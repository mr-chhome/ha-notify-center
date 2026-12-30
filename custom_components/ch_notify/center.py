"""Admin-only panel, local store and independent listener lifecycle."""

import asyncio
import hashlib
import json
from homeassistant.helpers.dispatcher import async_dispatcher_send
from email.utils import formataddr
from homeassistant.exceptions import HomeAssistantError
import html
import smtplib
import ssl
from copy import deepcopy
from datetime import timedelta
from email.message import EmailMessage
from pathlib import Path
from time import monotonic
from uuid import uuid4

import voluptuous as vol
from homeassistant.components import panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_change,
)
from homeassistant.helpers.storage import Store
from homeassistant.helpers.template import Template
from homeassistant.util import dt as dt_util

from . import engine as E
from .providers.pushplus import PushPlusProvider, DeliveryUnknown, PushRejected
import aiohttp


KEY = "ch_notify_manager"
ROOT = Path(__file__).parent


def destination(a, to):
    if a["kind"] == "push":
        parts = ["push", a.get("secret", ""), a.get("topic") or ""]
    elif a["kind"] == "ha":
        parts = ["ha", a.get("target")]
    else:
        parts = [
            "mail",
            a.get("host"),
            str(a.get("port")),
            a.get("user"),
            a.get("sender"),
            to,
        ]
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


def error_text(exc):
    if isinstance(exc, PushRejected):
        return str(exc)
    if isinstance(exc, (DeliveryUnknown, TimeoutError)):
        return "发送结果未知"
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return "SMTP 认证失败，请检查登录名及授权码"
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return "收件地址被拒绝，请核对收件人"
    if isinstance(exc, smtplib.SMTPResponseException):
        return f"SMTP 服务拒绝请求（{exc.smtp_code}）"
    if isinstance(exc, ssl.SSLError):
        return "证书或加密方式异常"
    if isinstance(exc, (aiohttp.ClientConnectorError, ConnectionRefusedError)):
        return "连接失败，请检查网络和服务器"
    return "发送失败（" + type(exc).__name__ + "）"


def smtp(a, to, title, body):
    msg = EmailMessage()
    msg["Subject"] = title
    msg["From"] = formataddr((a.get("display", ""), a["sender"]))
    msg["To"] = to
    msg.set_content(body)
    ctx = ssl.create_default_context()
    secure = a["tls"] == "ssl"
    cls = smtplib.SMTP_SSL if secure else smtplib.SMTP
    with cls(
        a["host"], int(a["port"]), timeout=15, **({"context": ctx} if secure else {})
    ) as client:
        if not secure:
            client.starttls(context=ctx)
        if a.get("user"):
            client.login(a["user"], a.get("secret", ""))
        if to:
            client.send_message(msg)


class Center:
    def __init__(self, hass):
        self.hass = hass
        self.store = Store(hass, 1, KEY, private=True)
        self.running = False
        self.signal = "ch_notify_pushplus_status"
        self.status = "尚未发送"
        self.last_source = self.last_attempt = self.last_success = None
        self.unsubs = []
        self.tasks = set()
        self.pending = {}
        self.last = {}
        self.slots = {}
        self.lock = asyncio.Lock()
        self.active = set()

    async def load(self):
        self.status = "尚未发送"
        self.last_source = self.last_attempt = self.last_success = None
        self.data = await self.store.async_load() or dict(
            rev=0,
            accounts=[],
            people=[],
            groups=[],
            rules=[],
            templates=[],
            deleted=[],
            history=[],
            settings=dict(
                keep=30,
                retry=0,
                mute=False,
                start="22:00",
                end="07:00",
                body=False,
                guard=True,
            ),
        )

    async def shutdown(self):
        self.running = False
        self.stop()
        for task in list(self.tasks):
            task.cancel()
        if self.tasks:
            await asyncio.gather(*list(self.tasks), return_exceptions=True)
        async with self.lock:
            await self.store.async_save(self.data)
        self.last.clear()
        self.slots.clear()

    def update_status(self, status, source):
        self.status = status
        self.last_source = source
        if status == "发送中":
            self.last_attempt = dt_util.utcnow()
        if status == "接口已接收":
            self.last_success = dt_util.utcnow()
        async_dispatcher_send(self.hass, self.signal)

    async def async_send(self, message, title, source):
        if not self.running or not message.strip():
            raise HomeAssistantError("通知中心未运行或正文为空")
        self.update_status("发送中", source)
        accounts = [a for a in self.data["accounts"] if a["kind"] == "push" and a["on"]]
        if not accounts:
            self.update_status("发送失败", source)
            raise HomeAssistantError("未启用 PushPlus 账号")
        failures = unknown = 0
        for a in accounts:
            status = await self.submit(a, "", title, message, source, a["name"])
            unknown += status == "发送结果未知"
            failures += status != "已提交"
        self.update_status(
            "发送结果未知" if unknown else "发送失败" if failures else "接口已接收",
            source,
        )
        if failures:
            raise HomeAssistantError(
                f"PushPlus 共 {len(accounts)} 个账号，成功 {len(accounts) - failures} 个，失败 {failures - unknown} 个，结果未知 {unknown} 个"
            )

    def snapshot(self):
        result = deepcopy(self.data)
        for a in result["accounts"]:
            a["configured"] = bool(a.pop("secret", ""))
        for row in result["history"]:
            row.pop("destination", None)
            row.pop("event_facts", None)
        warnings = E.compatibility_warnings(self.data)
        if warnings:
            result["warnings"] = warnings
        return result

    def prune(self, data=None):
        data = self.data if data is None else data
        limit = str(
            dt_util.now().date() - timedelta(days=int(data["settings"]["keep"]) - 1)
        )
        data["history"] = [x for x in data["history"] if x["time"][:10] >= limit][:2000]

    def record(self, name, route, status, body="", tries=1, **details):
        if not self.running:
            return
        self.data["history"].insert(
            0,
            dict(
                id=uuid4().hex,
                time=dt_util.now().isoformat(timespec="seconds"),
                name=name,
                route=route,
                status=status,
                tries=tries,
                **details,
                body=body if self.data["settings"]["body"] else "",
            ),
        )
        self.prune()
        self.store.async_delay_save(lambda: self.data, 2)

    async def save(self, request):
        async with self.lock:
            if not self.running:
                raise ValueError("通知中心已停用")
            old = self.data
            if request["rev"] != old["rev"]:
                raise ValueError("其他页面已修改配置，请刷新后重试")
            new = {
                k: deepcopy(request[k])
                for k in (
                    "accounts",
                    "people",
                    "groups",
                    "templates",
                    "rules",
                    "deleted",
                    "settings",
                )
            }
            prev = {a["id"]: a for a in old["accounts"]}
            for a in new["accounts"]:
                prev_a = prev.get(a["id"], {})
                if not a.get("secret"):
                    if prev_a.get("secret") and any(
                        (
                            str(prev_a.get(k)) != str(a.get(k))
                            if k == "port"
                            else prev_a.get(k) != a.get(k)
                        )
                        for k in ("kind", "host", "port", "user", "tls")
                    ):
                        raise ValueError("更改服务器或凭据类型请重新填写密钥")
                    a["secret"] = prev_a.get("secret", "")
                a.pop("configured", None)
            old_by_id = {rule["id"]: rule for rule in old["rules"]}
            E.normalize(
                {
                    "rules": [
                        rule
                        for rule in new["rules"]
                        if rule != old_by_id.get(rule["id"])
                    ]
                },
                dt_util.now(),
            )
            E.validate(new, old)
            new.update(rev=old["rev"] + 1, history=old["history"])
            self.prune(new)
            saved_history = list(old["history"])
            await self.store.async_save(new)
            if saved_history != old["history"]:
                new["history"] = old["history"]
                self.prune(new)
                self.store.async_delay_save(lambda: self.data, 1)
            self.data = new
            if not self.running:
                return
            if new["rules"] != old["rules"]:
                previous = {E.identity(r): r for r in E.runtime_rules(old["rules"])}
                keep = {
                    E.identity(r)
                    for r in E.runtime_rules(new["rules"])
                    if r["on"] and previous.get(E.identity(r)) == r
                }
                self.subscribe(keep)

    def stop(self, keep=()):
        for unsub in self.unsubs:
            unsub()
        self.unsubs.clear()
        for key in list(self.pending):
            if key not in keep:
                self.pending.pop(key).cancel()

    def subscribe(self, keep=()):
        self.stop(keep)
        self.unsubs.append(async_track_time_change(self.hass, self.tick, second=0))
        for r in E.runtime_rules(self.data["rules"]):
            if not r["on"]:
                continue
            if r["mode"] == "state":
                self.unsubs.append(
                    async_track_state_change_event(
                        self.hass, [r["entity"]], self.listener(r)
                    )
                )
            elif r["mode"] == "event":
                self.unsubs.append(
                    self.hass.bus.async_listen(r["event"], self.listener(r))
                )

    def listener(self, r):
        @callback
        def handle(event):
            if self.data["settings"].get("guard") and not self.hass.is_running:
                return
            if r["mode"] == "event":
                self.queue(r, None, event.data.get(r.get("field", ""), r["event"]))
                return
            a, b = [
                E.read(event.data.get(k), r.get("field"))
                for k in ("old_state", "new_state")
            ]
            if E.same(a, b):
                return
            task = self.pending.pop(E.identity(r), None)
            if task:
                task.cancel()
            if E.transition(a, b, r):
                self.queue(r, a, b)

        return handle

    @callback
    def tick(self, now):
        local = dt_util.as_local(now)
        if local.hour == local.minute == 0:
            self.prune()
            self.store.async_delay_save(lambda: self.data, 1)
        for r in self.data["rules"]:
            if not r["on"] or r["mode"] not in ("time", "interval"):
                continue
            slot = local.strftime("%Y%m%d%H%M")
            if self.slots.get(r["id"]) != slot and E.due(r, local):
                self.slots[r["id"]] = slot
                self.queue(r, None, slot)

    def queue(self, r, before, after):
        task = self.hass.async_create_task(self.run(r, before, after, dt_util.now()))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        if r["mode"] == "state" and int(r["hold"]):
            self.pending[E.identity(r)] = task

    def allowed(self, r, now, test=None):
        if test is None and not r["on"]:
            return "规则未启用"
        if E.quiet(self.data["settings"], now) and not r["urgent"]:
            return "免打扰"
        if test is None and monotonic() - self.last.get(E.identity(r), -1e12) < int(
            r["cool"]
        ):
            return "冷却中"
        cond = [
            E.match(
                (test or {}).get(
                    str(i), E.read(self.hass.states.get(q["entity"]), q.get("field"))
                ),
                q,
            )
            for i, q in enumerate(r["conditions"])
        ]
        if cond and not (all(cond) if r["logic"] == "all" else any(cond)):
            return "附加条件未满足"
        return ""

    async def run(self, r, before, after, triggered=None):
        id = E.identity(r)
        try:
            if r["mode"] == "state" and int(r["hold"]):
                await asyncio.sleep(int(r["hold"]))
                self.pending.pop(id, None)
                if not E.same(
                    E.read(self.hass.states.get(r["entity"]), r.get("field")), after
                ):
                    return
            if int(r["delay"]):
                await asyncio.sleep(int(r["delay"]))
            if (
                r not in E.runtime_rules(self.data["rules"])
                or self.allowed(r, dt_util.now())
                or id in self.active
            ):
                return
            await self.guarded_send(r, before, after, triggered)
        except Exception as exc:
            self.record(r["name"], "规则执行", type(exc).__name__, reason=r["mode"])

    async def guarded_send(self, r, before, after, triggered=None):
        key = E.identity(r)
        if key in self.active:
            raise ValueError("该来源正在发送")
        self.active.add(key)
        try:
            return await self.send(r, before, after, triggered=triggered, cooldown=True)
        finally:
            self.active.discard(key)

    def message(
        self,
        r,
        before="",
        after="",
        simulated=False,
        clock=None,
        sample=False,
        facts=None,
        capture=None,
    ):
        now = dt_util.now()
        now = clock or now
        vs = {
            "时间": now.strftime("%H:%M:%S"),
            "触发时间": now.isoformat(timespec="seconds"),
            "变化前": before,
            "变化后": after,
            "触发字段": r.get("field") or r.get("entity") or r["mode"],
        }
        state = self.hass.states.get(r["entity"]) if r.get("entity") else None
        friendly = state.attributes.get("friendly_name") if state else None
        alias = r.get("label") or friendly or r.get("name", "")
        stamp = now.strftime("%Y-%m-%d %H:%M:%S")
        vs.update(
            {
                "姓名": alias,
                "名称": alias,
                "实体名称": friendly or r.get("entity") or alias,
                "日期": stamp[:10],
                "开门时间": stamp,
                "查询时间": stamp,
            }
        )
        if "sources" in r:
            vs["触发时间"] = stamp
        for k, b in r["bindings"].items():
            if not E.valid_entity(b.get("entity")):
                vs[k] = ""
                continue
            if (
                after != ""
                and r["mode"] == "state"
                and b["entity"] == r.get("entity")
                and b.get("field", "") == r.get("field", "")
            ):
                vs[k] = E.format_value(after, b)
                continue
            vs[k] = E.format_value(
                E.read(self.hass.states.get(b["entity"]), b.get("field")), b
            )

        if sample:
            samples = [
                {"室温": "25 ℃", "天气": "多云", "余额": "58 元", "电量": "85%"},
                {"人员": "李四"},
                {"报警类型": "防撬", "变化后": "18:36"},
                {"余额": "48.26 元", "流量": "11 GB"},
                {"电量": "100%", "续航": "536 km"},
                {"触发字段": "车库摄像头"},
                {"时间": "19:22"},
            ]
            sample_data = samples[int(r.get("scene", 6))]
            sample_data.update(
                {
                    "话费余额": "48.26 元",
                    "剩余流量": "11 GB",
                    "剩余通话": "156 分钟",
                    "套餐流量": "50 GB",
                    "已用流量": "39 GB",
                    "位置": "家",
                    "车内温度": "26 ℃",
                    "门锁状态": "已上锁",
                    "电池电量": "82%",
                }
            )
            for k, v in sample_data.items():
                if k not in r["bindings"] or not r["bindings"][k].get("entity"):
                    vs[k] = v

        if facts:
            vs.update(facts)
        if capture is not None:
            for name in (
                "姓名",
                "名称",
                "实体名称",
                "人员",
                "开门时间",
                "触发时间",
                "时间",
                "日期",
                "变化前",
                "变化后",
                "触发字段",
            ):
                if name in vs:
                    capture[name] = (
                        vs[name]
                        if isinstance(vs[name], (str, float, int, bool, type(None)))
                        else str(vs[name])
                    )

        def render(t):
            if r.get("jinja"):
                return str(Template(t, self.hass).async_render(vs, parse_result=False))
            legacy = bool(E.DOUBLE.search(t)) and any(
                item == r for item in E.runtime_rules(self.data["rules"])
            )
            return E.render(t, vs, legacy=legacy)

        return render(r["title"]) or "Home Assistant", render(r["body"])

    async def deliver(self, a, target, title, body):
        if a["kind"] == "push":
            fmt = a.get("format", "txt")
            await PushPlusProvider(
                async_get_clientsession(self.hass),
                [a["secret"]],
                a.get("topic", ""),
                fmt,
            ).async_send_message(
                html.escape(body).replace("\n", "<br>") if fmt == "html" else body,
                title,
            )
        elif a["kind"] == "mail":
            await self.hass.async_add_executor_job(smtp, a, target, title, body)
        else:
            entity = a["target"]
            data = dict(title=title, message=body)
            if self.hass.states.get(entity):
                await self.hass.services.async_call(
                    "notify",
                    "send_message",
                    data,
                    target={"entity_id": entity},
                    blocking=True,
                )
            else:
                await self.hass.services.async_call(
                    "notify", entity.split(".", 1)[1], data, blocking=True
                )

    def person_matches(self, r, after, facts=None):
        E.check_person(r)
        if r.get("matchPerson") and facts and "人员" in facts:
            return facts["人员"] == r["matchPerson"]
        if r.get("matchPerson"):
            b = r["bindings"]["人员"]
            if (
                E.format_value(
                    after
                    if after != ""
                    and r["mode"] == "state"
                    and (b["entity"], b.get("field", ""))
                    == (r["entity"], r.get("field", ""))
                    else E.read(self.hass.states.get(b["entity"]), b.get("field")),
                    b,
                )
                != r["matchPerson"]
            ):
                return False
        return True

    async def send(
        self, r, before="", after="", only=None, triggered=None, cooldown=False
    ):
        if only and not only.get("destination"):
            raise ValueError("旧记录无法核实原接收目标，请核对当前规则后试发")
        E.check_person(r)
        if r.get("refresh"):
            ids = sorted(
                {
                    b["entity"]
                    for b in r["bindings"].values()
                    if E.valid_entity(b.get("entity"))
                }
            )
            if ids:
                await self.hass.services.async_call(
                    "homeassistant",
                    "update_entity",
                    {},
                    target={"entity_id": ids},
                    blocking=True,
                )
        if only:
            if [r.get("entity", ""), r.get("field", "")] != only.get("source"):
                raise ValueError("原触发来源已变化，无法重试")
            triggered = E.datetime.fromisoformat(only["triggered"])
        facts = only.get("event_facts") if only else None
        if not facts and only and only.get("display"):
            facts = {"姓名": only["display"], "名称": only["display"]}
        if not self.person_matches(r, after, facts):
            return ["人员不匹配"]
        captured = {}
        triggered = triggered or dt_util.now()
        title, body = self.message(
            r, before, after, clock=triggered, facts=facts, capture=captured
        )
        if not body.strip():
            raise ValueError("正文为空，请检查变量")
        paths = list(E.routes(self.data, r))
        if not paths:
            raise ValueError("原发送路径已变更" if only else "没有可用的发送路径")
        results = []
        if only:
            paths = [
                (a, p, to)
                for a, p, to in paths
                if (a["id"], p["id"], to) == (only["aid"], only["pid"], only["target"])
            ]
            if not paths:
                raise ValueError("原发送路径已变更")
            account, _, target = paths[0]
            if only["destination"] != destination(account, target):
                raise ValueError("接收目标已变化或旧记录无法核实，请核对当前规则后试发")
        pushes = [a for a, p, to in paths if a["kind"] == "push"]
        if pushes:
            self.update_status("发送中", r["name"])
        failed = unknown = False
        for a, p, to in paths:
            route = (
                a["name"]
                + " → "
                + p["name"]
                + (" · " + to if a["kind"] == "mail" else "")
            )
            status = await self.submit(
                a,
                to,
                title,
                body,
                r["name"],
                route,
                rule=r["id"],
                source=[r.get("entity", ""), r.get("field", "")],
                display=only["display"]
                if only and "display" in only
                else r.get("label", ""),
                event_facts=captured,
                destination=destination(a, to),
                pid=p["id"],
                reason=r["mode"] + " " + str(r.get("entity") or r.get("event") or ""),
                triggered=(triggered or dt_util.now()).isoformat(timespec="seconds"),
                before=None if before is None else str(before),
                after=None if after is None else str(after),
                native_values=True,
            )
            if cooldown and status == "已提交":
                self.last[E.identity(r)] = monotonic()
                cooldown = False
            unknown |= a["kind"] == "push" and status == "发送结果未知"
            failed |= a["kind"] == "push" and status != "已提交"
            results.append(route + " · " + status)
        if pushes:
            self.update_status(
                "发送结果未知" if unknown else "发送失败" if failed else "接口已接收",
                r["name"],
            )
        if not results:
            raise ValueError("原发送路径已变更")
        return results

    async def submit(self, a, to, title, body, name, route, **meta):
        for i in range(1 + int(self.data["settings"]["retry"])):
            if meta.get("destination") and not any(
                current["id"] == a["id"]
                and current["on"]
                and destination(current, to) == meta["destination"]
                for current in self.data["accounts"]
            ):
                raise ValueError("发送目标已变化，请核对当前规则")
            if not self.running:
                raise HomeAssistantError("已停止")
            try:
                await self.deliver(a, to, title, body)
                status = "已提交"
                break
            except Exception as exc:
                status = error_text(exc)
                if isinstance(exc, (DeliveryUnknown, TimeoutError)):
                    status = "发送结果未知"
                    break
                if a["kind"] == "push":
                    if not isinstance(exc, aiohttp.ClientConnectorError):
                        break
                elif isinstance(exc, smtplib.SMTPResponseException):
                    if (
                        isinstance(exc, smtplib.SMTPAuthenticationError)
                        or not 400 <= exc.smtp_code < 500
                    ):
                        break
                elif type(exc) is not OSError and not isinstance(
                    exc, ConnectionRefusedError
                ):
                    break
                if i < int(self.data["settings"]["retry"]):
                    await asyncio.sleep(2**i)
        self.record(
            name,
            route,
            status,
            title + "\n" + body,
            i + 1,
            channel=a["kind"],
            aid=a["id"],
            target=to,
            **meta,
        )
        return status


@websocket_api.websocket_command(
    {
        vol.Required("type"): "ch_notify/center",
        vol.Required("op"): str,
        vol.Optional("data", default={}): dict,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def api(hass, connection, msg):
    hub = hass.data[KEY]
    op, d = msg["op"], msg["data"]
    try:
        if not hub.running:
            raise ValueError("集成尚未加载")
        result = None
        if op == "retry":
            old = next(
                (
                    x
                    for x in hub.data["history"]
                    if x["id"] == d["id"] and x["status"] != "已提交"
                ),
                None,
            )
            if not old or not old.get("rule"):
                raise ValueError("该记录无法重试")
            r = next((x for x in hub.data["rules"] if x["id"] == old["rule"]), None)
            if not r:
                raise ValueError("原通知规则已删除，无法重试")
            if not all(
                k in old
                for k in ("aid", "pid", "target", "before", "after", "triggered")
            ):
                raise ValueError("原发送记录缺少路径，无法重试")
            r = E.resolve(r, old.get("source"))

            def original(k):
                value = old.get(k)
                return (
                    None if not old.get("native_values") and value == "None" else value
                )

            result = await hub.send(r, original("before"), original("after"), old)
        elif op == "connect":
            a = next(
                x
                for x in hub.data["accounts"]
                if x["id"] == d["id"] and x["kind"] == "mail"
            )
            try:
                await hass.async_add_executor_job(smtp, a, "", "", "")
            except Exception as exc:
                raise ValueError(error_text(exc)) from exc
            result = True
        elif op == "test_account":
            a = next(x for x in hub.data["accounts"] if x["id"] == d["id"] and x["on"])
            to = d.get("to", "")
            if a["kind"] == "mail" and ("@" not in to or "\n" in to or "\r" in to):
                raise ValueError("请填写测试邮箱")
            try:
                await hub.deliver(a, to, "Notify 2.1.3", "家庭通知中心 · 渠道测试")
            except Exception as exc:
                if isinstance(exc, (DeliveryUnknown, TimeoutError)):
                    hub.record("渠道测试", a["name"], "发送结果未知", channel=a["kind"])
                    raise ValueError("发送结果未知，请检查是否已收到通知") from exc
                hub.record("渠道测试", a["name"], error_text(exc), channel=a["kind"])
                raise ValueError(error_text(exc)) from exc
            hub.record("渠道测试", a["name"], "已提交", channel=a["kind"])
        elif op == "save":
            await hub.save(d)
        elif op == "delete":
            async with hub.lock:
                ids = set(d["ids"])
                hub.data["history"] = [
                    x for x in hub.data["history"] if x["id"] not in ids
                ]
                await hub.store.async_save(hub.data)
        elif op == "send":
            r = next(x for x in hub.data["rules"] if x["id"] == d["id"])
            r = E.resolve(r, d.get("source"))
            if d.get("respect"):
                reason = hub.allowed(r, dt_util.now())
                if reason:
                    raise ValueError(reason)
            sender = hub.guarded_send if d.get("respect") else hub.send
            after = d.get("after", "")
            if r["mode"] == "state" and after == "":
                after = E.read(hass.states.get(r["entity"]), r.get("field"))
                if after in (None, ""):
                    raise ValueError("未读取到触发实体状态或属性，请先核对来源")
            result = await sender(r, d.get("before", ""), after)
        elif op == "preview":
            draft = d["rule"]
            E.normalize({"rules": [draft]}, dt_util.now())
            if d.get("source"):
                if len(d["source"]) != 2:
                    raise ValueError("请选择触发来源")
                d["source"][1] = d["source"][1] or ""
            if draft["mode"] == "state" and draft.get("sources"):
                sources = [
                    {
                        **s,
                        "label": s.get("label")
                        or s.get("entity")
                        or ("爷爷" if str(draft.get("scene")) == "1" else "示例设备"),
                    }
                    for s in draft["sources"]
                    if [s.get("entity"), s.get("field", "")] == d.get("source")
                ]
                draft = {**draft, "sources": sources[:1]}
            r = E.resolve(draft, d.get("source"))
            if r["mode"] == "state":
                E.check_condition(r)
            for condition in r["conditions"]:
                E.check_condition(condition)
            clock = (
                E.datetime.fromisoformat(d["clock"])
                if d.get("clock")
                else dt_util.now()
            )
            title, body = hub.message(
                r, d.get("before", ""), d.get("after", ""), True, clock, d.get("sample")
            )
            result = dict(
                title=title,
                body=body,
                next=[],
                status=hub.allowed(
                    r,
                    clock,
                    {k: v for k, v in d.get("conditions", {}).items() if v != ""},
                ),
                paths=[
                    a["name"] + " → " + p["name"] for a, p, to in E.routes(hub.data, r)
                ],
            )
            if not result["status"] and not hub.person_matches(r, d.get("after", "")):
                result["status"] = "人员不匹配"
            if r["mode"] in ("interval", "time"):
                if (
                    r["mode"] == "interval"
                    and not 1 <= E.integer(r["interval"], "周期间隔") <= 3650
                ):
                    raise ValueError("周期无效")
                result["next"] = E.next_runs(r, dt_util.now())
                if d.get("clock"):
                    result["hit"] = E.due(r, E.datetime.fromisoformat(d["clock"]))
            if r["mode"] == "state":
                result["hit"] = E.transition(
                    d.get("before"), d.get("after"), r
                ) and E.integer(d.get("elapsed"), "模拟持续秒数", 0) >= E.integer(
                    r["hold"], "持续秒数", 0
                )
            elif r["mode"] == "event":
                result["hit"] = r["event"] == d.get("event", "")
            if r["mode"] == "manual":
                result["hit"] = True
            if d.get("startup") and hub.data["settings"]["guard"]:
                result["status"] = "已过滤启动事件"
        elif op != "load":
            raise ValueError("不支持该操作")
        connection.send_result(
            msg["id"], result if result is not None else hub.snapshot()
        )
    except ValueError as exc:
        connection.send_error(msg["id"], "invalid", str(exc)[:150])
    except Exception as exc:
        connection.send_error(
            msg["id"], "failed", "操作失败，请核对配置：" + type(exc).__name__
        )


async def install(hass):
    hub = Center(hass)
    hass.data[KEY] = hub

    async def trigger(call):
        if call.context.user_id:
            user = await hass.auth.async_get_user(call.context.user_id)
            if not user or not user.is_admin:
                raise HomeAssistantError("仅管理员可调用")
        r = next(
            (x for x in hub.data["rules"] if x["id"] == call.data["rule_id"]), None
        )
        if not hub.running or not r:
            raise HomeAssistantError("规则未加载")
        r = E.resolve(r, call.data.get("source"))
        if hub.allowed(r, dt_util.now()):
            return
        if E.identity(r) in hub.active:
            return
        await hub.guarded_send(
            r, call.data.get("before", ""), call.data.get("after", "")
        )

    hass.services.async_register(
        "ch_notify",
        "send_rule",
        trigger,
        schema=vol.Schema(
            {
                vol.Required("rule_id"): str,
                vol.Optional("source"): vol.ExactSequence([str, str]),
                vol.Optional("before"): str,
                vol.Optional("after"): str,
            }
        ),
    )
    websocket_api.async_register_command(hass, api)
    await hass.http.async_register_static_paths(
        [StaticPathConfig("/ch_notify_static", str(ROOT / "www"), False)]
    )


async def show_panel(hass):
    await panel_custom.async_register_panel(
        hass,
        webcomponent_name="notify-family-panel",
        frontend_url_path="ch-notify",
        sidebar_title="通知中心管理",
        sidebar_icon="mdi:bell-ring-outline",
        module_url="/ch_notify_static/panel.js?v=213",
        require_admin=True,
    )

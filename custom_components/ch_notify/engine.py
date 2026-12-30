"""Pure condition, schedule and routing functions for Notify 2."""

import re
from datetime import datetime, timedelta
from math import isfinite


VARIABLE = re.compile(r"(?<!\{)\{([^{}]+)\}(?!\})")
DOUBLE = re.compile(r"\{\{[^{}]+\}\}")


def integer(value, label, default=None):
    if value in ("", None) and default is not None:
        return default
    if not re.fullmatch(r"\d+", str(value)):
        raise ValueError(f"{label}请填写非负整数")
    return int(value)


def schedule_start(c, dt):
    try:
        start = datetime.fromisoformat(c["start"])
    except (TypeError, ValueError, KeyError):
        raise ValueError("请选择有效的首次执行时间") from None
    if start.tzinfo:
        if dt.tzinfo:
            start = start.astimezone(dt.tzinfo)
        start = start.replace(tzinfo=None)
    return start.replace(second=0, microsecond=0)


def normalize(c, now):
    for r in c["rules"]:
        for item in [r, *(r.get("sources") or [])]:
            for k in ("hold", "delay", "cool"):
                if item.get(k) == "":
                    item[k] = 0
            if item.get("field", "") is None:
                item["field"] = ""
        if r["mode"] == "interval" and r.get("start"):
            start = schedule_start(r, now)
            r["start"] = start.isoformat(timespec="minutes")
        if r["mode"] == "time" and re.fullmatch(
            r"\d{2}:\d{2}:[0-5]\d", r.get("time") or ""
        ):
            r["time"] = r["time"][:5]


def read(state, field=""):
    if state is None:
        return None
    return state.attributes.get(field) if field else state.state


def number(v):
    try:
        n = float(v)
    except (TypeError, ValueError):
        raise ValueError("请填写有效数值") from None
    if not isfinite(n):
        raise ValueError("数值无效")
    return n


def same(a, b):
    if a is None or b is None:
        return a is b
    if isinstance(a, bool) or isinstance(b, bool):
        return str(a).casefold() == str(b).casefold()
    return str(a) == str(b)


def check_condition(q):
    op = q.get("op")
    if op in ("eq", "ne", "from", "gt", "ge", "lt", "le", "range") and q.get(
        "value"
    ) in ("", None):
        raise ValueError("请填写区间下限" if op == "range" else "请填写目标值")
    if op == "from" and (q.get("old") in ("", None) or same(q["old"], q["value"])):
        raise ValueError("请填写不同的原状态与目标状态")
    if op in ("gt", "lt", "ge", "le", "range"):
        low = number(q["value"])
        if op == "range":
            if q.get("high") in ("", None):
                raise ValueError("请填写区间上限")
            if number(q["high"]) <= low:
                raise ValueError("区间上限必须大于下限")


def match(v, c):
    if v is None:
        return False
    op = c["op"]
    if op in ("eq", "ne", "from"):
        return same(v, c.get("value", "")) != (op == "ne")
    try:
        n, t = number(v), number(c["value"])
        if op == "range":
            return t <= n <= number(c["high"])
        return {"gt": n > t, "ge": n >= t, "lt": n < t, "le": n <= t}.get(op, False)
    except (TypeError, ValueError, KeyError):
        return False


def transition(a, b, c):
    if a is None or b is None or same(a, b):
        return False
    op = c["op"]
    if op == "offline":
        return b == "unavailable"
    if op == "online":
        return a == "unavailable" and b not in ("unknown", "unavailable")
    if a in ("unknown", "unavailable") or b in ("unknown", "unavailable"):
        return False
    if op == "changed":
        return True
    if op == "from":
        return same(a, c["old"]) and match(b, c)
    return not match(a, c) and match(b, c)


def due(c, dt):
    if c["mode"] == "interval":
        start = schedule_start(c, dt)
        elapsed = int(
            (dt.replace(tzinfo=None, second=0, microsecond=0) - start).total_seconds()
        )
        return (
            elapsed >= 0
            and elapsed
            % (int(c["interval"]) * {"min": 60, "hour": 3600, "day": 86400}[c["unit"]])
            == 0
        )
    return dt.strftime("%H:%M") == c["time"][:5] and (
        c["freq"] == "daily"
        or c["freq"] == "weekly"
        and dt.weekday() in c["days"]
        or c["freq"] == "monthly"
        and dt.day == int(c["day"])
        or c["freq"] == "once"
        and dt.date().isoformat() == c["date"]
    )


def next_runs(c, dt):
    if c["mode"] == "interval":
        d = schedule_start(c, dt)
        dt = dt.replace(tzinfo=None, second=0, microsecond=0)
        step = timedelta(
            minutes=int(c["interval"]) * {"min": 1, "hour": 60, "day": 1440}[c["unit"]]
        )
        if d < dt:
            d += ((dt - d) // step) * step
        if d < dt:
            d += step
        return [str(d + i * step)[:16] for i in range(3)]
    dt = dt.replace(tzinfo=None, second=0, microsecond=0)
    raw_time = c.get("time") or ""
    if not re.fullmatch(r"\d{2}:\d{2}(:[0-5]\d)?", raw_time):
        raise ValueError("请填写有效的执行时间")
    clock = raw_time[:5]
    if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", clock):
        raise ValueError("请填写有效的执行时间")
    if c["freq"] == "once":
        d = datetime.strptime(c["date"] + "T" + clock, "%Y-%m-%dT%H:%M")
        return [str(d)[:16]] if d >= dt else []
    h, m = map(int, clock.split(":"))
    out = []
    for i in range(370):
        d = dt.replace(hour=h, minute=m) + timedelta(days=i)
        if d >= dt and due(c, d):
            out.append(str(d)[:16])
        if len(out) == 3:
            break
    return out


def quiet(settings, dt):
    if not settings.get("mute"):
        return False
    a, b = settings["start"], settings["end"]
    t = dt.strftime("%H:%M")
    return a <= t < b if a < b else t >= a or t < b


def routes(config, r):
    ids = set(r["people"])
    for g in config["groups"]:
        if g["id"] in ids:
            ids.update(g["members"])
    sent = set()
    for p in config["people"]:
        if p["id"] not in ids:
            continue
        for a in config["accounts"]:
            if (
                not a["on"]
                or a["id"] not in r["accounts"]
                or a["id"] not in p["accounts"]
            ):
                continue
            targets = (
                re.split(r"[,;，\s]+", p.get("email", "").strip())
                if a["kind"] == "mail"
                else [a["id"]]
            )
            for target in targets:
                key = a["id"], target
                if target and key not in sent:
                    sent.add(key)
                    yield a, p, target


def format_value(raw, b):
    if raw is None or raw in ("unavailable", "unknown", ""):
        return b.get("fallback", "")
    for line in b.get("mapping", "").splitlines():
        k, sep, v = line.partition("=")
        if sep and same(raw, k.strip()):
            return v.strip()
    if b.get("digits", "") != "":
        try:
            digits = integer(b["digits"], "小数位数")
            if digits <= 10:
                raw = f"{number(raw):.{digits}f}"
        except (ValueError, TypeError):
            pass
    return str(raw) + b.get("unit", "")


def render(s, values, legacy=False):
    pattern = re.compile(r"\{([^{}]+)\}") if legacy else VARIABLE
    if not legacy and DOUBLE.search(s):
        raise ValueError("双花括号请使用高级 Jinja2 模式")
    parts = []
    for line in s.splitlines():
        if any(values.get(k) in (None, "") for k in pattern.findall(line)):
            continue
        parts.append(pattern.sub(lambda m: str(values[m[1]]), line))
    return "\n".join(parts).strip()


def empty_sources(r):
    return r.get("mode") == "state" and "sources" in r and not r["sources"]


def runtime_rules(rules):
    """Skip only stored empty source lists, never fall back to the legacy entity."""
    return expanded(r for r in rules if not empty_sources(r))


def valid_entity(value):
    return isinstance(value, str) and bool(
        re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", value)
    )


def check_person(r):
    if r.get("matchPerson") and not valid_entity(
        (r.get("bindings", {}).get("人员") or {}).get("entity")
    ):
        raise ValueError("请绑定人员变量，或取消指定人员筛选")


def validate(c, previous=None):
    previous = previous or {}
    old_accounts = {a["id"]: a for a in previous.get("accounts", [])}
    prior = {r["id"]: r for r in previous.get("rules", [])}
    old_rules = {identity(r): r for r in runtime_rules(prior.values())}
    old_templates = {t["id"]: t for t in previous.get("templates", [])}
    for t in c["templates"]:
        if t != old_templates.get(t["id"]):
            check_person(t)
    for rule in c["rules"]:
        if empty_sources(rule) and rule != prior.get(rule["id"]):
            raise ValueError("请添加触发来源")
    ids = set()
    for category in ("accounts", "people", "groups", "rules", "templates"):
        for item in c[category]:
            if (
                not item["name"].strip()
                or not re.fullmatch(r"[\w-]{1,96}", item["id"])
                or item["id"] in ids
            ):
                raise ValueError("名称或标识不正确")
            ids.add(item["id"])
    accounts = {a["id"] for a in c["accounts"]}
    people = {p["id"] for p in c["people"]}
    groups = {g["id"] for g in c["groups"]}
    for a in c["accounts"]:
        if a == old_accounts.get(a["id"]):
            continue
        validate_account(a)
    tokens = [a["secret"] for a in c["accounts"] if a["kind"] == "push"]
    if len(tokens) != len(set(tokens)):
        raise ValueError("PushPlus Token 重复")
    for p in c["people"]:
        if any(
            a["kind"] == "mail" and a["id"] in p["accounts"] for a in c["accounts"]
        ) and not re.fullmatch(
            r"[^\s,;，@]+@[^\s,;，@]+(?:\s*[,;，]\s*[^\s,;，@]+@[^\s,;，@]+)*",
            p.get("email", ""),
        ):
            raise ValueError("请填写有效收件地址")
        if not set(p["accounts"]) <= accounts:
            raise ValueError("账号仍被接收人引用")
    for g in c["groups"]:
        if not set(g["members"]) <= people:
            raise ValueError("成员仍被群组引用")
    for r in runtime_rules(c["rules"]):
        if (
            not set(r["accounts"]) <= accounts
            or not set(r["people"]) <= people | groups
        ):
            raise ValueError("该项目仍被规则引用")
        if r["on"] and not list(routes(c, r)):
            raise ValueError("启用的规则缺少有效发送路径")
        if old_rules and old_rules.get(identity(r)) == r:
            continue
        validate_rule(r)
    s = c["settings"]
    if previous.get("settings") == s:
        return
    validate_settings(s)


def expanded(rules):
    """Resolve one listener per entity/field without mutating stored rules."""
    for rule in rules:
        if rule["mode"] != "state" or "sources" not in rule:
            yield rule
            continue
        seen = set()
        if not rule["sources"]:
            raise ValueError("请添加触发来源")
        for s in rule["sources"]:
            key = (s["entity"], s.get("field", ""))
            if key in seen:
                raise ValueError("同一实体字段不能重复添加")
            seen.add(key)
            if not s.get("label", "").strip():
                raise ValueError("请填写显示名称")
            if re.search(r"[{}]", s["label"]):
                raise ValueError("显示名称不能包含变量括号")
            r = {
                **rule,
                "sources": [s],
                "field": s.get("field") or "",
                **{
                    k: s[k]
                    for k in (
                        "entity",
                        "label",
                        "op",
                        "old",
                        "value",
                        "high",
                        "hold",
                    )
                    if k in s
                },
            }
            if s.get("own"):
                r.update(title=s["title"], body=s["body"])
            yield r


def identity(r):
    if r["mode"] == "state":
        return (r["id"], r["entity"], r.get("field", ""))
    return r["id"]


def resolve(rule, source=None):
    choices = list(expanded([rule]))
    if rule["mode"] != "state" or "sources" not in rule:
        return choices[0]
    if source is None:
        if len(choices) == 1:
            return choices[0]
        raise ValueError("请选择触发来源")
    if len(source) == 2:
        source = [source[0], source[1] or ""]
    for r in choices:
        if [r["entity"], r.get("field", "")] == source:
            return r
    raise ValueError("触发来源已变更")


def validate_account(a):
    if a["kind"] == "mail":
        if not (
            1 <= integer(a.get("port"), "端口") <= 65535
            and a.get("host")
            and "@" in a.get("sender", "")
            and a.get("tls") in ("ssl", "starttls")
        ):
            raise ValueError("邮件设置不完整")
    elif a["kind"] == "push":
        a["secret"] = (a.get("secret") or "").strip()
        if not a["secret"] or re.search(r"[,;，；\s]", a["secret"]):
            raise ValueError("每个微信账号请填写一个 Token")
    elif a["kind"] == "ha":
        if a["target"] == "notify.ch_notify_pushplus" or not re.fullmatch(
            r"notify\.[a-z0-9_]+", a["target"]
        ):
            raise ValueError("请选择 HA 通知目标")
    else:
        raise ValueError("渠道不可用")


def validate_rule(r):
    if (
        r["mode"] == "time"
        and r["freq"] == "monthly"
        and not 1 <= integer(r.get("day"), "日期") <= 31
    ):
        raise ValueError("日期超出范围")
    if r["mode"] == "interval" and not r.get("start"):
        raise ValueError("请选择首次执行时间")
    if r["mode"] == "time" and r["freq"] == "once" and not r.get("date"):
        raise ValueError("请选择日期")
    if (
        r["mode"] == "state"
        and r["op"] in ("eq", "ne", "from")
        and r.get("value") in ("", None)
    ):
        raise ValueError("请填写目标值")
    for b in r["bindings"].values():
        if not re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", b.get("entity", "")):
            raise ValueError("变量尚未绑定")
        if (
            b.get("digits", "") != ""
            and not 0 <= integer(b["digits"], "小数位数") <= 10
        ):
            raise ValueError("小数位数无效")
    if not r["title"] or not r["body"]:
        raise ValueError("标题或正文为空")

    if not r.get("jinja"):
        if DOUBLE.search(r["title"] + "\n" + r["body"]):
            raise ValueError("双花括号请使用高级 Jinja2 模式")
        for k in VARIABLE.findall(r["title"] + "\n" + r["body"]):
            if k not in (
                "时间",
                "变化前",
                "变化后",
                "触发字段",
                "触发时间",
                "姓名",
                "名称",
                "开门时间",
                "查询时间",
                "日期",
                "实体名称",
            ) and not r["bindings"].get(k, {}).get("entity"):
                raise ValueError("请绑定变量 " + k)
    for n in ("delay", "hold", "cool"):
        if (
            not 0
            <= integer(
                r.get(n, 0),
                {"hold": "持续秒数", "delay": "延迟读取秒数", "cool": "冷却秒数"}[n],
                0,
            )
            <= 31536000
        ):
            raise ValueError("时间超出范围")
    if r["mode"] in ("time", "interval"):
        if (
            r["mode"] == "interval"
            and not 1 <= integer(r.get("interval"), "周期间隔") <= 3650
        ):
            raise ValueError("周期无效")
        try:
            runs = next_runs(r, datetime.now())
        except (ValueError, TypeError, KeyError, OverflowError):
            raise ValueError("请检查日期、执行时间及周期设置") from None
        if not runs and r.get("freq") != "once":
            raise ValueError("请选择执行时间")
    if r["mode"] == "event" and (not r["event"] or r["event"] == "*"):
        raise ValueError("请指定事件名")
    for test in r["conditions"] + ([r] if r["mode"] == "state" else []):
        if not re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", test.get("entity", "")):
            raise ValueError("请选择实体")
        check_condition(test)
    check_person(r)


def validate_settings(s):
    if s.get("mute"):
        if (
            not all(
                re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", s.get(k) or "")
                for k in ("start", "end")
            )
            or s["start"] == s["end"]
        ):
            raise ValueError("免打扰起止时间必须完整且不同")
    if not 0 <= integer(s.get("retry"), "重试次数") <= 5 or integer(
        s.get("keep"), "保留天数"
    ) not in (
        7,
        15,
        30,
        90,
    ):
        raise ValueError("记录或重试设置无效")


def compatibility_warnings(c):
    warnings = [
        f"{r['name']} · 缺少触发来源，当前无法执行，请编辑或删除规则"
        for r in c["rules"]
        if empty_sources(r)
    ]
    for items, check in (
        (c["accounts"], validate_account),
        (runtime_rules(c["rules"]), validate_rule),
        (c["templates"], check_person),
        ([c["settings"]], validate_settings),
    ):
        for item in items:
            try:
                check(dict(item))
            except (ValueError, TypeError, KeyError) as exc:
                warnings.append(f"{item.get('name', '系统设置')} · {exc}")
    return list(dict.fromkeys(warnings))

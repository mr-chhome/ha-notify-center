"""Run separately from HA. All network calls and core callbacks are isolated."""

import asyncio, sys, types, importlib, unittest
from pathlib import Path
from datetime import datetime
from types import SimpleNamespace as N
from unittest.mock import AsyncMock, Mock, patch

root = Path(__file__).resolve().parents[1] / "custom_components" / "ch_notify"


def mod(name, **kw):
    obj = types.ModuleType(name)
    vars(obj).update(kw)
    sys.modules[name] = obj
    if "." in name:
        parent, attr = name.rsplit(".", 1)
        setattr(sys.modules[parent], attr, obj)
    return obj


noop = lambda x: x
mod("ch_notify", __path__=[str(root)])
mod("homeassistant")
mod("homeassistant.components", panel_custom=N())
mod("homeassistant.components.http", StaticPathConfig=Mock())
mod(
    "homeassistant.components.websocket_api",
    async_response=noop,
    require_admin=noop,
    websocket_command=lambda s: noop,
)
mod("homeassistant.exceptions", HomeAssistantError=RuntimeError)
mod("homeassistant.core", callback=noop)
mod("homeassistant.helpers")
mod("homeassistant.helpers.dispatcher", async_dispatcher_send=Mock())
mod("homeassistant.helpers.aiohttp_client", async_get_clientsession=noop)
mod("homeassistant.helpers.template", Template=Mock())
mod(
    "homeassistant.helpers.event",
    async_track_time_change=Mock(return_value=Mock()),
    async_track_state_change_event=Mock(return_value=Mock()),
)
mod(
    "homeassistant.helpers.storage",
    Store=Mock(
        return_value=N(
            async_load=AsyncMock(return_value=None),
            async_save=AsyncMock(),
            async_delay_save=Mock(),
        )
    ),
)
mod(
    "homeassistant.util",
    dt=N(utcnow=datetime.now, now=lambda: datetime(2026, 12, 18, 8), as_local=noop),
)
C = importlib.import_module("ch_notify.center")
E = C.E


class Tests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.state = N(state="18", attributes={"alarm": "a"})
        self.h = N(
            states=N(get=lambda k: self.state),
            services=N(async_call=AsyncMock()),
            async_create_task=asyncio.create_task,
            is_running=True,
        )
        self.hub = C.Center(self.h)
        await self.hub.load()
        self.hub.running = True
        c = self.hub.snapshot()
        c["accounts"] = [
            dict(id="a", kind="ha", name="mobile", target="notify.phone", on=True)
        ]
        c["people"] = [dict(id="p", name="me", accounts=["a"])]
        c["groups"] = [dict(id="g", name="home", members=["p"])]
        c["rules"] = [
            dict(
                id="r",
                name="r",
                on=True,
                mode="state",
                entity="sensor.demo",
                field="alarm",
                op="changed",
                title="alert",
                body="{变化后} {余额}",
                bindings={"余额": {"entity": "sensor.demo", "unit": "元"}},
                people=["p", "g"],
                accounts=["a"],
                conditions=[],
                logic="all",
                hold=0,
                delay=0,
                cool=0,
                urgent=False,
            )
        ]
        await self.hub.save(c)
        self.r = self.hub.data["rules"][0]

    def change(self, a, b):
        self.state.attributes["alarm"] = b
        self.hub.listener(self.r)(
            N(
                data={
                    "old_state": N(state="18", attributes={"alarm": a}),
                    "new_state": self.state,
                }
            )
        )

    async def test_attribute(self):
        self.change("a", "a")
        self.assertFalse(self.hub.tasks)
        self.change("a", "b")
        await asyncio.gather(*self.hub.tasks)
        self.h.services.async_call.assert_awaited_once()
        self.assertEqual(
            self.h.services.async_call.await_args.args[2]["message"], "b 18元"
        )
        self.assertFalse(self.hub.data["history"][0]["body"])

    async def test_hold_cancel(self):
        self.r.update(hold=60, op="eq", value="b")
        self.change("a", "b")
        self.change("b", "a")
        await asyncio.gather(*self.hub.tasks, return_exceptions=True)
        self.h.services.async_call.assert_not_called()

    async def test_schedule(self):
        self.r.update(mode="time", freq="daily", time="08:00")
        for _ in range(2):
            self.hub.tick(datetime(2026, 12, 18, 8))
        await asyncio.gather(*self.hub.tasks)
        self.h.services.async_call.assert_awaited_once()

    def test_calendar(self):
        d = datetime(2026, 1, 31, 7)
        c = dict(mode="time", freq="monthly", time="08:00", day=31)
        self.assertEqual(E.next_runs(c, d)[1], "2026-03-31 08:00")
        c.update(freq="weekly", days=[0])
        self.assertEqual(E.next_runs(c, d)[0], "2026-02-02 08:00")
        c.update(freq="once", date="2026-02-01")
        self.assertEqual(len(E.next_runs(c, d)), 1)
        c.update(mode="interval", interval=6, unit="hour", start="2026-01-01T00:00")
        self.assertEqual(E.next_runs(c, d)[0], "2026-01-31 12:00")

    def test_compare(self):
        for a, b, op, v in [
            (40, 30, "le", "30"),
            (30, 31, "gt", "30"),
            ("unavailable", "on", "online", ""),
            ("on", "unavailable", "offline", ""),
            ("off", "on", "from", "on"),
            (30, 35, "range", "31"),
        ]:
            with self.subTest(op=op):
                self.assertTrue(
                    E.transition(a, b, dict(op=op, value=v, old="off", high=40))
                )
        self.assertFalse(E.transition(12, 15, dict(op="lt", value=20)))
        self.assertFalse(E.transition("unknown", "on", dict(op="changed")))

    def test_quiet(self):
        s = dict(mute=True, start="22:00", end="07:00")
        self.assertTrue(E.quiet(s, datetime(2026, 1, 1, 2)))
        self.assertFalse(E.quiet(s, datetime(2026, 1, 1, 7)))

    def test_format(self):
        self.assertEqual(E.format_value("on", {"mapping": "on=开门"}), "开门")
        self.assertEqual(E.render("test\n余额 {余额}", {}), "test")

    async def test_conflict_and_redaction(self):
        c = self.hub.snapshot()
        self.assertNotIn("first", str(c))
        c["accounts"].append(
            dict(id="w", kind="push", name="wx", on=True, secret="private")
        )
        await self.hub.save(c)
        self.assertNotIn("private", str(self.hub.snapshot()))
        with self.assertRaises(ValueError):
            await self.hub.save(c)
        await self.hub.save(self.hub.snapshot())
        self.assertEqual(self.hub.data["accounts"][1]["secret"], "private")

    async def test_references(self):
        c = self.hub.snapshot()
        c["accounts"] = []
        with self.assertRaises(ValueError):
            await self.hub.save(c)

    async def test_retry_and_history(self):
        self.hub.data["settings"].update(retry=1, body=True)
        self.hub.deliver = AsyncMock(side_effect=[OSError(), None])
        with patch.object(asyncio, "sleep", new=AsyncMock()):
            await self.hub.send(self.r, "a", "b")
        self.assertEqual(self.hub.data["history"][0]["tries"], 2)
        self.assertIn("18元", self.hub.data["history"][0]["body"])

    async def test_mail(self):
        with patch.object(C.smtplib, "SMTP") as fake:
            C.smtp(
                dict(
                    host="smtp.example.com",
                    port=587,
                    tls="starttls",
                    sender="me@example.com",
                    user="me",
                    secret="abc",
                ),
                "a@example.com",
                "测试",
                "正文",
            )
            c = fake.return_value.__enter__.return_value
            c.starttls.assert_called_once()
            c.login.assert_called_once()
            c.send_message.assert_called_once()

    async def test_stop(self):
        await self.hub.shutdown()
        self.assertEqual(self.hub.unsubs, [])

    async def test_all_enabled_only(self):
        self.hub.data["accounts"] += [
            dict(kind="push", id=str(i), name=str(i), on=i != 1) for i in range(3)
        ]
        self.hub.deliver = AsyncMock(side_effect=[OSError(), None])
        with self.assertRaises(RuntimeError):
            await self.hub.async_send("正文", "标题", "HA")
        self.assertEqual(
            [call.args[0]["id"] for call in self.hub.deliver.await_args_list],
            ["0", "2"],
        )
        self.assertEqual(self.hub.status, "发送失败")
        self.hub.deliver = AsyncMock()
        await self.hub.async_send("正文", "标题", "HA")
        self.assertEqual(self.hub.status, "接口已接收")
        await self.hub.send(self.r, "a", "b")
        self.assertEqual(self.hub.deliver.await_count, 3)
        self.assertEqual(self.hub.deliver.await_args.args[0]["kind"], "ha")

    async def test_empty(self):
        with self.assertRaises(RuntimeError):
            await self.hub.async_send("正文", "标题", "HA")
        self.assertEqual(self.hub.status, "发送失败")

    async def test_disabled(self):
        await self.hub.shutdown()
        with self.assertRaises(RuntimeError):
            await self.hub.async_send("正文", "标题", "HA")

    async def test_schedule_cancel(self):
        self.r.update(hold=50)
        self.change("a", "b")
        c = self.hub.snapshot()
        c["rules"] = []
        await self.hub.save(c)
        await asyncio.gather(*self.hub.tasks, return_exceptions=True)
        self.h.services.async_call.assert_not_called()

    async def test_preview_no_effect(self):
        self.h.data = {C.KEY: self.hub}
        conn = Mock()
        await C.api(
            self.h,
            conn,
            dict(op="preview", data=dict(rule=self.r, before="a", after="b"), id=1),
        )
        self.assertTrue(conn.send_result.call_args.args[1]["hit"])
        self.assertEqual(self.hub.data["history"], [])
        self.assertFalse(self.hub.last)

    async def test_no_self_target(self):
        c = self.hub.snapshot()
        c["accounts"][0]["target"] = "notify.ch_notify_pushplus"
        with self.assertRaises(ValueError):
            await self.hub.save(c)

    async def test_lifecycle(self):
        import importlib.util

        mod("homeassistant.const", Platform=N(NOTIFY="notify", SENSOR="sensor"))
        mod("homeassistant.components.frontend", async_remove_panel=Mock())
        sys.modules["homeassistant.exceptions"].ConfigEntryError = RuntimeError
        spec = importlib.util.spec_from_file_location(
            "ch_notify.boot", root / "__init__.py", submodule_search_locations=None
        )
        m = importlib.util.module_from_spec(spec)
        m.__package__ = "ch_notify"
        spec.loader.exec_module(m)
        m.show_panel = AsyncMock()
        h = self.h
        h.data = {C.KEY: self.hub}
        h.config_entries = N(
            async_forward_entry_setups=AsyncMock(),
            async_unload_platforms=AsyncMock(return_value=True),
        )
        entry = N(data={"center": True})
        hub = self.hub
        hub.store = N(
            async_load=AsyncMock(return_value=None),
            async_save=AsyncMock(),
            async_remove=AsyncMock(),
        )
        await m.async_setup_entry(h, entry)
        self.assertEqual(m.PLATFORMS, ["notify", "sensor"])
        self.assertFalse(
            any(
                hub.data[k]
                for k in ["groups", "people", "rules", "history", "accounts"]
            )
        )
        hub.data["settings"]["keep"] = 7
        await m.async_unload_entry(h, entry)
        self.assertFalse(hub.running)
        hub.store.async_remove.assert_not_called()
        hub.store.async_load.return_value = hub.store.async_save.await_args.args[0]
        await m.async_setup_entry(h, entry)
        self.assertEqual(hub.data["settings"]["keep"], 7)
        self.assertEqual(len(hub.unsubs), 1)
        await m.async_unload_entry(h, entry)
        await m.async_remove_entry(h, entry)
        hub.store.async_remove.assert_awaited_once()
        self.assertEqual(hub.data, {})
        self.assertEqual(m.show_panel.await_count, 2)
        with self.assertRaises(RuntimeError):
            await m.async_setup_entry(h, N(data={}))

    async def test_platforms(self):
        mod("homeassistant.config_entries", ConfigEntry=object, ConfigFlow=object)
        sys.modules["homeassistant.core"].HomeAssistant = object
        sys.modules[
            "homeassistant.helpers.dispatcher"
        ].async_dispatcher_connect = Mock()
        mod(
            "homeassistant.components.notify",
            NotifyEntity=object,
            NotifyEntityFeature=N(TITLE=1),
        )
        mod("homeassistant.components.sensor", SensorEntity=object)
        mod(
            "homeassistant.helpers.entity_platform",
            AddConfigEntryEntitiesCallback=object,
        )
        entry = N(entry_id="abc", runtime_data=self.hub, title="other")
        result = []
        for p in ["notify", "sensor"]:
            m = importlib.import_module("ch_notify." + p)
            await m.async_setup_entry(self.h, entry, result.extend)
        self.assertEqual(
            [x.entity_id for x in result],
            [
                "notify.ch_notify_pushplus",
                "sensor.ch_notify_pushplus_fa_song_zhuang_tai",
            ],
        )
        self.hub.data["accounts"] = [dict(id="1", kind="push", name="test", on=True)]
        self.hub.deliver = AsyncMock()
        await result[0].async_send_message("text")
        self.assertEqual(result[1].native_value, "接口已接收")

    async def test_simulation_isolation(self):
        self.r.update(
            on=False,
            conditions=[dict(entity="sensor.demo", op="lt", value=10)],
            cool=100,
        )
        self.hub.last["r"] = C.monotonic()
        self.assertEqual(self.hub.allowed(self.r, datetime.now(), {"0": "8"}), "")
        self.assertTrue(self.hub.allowed(self.r, datetime.now(), {}))
        self.assertTrue(self.hub.allowed(self.r, datetime.now()))

    async def test_single_retry(self):
        self.hub.data["accounts"].append(dict(id="b", name="wx", kind="push", on=True))
        self.hub.data["people"][0]["accounts"].append("b")
        self.r["accounts"].append("b")
        self.hub.deliver = AsyncMock(side_effect=[None, OSError(), None])
        await self.hub.send(self.r, "a", "b")
        failed = self.hub.data["history"][0]
        await self.hub.send(self.r, "a", "b", failed)
        self.assertEqual(
            [c.args[0]["id"] for c in self.hub.deliver.await_args_list], ["a", "b", "b"]
        )

    async def test_active_update(self):
        self.r["refresh"] = True
        await self.hub.send(self.r, "a", "b")
        self.assertEqual(
            self.h.services.async_call.await_args_list[0].args[:2],
            ("homeassistant", "update_entity"),
        )

    async def test_masks(self):
        self.r.update(scene=3, body="余额 {余额}")
        self.assertIn("18元", self.hub.message(self.r, simulated=True, sample=True)[1])
        self.assertIn(
            "48.26",
            self.hub.message(dict(self.r, bindings={}), simulated=True, sample=True)[1],
        )
        self.assertNotIn("48.26", self.hub.message(self.r)[1])

    async def test_first_install(self):
        import importlib.util

        fake = mod("homeassistant.config_entries")

        class Flow:
            def __init_subclass__(cls, **kwargs):
                pass

            async_set_unique_id = AsyncMock()
            _abort_if_unique_id_configured = Mock()
            _async_current_entries = Mock(return_value=[])

            def async_show_form(self, **kw):
                return kw

            def async_create_entry(self, **kw):
                return kw

            def async_abort(self, **kw):
                return kw

        fake.ConfigFlow = Flow
        f = importlib.import_module("ch_notify.config_flow").NotifyFlow()
        self.assertFalse(hasattr(f, "async_get_options_flow"))
        self.assertEqual((await f.async_step_user())["data_schema"].schema, {})
        self.assertEqual((await f.async_step_user({}))["data"], {"center": True})
        f._async_current_entries.return_value = [1]
        self.assertEqual((await f.async_step_user())["reason"], "already_configured")

    async def test_no_initial_alarm(self):
        self.change(None, "a")
        self.assertFalse(self.hub.tasks)
        self.h.is_running = False
        self.change("a", "b")
        self.assertFalse(self.hub.tasks)

    async def test_and_or(self):
        self.r["conditions"] = [
            dict(entity="sensor.demo", op="gt", value="25"),
            dict(entity="sensor.demo", op="lt", value="20"),
        ]
        self.assertTrue(self.hub.allowed(self.r, datetime.now()))
        self.r["logic"] = "any"
        self.assertFalse(self.hub.allowed(self.r, datetime.now()))

    async def test_duplicate_token(self):
        c = self.hub.snapshot()
        c["accounts"] += [
            dict(
                id="w" + str(i), name="w" + str(i), kind="push", secret="dummy", on=True
            )
            for i in range(2)
        ]
        with self.assertRaises(ValueError):
            await self.hub.save(c)

    async def test_preview_matches(self):
        self.h.data = {C.KEY: self.hub}
        conn = Mock()
        await C.api(
            self.h,
            conn,
            dict(
                op="preview",
                data=dict(rule=self.r, before="a", after="b", conditions={}),
                id=1,
            ),
        )
        conn.send_error.assert_not_called()
        self.assertEqual(len(conn.send_result.call_args.args[1]["paths"]), 1)

    async def test_retention(self):
        self.hub.data["history"] = [{"time": "2020-01-01"}]
        self.hub.prune()
        self.assertFalse(self.hub.data["history"])

    async def test_urgent(self):
        self.hub.data["settings"].update(mute=True, start="22:00", end="07:00")
        clock = datetime(2026, 4, 5, 23)
        self.assertTrue(self.hub.allowed(self.r, clock))
        self.r["urgent"] = True
        self.assertFalse(self.hub.allowed(self.r, clock))

    def family(self):
        self.r.update(
            cool=60,
            title="欢迎 {姓名}",
            body="{名称} {变化后}",
            sources=[
                dict(
                    entity="binary_sensor.a",
                    field="",
                    label="👴爷爷",
                    op="eq",
                    value="on",
                    hold=0,
                ),
                dict(
                    entity="binary_sensor.b",
                    field="",
                    label="妈妈",
                    op="eq",
                    value="on",
                    hold=0,
                    own=True,
                    title="{姓名}",
                    body="开门 {姓名}",
                ),
            ],
        )
        return list(E.expanded([self.r]))

    async def test_family(self):
        a, b = self.family()
        E.validate(self.hub.data)
        await asyncio.gather(*(self.hub.run(x, "off", "on") for x in (a, b)))
        await self.hub.run(a, "off", "on")
        calls = [x.args[2] for x in self.h.services.async_call.await_args_list]
        self.assertEqual([x["message"] for x in calls], ["👴爷爷 on", "开门 妈妈"])
        self.assertEqual([x["title"] for x in calls], ["欢迎 👴爷爷", "妈妈"])

    def test_resolve(self):
        a, b = self.family()
        with self.assertRaises(ValueError):
            E.resolve(self.r)
        self.assertEqual(E.resolve(self.r, ["binary_sensor.b", ""]), b)
        self.r["sources"][1]["entity"] = "binary_sensor.a"
        with self.assertRaises(ValueError):
            E.validate(self.hub.data)
        self.r["sources"][1]["field"] = "door"
        E.validate(self.hub.data)

    def test_mixed_reads(self):
        a, b = self.family()
        self.h.states.get = {
            "sensor.money": N(state="45", attributes={}),
            "sensor.data": N(state="22", attributes={"left": 8}),
            "binary_sensor.a": N(state="off", attributes={}),
        }.get
        a.update(
            body="{余额} {流量} {剩余} {开锁}",
            bindings={
                "余额": dict(entity="sensor.money", unit="元"),
                "流量": dict(entity="sensor.data"),
                "剩余": dict(entity="sensor.data", field="left", unit="GB"),
                "开锁": dict(entity="binary_sensor.a"),
            },
        )
        self.assertEqual(self.hub.message(a, "off", "on")[1], "45元 22 8GB on")

    async def test_legacy_roundtrip(self):
        snapshot = self.hub.snapshot()
        await self.hub.save(snapshot)
        self.assertNotIn("sources", self.hub.data["rules"][0])
        self.assertEqual(
            self.hub.message(E.resolve(self.hub.data["rules"][0]), "a", "b")[1],
            "b 18元",
        )

    async def test_independent_hold(self):
        a, b = self.family()
        a.update(hold=60)
        b.update(hold=60, entity=a["entity"], field="lock")

        def change(r, old, new):
            self.hub.listener(r)(
                N(
                    data=dict(
                        old_state=N(state=old, attributes={"lock": old}),
                        new_state=N(state=new, attributes={"lock": new}),
                    )
                )
            )

        change(a, "off", "on")
        change(b, "off", "on")
        change(a, "on", "off")
        self.assertEqual(list(self.hub.pending), [E.identity(b)])
        self.hub.stop()
        await asyncio.gather(*self.hub.tasks, return_exceptions=True)

    async def test_family_save_and_retry(self):
        self.family()
        await self.hub.save(self.hub.snapshot())
        stored = self.hub.data["rules"][0]
        b = E.resolve(stored, ["binary_sensor.b", ""])
        await self.hub.send(b, "off", "on")
        old = self.hub.data["history"][0]
        self.assertEqual(old["display"], "妈妈")
        await self.hub.send(
            E.resolve(stored, old["source"]), old["before"], old["after"], old
        )
        self.assertEqual(
            self.h.services.async_call.await_args.args[2]["message"], "开门 妈妈"
        )

    async def rpc(self, op, **data):
        self.h.data = {C.KEY: self.hub}
        conn = Mock()
        await C.api(self.h, conn, dict(op=op, data=data, id=1))
        return conn

    async def test_success_only_cooldown(self):
        h = self.hub
        self.r["cool"] = 120
        h.deliver = AsyncMock(side_effect=[TimeoutError(), None])
        await h.run(self.r, "a", "b")
        self.assertFalse(h.last)
        await h.run(self.r, "a", "b")
        await h.run(self.r, "a", "b")
        self.assertEqual(h.deliver.await_count, 2)
        self.assertFalse(h.active)

    async def test_no_cooldown_on_filtered_or_empty(self):
        self.r.update(matchPerson="王", bindings={"人员": {"entity": "sensor.demo"}})
        await self.hub.run(self.r, "a", "b")
        self.assertFalse(self.hub.last)
        self.r.update(matchPerson="", body="{空值}")
        await self.hub.run(self.r, "a", "b")
        self.assertFalse(self.hub.last)
        self.assertFalse(self.hub.active)

    async def test_partial_cools_direct_test_does_not(self):
        h = self.hub
        self.r.update(cool=60, body="test")
        h.data["accounts"].append(dict(id="b", name="other", kind="push", on=True))
        self.r["accounts"].append("b")
        h.data["people"][0]["accounts"].append("b")
        h.deliver = AsyncMock(side_effect=[None, None, TimeoutError(), None])
        await self.rpc("send", id="r", respect=False)
        self.assertFalse(h.last)
        await self.rpc("send", id="r", respect=True)
        self.assertEqual(h.allowed(self.r, datetime.now()), "冷却中")
        self.assertEqual(h.deliver.await_count, 4)

    async def test_service_failure_guard(self):
        h = self.h
        h.data = {}
        h.services.async_register = Mock()
        h.http = N(async_register_static_paths=AsyncMock())
        with patch.object(
            C.websocket_api, "async_register_command", Mock(), create=True
        ):
            await C.install(h)
        hub = h.data[C.KEY]
        hub.data = self.hub.data
        self.r["body"] = "test"
        hub.running = True
        hub.deliver = AsyncMock(side_effect=[TimeoutError(), None])
        trigger = h.services.async_register.call_args.args[2]
        call = N(data={"rule_id": "r"}, context=N(user_id=None))
        await trigger(call)
        self.assertFalse(hub.last)
        await trigger(call)
        self.assertIn(E.identity(self.r), hub.last)

    async def test_retry_null_and_old_history(self):
        self.r["body"] = "before={变化前}\nnow={变化后}"
        h = self.hub
        h.deliver = AsyncMock(side_effect=[TimeoutError(), None, None])
        await h.send(self.r, None, "b")
        item = h.data["history"][0]
        self.assertIsNone(item["before"])
        await self.rpc("retry", id=item["id"])
        item.pop("native_values")
        item["before"] = "None"
        await self.rpc("retry", id=item["id"])
        self.assertEqual([c.args[-1] for c in h.deliver.await_args_list], ["now=b"] * 3)

    async def test_delay_pulse(self):
        self.r.update(
            op="eq",
            value="on",
            delay=1,
            bindings={"反馈": dict(entity="sensor.demo", field="alarm")},
            body="{变化后} {反馈}",
        )
        self.change("off", "on")
        self.change("on", "off")
        await asyncio.gather(*self.hub.tasks)
        self.assertEqual(
            self.h.services.async_call.await_args.args[2]["message"], "on on"
        )

    async def test_hold_survives_unrelated_rule(self):
        h = self.hub
        self.r.update(hold=60)
        self.change("a", "b")
        task = h.pending[E.identity(self.r)]
        c = h.snapshot()
        c["rules"].append(dict(self.r, name="other", id="other"))
        await h.save(c)
        self.assertIs(h.pending[E.identity(self.r)], task)
        c = h.snapshot()
        c["rules"][0]["on"] = False
        await h.save(c)
        await asyncio.gather(task, return_exceptions=True)
        self.assertTrue(task.cancelled())

    async def test_hold_survives_other_source(self):
        self.family()
        self.r["sources"][0]["hold"] = 60
        a, b = list(E.expanded([self.r]))
        self.hub.queue(a, "off", "on")
        c = self.hub.snapshot()
        c["rules"][0]["sources"][1]["label"] = "新名称"
        await self.hub.save(c)
        self.assertIn(E.identity(a), self.hub.pending)
        self.hub.stop()
        await asyncio.gather(*self.hub.tasks, return_exceptions=True)

    async def test_seconds_input(self):
        c = self.hub.snapshot()
        c["rules"][0].update(hold="", delay="", cool="")
        await self.hub.save(c)
        for k in ("hold", "delay", "cool"):
            c = self.hub.snapshot()
            self.assertEqual(c["rules"][0][k], 0)
            c["rules"][0][k] = "0.5"
            with self.assertRaisesRegex(ValueError, "整数"):
                await self.hub.save(c)

    def test_zone(self):
        dt = datetime.fromisoformat("2026-12-18T08:00+08:00")
        for start in ["2026-12-18T00:00Z", "2026-12-18T08:00+08:00"]:
            c = dict(mode="interval", start=start, interval=3, unit="hour")
            self.assertTrue(E.due(c, dt))
            self.assertEqual(E.next_runs(c, dt)[0], "2026-12-18 08:00")
            E.normalize({"rules": [c]}, dt)
            self.assertEqual(c["start"], "2026-12-18T08:00")

    def test_invalid_once(self):
        self.r.update(mode="time", freq="once", time="08:00", date="2026-02-31")
        with self.assertRaisesRegex(ValueError, "日期"):
            E.validate(self.hub.data)

    def test_zero_false(self):
        for value in (0, False):
            self.r.update(op="eq", value=value)
            E.validate(self.hub.data)
            self.assertTrue(E.match(value, self.r))
            self.r.update(op="from", old=value, value="done")
            E.validate(self.hub.data)
            self.assertTrue(E.transition(value, "done", self.r))

    def test_precision(self):
        self.assertEqual(E.format_value("25.6", dict(digits=0, unit="℃")), "26℃")
        self.assertEqual(E.format_value(18, dict(digits="2")), "18.00")
        self.assertEqual(E.format_value("18.123", dict(digits="")), "18.123")

    def test_braces(self):
        self.r.update(body="{{余额}}")
        with self.assertRaisesRegex(ValueError, "Jinja2"):
            E.validate(self.hub.data)
        with self.assertRaisesRegex(ValueError, "Jinja2"):
            E.render(self.r["body"], {"余额": 18})
        self.r["jinja"] = True
        E.validate(self.hub.data)

    def test_token(self):
        a = self.hub.data["accounts"][0]
        a.update(kind="push", secret="  token  ")
        E.validate(self.hub.data)
        self.assertEqual(a["secret"], "token")
        for sep in ["，", "；", ",", ";", " "]:
            a["secret"] = "token" + sep + "other"
            with self.assertRaises(ValueError):
                E.validate(self.hub.data)

    async def test_title_pass_through(self):
        await self.hub.deliver(self.hub.data["accounts"][0], "", "标题", "正文")
        self.assertEqual(
            self.h.services.async_call.await_args.args,
            ("notify", "send_message", {"title": "标题", "message": "正文"}),
        )

    async def test_one_save_and_missing_retry(self):
        h = self.hub
        h.store.async_delay_save.reset_mock()
        h.store.async_save.reset_mock()
        await h.save(h.snapshot())
        h.store.async_save.assert_awaited_once()
        h.store.async_delay_save.assert_not_called()
        h.record("r", "a", "失败", rule="gone")
        conn = await self.rpc("retry", id=h.data["history"][0]["id"])
        self.assertIn("已删除", conn.send_error.call_args.args[-1])

    def test_mute_validation(self):
        for a, b in [("", ""), ("00:00", "00:00"), ("24:00", "08:00")]:
            self.hub.data["settings"].update(mute=True, start=a, end=b)
            with self.assertRaisesRegex(ValueError, "免打扰"):
                E.validate(self.hub.data)

    async def test_push_outcomes(self):
        h = self.hub
        h.data["settings"]["retry"] = 5
        a = dict(kind="push", secret="test", id="a")
        for code, expected in [
            (401, "PushPlus HTTP 401"),
            (403, "PushPlus HTTP 403"),
            (200, "PushPlus 业务错误 401"),
            (503, "发送结果未知"),
            (0, "发送结果未知"),
        ]:
            session = Mock()
            resp = AsyncMock(status=code)
            resp.json.return_value = {"code": 401}
            session.post.return_value = AsyncMock()
            session.post.return_value.__aenter__.return_value = resp
            if not code:
                session.post.side_effect = TimeoutError()
            with (
                patch.object(C, "async_get_clientsession", return_value=session),
                patch.object(asyncio, "sleep", new=AsyncMock()),
            ):
                result = await h.submit(a, "", "title", "body", "r", "a")
            self.assertTrue(result.startswith(expected), result)
            session.post.assert_called_once()

    async def test_safe_connect_retry(self):
        h = self.hub
        h.data["settings"]["retry"] = 1
        h.deliver = AsyncMock(
            side_effect=[
                C.aiohttp.ClientConnectorError(Mock(), OSError(111, "refused")),
                None,
            ]
        )
        with patch.object(asyncio, "sleep", new=AsyncMock()):
            result = await h.submit(
                dict(kind="push", id="a"), "", "title", "body", "r", "a"
            )
        self.assertEqual(result, "已提交")
        self.assertEqual(h.deliver.await_count, 2)

    def test_missing_field(self):
        self.family()
        del self.r["sources"][1]["field"]
        self.assertEqual(E.resolve(self.r, ["binary_sensor.b", None])["field"], "")

    async def test_changed_credentials(self):
        self.hub.data["accounts"][0].update(kind="mail", host="old", secret="pw")
        c = self.hub.snapshot()
        c["accounts"][0]["host"] = "other"
        with self.assertRaisesRegex(ValueError, "密钥"):
            await self.hub.save(c)
        self.assertEqual(self.hub.data["accounts"][0]["secret"], "pw")

    async def test_beta3_store_round_trip(self):
        import json

        self.family()
        data = self.hub.data
        data["accounts"].extend(
            [
                dict(kind="push", name="微信", id="wx", on=True, secret="mock-token"),
                dict(
                    kind="mail",
                    name="邮件",
                    id="mail",
                    on=True,
                    host="smtp.example.org",
                    port=465,
                    user="me",
                    tls="ssl",
                    sender="me@example.org",
                    secret="mock-password",
                ),
            ]
        )
        data["templates"] = [dict(self.r, id="tmpl", name="自建")]
        data["deleted"] = ["default2"]
        data["rules"].append(
            dict(
                self.r,
                id="period",
                name="周期",
                mode="interval",
                start="2026-12-18T08:00",
                unit="hour",
                interval=2,
            )
        )
        self.hub.record("旧记录", "a", "已提交")
        saved = json.loads(json.dumps(data))
        hub = C.Center(self.h)
        hub.store = N(
            async_load=AsyncMock(return_value=saved),
            async_save=AsyncMock(),
            async_delay_save=Mock(),
        )
        await hub.load()
        hub.running = True
        snapshot = hub.snapshot()
        self.assertNotIn("mock-password", str(snapshot))
        self.assertNotIn("mock-token", str(snapshot))
        await hub.save(snapshot)
        self.assertEqual(hub.data, dict(data, rev=data["rev"] + 1))

    async def test_missing_path(self):
        self.hub.deliver = AsyncMock(side_effect=TimeoutError())
        await self.hub.send(self.r, "a", "b")
        record = self.hub.data["history"][0]
        record["target"] = "removed"
        conn = await self.rpc("retry", id=record["id"])
        self.assertIn("路径", conn.send_error.call_args.args[-1])
        self.hub.deliver.assert_awaited_once()

    async def test_single_push_error(self):
        session = Mock()
        session.post.return_value = AsyncMock()
        session.post.return_value.__aenter__.return_value = AsyncMock(status=403)
        with self.assertRaisesRegex(RuntimeError, "403"):
            await C.PushPlusProvider(session, "fake", "", "txt").async_send_message(
                "message"
            )

    async def test_concurrent_guard(self):
        self.hub.deliver = AsyncMock()
        self.hub.active.add(E.identity(self.r))
        conn = await self.rpc("send", id="r", respect=True, after="on")
        self.assertIn("正在发送", conn.send_error.call_args.args[-1])
        self.hub.deliver.assert_not_awaited()

    async def test_legacy_conflicts_separately_repairable(self):
        h = self.hub
        self.r["body"] = "{{余额}}"
        h.data["settings"].update(mute=True, start="", end="")
        h.data["accounts"].append(
            dict(name="异常账号", id="bad", secret="fake，", kind="push", on=False)
        )
        self.assertEqual(len(h.snapshot()["warnings"]), 3)
        self.assertEqual(h.message(self.r)[1], "{18元}")
        c = h.snapshot()
        c["people"][0]["name"] = "新姓名"
        await h.save(c)
        c = h.snapshot()
        c["rules"][0]["name"] = "修改旧规则"
        with self.assertRaisesRegex(ValueError, "双花括号"):
            await h.save(c)
        c = h.snapshot()
        c["settings"].update(mute=False)
        await h.save(c)
        c = h.snapshot()
        c["rules"][0]["body"] = "{余额}"
        await h.save(c)
        c = h.snapshot()
        c["accounts"][-1]["secret"] = "fake"
        await h.save(c)
        self.assertNotIn("warnings", h.snapshot())

    async def test_reject_changed_destinations(self):
        for kind, field in (("ha", "target"), ("push", "secret"), ("push", "topic")):
            a = self.hub.data["accounts"][0]
            a.update(kind=kind, target="notify.first", secret="mock", topic="home")
            self.hub.deliver = AsyncMock(side_effect=TimeoutError())
            await self.hub.send(self.r, "a", "b")
            old = self.hub.data["history"][0]
            self.assertNotIn("destination", self.hub.snapshot()["history"][0])
            a[field] = "other"
            conn = await self.rpc("retry", id=old["id"])
            self.assertIn("接收目标", conn.send_error.call_args.args[-1])
            self.hub.deliver.assert_awaited_once()

    async def test_no_blind_legacy_retry(self):
        h = self.hub
        h.deliver = AsyncMock(side_effect=TimeoutError())
        await h.send(self.r, "a", "b")
        old = h.data["history"][0]
        del old["destination"]
        conn = await self.rpc("retry", id=old["id"])
        self.assertIn("无法核实", conn.send_error.call_args.args[-1])
        h.deliver.assert_awaited_once()

    async def test_retry_event_facts_current_template(self):
        h = self.hub
        a, _ = self.family()
        h.deliver = AsyncMock(side_effect=[TimeoutError(), None])
        await h.send(a, "off", "on", triggered=datetime(2026, 12, 18, 7, 20))
        old = h.data["history"][0]
        self.r["sources"][0]["label"] = "其他人员"
        self.r.update(body="新文案 {姓名} {开门时间} {变化后} {余额}")
        self.state.state = "27"
        conn = await self.rpc("retry", id=old["id"])
        conn.send_error.assert_not_called()
        self.assertEqual(
            h.deliver.await_args.args[-1], "新文案 👴爷爷 2026-12-18 07:20:00 on 27元"
        )
        self.assertEqual(old["triggered"], h.data["history"][0]["triggered"])

    async def test_preview_filter(self):
        self.r.update(
            matchPerson="妈妈",
            bindings={"人员": dict(entity="sensor.demo", field="alarm")},
            body="{人员}",
        )
        for name, status in [("爷爷", "人员不匹配"), ("妈妈", "")]:
            conn = await self.rpc(
                "preview", rule=self.r, before="无", after=name, sample=True
            )
            self.assertEqual(conn.send_result.call_args.args[-1]["status"], status)
        self.h.services.async_call.assert_not_called()

    async def test_trial_reads_attr_and_state(self):
        self.r.update(body="{变化后}")
        for field, value in (("alarm", "a"), ("", "18")):
            self.r["field"] = field
            conn = await self.rpc("send", id=self.r["id"])
            conn.send_error.assert_not_called()
            self.assertEqual(
                self.h.services.async_call.await_args.args[2]["message"], value
            )

    def test_seconds_interval(self):
        now = datetime.fromisoformat("2026-12-18T08:00+08:00")
        for suffix in ("", "+08:00"):
            rule = dict(
                mode="interval",
                interval="10",
                unit="min",
                start="2026-12-18T08:00:30" + suffix,
            )
            self.assertTrue(E.due(rule, now))
            self.assertEqual(E.next_runs(rule, now)[1], "2026-12-18 08:10")
            E.normalize({"rules": [rule]}, now)
            self.assertEqual(rule["start"], "2026-12-18T08:00")
        self.r.update(mode="time", freq="once", date="2026-12-18", time="08:00:00")
        self.assertTrue(E.due(self.r, now))
        E.validate(self.hub.data)

    async def test_relay(self):
        c = self.hub.snapshot()
        c["accounts"].append(
            dict(
                id="relay",
                name="无密码",
                kind="mail",
                host="smtp.example.org",
                port=25,
                user="",
                sender="a@example.org",
                tls="starttls",
                on=True,
            )
        )
        await self.hub.save(c)
        with patch.object(C.smtplib, "SMTP") as smtp:
            C.smtp(self.hub.data["accounts"][-1], "x@example.org", "test", "mock")
            smtp.return_value.__enter__.return_value.login.assert_not_called()

    def test_boolean_types(self):
        self.assertTrue(E.transition(0, False, dict(op="eq", value="false")))
        self.assertTrue(E.match(True, dict(op="eq", value="true")))
        self.assertFalse(E.match(False, dict(op="eq", value="off")))
        self.assertTrue(
            E.transition(False, True, dict(op="from", old="false", value="TRUE"))
        )
        self.assertEqual(E.format_value(False, dict(mapping="false=关闭")), "关闭")

    async def test_range_messages(self):
        self.r.update(op="range", value="10")
        with self.assertRaisesRegex(ValueError, "区间上限"):
            E.validate(self.hub.data)
        conn = await self.rpc("preview", rule=self.r)
        self.assertIn("上限", conn.send_error.call_args.args[-1])
        self.r["value"] = ""
        with self.assertRaisesRegex(ValueError, "区间下限"):
            E.validate(self.hub.data)

    async def test_incomplete_response(self):
        for data in ({}, {"code": None}, {"code": "unexpected"}):
            session = Mock()
            session.post.return_value = AsyncMock()
            response = AsyncMock(status=200)
            response.json.return_value = data
            session.post.return_value.__aenter__.return_value = response
            self.hub.data["settings"]["retry"] = 3
            with patch.object(C, "async_get_clientsession", return_value=session):
                outcome = await self.hub.submit(
                    dict(kind="push", secret="test", id="wx"), "", "t", "b", "r", "a"
                )
            self.assertEqual(outcome, "发送结果未知")
            session.post.assert_called_once()

    def test_safe_error_text(self):
        exc = C.smtplib.SMTPAuthenticationError(535, b"private data")
        self.assertIn("认证失败", C.error_text(exc))
        self.assertNotIn("private", C.error_text(exc))

    async def test_missing_person_preview_and_send(self):
        self.r.update(matchPerson="妈妈", scene=1, refresh=True)
        for binding in (None, {}, {"entity": "  "}):
            self.r["bindings"] = {} if binding is None else {"人员": binding}
            conn = await self.rpc("preview", rule=self.r, before="a", after="b")
            self.assertIn("请绑定人员变量", conn.send_error.call_args.args[-1])
            with self.assertRaisesRegex(ValueError, "筛选"):
                await self.hub.send(self.r, "a", "b")
        self.h.services.async_call.assert_not_called()

    async def test_template_missing_person_rejected(self):
        c = self.hub.snapshot()
        c["templates"].append(dict(self.r, id="tmp", scene=1, matchPerson="妈妈"))
        with self.assertRaisesRegex(ValueError, "请绑定人员变量"):
            await self.hub.save(c)
        self.assertEqual(self.hub.data["templates"], [])

    async def test_legacy_person_template_rebind(self):
        self.hub.data["templates"] = [
            dict(self.r, id="tmp", scene=1, matchPerson="妈妈", bindings={})
        ]
        c = self.hub.snapshot()
        self.assertIn("筛选", c["warnings"][0])
        c["settings"]["retry"] = 1
        await self.hub.save(c)
        c = self.hub.snapshot()
        c["templates"][0]["bindings"]["人员"] = dict(entity="sensor.demo")
        await self.hub.save(c)
        self.assertNotIn("warnings", self.hub.snapshot())

    async def test_empty_sources_isolate(self):
        h = self.hub
        for flag in (True, False):
            bad = dict(self.r, id="bad", name="异常", sources=[], on=flag)
            h.data["rules"] = [bad, self.r]
            h.subscribe()
            self.assertEqual(len(h.unsubs), 2)
            self.assertIn("异常", h.snapshot()["warnings"][0])
            await h.run(self.r, "a", "b")
            self.assertEqual(h.data["history"][0]["status"], "已提交")
            c = h.snapshot()
            c["settings"]["retry"] = 2
            await h.save(c)
            self.assertEqual(h.data["rules"][0], bad)
            self.assertRaises(ValueError, E.resolve, bad)
            h.stop()
        self.assertEqual(self.h.services.async_call.await_count, 2)

    async def test_empty_sources_block_new_and_changed(self):
        for action in ("new", "changed"):
            c = self.hub.snapshot()
            if action == "new":
                c["rules"].append(dict(self.r, id="new"))
            c["rules"][-1].update(sources=[], on=False)
            with self.assertRaisesRegex(ValueError, "触发来源"):
                await self.hub.save(c)

    async def test_empty_sources_repair_delete(self):
        h = self.hub
        self.r["sources"] = []
        c = h.snapshot()
        c["rules"][0]["sources"] = [
            dict(
                entity="sensor.demo", label="正常", field="alarm", op="changed", hold=0
            )
        ]
        await h.save(c)
        self.assertEqual(len(h.unsubs), 2)
        self.assertNotIn("warnings", h.snapshot())
        h.data["rules"][0]["sources"] = []
        c = h.snapshot()
        c["rules"] = []
        await h.save(c)
        self.assertNotIn("warnings", h.snapshot())

    async def test_refresh_excludes_invalid(self):
        self.r.update(
            refresh=True,
            body="hi",
            bindings={
                str(i): b
                for i, b in enumerate(
                    [
                        {},
                        dict(entity=""),
                        dict(entity="  "),
                        dict(entity="wrong"),
                        dict(entity="sensor.demo"),
                        dict(entity="sensor.demo"),
                        dict(entity="sensor.test"),
                    ]
                )
            },
        )
        await self.hub.send(self.r)
        calls = self.h.services.async_call.await_args_list
        self.assertEqual(
            calls[0].kwargs["target"]["entity_id"], ["sensor.demo", "sensor.test"]
        )

    async def test_refresh_no_targets(self):
        self.r.update(refresh=True, body="hi", bindings={"a": {}, "b": {"entity": ""}})
        await self.hub.send(self.r)
        self.h.services.async_call.assert_awaited_once()
        self.assertEqual(self.h.services.async_call.await_args.args[0], "notify")

    async def test_port_type_preserves_secret(self):
        self.hub.data["accounts"].append(
            dict(
                id="m",
                name="邮件",
                kind="mail",
                host="smtp.test",
                tls="ssl",
                port=465,
                user="a",
                sender="a@b",
                secret="mock",
                on=True,
            )
        )
        for port in ("465", 465):
            c = self.hub.snapshot()
            c["accounts"][-1]["port"] = port
            await self.hub.save(c)
            self.assertEqual(self.hub.data["accounts"][-1]["secret"], "mock")
        for key, value in (
            ("port", 587),
            ("user", "b"),
            ("host", "smtp.other"),
            ("tls", "starttls"),
        ):
            c = self.hub.snapshot()
            c["accounts"][-1][key] = value
            with self.assertRaisesRegex(ValueError, "密钥"):
                await self.hub.save(c)

    async def test_start_with_empty_source_and_normal_rule(self):
        import importlib.util

        mod("homeassistant.const", Platform=N(NOTIFY="notify", SENSOR="sensor"))
        mod("homeassistant.components.frontend", async_remove_panel=Mock())
        sys.modules["homeassistant.exceptions"].ConfigEntryError = RuntimeError
        spec = importlib.util.spec_from_file_location(
            "ch_notify.boot", root / "__init__.py", submodule_search_locations=None
        )
        m = importlib.util.module_from_spec(spec)
        m.__package__ = "ch_notify"
        spec.loader.exec_module(m)
        m.show_panel = AsyncMock()
        h = self.h
        h.data = {C.KEY: self.hub}
        h.config_entries = N(
            async_forward_entry_setups=AsyncMock(),
            async_unload_platforms=AsyncMock(return_value=True),
        )
        entry = N(data={"center": True})
        hub = self.hub
        hub.data["rules"].insert(0, dict(self.r, id="empty", name="需修复", sources=[]))
        hub.store = N(
            async_load=AsyncMock(return_value=hub.data), async_save=AsyncMock()
        )
        await m.async_setup_entry(h, entry)
        self.assertTrue(hub.running)
        m.show_panel.assert_awaited_once()
        self.assertEqual(len(hub.unsubs), 2)
        self.assertIn("需修复", hub.snapshot()["warnings"][0])
        await m.async_unload_entry(h, entry)
        self.assertTrue(hub.store.async_save.await_args.args[0]["rules"][0]["on"])


if __name__ == "__main__":
    unittest.main()

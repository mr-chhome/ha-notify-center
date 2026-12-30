"""Run from work/notify213 with sibling notify20b3, notify21, notify211 and notify212 source trees."""

from pathlib import Path
import sys, asyncio, importlib.util, json

sys.path.insert(0, "tests")
from test_center import Tests, C, E, AsyncMock, N, Mock


async def main():
    for old in ["notify20b3", "notify21", "notify211", "notify212"]:
        root = Path("../" + old + "/custom_components/ch_notify")

        def load(name):
            spec = importlib.util.spec_from_file_location(
                "ch_notify." + name, root / (name + ".py")
            )
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            return m

        old_engine = load("engine")
        old_center = load("center")
        old_center.E = old_engine
        t = Tests()
        await t.asyncSetUp()
        t.family()
        hub = old_center.Center(t.h)
        hub.data = t.hub.data
        hub.running = True
        hub.store = N(async_save=AsyncMock(), async_delay_save=Mock())
        c = hub.snapshot()
        c["rules"].append(
            dict(
                t.r,
                id="period",
                name="话费",
                mode="interval",
                unit="hour",
                interval=1,
                start="2026-12-18T08:00",
            )
        )
        c["accounts"].extend(
            [
                dict(id="wx", kind="push", on=True, secret="mock-secret", name="wx"),
                dict(
                    id="smtp",
                    kind="mail",
                    host="smtp.example.org",
                    user="user",
                    sender="test@example.org",
                    tls="ssl",
                    port=465,
                    on=True,
                    secret="example",
                    name="mail",
                ),
            ]
        )
        c["templates"] = [dict(t.r, name="我的模板", id="tmpl")]
        c["deleted"] = ["default2"]
        await hub.save(c)
        hub.deliver = AsyncMock(side_effect=TimeoutError())
        await hub.send(
            old_engine.resolve(hub.data["rules"][0], ["binary_sensor.b", ""]),
            "off",
            "on",
        )
        persisted = json.loads(json.dumps(hub.data))
        current = C.Center(t.h)
        current.store = N(
            async_load=AsyncMock(return_value=persisted),
            async_save=AsyncMock(),
            async_delay_save=Mock(),
        )
        await current.load()
        current.running = True
        await current.save(current.snapshot())
        assert current.data == dict(persisted, rev=persisted["rev"] + 1)
        assert (
            current.message(
                E.resolve(current.data["rules"][0], ["binary_sensor.b", ""]),
                "off",
                "on",
            )[1]
            == "开门 妈妈"
        )
        print(
            old,
            " -> 2.1.3 OK: account credentials, templates, rules, source, history, settings",
        )


asyncio.run(main())

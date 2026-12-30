"""Line-based bridge to the production handler. No HA credentials or network."""

import asyncio, json, sys
from test_center import Tests, N, AsyncMock, C, Mock


async def main():
    test = Tests()
    await test.asyncSetUp()
    hub = test.hub
    hub.data["rules"] = []
    test.h.data = {C.KEY: hub}
    hub.deliver = AsyncMock()
    for line in sys.stdin:
        msg = json.loads(line)
        states = {key: N(**state) for key, state in msg.pop("states").items()}
        test.h.states.get = states.get
        if msg.get("op") == "legacy":
            row = hub.data["rules"][0]
            hub.data["rules"].append(
                dict(
                    row,
                    id="empty",
                    name="异常规则",
                    mode="state",
                    sources=[],
                    entity="sensor.stale",
                    op="changed",
                )
            )
            hub.data["templates"].append(
                dict(
                    row,
                    id="legacy",
                    name="旧人员模板",
                    scene=1,
                    matchPerson="妈妈",
                    body="开门 {人员}",
                    bindings={},
                )
            )
            msg = {"op": "load", "data": {}}
        if msg.get("op") == "test_event":
            rule = hub.data["rules"][0]
            hub.deliver.side_effect = TimeoutError()
            source = next(
                r for r in C.E.expanded([rule]) if r["entity"] == "binary_sensor.a"
            )
            hub.listener(source)(
                N(
                    data=dict(
                        old_state=N(state="off", attributes={}),
                        new_state=N(state="on", attributes={}),
                    )
                )
            )
            await asyncio.gather(*hub.tasks)
            hub.deliver.side_effect = None
            msg = {"op": "load", "data": {}}
        conn = Mock()
        await C.api(test.h, conn, dict(msg, id=1))
        if conn.send_error.called:
            result = {"error": conn.send_error.call_args.args[-1]}
        else:
            result = {"value": conn.send_result.call_args.args[1]}
        if hub.deliver.await_count:
            result["latest"] = hub.deliver.await_args.args[2:]
        result["sent"] = hub.deliver.await_count
        print(json.dumps(result), flush=True)


asyncio.run(main())

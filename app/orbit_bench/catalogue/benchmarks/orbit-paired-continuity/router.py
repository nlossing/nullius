"""Orbit's own router on one case's requests, one after the other, each on its own. Run by Orbit's Python, never the driver's. It never sees the expected answer.
Its Jev calls go to Nullius's relay, which sends them on, records them and counts what they cost against the run's spending cap.
stdin: {"conversations", "asks", "base_url", "key", "model", "strategy" (shipped: Orbit's own default)}   stdout: a list of {"outcome", "source"}"""
import asyncio
import json
import sys

from orbit_bridge.continuity_strategy.decider import JevDecider
from orbit_bridge.continuity_strategy.home import ORBIT_CONFIG_PATH, ORBIT_SPEC_PATH
from orbit_bridge.continuity_strategy.models import Conversation, Turn
from orbit_bridge.continuity_strategy.spec import load_spec
from orbit_bridge.continuity_strategy.strategy import route
from orbit_bridge.orbit_router import AiohttpJevTransport, JevClient


async def main(case):
    history = [Conversation(id=c["name"], title=c["title"], age_s=c["seconds_ago"], status=c["status"],
                            turns=[Turn(ask=t["person"], reply=t["assistant"]) for t in c["turns"]]) for c in case["conversations"]]
    spec = load_spec(ORBIT_SPEC_PATH, ORBIT_CONFIG_PATH)
    settings = spec.settings(spec.strategy if case["strategy"] == "shipped" else case["strategy"])
    client = JevClient(api_key=case["key"], url=case["base_url"].rstrip("/") + "/decisions", model=case["model"], timeout_s=20,
                       transport=AiohttpJevTransport())
    decider = JevDecider(client)
    said = []
    for ask in case["asks"]:
        decision = await route(spec, settings, ask, history, decider)
        said.append({"outcome": decision.outcome, "source": decision.source})
    return said


if __name__ == "__main__":
    print(json.dumps(asyncio.run(main(json.loads(sys.stdin.buffer.read())))))

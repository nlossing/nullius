"""DigitalMate's Beebou on one case's requests, one after the other, each on its own. It never sees the expected answer.
DigitalMate has no routing call: its Home agent decides by the tool it reaches for. Beebou's own instruction and tools come from the
pinned DigitalMate checkout, and each earlier conversation is a Bee with one task, answered to its list_bees in the shape of
server/agent_service/bots/model_roster.py. The first decisive call is the answer: dispatch names a conversation, create_bee is new,
ask_choice is clarify; a reply with no call at all is clarify when it ends in a question mark, else new.
Its chat calls go to Nullius's relay, which sends them on, records them and counts what they cost against the run's spending cap.
stdin: {"conversations", "asks", "base_url", "key", "model", "seed", "source"}   stdout: a list of {"outcome", "source"}"""
import ast
from functools import partial
import hashlib
import http.client
import json
import os
import re
import sys
import urllib.error
import urllib.request

HISTORY_CHARS, FINISHED, PREVIEW, STEPS = 12000, 10, 120, 6   # the last two of choice_card.toml's own
FACT = re.compile(r"(?:Settled for|This record for) [^\n]*")


def beebou(source):
    """Beebou's instruction, tools, roster hint and normal-turn limits at the selected pin."""
    sys.path[:0] = [source, os.path.join(source, "plugins/beebou/src"), os.path.join(source, "server/agent_service/bot_contracts/src")]
    from dm_hive_beebou.config.settings import load_quick_reply
    from dm_hive_beebou.harness.model import beebou_instruction
    from dm_hive_beebou.selection import bee_tools
    with open(os.path.join(source, "server/agent_service/bots/model_roster.py"), encoding="utf-8") as handle:
        hint = ast.literal_eval(re.search(r"_ROUTING_HINT = (\(.*?\n\))", handle.read(), re.S).group(1))
    tools = [t if "type" in t else {"type": "function", "function": t} for t in bee_tools()]
    return beebou_instruction(), tools, hint, load_quick_reply().model


def fact(conversation):
    """What the conversation settled, as its own replies say it."""
    for turn in conversation["turns"]:
        found = FACT.search(turn["assistant"])
        if found:
            return found.group(0)
    return conversation["turns"][-1]["assistant"][:200] or conversation["turns"][0]["person"]


def world(case, hint):
    """The case as a DigitalMate Home: a roster of Bees, the Home's own history, and the way back to a conversation's name.
    The ids are made from the case's seed, so neither a name nor a place tells the answer."""
    order = sorted(case["conversations"], key=lambda c: c["seconds_ago"])     # newest first, as a Home lists them
    active, finished, back = [], [], {}
    for c in order:
        seed = (case["seed"] + c["name"]).encode()
        bee = "bee-" + hashlib.sha256(seed).hexdigest()[:8]
        task = "task-" + hashlib.sha256(seed + b"t").hexdigest()[:10]
        back[bee] = back[task] = c["name"]
        state = "running" if c["status"] == "running" else "completed"
        active.append({"profile": {"bee_id": bee, "name": c["title"], "duty": c["title"]},
                       "tasks": [{"task_ref": task, "state": state}], "current_host_profile": "matched",
                       "accepts_new_dispatch": True, "load": "busy" if state == "running" else "idle", "queue_depth": None})
        if state == "completed" and len(finished) < FINISHED:
            finished.append({"bee_id": bee, "task_ref": task, "state": state, "asked": c["turns"][0]["person"][:PREVIEW],
                             "result": fact(c)[:PREVIEW], "reported": True})
    roster = {"roster_version": 1, "finished": finished, "active": active[::-1], "routing_hint": hint,
              "profile_references": [], "results": [], "open_questions": []}
    history, size = [], 0
    for c in order:                                        # newest first, until the budget is spent
        block = [{"role": "user", "content": c["turns"][0]["person"]},
                 {"role": "assistant", "content": f"已转给{c['title']}。"},
                 {"role": "assistant", "content": f"{c['title']} reported: {fact(c)}"}]
        size += sum(len(m["content"]) for m in block)
        if size > HISTORY_CHARS:
            break
        history[:0] = block                                # oldest first again, as the model reads it
    return roster, history, back


def call(case, tools, budget, messages):
    """Bound generation at the provider before the relay's non-streamed reply is due."""
    body = json.dumps({"model": case["model"], "messages": messages, "tools": tools, "temperature": 0,
                       "max_tokens": budget.max_tokens}).encode()
    headers = {"Authorization": "Bearer " + case["key"], "Content-Type": "application/json"}
    request = urllib.request.Request(case["base_url"].rstrip("/") + "/chat/completions", body, headers)
    try:
        with urllib.request.urlopen(request, timeout=budget.timeout_seconds) as reply:
            return json.load(reply)
    except urllib.error.HTTPError as refused:
        with refused:
            said = refused.read(400).decode(errors="replace").strip()
        raise RuntimeError(f"the relay answered {refused.code}: {said}") from None
    except (OSError, http.client.HTTPException) as problem:
        # A lost reply can still be billed. Never replay the POST.
        if isinstance(getattr(problem, "reason", problem), TimeoutError):
            raise RuntimeError(f"no reply after {budget.timeout_seconds:g} s (max_tokens={budget.max_tokens})") from None
        raise RuntimeError(f"no complete reply: {problem}") from None


def decision(name, arguments, back):
    """Require a JSON object with unique keys and valid numbers, as Beebou does."""
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("duplicate key")
        return obj

    def invalid_number(value):
        raise ValueError(value)

    try:
        args = json.loads(arguments, object_pairs_hook=unique, parse_constant=invalid_number)
    except (TypeError, ValueError):
        return f"unknown:{name}"
    if not isinstance(args, dict):
        return f"unknown:{name}"
    if name == "ask_choice":
        return "clarify"
    if name == "create_bee":
        return "new"
    ref = args.get("task_ref") or args.get("follows") or args.get("id") or args.get("bee_id")
    if not isinstance(ref, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", ref):
        return "unknown:dispatch"
    return back.get(ref, f"unknown:{ref}")


def decide(chat, ask, instruction, roster, history, back):
    """Where one request belongs, and the call that said so."""
    messages = [{"role": "system", "content": instruction}, *history, {"role": "user", "content": ask}]
    for _ in range(STEPS):
        choice = chat(messages)["choices"][0]
        said = choice["message"]
        finish = choice.get("finish_reason")
        if finish == "length":
            return "unknown:incomplete", "length"
        if finish == "content_filter" or said.get("refusal"):
            return "unknown:incomplete", "text"
        calls = said.get("tool_calls") or []
        if not calls:
            text = (said.get("content") or "").strip()
            if not text:
                return "unknown:empty", "text"
            return ("clarify" if text.endswith(("?", "？")) else "new"), "text"
        messages.append({"role": "assistant", "content": said.get("content") or "", "tool_calls": calls})
        for one in calls:
            function = one["function"]
            name = function["name"]
            if name in ("ask_choice", "create_bee", "dispatch"):
                return decision(name, function.get("arguments"), back), name
            if name == "list_bees":
                answered = roster
            elif name == "describe_capabilities":
                answered = {"status": "ok", "capabilities": ["web search", "documents", "planning"]}
            else:
                answered = {"status": "unsupported"}
            messages.append({"role": "tool", "tool_call_id": one["id"], "content": json.dumps(answered, ensure_ascii=False)})
    return "unknown:no decision", "loop"


def main(case):
    instruction, tools, hint, budget = beebou(case["source"])
    chat = partial(call, case, tools, budget)
    roster, history, back = world(case, hint)
    decisions = []
    for ask in case["asks"]:
        outcome, source = decide(chat, ask, instruction, roster, history, back)
        decisions.append({"outcome": outcome, "source": source})
    return decisions


if __name__ == "__main__":
    print(json.dumps(main(json.loads(sys.stdin.buffer.read()))))

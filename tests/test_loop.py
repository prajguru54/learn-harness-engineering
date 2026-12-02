"""Loop and session tests using a scripted fake model. No network."""

import json

import pytest

from harness.loop import run_turn
from harness.model import ModelReply
from harness.session import Session
from harness.tools.toy import registry

TOOL_SCHEMAS, run_tool = registry.schemas, registry.run
from harness.trace import InfoTracer


class FakeModel:
    """Returns pre-scripted replies in order and records what it was sent."""

    def __init__(self, replies: list[ModelReply]) -> None:
        self.replies = list(replies)
        self.seen: list[list[dict]] = []

    def __call__(self, messages, tools, on_text):
        self.seen.append(json.loads(json.dumps(messages)))  # deep copy snapshot
        reply = self.replies.pop(0)
        for b in reply.content:
            if b["type"] == "text":
                on_text(b["text"])
        return reply


def text(s: str, stop: str = "end_turn") -> ModelReply:
    return ModelReply([{"type": "text", "text": s}], stop, {"input_tokens": 5, "output_tokens": 2})


def tool_call(tid: str, name: str, **inp) -> dict:
    return {"type": "tool_use", "id": tid, "name": name, "input": inp}


def tools_reply(*blocks: dict) -> ModelReply:
    return ModelReply(list(blocks), "tool_use", {"input_tokens": 5, "output_tokens": 2})


def make_session(replies, **kw) -> tuple[Session, FakeModel]:
    model = FakeModel(replies)
    return Session(model, TOOL_SCHEMAS, run_tool, **kw), model


def test_tool_loop_completes_and_ids_match():
    session, _ = make_session(
        [
            tools_reply(
                tool_call("t1", "calculator", expression="17*23"),
                tool_call("t2", "clock"),
            ),
            text("391 and it is noon"),
        ]
    )
    result = session.send("what is 17*23 and the time?")

    assert result.stop == "end_turn"
    assert result.calls == 2
    assert result.text == "391 and it is noon"
    # user, assistant(tool_use x2), user(tool_result x2), assistant(final)
    assert [m["role"] for m in session.messages] == ["user", "assistant", "user", "assistant"]
    results = session.messages[2]["content"]
    assert [r["tool_use_id"] for r in results] == ["t1", "t2"]
    assert results[0]["content"] == "391"
    assert not results[0]["is_error"]


def test_tool_error_is_returned_not_raised():
    session, _ = make_session(
        [tools_reply(tool_call("t1", "calculator", expression="__import__('os')")), text("sorry")]
    )
    session.send("hack")
    result = session.messages[2]["content"][0]
    assert result["is_error"] is True


def test_unknown_tool_is_an_error_result():
    session, _ = make_session([tools_reply(tool_call("t1", "nope")), text("ok")])
    session.send("x")
    assert session.messages[2]["content"][0]["is_error"] is True


def test_max_tokens_stops_explicitly():
    session, _ = make_session([text("partial...", stop="max_tokens")])
    result = session.send("long")
    assert result.stop == "max_tokens"


def test_unknown_stop_reason_is_reported():
    session, _ = make_session([text("hm", stop="refusal")])
    assert session.send("x").stop == "unexpected:refusal"


def test_call_cap_stops_and_keeps_history_valid():
    # Model asks for tools forever; cap is 2 model calls.
    session, model = make_session(
        [
            tools_reply(tool_call("a", "clock")),
            tools_reply(tool_call("b", "clock")),
        ],
        max_calls=2,
    )
    result = session.send("loop")
    assert result.stop == "max_calls"
    assert result.calls == 2
    # Last message answers the final tool_use, flagged as not run.
    last = session.messages[-1]["content"][0]
    assert last["tool_use_id"] == "b" and last["is_error"] is True


def test_session_keeps_context_across_turns():
    session, model = make_session([text("first"), text("second")])
    session.send("one")
    session.send("two")
    # The second request carried turn 1 in full.
    assert [m["role"] for m in model.seen[1]] == ["user", "assistant", "user"]
    assert model.seen[1][0]["content"] == "one"


def test_clear_forgets_history():
    session, model = make_session([text("a"), text("b")])
    session.send("one")
    session.clear()
    session.send("two")
    assert len(model.seen[1]) == 1


def test_interrupt_discards_turn_but_keeps_session():
    class Boom(FakeModel):
        def __call__(self, messages, tools, on_text):
            if len(self.replies) == 1:  # second model call of turn 2
                raise KeyboardInterrupt
            return super().__call__(messages, tools, on_text)

    model = Boom([text("first"), tools_reply(tool_call("t", "clock")), text("unused")])
    session = Session(model, TOOL_SCHEMAS, run_tool)
    session.send("one")
    before = list(session.messages)
    with pytest.raises(KeyboardInterrupt):
        session.send("two")
    assert session.messages == before  # turn 2 fully rolled back


def test_trace_has_one_record_per_model_call(tmp_path):
    tracer = InfoTracer(tmp_path)
    session, _ = make_session(
        [tools_reply(tool_call("t1", "clock")), text("done")], tracer=tracer
    )
    session.send("time?")
    lines = [json.loads(line) for line in tracer.path.read_text().splitlines()]
    calls = [r for r in lines if r["event"] == "model_call"]
    assert lines[0]["event"] == "run_start"
    assert len(calls) == 2
    assert calls[0]["response"]["stop_reason"] == "tool_use"
    assert calls[1]["request"]["messages_total"] == 3
    assert calls[1]["request"]["messages_tail"][-1]["content"][0]["tool_use_id"] == "t1"
    assert calls[1]["response"]["usage"]["output_tokens"] == 2
    assert any(r["event"] == "tool_exec" and r["name"] == "clock" for r in lines)


def test_run_turn_with_zero_calls_does_not_hang():
    msgs = [{"role": "user", "content": "x"}]
    result = run_turn(FakeModel([]), msgs, TOOL_SCHEMAS, run_tool, max_calls=0)
    assert result.stop == "max_calls"

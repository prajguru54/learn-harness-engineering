"""Terminal front end: one-shot turns and the interactive REPL."""

from harness.loop import TurnResult
from harness.session import Session

_STOP_NOTES = {
    "max_calls": "stopped: model-call limit reached for this turn (raise --max-turns)",
    "max_tokens": "stopped: reply was cut off by the max_tokens limit",
}


def _print_chunk(text: str) -> None:
    print(text, end="", flush=True)


def run_one_turn(session: Session, user_text: str) -> TurnResult:
    """Send one message, streaming the reply. Ctrl-C cancels the turn only."""
    try:
        result = session.send(user_text, on_text=_print_chunk)
    except KeyboardInterrupt:
        print("\n[interrupted: turn discarded, session kept]")
        return TurnResult("", "interrupted", 0, 0, 0)
    print()
    note = _STOP_NOTES.get(result.stop)
    if note is None and result.stop.startswith("unexpected:"):
        note = f"stopped: unhandled stop_reason {result.stop.split(':', 1)[1]!r}"
    if note:
        print(f"[{note}]")
    print(
        f"[{result.calls} model call(s), "
        f"{result.input_tokens} in / {result.output_tokens} out tokens]"
    )
    return result


def repl(session: Session) -> None:
    print("harness — type a message. /clear resets the conversation, /exit quits.")
    while True:
        try:
            line = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not line:
            continue
        if line == "/exit":
            return
        if line == "/clear":
            session.clear()
            print("[conversation cleared]")
            continue
        run_one_turn(session, line)

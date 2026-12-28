# Lesson 2.19, the Agent SDK half: a named analysis session, a file changed behind its back,
# a resume without notice and a resume with one, then two forks for two testing strategies.
# Live only (it drives Claude Code through the SDK). Works on a scratch copy, never on the repo.
# Sources: code.claude.com/docs/en/agent-sdk/sessions.md ; the SDK's list/rename/get_session_* helpers.
import asyncio
import shutil
import sys
from pathlib import Path

from claude_agent_sdk import (ClaudeAgentOptions, ResultMessage, get_session_messages, query,
                              rename_session)

import session_notice

HERE = Path(__file__).parent
WORK = HERE / "sandbox-2.19"
READ_ONLY = ["Read", "Grep", "Glob"]


def opts(**kw):
    return ClaudeAgentOptions(model="claude-sonnet-5-5", cwd=str(WORK), tools=READ_ONLY,
                              allowed_tools=READ_ONLY, permission_mode="dontAsk", max_turns=8, **kw)


async def ask(prompt, **kw):
    """Run one query; return (session_id, result text)."""
    sid, text = None, None
    async for m in query(prompt=prompt, options=opts(**kw)):
        if isinstance(m, ResultMessage):
            sid, text = m.session_id, m.result if m.subtype == "success" else f"[{m.subtype}]"
    return sid, text


def turns(session_id):
    return len(get_session_messages(session_id, directory=str(WORK)))


async def main():
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir()
    for f in ("hooks.py", "mock_tools.py", "tools_v2.py"):
        shutil.copy(HERE / f, WORK / f)

    # 1. Baseline analysis, then give it a human name (the SDK's equivalent of claude -n / /rename).
    base, text = await ask("Read hooks.py and mock_tools.py. Summarise exactly how a refund is gated: "
                           "which checks run, in what order, and every threshold value.")
    rename_session(base, "refund-gate-review", directory=str(WORK))
    session_notice.record_reads("refund-gate-review", ["hooks.py", "mock_tools.py"], root=WORK)
    print(f"BASELINE {base} ({turns(base)} messages)\n{text}\n")

    # 2. Leila changes the policy while the session sits on disk.
    hooks = WORK / "hooks.py"
    hooks.write_text(hooks.read_text().replace("REFUND_LIMIT = 500", "REFUND_LIMIT = 750"))

    question = "Write the two boundary test cases for the refund ceiling: the largest amount that " \
               "goes through and the smallest that escalates."

    # 3a. Resume WITHOUT notice (forked, so the baseline stays clean for the next comparison).
    sid_a, a = await ask(question, resume=base, fork_session=True)
    print(f"RESUMED, NO NOTICE (fork {sid_a})\n{a}\n")

    # 3b. Resume WITH a computed notice naming only the changed file.
    notice = session_notice.resume_notice("refund-gate-review", why="refund ceiling policy updated")
    sid_b, b = await ask(f"{notice}\n\n{question}", resume=base, fork_session=True)
    print(f"RESUMED WITH NOTICE (fork {sid_b})\n{b}\n")

    # 4. Two exploration branches from the same baseline (Task 1.7: compare testing strategies).
    sid_t, t = await ask(f"{notice}\n\nPropose a table-driven pytest plan for the refund gates.",
                         resume=base, fork_session=True)
    sid_p, p = await ask(f"{notice}\n\nPropose a property-based (hypothesis) plan for the refund gates.",
                         resume=base, fork_session=True)
    rename_session(sid_t, "refund-tests-table", directory=str(WORK))
    rename_session(sid_p, "refund-tests-property", directory=str(WORK))
    print(f"FORK table-driven {sid_t}\n{t}\n\nFORK property-based {sid_p}\n{p}\n")

    ids = [base, sid_a, sid_b, sid_t, sid_p]
    print("distinct session ids:", len(set(ids)) == len(ids))
    print(f"baseline still has {turns(base)} messages (unchanged by the four forks)")


if __name__ == "__main__":
    if "--offline" in sys.argv:                     # show the notice logic without any model call
        print("run session_notice tests instead: pytest tests_m2/test_session_notice.py")
    else:
        asyncio.run(main())

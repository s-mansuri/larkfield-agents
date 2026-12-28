# Lesson 2.19, the Claude Code half: the commands, in the order they are typed on camera

Run from a scratch copy of `support-agent/` (the demo edits `hooks.py`). Flags are from
https://code.claude.com/docs/en/cli-reference and https://code.claude.com/docs/en/sessions (fetched 2026-10-12).

```bash
cp -R support-agent /tmp/larkfield-2.19 && cd /tmp/larkfield-2.19

# 1. Start a NAMED session (shown in /resume and the terminal title)
claude -n refund-gate-review
#   > Read hooks.py and mock_tools.py. Summarise exactly how a refund is gated, with every threshold.
#   > /exit

# 1b. Record what the session read, BEFORE anything is edited (the notice in 3b is computed from this)
python -c "import session_notice as s; s.record_reads('refund-gate-review', ['hooks.py', 'mock_tools.py'])"

# 2. The file changes while the session is closed (Leila's new ceiling)
sed -i '' 's/REFUND_LIMIT = 500/REFUND_LIMIT = 750/' hooks.py      # macOS sed; on Linux drop the ''

# 3a. Resume by name, WITHOUT saying what changed, into a branch so the original stays clean
claude -r refund-gate-review --fork-session
#   > /rename no-notice
#   > Write the two boundary test cases for the refund ceiling.
#   (expected: tests at 500/500.01, because the session still holds the old Read result)

# 3b. Resume by name WITH a targeted notice, again as a branch
python -c "import session_notice as s; print(s.resume_notice('refund-gate-review', 'ceiling policy updated'))"
claude -r refund-gate-review --fork-session
#   > /rename with-notice
#   > <paste the notice> Write the two boundary test cases for the refund ceiling.
#   (expected: one Read of hooks.py only, tests at 750/750.01)

# 4. Two exploration branches from inside the original session
claude -r refund-gate-review
#   > /branch refund-tests-table
#   > Propose a table-driven pytest plan for the refund gates.
#   > /resume refund-gate-review
#   > /branch refund-tests-property
#   > Propose a property-based plan for the refund gates.

# 5. Everything is in the picker as separate rows
claude -r            # opens the picker; Ctrl+R renames, Space previews

# Scripted variant (no picker): -p sessions are left out of the picker and of -c, so resume by ID
claude -p -n refund-gate-ci --output-format json "Summarise the refund gates" | jq -r .session_id
claude -p --resume <session-id> --output-format json "What changed?" | jq -r .result
```

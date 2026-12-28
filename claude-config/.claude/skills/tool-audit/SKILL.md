---
name: tool-audit
description: Audit tool implementation files for violations of the tool_error envelope convention. Use when asked to check, audit or review tool files.
argument-hint: "[path glob, e.g. **/tools_*.py]"
context: fork
agent: auditor
background: false
allowed-tools: Read Grep Glob
disallowed-tools: Edit Write NotebookEdit Bash
---

Audit the tool files matching: $ARGUMENTS

If no glob was given above, audit `**/tools_*.py` and `**/mock_tools.py` and say that you used
the default.

For each file:
1. Read it in full. The tool conventions in .claude/rules/tools.md load when you read a tool file.
2. Flag every return path that is a bare {"error": ...} dict, every failure without
   isError / errorCategory / isRetryable / message, and every retry decision made on message text.
3. Treat "no match" returned as a valid empty result as correct, not as a violation.

Return at most 15 lines: one line per finding as `path:line - rule - fix`, then a one-line total.
Read only. Make no edits, even if asked to fix what you find.

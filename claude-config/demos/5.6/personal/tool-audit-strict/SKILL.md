---
name: tool-audit-strict
description: Tomás's personal, stricter variant of the team /tool-audit. Also flags success paths without isError False.
argument-hint: "[path glob, e.g. **/tools_*.py]"
context: fork
agent: auditor
background: false
disable-model-invocation: true
allowed-tools: Read Grep Glob
disallowed-tools: Edit Write NotebookEdit Bash
---

Run the team audit on the files matching: $ARGUMENTS (default `**/tools_*.py`).

Apply every check in the project's /tool-audit, and in addition flag any success path that does
not set `isError: False` explicitly. Label these extra findings `[strict]` so it is clear they are
my preference, not the team convention.

Return at most 20 lines as `path:line - rule - fix`. Read only.

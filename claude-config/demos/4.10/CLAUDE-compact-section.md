# Compact instructions

<!-- Lesson 4.10. Append this section to the CLAUDE.md of the repository being explored (not to
     larkfield-agents' own CLAUDE.md unless Tomás agrees). Claude Code reads a "Compact instructions"
     section when it summarises the conversation; CLAUDE.md itself reloads after compaction. -->

When compacting, keep:
- every file path and symbol name we confirmed by opening the file, with what it does;
- the current phase (map, trace or plan) and the open questions;
- any decision taken and the reason for it.
Drop raw tool output and search listings; the findings are in `.exploration/SCRATCHPAD.md`.

# Exploration discipline

- Before answering a question about where something lives or how it works, re-read
  `.exploration/SCRATCHPAD.md`. If the answer is not there, look it up; never answer with what such
  code "typically" looks like.
- After each confirmed finding, add it to the scratchpad: path, symbol, one line on its role.
- Send broad discovery (finding all files of a kind, tracing a call chain) to a subagent and keep
  only its summary here.

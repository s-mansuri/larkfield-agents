#!/usr/bin/env bash
# Lesson 5.2: simulate "a second engineer clones the repo" on one machine, with no second account.
#
# CLAUDE_CONFIG_DIR points Claude Code at a fresh config directory in place of ~/.claude, which is
# exactly what a new teammate's laptop looks like: no user-level CLAUDE.md, no personal skills.
# (Documented in https://code.claude.com/docs/en/debug-your-config, "Test against a clean configuration".)
#
#   scripts/newhire_sim.sh setup   # build the BEFORE state in a scratch dir
#   scripts/newhire_sim.sh tomas   # print the command that starts Tomás's session
#   scripts/newhire_sim.sh newhire # print the command that starts the new hire's session
#   scripts/newhire_sim.sh fix     # move team conventions into the project CLAUDE.md
#   scripts/newhire_sim.sh clean   # remove the scratch dir
set -euo pipefail

REPO_SRC="$(cd "$(dirname "$0")/.." && pwd)"
SIM="${SIM_DIR:-${TMPDIR:-/tmp}/lrk-5.2}"

case "${1:-}" in
  setup)
    rm -rf "$SIM" && mkdir -p "$SIM/tomas-home/.claude" "$SIM/newhire-home/.claude"
    cp -R "$REPO_SRC" "$SIM/larkfield-agents"
    cp "$REPO_SRC/demos/5.2/project-CLAUDE-before.md" "$SIM/larkfield-agents/CLAUDE.md"
    cp "$REPO_SRC/demos/5.2/tomas-user-CLAUDE.md" "$SIM/tomas-home/.claude/CLAUDE.md"
    rm -rf "$SIM/larkfield-agents/.claude/logs"
    echo "BEFORE state ready in $SIM"
    echo "  Tomás's user CLAUDE.md:  $SIM/tomas-home/.claude/CLAUDE.md (holds the team conventions)"
    echo "  New hire's user config:  $SIM/newhire-home/.claude (empty)"
    ;;
  tomas)
    echo "cd \"$SIM/larkfield-agents\" && CLAUDE_CONFIG_DIR=\"$SIM/tomas-home/.claude\" claude" ;;
  newhire)
    echo "cd \"$SIM/larkfield-agents\" && CLAUDE_CONFIG_DIR=\"$SIM/newhire-home/.claude\" claude" ;;
  fix)
    cp "$REPO_SRC/CLAUDE.md" "$SIM/larkfield-agents/CLAUDE.md"
    cat > "$SIM/tomas-home/.claude/CLAUDE.md" <<'EON'
# Tomás's personal instructions (~/.claude/CLAUDE.md) - lesson 5.2 AFTER state
- Explain a plan in three bullets before a large edit.
- I use uv, not pip, on my machine.
EON
    echo "AFTER: team conventions now in $SIM/larkfield-agents/CLAUDE.md; Tomás keeps only personal ones."
    ;;
  clean) rm -rf "$SIM" ;;
  *) echo "usage: $0 setup|tomas|newhire|fix|clean" >&2; exit 2 ;;
esac

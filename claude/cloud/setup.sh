#!/bin/bash
# Paste into the cloud environment under "Setup script". It must always end with exit 0, or sessions may not start.
DEST="$HOME/.claude/agent-md"
NEW="$DEST.new"
URL="${AGENT_MD_URL:-https://github.com/koshado/agent-workflow}"
mkdir -p "$HOME/.claude/skills" "$HOME/.claude/agents"

fetch() {
  rm -rf "$NEW"
  GIT_TERMINAL_PROMPT=0 timeout 60 git clone -q --depth 1 "$1" "$NEW" && [ -f "$NEW/claude/cloud/CLAUDE.md" ]
}

if fetch "$URL" || fetch "file://$PWD/agent-workflow"; then
  rm -rf "$DEST"
  mv "$NEW" "$DEST"
fi
rm -rf "$NEW"

if [ -f "$DEST/claude/cloud/CLAUDE.md" ]; then
  printf '@agent-md/CLAUDE.md\n\n@agent-md/claude/cloud/CLAUDE.md\n' > "$HOME/.claude/CLAUDE.md"
  ln -sfn "$DEST"/shared/skills/* "$HOME/.claude/skills/"
  ln -sfn "$DEST"/claude/agents/*.md "$HOME/.claude/agents/"
  sed "s|@HOME@|$HOME|" "$DEST/claude/cloud/settings.json" > "$HOME/.claude/settings.json"
  echo "agent-md installed: $(git -C "$DEST" log -1 --format='%h %cs')"
else
  cat > "$HOME/.claude/CLAUDE.md" <<'RULES'
# Cloud session: agent-md could not be fetched

- Tell me in your first reply that my agent-md rules are missing. If `agent-workflow` is among this session's repositories, read
  its `CLAUDE.md` and `claude/cloud/CLAUDE.md` and follow them.
- Name every branch `feat/<feature>`, never `claude/...`. No AI attribution in commits.
- The container is temporary: push before you end a turn.
RULES
  echo "agent-md not installed: fallback rules written"
fi
exit 0

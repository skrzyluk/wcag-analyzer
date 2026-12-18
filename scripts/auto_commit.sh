#!/usr/bin/env bash
# Hook SessionEnd Claude Code: commit + push zmian na gałąź roboczą (nigdy na master/main).
set -u
cd "${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel)}" || exit 0

branch=$(git symbolic-ref --short -q HEAD) || { echo "auto-commit: odłączony HEAD, pomijam"; exit 0; }
case "$branch" in
  master|main) echo "auto-commit: jesteś na $branch, pomijam (przełącz na auto-zmiany)"; exit 0 ;;
esac

git add -A
if git diff --cached --quiet; then
  echo "auto-commit: brak zmian"
else
  git commit -q -m "auto: zmiany z sesji Claude $(date '+%Y-%m-%d %H:%M')" \
    -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" || exit 0
fi

# Push też wtedy, gdy wcześniejszy push się nie udał (commity czekają lokalnie).
git push -q -u origin HEAD 2>&1 || echo "auto-commit: push nieudany, commit został lokalnie"
exit 0

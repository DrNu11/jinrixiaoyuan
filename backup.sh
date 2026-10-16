#!/bin/bash
# 把当前已提交状态快照到 GitHub 备份仓库（绕开 thin-pack 问题）
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
BK=/tmp/bk
REMOTE=https://github.com/DrNu11/jinrixiaoyuan.git
MSG="${1:-备份 $(date '+%Y-%m-%d %H:%M')}"

if [ ! -d "$BK/.git" ]; then
  rm -rf "$BK"; git clone -q "$REMOTE" "$BK" 2>/dev/null || { mkdir -p "$BK"; cd "$BK"; git init -q -b main; git remote add origin "$REMOTE"; }
fi
cd "$BK"
git rm -rq --cached . 2>/dev/null || true
find . -mindepth 1 -maxdepth 1 -not -name .git -exec rm -rf {} +
cd "$SRC" && git archive HEAD | tar -x -C "$BK"
cd "$BK"
git add -A
if git diff --cached --quiet; then echo "无变更，跳过"; exit 0; fi
git -c user.name="DrNu11" -c user.email="DrNu11@users.noreply.github.com" commit -q -m "$MSG"
git push -q origin main
echo "✅ 已备份: $(git log --oneline -1)"

#!/usr/bin/env bash
# line-refresh.sh [doc] [--verify]
# 校验 §31/§34 与标题实测是否一致；--verify 只读（有漂移退出码1）。
set -euo pipefail
DOC="${1:-references/19-typing-workflow.md}"; MODE="${2:-}"
if [ "$MODE" = "--verify" ]; then
  exec "$(dirname "$0")/gen-structure.sh" "$DOC" --check
else
  "$(dirname "$0")/gen-structure.sh" "$DOC" --check || true
  echo "如需重写表与指针：sh tools/gen-structure.sh $DOC"
fi

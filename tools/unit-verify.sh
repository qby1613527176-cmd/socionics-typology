#!/usr/bin/env bash
# unit-verify.sh <file> <start> <end>
# 输出并落盘：行数/首行/末行/字节/mtime —— 作为"真读过"的机械物证。
set -euo pipefail
F="${1:?file}"; S="${2:?start}"; E="${3:?end}"
[ -f "$F" ] || { echo "ERR: 文件不存在 $F"; exit 2; }
TOTAL=$(wc -l < "$F")
if [ "$S" -lt 1 ] || [ "$E" -gt "$TOTAL" ] || [ "$S" -gt "$E" ]; then
  echo "ERR: 行段越界 S=$S E=$E total=$TOTAL"; exit 3
fi
N=$((E-S+1)); FIRST=$(sed -n "${S}p" "$F"); LAST=$(sed -n "${E}p" "$F")
BYTES=$(sed -n "${S},${E}p" "$F" | wc -c); MT=$(date -r "$F" '+%Y-%m-%d %H:%M:%S' 2>/dev/null || echo '-')
LOG_DIR="${SESSION_DIR:-${AUDIT_DIR:-$PWD/session-audit}}"; mkdir -p "$LOG_DIR"
LINE="$F|$S-$E|$N|$BYTES|$MT|${FIRST:0:60}|${LAST:0:60}"
printf '%s\n' "$LINE" | tee -a "$LOG_DIR/unit-verify.log"
echo "✔ 行数=$N 字节=$BYTES 首行=${FIRST:0:50}"
echo "✔ 末行=${LAST:0:50}"

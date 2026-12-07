#!/usr/bin/env bash
# section.sh <doc> <heading-regex> [--lines]
# 按锚点取出一个小节（从匹配行到下一个同级/更高级标题前）；--lines 只打印行段
set -euo pipefail
DOC="${1:?doc}"; PAT="${2:?heading regex}"; MODE="${3:-text}"
awk -v pat="$PAT" -v mode="$MODE" '
  BEGIN{ f=0; start=0; n=0 }
  {
    if (f==0 && $0 ~ pat) { f=1; start=NR; print_start=NR }
    else if (f==1 && ($0 ~ /^## / || $0 ~ /^# /)) {
      if (mode=="lines") { print start "-" (NR-1); } else { exit }
      exit
    }
    if (f==1) { n++; if (mode!="lines") print }
  }
  END{ if (mode=="lines" && f==1) print start "-" NR }
' "$DOC"

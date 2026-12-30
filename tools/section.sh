#!/usr/bin/env bash
# section.sh <doc> <heading-regex> [--lines]
# 按锚点取出一个小节（从匹配行到下一个同级/更高级标题前）；--lines 只打印行段
set -euo pipefail
DOC="${1:?doc}"; PAT="${2:?heading regex}"; case "${3:-}" in --lines|lines) MODE="lines";; *) MODE="${3:-text}";; esac
awk -v pat="$PAT" -v mode="$MODE" '
  BEGIN{ f=0; start=0; n=0; mlvl=0 }
  {
    lvl=0
    if ($0 ~ /^# /) lvl=1
    else if ($0 ~ /^## /) lvl=2
    else if ($0 ~ /^### /) lvl=3
    else if ($0 ~ /^#### /) lvl=4
    else if ($0 ~ /^##### /) lvl=5
    if (f==0 && $0 ~ pat) { f=1; start=NR; mlvl=lvl }
    else if (f==1 && lvl>0 && lvl<=mlvl) {
      if (mode=="lines") { print start "-" (NR-1); }
      f=0; exit
    }
    if (f==1) { n++; if (mode!="lines") print }
  }
  END{ if (mode=="lines" && f==1) print start "-" NR }
' "$DOC"

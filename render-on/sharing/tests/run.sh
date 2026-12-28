#!/bin/sh
# Every test as a program of its own, six at a time: run.sh <python 3.13 or newer> <folder with sender.py>
cd "$(dirname "$0")" || exit 1
export RENDER_HELPER="$2" PY="$1"
for f in test_*.py; do sed -n "s/^    def \(test_[a-z0-9_]*\).*/$f \1/p" "$f"; done | xargs -P 6 -L 1 sh -c '
  s=$(date +%s); out=$(timeout 40 "$PY" -B "$0" "Tests.$1" 2>&1) && r=ok || r=FAILED
  echo "$r $(($(date +%s)-s))s $1"; [ $r = ok ] || { echo "$out" | tail -25; exit 1; }'

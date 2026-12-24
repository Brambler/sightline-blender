#!/bin/bash
# space composite beside the toy render, then the toy composite; three workers at most
comp(){ P=(); for r in "0 163" "164 326" "327 489"; do set -- $1 $2 $3 $r; python scripts/comp.py $1 $2 $3 $4 $5 > $3.b$4.log 2>&1 & P+=($!); done; for p in "${P[@]}"; do wait $p || echo "worker failed $1"; done; }
bash scripts/bl.sh toy.blend render.py 5400 fty 0-489 32 > fty.w2.log 2>&1 & R=$!
comp space fsp cfsp; echo space comp $(ls cfsp/*.png | wc -l)
wait $R; echo toy render $(ls fty/*.z | wc -l) $(tail -1 fty.w2.log)
comp toy fty cfty; echo toy comp $(ls cfty/*.png | wc -l)

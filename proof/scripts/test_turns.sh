#!/bin/bash
# turns.sh on a temporary slot: a reservation made during step 1 gets the slot after it; the rest runs once the reservation is gone.
H="$(cygpath -m "$(cd "$(dirname "$0")" && pwd)")"; T="$(cygpath -m "$(mktemp -d -t turns-test-XXXXXX)")"
cat > $T/steps.sh <<S
if [ ! -e $T/one ]; then cat $T/HEAVY-JOB.txt > $T/note; echo another > $T/HEAVY-NEXT.txt; touch $T/one; REAL_SLOT=$T/HEAVY-JOB.txt python $H/pause.py || exit 75; fi
touch $T/two
S
export SLOT=$T/HEAVY-JOB.txt SLOT_POLL=.3 MARGIN=-7 TURN_GAP=0 OWNER_FOLDER=no-such-owner-folder SLOT_NOTE="a note"
bash $H/turns.sh 7 0 60 $T/steps.sh > $T/log & P=$!
for i in $(seq 60); do grep -q "waiting: reserved" $T/log && break; sleep .5; done
A=$([ -e $T/one ] && [ ! -e $T/two ] && [ ! -e $SLOT ] && grep -q "a note" $T/note && echo yes); rm $T/HEAVY-NEXT.txt; wait $P; R=$?
if [ "$A" = yes ] && [ $R = 0 ] && [ -e $T/two ] && [ ! -e $SLOT ]; then echo "turns: pass"; rm $T/{one,two,note,log,steps.sh}; rmdir $T; else echo "turns: FAIL ($A, $R)"; cat $T/log; exit 1; fi

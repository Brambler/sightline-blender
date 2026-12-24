#!/bin/bash
# turns.sh <cap> <min free> <timeout s> <steps script>: run the steps in turns of the slot. A script that ends with 75 gave the slot back; queue again for the rest.
H="$(cygpath -m "$(cd "$(dirname "$0")" && pwd)")"
while :; do python -u "$H/watch.py" $1 $2 $3 -- "$(cygpath -m "$BASH")" "$4" inner; R=$?; [ $R = 75 ] || exit $R; echo "queued again $(date +%H:%M:%S)"; sleep ${TURN_GAP:-15}; done

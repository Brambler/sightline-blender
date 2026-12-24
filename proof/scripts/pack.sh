#!/bin/bash
# pack.sh <name> <ordinary> <light> [scene file]: a clean folder send/<name> with only what the scene uses; then the name search and the sender's rules on that folder.
W=${WORK:?the scratch folder with jobs/, smvm/ and scripts/}; : ${SOURCEMVM:?}; export SOURCEMVM MARGIN=0 WAIT=60; B="$(cygpath -m "$LOCALAPPDATA/Microsoft/WindowsApps/blender-launcher.exe")"; cd $W; J=jobs/$1; S=send/$1; F=${4:-scene-$2-$3.blend}
[ -e $S ] && { echo "$S exists"; exit 1; }
bl(){ n=$1; shift; python -u scripts/watch.py 6 2 90 -- "$B" --background --factory-startup "$@" >/dev/null; R=$?; grep "INFO\|Error\|searched" smvm/bl/$n.log | grep -v HIP | cut -c1-420; return $R; }
if [ ! -e $J/$F ]; then bl fit-$1 $W/$J/scene.blend --python $W/smvm/logrun.py -- $W/smvm/bl/fit-$1.log $W/smvm/fit.py $2/$3 || exit 1; python smvm/fit_pictures.py $J || exit 1; fi
bl used-$1 $W/$J/$F --python $W/smvm/logrun.py -- $W/smvm/bl/used-$1.log $W/smvm/used.py $W/$J/used.json || exit 1
python - $J $S $F <<'P' || exit 1
import json,os,shutil,sys
from concurrent.futures import ThreadPoolExecutor
j,s,f=sys.argv[1:]; U=json.load(open(j+'/used.json')); [os.makedirs(os.path.join(s,d),exist_ok=True) for d in {os.path.dirname(u) for u in U}]; list(ThreadPoolExecutor(8).map(lambda u:shutil.copyfile(f'{j}/{u}',f'{s}/{u}'),U)); shutil.copyfile(f'{j}/{f}',s+'/scene.blend')
print('packed',len(U)+1,'files,',round(sum(os.path.getsize(os.path.join(a,n)) for a,_,N in os.walk(s) for n in N)/2**20),'MB')
P
bl search-send-$1 --python $W/smvm/logrun.py -- $W/smvm/bl/search-send-$1.log $W/smvm/search.py $W/$S/scene.blend "${TAKE:?the recording, for its names}" & bl sendable-$1 --python $W/smvm/logrun.py -- $W/smvm/bl/sendable-$1.log $W/smvm/sendable.py $W/$S/scene.blend & wait
find $S -mindepth 1 -printf '%f\n' | grep -vE '^[A-Za-z0-9_][A-Za-z0-9._-]*$' | head -3; find $S -type l | head; find $S \( -name '*.jsonl' -o -name '*.dem' -o -name '*.json' -o -name '*.mp4' \) | head
sha256sum $S/scene.blend

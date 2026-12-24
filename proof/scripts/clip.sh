#!/bin/bash
# Runs from a folder with scripts/, smvm/ (these SourceMVM scripts) and look/; SOURCEMVM = folder with src/, takes/ and cache/
# clip.sh <blend> <take> <shots> <first> <last> <title> : render a stretch in motion with dashboard posts, then a film beside CS2's own. OFF = CS2 video frames before blend frame 1
cd "$(dirname "$0")/.."; export MARGIN=2 WAIT=1500 CAP=10 T=${T:-3000}; W=$(cygpath -m "$PWD")/smvm; O=clip-$1
python scripts/dash.py $1-motion "$6" smvm/bl/$O-$4.log $(($5-$4+1)) - -- bash smvm/one.sh $1 $O $4 $5 shots=$W/fx/$3 settings=$W/small.json; R=$?
[ $R = 0 ] && [ $(ls smvm/bl/$O/*.png | wc -l) -ge $(($5-$4+1)) ] || { echo "clip $1 FAILED ($R)"; exit 1; }
V=$(cygpath -m "$(ls $SOURCEMVM/takes/capture-$2/*/beauty/everything.mp4)"); S=$(($4-1+${OFF:-0})); N=$(($5-$4+1)); F=$(ls "$(cygpath "$PROGRAMFILES (x86)")"/HLAE/ffmpeg/bin/ffmpeg.exe 2>/dev/null || which ffmpeg)
"$F" -y -v error -framerate 64 -start_number $4 -i $W/bl/$O/%04d.png -i "$V" -filter_complex "[0:v]scale=960:540,setpts=N/64/TB[a];[1:v]trim=start_frame=$S:end_frame=$((S+N)),setpts=N/64/TB,scale=960:540[b];[a][b]hstack,split[c][d];[d]setpts=4*PTS[e];[c][e]concat=n=2,fps=64" -frames:v $((N*5)) -c:v libx264 -crf 18 -pix_fmt yuv420p look/$O.mp4 && ls -la look/$O.mp4

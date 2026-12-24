#!/bin/bash
# enc.sh <framedir> <wav> <out.mp4> <poster frame> <poster.jpg>
ffmpeg -y -v error -framerate 60 -i $1/%05d.png -i $2 -frames:v 490 -t 8.1667 -c:v libx264 -preset slow -crf 21 -maxrate 14M -bufsize 20M -profile:v high -level 4.2 -vf "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p" -colorspace bt709 -color_primaries bt709 -color_trc bt709 -g 30 -threads 6 -c:a aac -b:a 192k -movflags +faststart -map_metadata -1 $3
ffmpeg -y -v error -i $1/$4.png -vf scale=1280:-1 -q:v 3 $5
ffprobe -v error -show_entries stream=codec_name,width,height,nb_frames,r_frame_rate,duration -show_entries format=size,duration -of compact $3
ffmpeg -hide_banner -i $3 -af volumedetect -vn -f null - 2>&1 | grep -E 'mean_volume|max_volume'

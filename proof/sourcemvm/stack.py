"""Rows of the same moments: CS2's own recording, then a world layer with different gun layers over it, with the take's sound.
stack.py <take> <first video frame of blend frame 1> <world dir> <out.mp4> <first> <last> cs2|<gun dir> ..."""
import cv2,sys,glob,os,subprocess,numpy as np
from concurrent.futures import ThreadPoolExecutor
from over import over
t,k0,w,out,a,b=sys.argv[1],int(sys.argv[2]),sys.argv[3],sys.argv[4],int(sys.argv[5]),int(sys.argv[6]); rows=sys.argv[7:]; F=range(a,b+1)
gone=[p for f in F for p in [f'bl/{d}/{f:04d}.png' for d in [w,*[r for r in rows if r!='cs2']]] if not os.path.exists(p)]; assert not gone,(len(gone),gone[:5])
d=glob.glob(f'{os.environ["SOURCEMVM"]}/takes/capture-{t}/*/')[0]; v=cv2.VideoCapture(glob.glob(d+'beauty/everything.mp4')[0]); [v.read() for _ in range(k0+a-1)]; C=[cv2.resize(v.read()[1],(960,540),interpolation=cv2.INTER_AREA) for _ in F]
def one(f): return np.vstack([C[f-a] if r=='cs2' else over(f'bl/{w}/{f:04d}.png',f'bl/{r}/{f:04d}.png') for r in rows])
p=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','bgr24','-s',f'960x{540*len(rows)}','-framerate','64','-i','-','-ss',str((k0+a-1)/64),'-i',d+'audio.wav','-c:v','libx264','-crf','19','-preset','slow','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-shortest','-movflags','+faststart',out],stdin=subprocess.PIPE)
with ThreadPoolExecutor(6) as X:
    for i in range(a,b+1,48): [p.stdin.write(x.tobytes()) for x in X.map(one,range(i,min(i+48,b+1)))]
p.stdin.close(); print(out,'exit',p.wait(),os.path.getsize(out)//1024,'KB',len(F),'frames')

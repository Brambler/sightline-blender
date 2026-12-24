"""Renders beside CS2's own frames. side.py <take> <first video frame of blend frame 1> <dir> <out.png> <frame> ..."""
import cv2,glob,os,sys,numpy as np
t,k,d,out,*F=sys.argv[1:]; F=list(map(int,F)); v=cv2.VideoCapture(glob.glob(f'{os.environ["SOURCEMVM"]}/takes/capture-{t}/*/beauty/everything.mp4')[0]); C={}; n=0
while len(C)<len(F):
    ok,i=v.read()
    if not ok: break
    if n-int(k)+1 in F: C[n-int(k)+1]=cv2.resize(i,(960,540),interpolation=cv2.INTER_AREA)
    n+=1
cv2.imwrite(out,np.vstack([np.hstack([cv2.resize(cv2.imread(f'{d}/{f:04d}.png'),(960,540)),C[f]]) for f in F]))

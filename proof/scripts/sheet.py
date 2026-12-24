"""Labelled grid beside CS2. sheet.py <take> <out.png> <columns> <item> ...   item: cs2:<video frame from 1> or <label>=<picture>; crop=l,t,r,b in shares applies to all"""
import cv2,glob,os,sys,numpy as np
t,out,cols,*I=sys.argv[1:]; cols=int(cols); c=[float(x) for x in next((x[5:] for x in I if x.startswith('crop=')),'0,0,1,1').split(',')]; I=[x for x in I if not x.startswith('crop=')]; T=[]; W=1920//cols if cols>1 else 960
want={int(x[4:]) for x in I if x.startswith('cs2:')}; v=cv2.VideoCapture(glob.glob(f'{os.environ["SOURCEMVM"]}/takes/capture-{t}/*/beauty/everything.mp4')[0]); V={}; n=0
while len(V)<len(want):
    ok,i=v.read(); n+=1
    if not ok: sys.exit('no such video frame')
    if n in want: V[n]=i
for x in I:
    cs=x.startswith('cs2:'); l,p=('CS2',None) if cs else x.split('=',1); i=V[int(x[4:])] if cs else cv2.imread(p); h,w=i.shape[:2]
    if cs or not l.startswith('*'): i=i[int(c[1]*h):int(c[3]*h),int(c[0]*w):int(c[2]*w)]   # *label: already cropped
    i=cv2.resize(i,(W,round(W*(c[3]-c[1])*9/((c[2]-c[0])*16))),interpolation=cv2.INTER_AREA); cv2.putText(i,l.strip('*'),(8,28),0,.8,(0,0,0),4); cv2.putText(i,l.strip('*'),(8,28),0,.8,(0,255,255),2); T.append(i)
while len(T)%cols: T.append(T[0]*0)
cv2.imwrite(out,np.vstack([np.hstack(T[j:j+cols]) for j in range(0,len(T),cols)]))

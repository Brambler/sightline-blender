"""Every frame: where the 3D gun sits against CS2's own (px at 960 wide), and how much that gap wobbles between frames.
match.py <take> <first video frame of blend frame 1> <gun dir> <first> <last> [name:from:to ...]"""
import cv2,glob,sys,os,numpy as np
from concurrent.futures import ThreadPoolExecutor
t,k0,d,a,b=sys.argv[1],int(sys.argv[2]),sys.argv[3],int(sys.argv[4]),int(sys.argv[5]); v=cv2.VideoCapture(glob.glob(f'{os.environ["SOURCEMVM"]}/takes/capture-{t}/*/beauty/everything.mp4')[0]); [v.read() for _ in range(k0+a-1)]
C=[cv2.cvtColor(cv2.resize(v.read()[1],(960,540),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY) for _ in range(a,b+1)]
def e(i): b=cv2.GaussianBlur(i,(5,5),0); return np.log1p(cv2.magnitude(cv2.Sobel(b,cv2.CV_32F,1,0),cv2.Sobel(b,cv2.CV_32F,0,1))).astype('f4')
def one(f):
    y=cv2.imread(f'bl/{d}/{f:04d}.png',-1); w=np.eye(2,3,dtype='f4')
    if y is None or (y[...,3]>65000).sum()<3000: return np.nan,np.nan,np.nan
    m=(y[...,3]>65000).astype('u1')*255; m=cv2.dilate(m,np.ones((5,5))); A=y[...,3:]/65535; g=cv2.cvtColor(((y[...,:3]>>8)*A+90*(1-A)).astype('u1'),cv2.COLOR_BGR2GRAY)
    try: q,w=cv2.findTransformECC(e(g),e(C[f-a]),w,cv2.MOTION_TRANSLATION,(cv2.TERM_CRITERIA_EPS|cv2.TERM_CRITERIA_COUNT,80,1e-5),m,5)
    except cv2.error: return np.nan,np.nan,0
    return *w[:,2],q
with ThreadPoolExecutor(6) as X: R=np.array(list(X.map(one,range(a,b+1))))
g=np.hypot(R[:,0],R[:,1]); s=np.r_[np.nan,np.hypot(*np.diff(R[:,:2],axis=0).T)]; F=np.arange(a,b+1); print(t,d,'frames',len(F),'no gun in view or no match',int(np.isnan(g).sum()),'score mean %.2f'%np.nanmean(R[:,2]))
for x in ['all:%d:%d'%(a,b),*sys.argv[6:]]:
    n,p,q=x.split(':'); k=(F>=int(p))&(F<=int(q)); print(f'{n:14} gap median {np.nanmedian(g[k]):.2f} 95% {np.nanpercentile(g[k],95):.2f} max {np.nanmax(g[k]):.2f} | wobble median {np.nanmedian(s[k]):.2f} 95% {np.nanpercentile(s[k],95):.2f}')
o=np.argsort(-np.nan_to_num(g))[:10]; print('worst',[(int(F[i]),round(float(g[i]),1),round(float(R[i,2]),2)) for i in o])

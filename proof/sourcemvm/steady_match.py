"""Every frame: where the 3D gun sits against CS2's own gun (px at 960 wide), and how much that gap wobbles."""
import cv2,glob,numpy as np
N=255; T=list(map(int,open('smvm/ticks.txt').read().split())); v=cv2.VideoCapture(glob.glob('smvm/capture-nopredict/Blender_*/beauty/everything.mp4')[0]); [v.read() for _ in range(33)]
O=[];Q=[]
for f in range(1,N+1):
    x=cv2.cvtColor(cv2.resize(v.read()[1],(960,540),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY); y=cv2.imread(f'smvm/bl/gunlayer/{f:04d}.png',-1); m=(cv2.erode((y[...,3]>65000).astype('u1'),np.ones((7,7)))*255); g=cv2.cvtColor((y[...,:3]>>8).astype('u1'),cv2.COLOR_BGR2GRAY)
    e=lambda i:(lambda b:cv2.magnitude(cv2.Sobel(b,cv2.CV_32F,1,0),cv2.Sobel(b,cv2.CV_32F,0,1)))(cv2.GaussianBlur(i,(5,5),0)); a,b=np.log1p(e(g)),np.log1p(e(x)); w=np.eye(2,3,dtype='f4')
    try: q,w=cv2.findTransformECC(a.astype('f4'),b.astype('f4'),w,cv2.MOTION_TRANSLATION,(cv2.TERM_CRITERIA_EPS|cv2.TERM_CRITERIA_COUNT,80,1e-5),m,5)
    except cv2.error: q=np.nan; w=np.full((2,3),np.nan)
    O.append(w[:,2]); Q.append(q)
O=np.array(O);Q=np.array(Q); s=np.linalg.norm(np.diff(O,axis=0),axis=1); print('failed',int(np.isnan(Q).sum()),'match score min %.2f mean %.2f'%(np.nanmin(Q),np.nanmean(Q)))
for n,a,b in(('moving',0,60),('61-100',60,100),('firing etc 101-180',100,180),('181-255',180,255)): print(f'{n:20} gap mean {np.nanmean(np.linalg.norm(O[a:b],axis=1)):.2f} max {np.nanmax(np.linalg.norm(O[a:b],axis=1)):.2f} | wobble per frame mean {np.nanmean(s[a:b-1]):.2f} max {np.nanmax(s[a:b-1]):.2f}')
w=np.argsort(-np.nan_to_num(s))[:8]; print('worst',[(int(i)+1,T[i],O[i].round(1).tolist(),O[i+1].round(1).tolist(),round(float(Q[i+1]),2)) for i in w])

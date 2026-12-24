"""How evenly the gun moves on screen: the gun's own shift between consecutive frames, by optical flow inside its outline. 960 px wide."""
import cv2,glob,numpy as np
N=60; vid=cv2.VideoCapture(glob.glob('smvm/capture-nopredict/Blender_*/beauty/everything.mp4')[0]); vid.set(cv2.CAP_PROP_POS_FRAMES,0); G=[]
for i in range(33+N): ok,x=vid.read(); G.append(x)
G=[cv2.resize(cv2.cvtColor(x,cv2.COLOR_BGR2GRAY),(960,540),interpolation=cv2.INTER_AREA) for x in G[33:33+N]]
def load(n):
    o=[]; m=[]
    for f in range(1,N+1):
        x=cv2.imread(f'smvm/bl/steady-{n}/{f:04d}.png',-1); a=x[...,3:]/255.; g=cv2.cvtColor((x[...,:3]*a+90*(1-a)).astype('u1'),cv2.COLOR_BGR2GRAY); o.append(cv2.GaussianBlur(cv2.resize(g,(960,540)),(3,3),0)); m.append(cv2.resize(x[...,3],(960,540)))
    return o,m
old,_=load('fixed2'); new,M=load('fixed3'); R={}
for tag,S in(('CS2',G),('Blender before',old),('Blender after',new)):
    v=[];q=[]
    for i in range(N-1):
        mask=cv2.erode((M[i]>250).astype('u1')*255,np.ones((9,9))); p=cv2.goodFeaturesToTrack(S[i],200,.01,5,mask=mask); n,st,_=cv2.calcOpticalFlowPyrLK(S[i],S[i+1],p,None,winSize=(21,21),maxLevel=3); b,sb,_=cv2.calcOpticalFlowPyrLK(S[i+1],S[i],n,None,winSize=(21,21),maxLevel=3)
        k=(st[:,0]==1)&(np.linalg.norm(b-p,axis=2)[:,0]<.5); d=(n-p)[k,0]; v.append(np.median(d,0)); q.append(k.sum())
    v=np.array(v); j=np.linalg.norm(np.diff(v,axis=0),axis=1); R[tag]=v; print(f'{tag:15} change of motion per frame, px: mean {j.mean():.2f} max {j.max():.2f} | points {min(q)}-{max(q)} | first x steps',v[5:22,0].round(1).tolist())
for t in('Blender before','Blender after'): e=np.linalg.norm(R[t]-R['CS2'],axis=1); print(t,'step differs from CS2 by px: mean %.2f max %.2f'%(e.mean(),e.max()))

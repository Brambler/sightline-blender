"""Crossfade the gun's ground light where it switches in one frame (76 and 183), in linear light: gunlayer + gunalt<p> -> gunfinal."""
import cv2,os,shutil,numpy as np
from over import lin,enc
H=15; P=(76,183); os.makedirs('bl/gunfinal',exist_ok=True)
for f in range(1,256):
    a=f'bl/gunlayer/{f:04d}.png'; p=next((p for p in P if p-H<=f<p+H),None)
    if p is None: shutil.copy(a,'bl/gunfinal'); continue
    x=cv2.imread(a,-1).astype('f4')/65535; y=cv2.imread(f'bl/gunalt{p}/{f:04d}.png',-1).astype('f4')/65535; t=(f-(p-H)+.5)/(2*H); t=t*t*(3-2*t); w=t if f<p else 1-t   # share of the other light
    z=x.copy(); z[...,:3]=enc(lin(x[...,:3])*(1-w)+lin(y[...,:3])*w); cv2.imwrite(f'bl/gunfinal/{f:04d}.png',(np.clip(z,0,1)*65535+.5).astype('u2'))
c=[]
for f in range(1,256): g=cv2.imread(f'bl/gunfinal/{f:04d}.png',-1); c.append(g[g[...,3]>65000][:,:3].mean(0)/257)
d=np.abs(np.diff(np.array(c),axis=0)).max(1); print('biggest tint steps now',[(int(i)+2,round(float(d[i]),1)) for i in np.argsort(-d)[:6]])

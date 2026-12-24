"""Where and when things land: hit.json (the first victim's feet), fall.json (the star's path per frame)."""
import json,numpy as np
b=json.load(open('bodies.json'))['0']; K=191; f=b[K]; print('victim at',f); g=[f[0],f[1],-416.]; json.dump(dict(ground=g,chest=[f[0],f[1],-372.],frame=K),open('hit.json','w'))
az,el=np.radians(-14.),np.radians(38.); d=np.array([np.cos(el)*np.cos(az),np.cos(el)*np.sin(az),np.sin(el)]); T=[]
c=np.array([f[0],f[1],-372.])
for k in range(142,K+1):
    s=(K-k)/60; T.append([k,[float(x) for x in c+d*(3300*s+2600*s*s)]])
json.dump(T,open('fall.json','w'))
F=json.load(open('camera.json'))['frames']; import sys; sys.path.insert(0,'scripts'); import raster
for k,p in T[::7]+[T[-1]]:
    q=F[k]; e,R,fo=raster.cam(np.array([0,*q['pos'],90,0,q['pitch'],q['yaw']]),1920,1080); v=R@(np.array(p)-e); print(k,(960+fo*v[0]/v[2]).round(),(540+fo*v[1]/v[2]).round(),v[2].round())

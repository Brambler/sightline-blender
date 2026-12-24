"""CS2 beside the 3D gun, same moments. sheet2.py <take> <dir> <in tick> <out.png> <frame...>"""
import os,cv2,sys,glob,csv,numpy as np
t,d,i0,out=sys.argv[1],sys.argv[2],int(sys.argv[3]),sys.argv[4]; C=[int(r['demo_tick']) for r in csv.DictReader(open(glob.glob(f'{os.environ['SOURCEMVM']}/takes/fixed-{t}/*/frames.csv')[0]))]; k0=next(i for i,x in enumerate(C) if x>=i0)
v=cv2.VideoCapture(glob.glob(f'{os.environ['SOURCEMVM']}/takes/fixed-{t}/*/beauty/everything.mp4')[0]); V=[]
while True:
    ok,x=v.read()
    if not ok: break
    V.append(cv2.resize(x,(480,270),interpolation=cv2.INTER_AREA))
r=[]
for f in map(int,sys.argv[5:]):
    g=cv2.imread(f'smvm/bl/{d}/{f:04d}.png',-1).astype('f4')/(65535 if cv2.imread(f'smvm/bl/{d}/{f:04d}.png',-1).dtype=='uint16' else 255); g=cv2.resize(g,(480,270),interpolation=cv2.INTER_AREA); a=g[...,3:]; x=V[k0+f-1]; m=(a[...,0]>.5).astype('u1'); e=cv2.morphologyEx(m,cv2.MORPH_GRADIENT,np.ones((2,2)))>0; o=x.copy(); o[e]=(255,0,255); r.append(np.hstack([o,((g[...,:3]*a+.35*(1-a)).clip(0,1)*255).astype('u1')]))
n=len(r)//2; cv2.imwrite(out,np.hstack([np.vstack(r[:n]),np.vstack(r[n:2*n])])); print('video',len(V),'csv',len(C),'first',k0)

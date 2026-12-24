import sys,json; sys.path.insert(0,'scripts'); import receipts; T=open('take.txt').read().strip(); sh=T.rsplit('/take/',1)[0]
v=receipts.load(sh+'/receipt_view.campath.xml'); c=receipts.load(sh+'/receipt_clock.campath.xml'); print(len(v),v[0],v[-1])
row=lambda r,k:dict(tick=round(c[k,0]*64,3),pos=[round(x,5) for x in r[1:4]],pitch=round(r[6],6),yaw=round(r[7],6),roll=round(r[5],6),fov=r[4])
json.dump(dict(frames=[row(r,k) for k,r in enumerate(v)]),open('camera.json','w')); F=[row(r,k) for k,r in enumerate(v)]
for k in (60,102,145,190,191,192,193,372,373,489,494,499): print(k,F[k]['tick'],F[k]['pitch'],F[k]['yaw'])
from events import full; import numpy as np; t=full(open('timeline.txt').read().strip()); import timeline; tk,s=timeline.track(t,3)
P=np.array([f['pos'] for f in F]); q=np.array([f['tick'] for f in F]); e=lambda l:np.linalg.norm(np.stack([np.interp(q+l,tk,s['pos'][:,k])for k in(0,1)],1)-P[:,:2],axis=1).mean(); L=np.arange(-6,8,.05); b=min(L,key=e); print('best lag',b,'err',e(b))

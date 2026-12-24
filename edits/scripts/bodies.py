import sys,json; sys.path.insert(0,'scripts'); from events import full; import timeline,numpy as np
t=full(open('timeline.txt').read().strip()); q=np.array([f['tick'] for f in json.load(open('camera.json'))['frames']])-2; out={}
for p in range(10):
    if p==3: continue
    tk,s=timeline.track(t,p); i=np.clip(np.searchsorted(tk,q),0,len(tk)-1); a=s['alive'][i].astype(int); P=np.stack([np.interp(q,tk,s['pos'][:,k]) for k in range(3)],1)
    if a.max()==0: continue
    print(p,'dies at frame',int(np.argmin(a)) if a.min()==0 else None,P[0].round(),P[-1].round()); out[p]=[[*map(float,P[k].round(2)),0,int(a[k])] for k in range(len(q))]
json.dump(out,open('bodies.json','w'))

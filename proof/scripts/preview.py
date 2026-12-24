import sys,os,numpy as np,cv2
sys.path.insert(0,'scripts'); import glbmap,raster,timeline
t=timeline.load(sys.argv[1]); g=glbmap.Glb(sys.argv[2]); T=[]
for n,k,i,x in g.tris(): T.append(x)
T=np.concatenate(T); ids=np.zeros(len(T),int)
def box(p,h):
    a=np.array([[x,y,z] for x in(-14,14) for y in(-14,14) for z in(0,h)],float)+p
    q=[(0,1,3),(0,3,2),(4,6,7),(4,7,5),(0,4,5),(0,5,1),(2,3,7),(2,7,6),(0,2,6),(0,6,4),(1,5,7),(1,7,3)]
    return a[np.array(q)].astype(np.float32)
for spec in sys.argv[3:]:
    pl,a,b=map(int,spec.split(':')); rows=[]
    tr={q:timeline.track(t,q) for q in range(10)}
    for tk in np.linspace(a,b,12).astype(int):
        def at(q):
            tt,s=tr[q]; i=np.searchsorted(tt,tk); return s[min(i,len(s)-1)] if len(s) else None
        s=at(pl); v=np.array([0,*s['pos'][:2],s['pos'][2]+s['eye'],90,0,s['pitch'],s['yaw']],float)
        X=[T];I=[ids]
        for q in range(10):
            o=at(q)
            if q!=pl and o is not None and o['alive']: X.append(box(o['pos'],72 if not o['flags']&1 else 54)); I.append(np.full(12,1 if o['team']!=s['team'] else 2))
        Z,Id=raster.render(np.concatenate(X),np.concatenate(I),v,640,360); N=raster.normals(Z,v)
        im=np.where(Z<1e8,60+170*abs(N@np.array([.36,.56,.74])),245).astype(np.uint8); im=np.dstack([im]*3); im[Id==1]=(60,60,230); im[Id==2]=(230,160,60)
        sp=np.hypot(*(s['pos'][:2]-tr[pl][1][max(0,np.searchsorted(tr[pl][0],tk)-8)]['pos'][:2]))*8
        cv2.putText(im,f'{tk} w{s["weapon"]} v{sp:.0f}',(6,20),0,.6,(0,0,0),2); rows.append(im)
    cv2.imwrite(f'cmp/pv_{pl}_{a}.jpg',np.vstack([np.hstack(rows[i:i+4]) for i in(0,4,8)]))

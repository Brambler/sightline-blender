"""Which demo time are the enemies shown at? Left/right edge and centre of the recorded player silhouette against boxes placed from the demo at lag L (free constant offset in units)."""
import sys,glob,os,numpy as np,cv2; sys.path.insert(0,'scripts'); import timeline,receipts,raster
M=np.load('cmp/pl.npz')['M']; T=open('take.txt').read().strip(); d=os.path.dirname(os.path.dirname(T)); v=receipts.load(d+'/receipt_view.campath.xml'); q=receipts.load(d+'/receipt_clock.campath.xml')[:,0]*64
t=[timeline.load(x) for x in glob.glob('cache/*.sltimeline')]; t=[x for x in t if x and x['map']=='de_nuke'][0]; tr={p:timeline.track(t,p) for p in (4,7)}
def alive(p,k): a,s=tr[p]; return s['alive'][np.searchsorted(a,k)]>0
def spans(f,L):
    e,B,foc=raster.cam(v[f],960,540); o=[]
    for p in (4,7):
        a,s=tr[p]; P=np.array([np.interp(q[f]+L,a,s['pos'][:,j]) for j in range(3)]); w=B@(P+[0,0,45]-e); o.append((480+foc*w[0]/w[2],270+foc*w[1]/w[2],foc/w[2]))
    return o
F=[f for f in range(30,130) if alive(4,q[f]-6) and alive(4,q[f]+8) and alive(7,q[f]-6) and alive(7,q[f]+8)]
obs=[]
for f in F:
    o=spans(f,1); s=np.mean([x[2] for x in o]); x0=int(min(x[0] for x in o)-50*s); x1=int(max(x[0] for x in o)+50*s); y=np.mean([x[1] for x in o]); m=M[f,int(y-14*s):int(y+14*s),x0:x1]>127; c=np.nonzero(m.sum(0)>=max(2,3*s))[0]
    obs.append((np.nan,)*3 if len(c)<4 else (x0+c.min(),x0+c.max()+1,s))
obs=np.array(obs); ok=np.isfinite(obs[:,0]); F=np.array(F)[ok]; obs=obs[ok]; print('frames both alive and seen',len(F),F.min(),F.max())
L=np.arange(-8,10.01,.25)
def curve(idx,kind):
    E=[]
    for l in L:
        r=[]
        for i in idx:
            o=spans(F[i],l); a=min(x[0] for x in o); b=max(x[0] for x in o); s=obs[i,2]; r.append((obs[i,0]-a)/s if kind=='left' else (obs[i,1]-b)/s if kind=='right' else ((obs[i,0]+obs[i,1])-(a+b))/2/s)
        r=np.array(r); E.append(np.mean(np.minimum(abs(r-np.median(r)),12)))
    return np.array(E)
rng=np.random.default_rng(0)
for kind in('left','right','centre'):
    E=curve(range(len(F)),kind); print(f'{kind:6s} best {L[E.argmin()]:+.2f} ticks; error in units at', ' '.join(f'{l:+.1f}:{E[abs(L-l).argmin()]:.2f}' for l in(-6,-4,-2,0,2,4.5,6,8)))
for n,idx in(('first half',range(len(F)//2)),('second half',range(len(F)//2,len(F)))): E=curve(idx,'centre'); print(n,'best',L[E.argmin()])

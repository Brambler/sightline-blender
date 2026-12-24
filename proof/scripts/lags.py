"""Best clock offset per recorded POV shot against every cached timeline. Read-only on the recordings; prints indices, no names, ids or paths."""
import sys,glob,os,json,numpy as np; sys.path.insert(0,'scripts'); import timeline,receipts
class O: pass
def minimize_scalar(f,bounds,method):
    x=np.arange(bounds[0],bounds[1],.01); y=[f(a) for a in x]; o=O(); o.x=x[int(np.argmin(y))]; o.fun=min(y); return o
tls=[]
for f in sorted(glob.glob('tl/*.sltimeline')+glob.glob('cache/*.sltimeline')):
    try: t=timeline.load(f)
    except Exception as e: continue
    if t: t['f']=f; tls.append(t)
print(len(tls),'timelines')
roots=sys.argv[1:]   # folders holding Sightline render batches
R=sorted(p for r in roots for p in glob.glob(r+'/**/receipt_view.campath.xml',recursive=True))
for n,p in enumerate(R):
    d=os.path.dirname(p); job=json.load(open(d+'/job.json',encoding='utf8')); pov=job.get('pov')
    if n==0: print('job keys',sorted(job), 'pov keys',sorted(pov) if pov else None)
    if not pov: print(n,'no pov'); continue
    v=receipts.load(p); c=receipts.load(d+'/receipt_clock.campath.xml'); fol=pov.get('follow') is not None
    if fol: print(n,'follow shot, skipped'); continue
    best=None
    for k,t in enumerate(tls):
        if pov['player'] not in t['ids']: continue
        tk,s=timeline.track(t,t['ids'].index(pov['player']))
        if not len(tk): continue
        P=s['pos'].astype(float).copy(); P[:,2]+=s['eye']
        def e(l,b=None):
            q=c[:,0]*64+l; X=np.stack([np.interp(q,tk,P[:,j]) for j in range(3)],1); r=np.linalg.norm(X-v[:,1:4],axis=1); return r.mean(),r.max()
        L=np.arange(-40,40.01,.5); E=[e(l)[0] for l in L]; i=int(np.argmin(E)); o=minimize_scalar(lambda l:e(l)[0],bounds=(L[i]-1,L[i]+1),method='bounded')
        if best is None or o.fun<best[1]: best=(k,o.fun,e(o.x)[1],o.x,e(-2)[0],t)
    if best is None: print(n,'no timeline'); continue
    k,m,mx,l,e2,t=best; mv=np.linalg.norm(np.diff(v[:,1:4],axis=0),axis=1).sum(); h=np.array_split(np.arange(len(v)),2)
    print(f"{n:2d} tl{k:02d} {t['map']:11s} patch {t['patch']} t0 {c[0,0]:8.1f}s tick {c[0,2]:.0f} first tl tick {t['frames']['tick'][0]} frames {len(v)} moved {mv:5.0f}u | best lag {l:+.2f} mean {m:.3f} max {mx:.2f} | at -2: {e2:.3f} | cur-demo {c[0,3]-c[0,0]:.4f} | {t['f'][:5]}")

import json,glob,numpy as np,sys; sys.argv=['x']
exec(open('proof/sourcemvm/check_hands.py').read().split("ang=lambda")[0].split("sys.path.insert(0,'smvm')")[1])
for tag in('normal','nopredict'):
    A={}; r=[]
    for l in open(glob.glob(f'smvm/capture-{tag}/Blender_*/scene.jsonl')[0],encoding='utf8'):
        o=json.loads(l)
        if 'entities' not in o: continue
        for a in o['assets']: A[a['id']]=a['bones']
        g=next(e for e in o['entities'] if e['role']=='viewWeapon'); G=np.linalg.inv(M(g['bones'][0])); r.append((o['tick'],[G@M(b) for b in g['bones']]))
    n=A[g['asset']]; t=np.array([x[0] for x in r]); 
    for i,b in enumerate(n):
        X=np.array([x[1][i] for x in r]); p=X[:,:3,3]; d=np.linalg.norm(p-np.median(p,0),axis=1); a=np.array([np.degrees(np.arccos(np.clip((np.trace(np.median(X,0)[:3,:3].T@x[:3,:3])-1)/2,-1,1))) for x in X])
        print(tag,b,'frames off by >0.3in or >5deg:',int(((d>.3)|(a>5)).sum()),'max %.2f in %.0f deg'%(d.max(),a.max()),'ticks',[int(x) for x in t[(d>.3)|(a>5)]][:14])
print('--- after subtracting the release error')
for tag in('nopredict',):
    r=[];fire=set()
    for l in open(glob.glob(f'smvm/capture-{tag}/Blender_*/scene.jsonl')[0],encoding='utf8'):
        o=json.loads(l)
        if 'entities' not in o: continue
        g=next(e for e in o['entities'] if e['role']=='viewWeapon'); G=np.linalg.inv(M(g['bones'][0])); r.append((o['tick'],[G@M(b) for b in g['bones']]))
    t=np.array([x[0] for x in r]); B={b:np.array([x[1][i] for x in r]) for i,b in enumerate(n)}
    cr=B['cliprelease']; med=cr[np.argmin(np.linalg.norm(cr[:,:3,3]-np.median(cr[:,:3,3],0),axis=1))]; X=np.array([med@np.linalg.inv(c) for c in cr])
    for b in('bolt','trigger'):
        Y=X@B[b]; q=np.median(Y[:,:3,3],0); d=Y[:,:3,3]-q; w=t[np.linalg.norm(d,axis=1)>.3]; print(b,'range per axis (in)',np.ptp(d,0).round(3),'moving at',w.tolist()[:60]); R0=Y[0][:3,:3]; print('   rotation up to %.1f deg'%max(np.degrees(np.arccos(np.clip((np.trace(R0.T@y[:3,:3])-1)/2,-1,1))) for y in Y))

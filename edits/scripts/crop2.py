import sys; sys.path.insert(0,'scripts'); from geo import *; import raster; from events import full,at
g=Gltf('maptex/de_nuke.gltf'); J=g.j; X=np.load('tris.npy'); I=np.load('triI.npy'); info=json.load(open('prims.json'))
t=full(open('timeline.txt').read().strip()); V=[]
for tk in range(74060,74610,5):
    s=at(t,3,tk); V.append(np.array([0,*s['pos'][:2],s['pos'][2]+s['eye'],90,0,s['pitch'],s['yaw']],float))
seen=set()
for v in V: seen|=set(np.unique(raster.render(X,I,v,1280,720)[1]).tolist())
seen.discard(-1); eyes=np.array([v[1:4] for v in V[::10]])
lo=np.full((len(info),3),1e9);hi=-lo.copy()
for k in range(3): np.minimum.at(lo[:,k],I,X[:,:,k].min(1)); np.maximum.at(hi[:,k],I,X[:,:,k].max(1))
near={q for q in range(len(info)) if min(np.linalg.norm(np.maximum(np.maximum(lo[q]-e,e-hi[q]),0)) for e in eyes)<700 and hi[q][2]>-420}
near|={q for q in range(len(info)) if (lo[q]<=[880,-1500,-200]).all() and (hi[q]>=[470,-1800,-420]).all()}
keep={info[q][2] for q in seen|near}; print('prims',len(info),'seen',len(seen),'near',len(near),'nodes',len(keep))
par={c:i for i,n in enumerate(J['nodes']) for c in n.get('children',[])}; alln=set()
for i in keep:
    while i is not None and i not in alln: alln.add(i); i=par.get(i)
for i,n in enumerate(J['nodes']):
    if 'children' in n:
        n['children']=[c for c in n['children'] if c in alln]
        if not n['children']: del n['children']
    if i not in keep: n.pop('mesh',None)
    n.pop('skin',None); n.pop('extensions',None)
s=J['scenes'][J.get('scene',0)]; s['nodes']=[c for c in s['nodes'] if c in alln]
for k in('animations','skins','extensions'): J.pop(k,None)
json.dump(J,open('maptex/crop2.gltf','w')); from collections import Counter
cnt=Counter()
for v in V[::6]:
    for q,c in zip(*np.unique(raster.render(X,I,v,640,360)[1],return_counts=True)):
        if q>=0: cnt[info[q][3]]+=int(c)
tot=sum(cnt.values()); print([(n,round(c/tot*100,1)) for n,c in cnt.most_common(45)])

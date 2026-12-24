import sys,json,os,numpy as np; sys.path.insert(0,'scripts'); import glbmap,raster,receipts
class Gltf(glbmap.Glb):
    def __init__(s,p):
        s.j=json.load(open(p,encoding='utf8')); s.m=np.memmap(os.path.join(os.path.dirname(p),s.j['buffers'][0]['uri']),mode='r'); s.bin=0
T=open('take.txt').read().strip(); v=receipts.load(os.path.dirname(os.path.dirname(T))+'/receipt_view.campath.xml')
g=Gltf('maptex/de_nuke.gltf'); J=g.j; X=[];I=[];node=[]
for n,k,i,t in g.tris(): X.append(t); I.append(np.full(len(t),len(node))); node.append((i,t.reshape(-1,3).min(0),t.reshape(-1,3).max(0),len(t)))
X=np.concatenate(X);I=np.concatenate(I); Y=np.load('cmp/tris.npy'); print('same geometry as the Sightline map:',X.shape==Y.shape and np.allclose(X,Y,atol=.01))
seen=set()
for f in range(0,243,3): seen|=set(np.unique(raster.render(X,I,v[f],960,540)[1]).tolist())
seen.discard(-1); eye=v[:,1:4].mean(0)
near={q for q,(i,a,b,_) in enumerate(node) if np.linalg.norm(np.maximum(np.maximum(a-eye,eye-b),0))<1800}
keep={node[q][0] for q in seen|near}; print('prims',len(node),'seen',len(seen),'near',len(near),'nodes kept',len(keep),'tris',sum(node[q][3] for q in seen|near))
par={c:i for i,n in enumerate(J['nodes']) for c in n.get('children',[])}
alln=set()
for i in keep:
    while i is not None and i not in alln: alln.add(i); i=par.get(i)
for i,n in enumerate(J['nodes']):
    if 'children' in n:
        n['children']=[c for c in n['children'] if c in alln]
        if not n['children']: del n['children']
    if i not in keep: n.pop('mesh',None)
    n.pop('skin',None); n.pop('extensions',None)
s=J['scenes'][J.get('scene',0)]; s['nodes']=[c for c in s['nodes'] if c in alln]
print('lights',json.dumps(J.get('extensions',{}).get('KHR_lights_punctual',{}))[:600]); print('ext',J.get('extensionsUsed'))
J.pop('animations',None); J.pop('skins',None); J.pop('extensions',None)
json.dump(J,open('maptex/crop.gltf','w'))
mats={J['meshes'][J['nodes'][i]['mesh']]['primitives'][k].get('material') for i in keep for k in range(len(J['meshes'][J['nodes'][i]['mesh']]['primitives']))}
from collections import Counter
print('materials',len(mats),Counter(J['materials'][m].get('alphaMode') for m in mats if m is not None)); print(json.dumps(J['materials'][next(iter(m for m in mats if m is not None))])[:500])
cnt=Counter()
for f in (40,100,200):
    for q,c in zip(*np.unique(raster.render(X,I,v[f],960,540)[1],return_counts=True)):
        if q>=0: 
            i=node[q][0]; cnt[J['meshes'][J['nodes'][i]['mesh']].get('name','')[:90]]+=int(c)
for n,c in cnt.most_common(28): print(round(c/960/540/3*100,1),n)
print(set(a for m in J['meshes'] for p in m['primitives'] for a in p['attributes']))

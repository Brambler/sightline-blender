import sys,json,os,numpy as np; sys.path.insert(0,'scripts'); import glbmap
class Gltf(glbmap.Glb):
    def __init__(s,p):
        s.j=json.load(open(p,encoding='utf8')); s.m=np.memmap(os.path.join(os.path.dirname(p),s.j['buffers'][0]['uri']),mode='r'); s.bin=0
def load():
    g=Gltf('maptex/de_nuke.gltf'); X=[];I=[];info=[]
    for n,k,i,t in g.tris():
        m=g.j['meshes'][g.j['nodes'][i]['mesh']]['primitives'][k].get('material'); X.append(t); I.append(np.full(len(t),len(info))); info.append((n,k,i,g.j['materials'][m]['name'] if m is not None else None))
    return np.concatenate(X),np.concatenate(I),info
def ray(X,o,d):
    a,e1,e2=X[:,0].astype(float),(X[:,1]-X[:,0]).astype(float),(X[:,2]-X[:,0]).astype(float); p=np.cross(d,e2); det=(e1*p).sum(1); ok=abs(det)>1e-9; det=np.where(ok,det,1); s=o-a; u=(s*p).sum(1)/det; q=np.cross(s,e1); v=(q@d)/det; t=(e2*q).sum(1)/det
    return np.nonzero(ok&(u>=0)&(v>=0)&(u+v<=1)&(t>0))[0],t

"""How much sun and sky reaches the first-person gun in each frame, traced through the whole map (the importer's cached .blend).
-- <cameras.npz> <out.npz> [<cameras.npz> <out.npz> ...]"""
import bpy,sys,time,numpy as np
from mathutils import Vector
from collections import Counter
a=sys.argv[sys.argv.index('--')+1:]; s=bpy.context.scene; d=bpy.context.evaluated_depsgraph_get(); print('INFO map objects',len(s.objects)); rng=np.random.default_rng(1); hit=Counter()
n=96; i=np.arange(n)+.5; z=i/n; ph=i*2.399963; D=np.c_[np.sqrt(1-z*z)*np.cos(ph),np.sqrt(1-z*z)*np.sin(ph),z]   # even over the upper half
O=[o for o in s.objects if o.type=='MESH' and len(o.data.polygons) and not any(w in o.name for w in('fence_wire','steam')) and not any(m and 'glass' in m.name.lower() for m in o.data.materials)]; B=np.array([[np.array(o.matrix_world@Vector(c)) for c in o.bound_box] for o in O]); lo,hi=B.min(1),B.max(1); I=[o.matrix_world.inverted() for o in O]; print('INFO solid',len(O),flush=True)
W,H=32,16; u,v=np.meshgrid((np.arange(W)+.5)/W,1-(np.arange(H)+.5)/H); ph=-(u-.5)*2*np.pi; th=(v-.5)*np.pi; GRID=np.stack([np.cos(ph)*np.cos(th),np.sin(ph)*np.cos(th),np.sin(th)],-1)   # Cycles' own mapping, row 0 at the top
def blocked(p,v):
    p=np.asarray(p); v=np.asarray(v)+1e-9; x=(lo-p)/v; y=(hi-p)/v; near=np.minimum(x,y).max(1); far=np.maximum(x,y).min(1); k=np.flatnonzero((far>np.maximum(near,0))&(near<400))
    for j in k[np.argsort(near[k])]:
        L=I[j]; q=L@Vector(p); w=(L.to_3x3()@Vector(v)); ok,*_=O[j].ray_cast(q,w.normalized(),distance=400*w.length)
        if ok: hit[O[j].name.split('.')[0][:50]]+=1; return True
    return False
for src,out in zip(a[::2],a[1::2]):
    q=np.load(src); M=q['M']; S=q['sun'][:3,2]; R=[]
    for m in M[::4]:
        g=m[:3,3]-m[:3,2]*.45-m[:3,1]*.15; P=g+rng.normal(0,.07,(24,3))
        R.append((1-np.mean([blocked(p,S) for p in P]),1-np.mean([blocked(g,v) for v in D])))
    K=sorted({*range(0,len(M),16),len(M)-1}); G=np.array([[[th[y,x]<0 or blocked(M[k][:3,3]-M[k][:3,2]*.45-M[k][:3,1]*.15,GRID[y,x]) for x in range(W)] for y in range(H)] for k in K]); R=np.array(R); t=np.arange(len(M)); R=np.stack([np.interp(t,np.arange(0,len(M),4),R[:,i]) for i in(0,1)],1); np.savez(out,sun=R[:,0],sky=R[:,1],grid=G,grid_frames=np.array(K)+1); print('INFO %.0fs'%time.process_time(),src.split('/')[-1],'sun',R[::20,0].round(2).tolist(),'sky',R[::20,1].round(2).tolist(),flush=True)
print('INFO blockers',hit.most_common(12))

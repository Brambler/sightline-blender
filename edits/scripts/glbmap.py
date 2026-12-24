"""Minimal glb reader (numpy, memory-mapped): triangles per primitive in Source units. Inverse of Source2Viewer's bake: world=(y,z,x)*0.0254."""
import json,struct,mmap,numpy as np
CT={5121:np.uint8,5123:np.uint16,5125:np.uint32,5126:np.float32,5120:np.int8,5122:np.int16}
NC={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}
class Glb:
    def __init__(s,path):
        f=open(path,'rb'); s.m=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)
        n=struct.unpack_from('<I',s.m,12)[0]; s.j=json.loads(s.m[20:20+n]); s.bin=20+n+8; s.cache={}
    def acc(s,i):
        a=s.j['accessors'][i]; v=s.j['bufferViews'][a['bufferView']]; dt=np.dtype(CT[a['componentType']]); c=NC[a['type']]
        off=s.bin+v.get('byteOffset',0)+a.get('byteOffset',0); st=v.get('byteStride',0) or dt.itemsize*c
        return np.ndarray((a['count'],c),dt,s.m,off,(st,dt.itemsize))
    def nodes(s):
        J=s.j; out=[]
        def mat(n):
            if 'matrix' in n: return np.array(n['matrix'],float).reshape(4,4).T
            M=np.eye(4); 
            if 'rotation' in n:
                x,y,z,w=n['rotation']; M[:3,:3]=[[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]]
            if 'scale' in n: M[:3,:3]=M[:3,:3]*np.array(n['scale'])
            if 'translation' in n: M[:3,3]=n['translation']
            return M
        st=[(i,np.eye(4)) for i in J['scenes'][J.get('scene',0)]['nodes']]
        while st:
            i,P=st.pop(); n=J['nodes'][i]; M=P@mat(n)
            if 'mesh' in n: out.append((i,n['mesh'],M,'skin' in n))
            st+=[(c,M) for c in n.get('children',[])]
        return out
    def tris(s):
        """yield (mesh name, prim index, node, tri[N,3,3] in Source units)"""
        for i,m,M,skin in s.nodes():
            me=s.j['meshes'][m]
            for k,p in enumerate(me['primitives']):
                if p.get('mode',4)!=4 or 'indices' not in p: continue
                idx=s.acc(p['indices'])[:,0]
                u,inv=np.unique(idx,return_inverse=True)
                P=s.acc(p['attributes']['POSITION'])[u].astype(np.float64)
                P=(P@M[:3,:3].T+M[:3,3])/0.0254; P=P[:,[2,0,1]]
                yield me.get('name',''),k,i,P[inv].reshape(-1,3,3).astype(np.float32)

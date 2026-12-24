"""Repair SourceMVM's first-person bones. The gun's small parts (bolt, trigger) lose the shift its fixed magazine release shows; then the arms go back on the gun: moved as one piece so the right hand keeps its firing position. fix_arms.py <scene.jsonl> <out> <reference tick>"""
import json,sys,numpy as np
def rot(q):
    x,y,z,w=np.array(q)/np.linalg.norm(q); return np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])
def quat(R):
    K=np.array([[R[0,0]-R[1,1]-R[2,2],0,0,0],[R[0,1]+R[1,0],R[1,1]-R[0,0]-R[2,2],0,0],[R[0,2]+R[2,0],R[1,2]+R[2,1],R[2,2]-R[0,0]-R[1,1],0],[R[2,1]-R[1,2],R[0,2]-R[2,0],R[1,0]-R[0,1],np.trace(R)]])/3
    w,v=np.linalg.eigh(K); return v[:,-1]
def M(b): m=np.eye(4); m[:3,:3]=rot(b[3:7]); m[:3,3]=b[:3]; return m
L=[json.loads(l) for l in open(sys.argv[1],encoding='utf8')]; A={}; S=[]
for o in L:
    if 'entities' not in o: S.append(None); continue
    for a in o['assets']: A[a['id']]=a['bones']
    a=next(e for e in o['entities'] if e['role']=='viewArms'); g=next(e for e in o['entities'] if e['role']=='viewWeapon'); S.append((a,M(g['bones'][0]),A[a['asset']].index('hand_R')))
ref=next(np.linalg.inv(G)@M(a['bones'][h]) for o,s in zip(L,S) if s and o['tick']>=int(sys.argv[3]) for a,G,h in [s]); mv=[]
REL='cliprelease'; gs=[(next(e for e in o['entities'] if e['role']=='viewWeapon'),s[1]) for o,s in zip(L,S) if s]; I=[A[g['asset']] for g,_ in gs]
def put(b,m): q=quat(m[:3,:3]); q=-q if np.dot(q,b[3:7])<0 else q; return [*map(float,m[:3,3]),*map(float,q),*b[7:]]
if all(REL in n for n in I):
    C=[np.linalg.inv(G)@M(g['bones'][n.index(REL)]) for (g,G),n in zip(gs,I)]; P=np.array([c[:3,3] for c in C]); k=int(np.argmin(np.linalg.norm(P-np.median(P,0),axis=1)))
    for (g,G),n,c in zip(gs,I,C):
        X=G@C[k]@np.linalg.inv(c)@np.linalg.inv(G)
        for b in('bolt',REL,'trigger'):
            i=n.index(b); g['bones'][i]=put(g['bones'][i],X@M(g['bones'][i]))
    print('gun parts repaired in',int((np.linalg.norm(P-P[k],axis=1)>.05).sum()),'frames')
for s in S:
    if not s: continue
    a,G,h=s; X=G@ref@np.linalg.inv(M(a['bones'][h])); mv.append(np.linalg.norm((X@np.r_[a['bones'][h][:3],1])[:3]-a['bones'][h][:3]))
    for i,b in enumerate(a['bones']):
        m=X@M(b); q=quat(m[:3,:3]); q=-q if np.dot(q,b[3:7])<0 else q; a['bones'][i]=[*map(float,m[:3,3]),*map(float,q),*b[7:]]
open(sys.argv[2],'w',encoding='utf8').write('\n'.join(json.dumps(o,separators=(',',':')) for o in L)+'\n'); print('frames',len(mv),'moved by up to %.2f in'%max(mv))

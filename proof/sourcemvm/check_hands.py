import json,glob,numpy as np,sys
sys.path.insert(0,'smvm')
def rot(q):
    x,y,z,w=np.array(q)/np.linalg.norm(q); return np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])
def M(b): m=np.eye(4); m[:3,:3]=rot(b[3:7]); m[:3,3]=b[:3]; return m
ang=lambda R: np.degrees(np.arccos(np.clip((np.trace(R[:3,:3])-1)/2,-1,1)))
for tag in('normal','nopredict'):
    A={}; r=[]
    for l in open(glob.glob(f'smvm/capture-{tag}/Blender_*/scene.jsonl')[0],encoding='utf8'):
        o=json.loads(l)
        if 'entities' not in o: continue
        for a in o['assets']: A[a['id']]=a['bones']
        a=next(e for e in o['entities'] if e['role']=='viewArms'); g=next(e for e in o['entities'] if e['role']=='viewWeapon'); n=A[a['asset']]; m=A[g['asset']]
        G=np.linalg.inv(M(g['bones'][0])); hr=G@M(a['bones'][n.index('hand_R')]); hl=G@M(a['bones'][n.index('hand_L')]); ag=G@M(g['bones'][m.index('ag1_hand_r')]); wp=G@M(a['bones'][n.index('wpn')]); r.append((o['tick'],hr,hl,ag,wp))
    t=np.array([x[0] for x in r]); HR,HL,AG,WP=(np.array([x[i] for x in r]) for i in(1,2,3,4))
    k=np.argmin(np.abs(t-111167)); d=lambda X,Y:np.linalg.norm(X[:,:3,3]-Y[:,:3,3],axis=1)
    print(tag,'right hand to ag1_hand_r: min %.3f median %.3f max %.3f in'%(d(HR,AG).min(),np.median(d(HR,AG)),d(HR,AG).max()),'| marker moves in gun frame by %.3f'%np.ptp(AG[:,:3,3],0).max())
    print(' rotation of right hand vs best frame, deg: max %.2f'%max(ang(HR[k].T@x) for x in HR))
    F=np.array([HR[k]@np.linalg.inv(x)@y for x,y in zip(HR,HL)]); print(' left hand after moving the arms so the right hand sits where it does when firing: median %.3f max %.3f in off'%(np.median(d(F,HL[k:k+1].repeat(len(F),0))),d(F,HL[k:k+1].repeat(len(F),0)).max()))

"""Repair SourceMVM's first-person bones for any gun, reloads and switches included. fix_viewmodel2.py <scene.jsonl> <out>
The arms and the gun's moving parts are often read before the game has updated them, so a reading is either this frame's or
exactly the last frame's. The arms' root bone (fixed to the model's origin) and the trigger (fixed to the gun) show which.
Each reading goes back to its own frame; a frame nobody read is filled from its two neighbours. Stowed guns are dropped."""
import copy,json,math,sys,numpy as np
inv=np.linalg.inv
def rot(q):
    x,y,z,w=np.array(q)/np.linalg.norm(q); return np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])
def quat(R):
    K=np.array([[R[0,0]-R[1,1]-R[2,2],0,0,0],[R[0,1]+R[1,0],R[1,1]-R[0,0]-R[2,2],0,0],[R[0,2]+R[2,0],R[1,2]+R[2,1],R[2,2]-R[0,0]-R[1,1],0],[R[2,1]-R[1,2],R[0,2]-R[2,0],R[1,0]-R[0,1],np.trace(R)]])/3
    return np.linalg.eigh(K)[1][:,-1]
def M(b): m=np.eye(4); m[:3,:3]=rot(b[3:7]); m[:3,3]=b[:3]; return m
def put(b,m): q=quat(m[:3,:3]); q=-q if np.dot(q,b[3:7])<0 else q; return [*map(float,m[:3,3]),*map(float,q),*b[7:]]
def mid(a,b): 
    p,q=quat(a[:3,:3]),quat(b[:3,:3]); q=-q if np.dot(p,q)<0 else q; m=np.eye(4); m[:3,:3]=rot(p+q); m[:3,3]=(a[:3,3]+b[:3,3])/2; return m
def old(base,part,ok,near=.08):
    """Per frame: True when the part's reading fits the last frame's base and not this one's."""
    n=len(base); f=lambda k:np.array([(inv(base[i+k])@part[i])[:3,3] if i+k>=0 and ok[i] and ok[i+k] else [np.nan]*3 for i in range(n)]); now,last=f(0),f(-1)
    Z=np.vstack([now,last]); Z=Z[np.isfinite(Z[:,0])]; c=max(Z[::max(1,len(Z)//150)],key=lambda z:(np.linalg.norm(Z-z,axis=1)<.05).sum()); a,b=np.linalg.norm(now-c,axis=1),np.linalg.norm(last-c,axis=1)
    return (b<a)&(a>.03)&(b<near),int((np.fmin(a,b)>=near).sum())
def settle(base,root,pose):
    """Which arm readings are a frame old, also while the view stands still and the root can't tell: going from current to old the
    same pose is read twice, going back one is skipped. The cheapest story over the whole take. pose: some bones' own movement."""
    n=len(base); f=lambda k:np.array([(inv(base[max(i+k,0)])@root[i])[:3,3] for i in range(n)]); now,last=f(0),f(-1); Z=np.vstack([now,last]); c=max(Z[::max(1,len(Z)//200)],key=lambda z:(np.linalg.norm(Z-z,axis=1)<.03).sum())
    E=np.c_[np.linalg.norm(now-c,axis=1),np.linalg.norm(last-c,axis=1)]; E=np.minimum(np.maximum(E-.012,0)/.01,40); d=np.linalg.norm(np.diff(pose,axis=0),axis=2).mean(1); v=np.array([np.median(d[max(0,i-3):i+4]) for i in range(n-1)])
    C=E[0].copy(); B=[]
    for i in range(1,n):
        T=np.array([[min(abs(d[i-1]-(1+a-b)*v[i-1])/(.03+.5*v[i-1]),6)+(.7 if a!=b else 0) for b in(0,1)] for a in(0,1)]); X=C[:,None]+T; B.append(X.argmin(0)); C=X.min(0)+E[i]
    q=[int(C.argmin())]
    for b in B[::-1]: q.append(int(b[q[-1]]))
    q=np.array(q[::-1],bool); return q,int((np.abs(E[:,0]-E[:,1])<1).sum())
def own(base,part,ok,hint,slides):
    """The same question for a part that moves: whichever reading carries on from where the part last was; the trigger's answer breaks ties."""
    tip=np.array([[0,0,0,1],[3,0,0,1],[0,0,3,1]]).T; p=lambda i,k:(inv(base[i-k])@part[i]@tip)[:3]; o_=lambda i,k:(inv(base[i-k])@part[i])[1:3,3]; far=lambda i,k:0; out=np.zeros(len(base),bool); last=None
    if slides:   # a bolt or slide only runs along the gun
        Z=np.array([o_(i,k) for i in range(1,len(base)) if ok[i] and ok[i-1] for k in(0,1)]); c=max(Z[::max(1,len(Z)//200)],key=lambda z:(np.linalg.norm(Z-z,axis=1)<.05).sum()); far=lambda i,k:4*np.linalg.norm(o_(i,k)-c)
    for i in range(len(base)):
        if not ok[i]: last=None; continue
        if last is None or not(i and ok[i-1]): out[i]=hint[i]; last=p(i,int(hint[i]) if i else 0); continue
        d=[np.linalg.norm(p(i,k)-last,axis=0).mean()+.15*(k!=int(hint[i]))+far(i,k) for k in(0,1)]; out[i]=d[1]<d[0]; q=p(i,int(out[i])); last=q if min(d)<40 else last
    return out
def refile(L,late,ok):
    """L[i][k]: reading i relative to frame i (k=0) or i-1 (k=1). Returns each frame's own pose and the frames filled in."""
    n=len(L); P=[None]*n
    for i in range(n):
        if ok[i] and not late[i]: P[i]=L[i][0]
        elif i+1<n and ok[i] and ok[i+1] and late[i+1]: P[i]=L[i+1][1]
    gap=[i for i in range(n) if ok[i] and P[i] is None]
    for i in gap:
        a=P[i-1] if i and ok[i-1] else None; b=P[i+1] if i+1<n and ok[i+1] else None
        P[i]=[mid(x,y) for x,y in zip(a,b)] if a is not None and b is not None else a if a is not None else b if b is not None else L[i][0]
    return P,gap
def real_bones(O):
    """The recorder reads a model's bone names until one looks invalid, sometimes past the last real one, with any numbers for a
    position. A name already read is false: the importer would take the later one, and the gun would be drawn at the map's
    origin. A last one without a position is false too. Other names the model doesn't have, the importer passes over."""
    A={a['id']:a for o in O for a in o['assets']}; keep={}
    for i,a in A.items(): keep[i]=[k for k,b in enumerate(a['bones']) if b not in a['bones'][:k]]
    ok=lambda b: len(b)>6 and all(map(math.isfinite,b)) and any(b[3:7])
    E=[e for o in O for e in o['entities'] if e['bones']]; found={i:set() for i in A}; lost={i:set() for i in A}
    for e in E:
        for k in keep[e['asset']]:
            if ok(e['bones'][k]): found[e['asset']].add(k)
            elif e['role'] in('viewArms','viewWeapon'): lost[e['asset']].add(k)   # what is in view is worked on below: there every reading needs a position
    for i in {e['asset'] for e in E}:
        while keep[i] and (keep[i][-1] not in found[i] or keep[i][-1] in lost[i]): keep[i].pop()
    for e in E: e['bones']=[e['bones'][k] for k in keep[e['asset']]]
    n=0
    for i,a in A.items(): n+=len(a['bones'])-len(keep[i]); a['bones']=[a['bones'][k] for k in keep[i]]
    return n
def unseen(role,model):
    """In the recording, not in CS2's picture: the weapons put away, and the plain hand that only keeps a sleeve's cloth off some gloves. Drawn, it is a white glove over the real one."""
    return role=='viewAttachment' and ('/weapon' in model or '/glove_cloth_collision' in model)
if __name__=='__main__':
    R=[json.loads(l) for l in open(sys.argv[1],encoding='utf8')]; O=[o for o in R if 'entities' in o]; real_bones(O); A={}; S=[]; n=len(O)
    for o in O:
        for a in o['assets']: A[a['id']]=a
        o['entities']=[e for e in o['entities'] if not unseen(e['role'],A[e['asset']]['model'])]
        S.append([next((e for e in o['entities'] if e['role']==r),None) for r in('viewArms','viewWeapon')])
    # CS2 can show no gun, or no hands, for a moment: just after a jump in the demo, or while a gun is changed. Such a frame borrows them from the nearest whole one, for what follows only: they are never written.
    whole=[i for i in range(n) if all(S[i])]; lent=[i for i in range(n) if not all(S[i])]
    if not whole: raise RuntimeError('The recording shows no gun in any frame.')
    for i in lent:
        k=min(whole,key=lambda k:abs(k-i)); a,g=(copy.deepcopy(e) for e in S[k]); D=M(S[i][0]['world'])@inv(M(a['world'])) if S[i][0] else np.eye(4)
        for e in(a,g): e['world']=put(e['world'],D@M(e['world'])); e['bones']=[put(b,D@M(b)) for b in e['bones']]
        S[i]=[a,g]
    if lent: print(len(lent),'frames without a gun or hands, the first and last:',lent[0],lent[-1])
    G=[M(g['bones'][0]) for _,g in S]; W=[M(a['world']) for a,_ in S]; Wg=[M(g['world']) for _,g in S]; every=[True]*n
    late,bad=old(Wg,[M(a['bones'][0]) for a,_ in S],every); names=A[S[0][0]['asset']]['bones']
    pose=np.array([[(inv(M(a['bones'][0]))@np.r_[a['bones'][names.index(b)][:3],1])[:3] for b in('hand_L','hand_R','finger_index_1_L','finger_index_1_R','arm_lower_L')] for a,_ in S]); was=late; late,vague=settle(Wg,[M(a['bones'][0]) for a,_ in S],pose); print(vague,'frames with a still view;',int((late!=was).sum()),'settled as one frame old by the hands'' own movement')
    Q=[[M(b) for b in a['bones']] for a,_ in S]
    P,gap=refile([[[inv(Wg[i])@b for b in q],[inv(Wg[max(i-1,0)])@b for b in q]] for i,q in enumerate(Q)],late,every); T=[[w@b for b in p] for w,p in zip(Wg,P)]
    h=A[S[0][0]['asset']]['bones'].index('hand_R')
    for i in gap:   # nobody read this frame: keep the right hand where its neighbours hold the gun
        if 0<i<n-1 and S[i-1][1]['asset']==S[i][1]['asset']==S[i+1][1]['asset']: X=G[i]@mid(inv(G[i-1])@T[i-1][h],inv(G[i+1])@T[i+1][h])@inv(T[i][h]); T[i]=[X@b for b in T[i]]
    print(f'arms: {int(late.sum())} of {n} readings one frame old, {bad} fit neither, {len(gap)} frames filled in')
    for (a,_),t in zip(S,T): a['bones']=[put(b,m) for b,m in zip(a['bones'],t)]
    for asset in dict.fromkeys(g['asset'] for _,g in S):
        nm=A[asset]['bones']; ok=[g['asset']==asset for _,g in S]
        if 'trigger' not in nm: print(A[asset]['model'].split('/')[-1],'no trigger, left alone'); continue
        B=lambda b:[M(g['bones'][nm.index(b)]) if k else np.eye(4) for k,(_,g) in zip(ok,S)]; tl,bad=old(G,B('trigger'),ok); moved=[]; junk=0
        for b in nm:
            if b in('weapon','weapon_offset','ag1_hand_r'): continue
            X=B(b); o_,_=old(G,X,ok)
            if (o_&tl).sum()<=.1*max(1,tl.sum()): continue   # this part is always read on time
            far=[k and np.linalg.norm((inv(G[i])@x)[:3,3])>80 for i,(k,x) in enumerate(zip(ok,X))]; junk+=sum(far)   # a reading from nowhere
            fine=[k and not f for k,f in zip(ok,far)]; mine=tl if b in('trigger','cliprelease') else own(G,X,fine,tl,b not in('clip','magazine'))
            P,gp=refile([[[inv(G[i])@x],[inv(G[max(i-1,0)])@x]] for i,x in enumerate(X)],mine,fine); moved.append(f'{b} {int((mine!=tl).sum())} unlike the trigger')
            for i in np.where(far)[0]: k=min((k for k in range(n) if P[k] is not None),key=lambda k:abs(k-i)); P[i]=P[k]
            for i,(_,g) in enumerate(S):
                if ok[i]: j=nm.index(b); g['bones'][j]=put(g['bones'][j],G[i]@P[i][0])
        print(f"{A[asset]['model'].split('/')[-1]}: {int(tl.sum())} of {sum(ok)} part readings one frame old, {bad} fit neither; parts refiled {moved}; {junk} junk readings replaced")
    open(sys.argv[2],'w',encoding='utf8').write('\n'.join(json.dumps(o,separators=(',',':')) for o in R)+'\n')

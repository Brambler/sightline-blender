"""Plain Python: python smoke_shape_test.py [smoke-journal.json of a recording]"""
import os,struct,sys,time
import numpy as np
sys.path.insert(0,os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),'addon','pov'))
import smoke_shape as S
def record(n,kind,blocks,seeds=()):
    p=bytes([0,kind])+(bytes([len(seeds)])+b''.join(bytes(q)+bytes([5,0,0,0,0]) for q in seeds) if kind==3 else b'')+struct.pack('<H',len(blocks))+b''.join(struct.pack('<HQ',b,m) for b,m in blocks)+b'\0'; return struct.pack('<HH',n,len(p))+p
z,y,x=np.indices((32,)*3)
def pack(solid,sent=None):
    B=[]
    for b,(u,v,w) in enumerate(S.BLOCKS):
        q=(slice(4*w,4*w+4),slice(4*v,4*v+4),slice(4*u,4*u+4))
        if sent is None or sent[q].any(): B.append((b,sum(1<<i for i,(a,c,d) in enumerate(S.CELLS) if solid[q][d,c,a])))
    return B
floor=z<15; seeds=[(15,15,16),(16,16,16)]; none=np.zeros((32,)*3,bool)
B=pack(floor); raw=record(0,3,B[:200],seeds)+struct.pack('<HH',1,3)+b'\0\0\0'+record(2,2,B[200:]); a,b,c=S.read(raw); assert (a==floor).all() and b.all() and c==seeds,'read back'
for bad in(raw[:-1],record(0,7,[]),record(1,2,[])+record(1,2,[]),record(0,2,[(600,1)])):
    try: S.read(bad); raise SystemExit('a broken record was read')
    except ValueError: pass
t=time.time(); s,d=S.shape(floor,~none,seeds); print('seconds %.2f'%(time.time()-t),'cells',s.sum())
assert not s[floor].any() and d[15,16,16]>.95 and d[14,16,16]>.9 and d[10].max()==0,'full down to the floor, not under it'
up=np.where(s[:,16,16])[0].max()-15; side=np.where(s[15,16])[0].max()-15.5; assert side>1.4*up,('flatter than wide',up,side)
wall=floor|(x==20); s,d=S.shape(wall,~none,seeds); assert s[16,16,19] and not s[:,:,21:].any() and d[:,:,21:].max()==0,'a wall stops it'
door=wall.copy(); door[15:22,14:18,20]=False; s,d=S.shape(door,~none,seeds); assert s[16,16,23] and not s[27,16,23],'a doorway lets it through, low'
half=x<20; s,d=S.shape(floor,half,seeds); assert s[16,16,21] and not s[:,:,23:].any(),'only the rim leaves the blocks that were sent'
assert not S.shape(floor|True,~none,seeds)[0].any(),'no room, no smoke'
class I: pass
I.journal_tracks=staticmethod(lambda f,t:{k:{n+1:dict(id=k,raw=RAW,density=b'full',seeds=()) for n,x in enumerate(t) if x>=b} for k,b in dict(old=100,new=132,late=195).items()})
Q=dict(flat=1.7,reach=16.,pad=2.,soft=1.1,opens=dict(on=True,wait=.5,ball=7.2,rise=.12,wide=[.7,1.6])); S.install(I,Q); g,k=I.journal_density(raw,with_seeds=True); s,d=S.shape(floor,~none,seeds); assert k==tuple(seeds) and (g==s).all() and np.allclose(I.render_density(np.packbits(g>0).tobytes()),d)
if len(sys.argv)>1:
    import json,base64
    for c in json.load(open(sys.argv[1]))['frames'][-1]['clouds']: a,b,q=S.read(base64.b64decode(c['raw'])); s,d=S.shape(a,b,q); n=sum(a[w,v,u] for u,v,w in q); print('a recorded cloud: smoke cells',s.sum(),'solid',a.sum(),'starts in a wall',n); assert n==0
# a cloud that starts while we look: nothing for half a second, then it grows and never shrinks; one that was there before stays whole
import json as J_,base64 as B_,pathlib,tempfile
RAW=B_.b64encode(raw).decode(); F=pathlib.Path(tempfile.mkdtemp())/'j.json'; F.write_text(J_.dumps(dict(version=1,frames=[dict(tick=100,clouds=[dict(id='old',raw=RAW)]),dict(tick=132,clouds=[dict(id='old',raw=RAW),dict(id='new',raw=RAW)]),dict(tick=195,clouds=[dict(id='late',raw=RAW)])])))
T=list(range(100,200)); z=I.journal_tracks(F,T); assert sorted(z)==['new','old'] and all(c['density']==b'full' for c in z['old'].values()) and len(z['old'])==100
n=[I.render_density(z['new'][f]['density']).sum() for f in sorted(z['new'])]; assert min(z['new'])==T.index(132+32)+2 and all(0<b-a<330 for a,b in zip(n,n[1:])) and 0<n[0]<n[-1]/8,(min(z['new']),[round(float(x)) for x in n])
assert S.opening(2.2,Q)==S.math.inf and S.opening(.5,Q) is None and S.size(99,Q)==(16.,1.7) and S.size(3,Q)==(3,1.) and abs(S.opening(1.1999,Q)-7.2)<.05
Q_=dict(team=.8,daylight=[.428,.562,.704])   # two clouds in one CS2 film, measured there: sandy in one room, bluish in the other
for team,near,film in(((.7,.56,.35),(.78,.54,.31),(1,.78,.4)),((.45,.61,.7),(.54,.38,.27),(.82,1,.99))):
    w,c=S.indoors(team,near,Q_); assert w==1 and all(abs(x/max(c)-y)<.03 for x,y in zip(c,film)),(w,c); assert abs(sum(a*b for a,b in zip(c,S.LUM))-1)<1e-9
assert S.indoors((.7,.56,.35),(1,1,1),Q_)[0]==0 and S.indoors((.7,.56,.35),(.5,.5,.5),dict(Q_,team=0))[0]==0   # daylight hides it
# the light stored at eight of Nuke's fires, against daylight's: rooms, one of them right under a lamp, then three outdoors
assert all(S.lamplit(n)==1 for n in((.59,.42,.3),(.53,.37,.27),(.93,.61,.4),(.63,.45,.3),(3.17,1.82,1.11))) and all(S.lamplit(n)<.1 for n in((.87,.81,.85),(.8,.86,.92),(1.,1.01,1.04)))
assert S.near_at(lambda p:[(p[2],1,2)]*6,dict(daylight=[1,1,1]))((0,0,0))==[1.]*3 and S.near_at(lambda p:[(p[2],1,2)]*3+[(p[2],1,4)]*3,dict(daylight=[.5,1,3]))((0,0,.1))==[2.,1.,1.]
print('smoke_shape: all passed')

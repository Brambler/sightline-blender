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
S.install(I,dict(flat=1.7,reach=16.,pad=2.,soft=1.1)); g,k=I.journal_density(raw,with_seeds=True); s,d=S.shape(floor,~none,seeds); assert k==tuple(seeds) and (g==s).all() and np.allclose(I.render_density(np.packbits(g>0).tobytes()),d)
if len(sys.argv)>1:
    import json,base64
    for c in json.load(open(sys.argv[1]))['frames'][-1]['clouds']: a,b,q=S.read(base64.b64decode(c['raw'])); s,d=S.shape(a,b,q); n=sum(a[w,v,u] for u,v,w in q); print('a recorded cloud: smoke cells',s.sum(),'solid',a.sum(),'starts in a wall',n); assert n==0
print('smoke_shape: all passed')

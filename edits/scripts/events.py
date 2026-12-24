import sys,struct,numpy as np; sys.path.insert(0,'scripts'); import timeline as T
def full(path):
    r=T.R(open(path,'rb').read()); r.i=4; r.f('I'); r.str(); r.f('Q'); r.f('Q')
    t={'map':r.str(),'hz':r.f('d'),'patch':r.opt('i'),'names':[],'ids':[]}
    for _ in range(r.f('I')): t['names'].append(r.str()); t['ids'].append(r.opt('Q')); r.str()
    n=r.f('I'); t['frames']=np.frombuffer(r.b,np.dtype([('tick','<i4'),('start','<u4')]),n,r.i); r.i+=8*n
    n=r.f('I'); t['samples']=np.frombuffer(r.b,T.SAMP,n,r.i); r.i+=T.SAMP.itemsize*n
    v3=lambda:[r.f('f') for _ in range(3)]
    t['grenades']=[]
    for _ in range(r.f('I')):
        g=dict(kind=r.f('B'),team=r.f('B'),start=r.f('i'),end=r.f('i')); g['pts']=[(r.f('i'),v3()) for _ in range(r.f('I'))]; t['grenades'].append(g)
    t['effects']=[dict(kind=r.f('B'),team=r.f('B'),start=r.f('i'),end=r.f('i'),pos=v3()) for _ in range(r.f('I'))]
    t['rounds']=[dict(num=r.f('i'),start=r.opt('i'),freeze=r.opt('i'),end=r.f('i'),off=r.opt('i'),win=r.f('B')) for _ in range(r.f('I'))]
    t['kills']=[dict(tick=r.f('i'),a=r.opt('H'),v=r.opt('H'),at=r.f('B'),vt=r.f('B'),w=r.str(),hs=r.f('B')) for _ in range(r.f('I'))]
    return t
def at(t,p,tick):
    tk,s=T.track(t,p); return s[min(np.searchsorted(tk,tick),len(s)-1)]

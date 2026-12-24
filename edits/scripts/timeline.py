"""Read-only reader for Sightline timeline caches (format 6). Prints no names or SteamIDs."""
import struct, numpy as np
class R:
    def __init__(s,b): s.b=b; s.i=0
    def f(s,fmt):
        v=struct.unpack_from('<'+fmt,s.b,s.i); s.i+=struct.calcsize('<'+fmt); return v[0]
    def str(s): n=s.f('I'); v=s.b[s.i:s.i+n].decode('utf8'); s.i+=n; return v
    def opt(s,fmt): k=s.f('B'); v=s.f(fmt); return v if k else None
SAMP=np.dtype([('player','<u2'),('team','u1'),('alive','u1'),('pos','<f4',3),('pitch','<f4'),('yaw','<f4'),('body','<f4'),('agent','<u2'),('weapon','u1'),('flags','u1'),('eye','<f4')])
def load(path):
    r=R(open(path,'rb').read()); assert r.b[:4]==b'SLTL'; r.i=4
    ver=r.f('I'); r.str(); r.f('Q'); r.f('Q')
    if ver!=6: return None
    t={'map':r.str(),'hz':r.f('d'),'patch':r.opt('i')}
    t['ids']=[]; t['xhair']=[]
    for _ in range(r.f('I')): r.str(); t['ids'].append(r.opt('Q')); t['xhair'].append(r.str())
    n=r.f('I'); t['frames']=np.frombuffer(r.b,np.dtype([('tick','<i4'),('start','<u4')]),n,r.i); r.i+=8*n
    n=r.f('I'); t['samples']=np.frombuffer(r.b,SAMP,n,r.i); r.i+=SAMP.itemsize*n
    return t
def track(t,idx):
    s=t['samples']; fr=t['frames']; counts=np.diff(np.append(fr['start'],len(s)))
    ticks=np.repeat(fr['tick'],counts); m=s['player']==idx
    return ticks[m],s[m]

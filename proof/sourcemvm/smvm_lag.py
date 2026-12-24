"""Clock offset of each SourceMVM take against the demo's own positions (idx 5)."""
import sys,glob,csv,numpy as np
sys.path.insert(0,'scripts'); import timeline as T
t=None
for c in glob.glob('cache/*.sltimeline'):
    x=T.load(c)
    if x and 'nuke' in x['map']: t=x
tk,s=T.track(t,5); m=(tk>110900)&(tk<111500); tk,s=tk[m],s[m]
P=np.c_[s['pos'][:,0],s['pos'][:,1],s['pos'][:,2]+s['eye']].astype(float); yaw=np.unwrap(np.radians(s['yaw'].astype(float))); pit=s['pitch'].astype(float)
for tag in('normal','nopredict'):
    r=list(csv.DictReader(open(glob.glob(f'smvm/capture-{tag}/Blender_*/frames.csv')[0])))
    f=lambda k:np.array([float(q[k]) for q in r]); n=f('demo_tick'); C=np.c_[f('camera_x'),f('camera_y'),f('camera_z')]; Y=np.unwrap(np.radians(f('yaw'))); keep=n>=111080
    def err(o): return np.linalg.norm(np.c_[[np.interp(n+o,tk,P[:,i]) for i in range(3)]].T-C,axis=1)[keep]
    g=np.arange(-12,12,.05); e=[err(o).mean() for o in g]; b=g[int(np.argmin(e))]
    ye=[np.degrees(np.abs((np.interp(n+o,tk,yaw)-Y+np.pi)%(2*np.pi)-np.pi))[keep].mean() for o in g]; yb=g[int(np.argmin(ye))]
    pe=np.abs(np.interp(n+b,tk,pit)-f('pitch'))[keep]
    print(tag,'frames',keep.sum(),'ticks/frame',np.diff(n).mean(),'| position best %+.2f ticks, mean error %.3f u, max %.3f'%(b,min(e),err(b).max()),'| yaw best %+.2f, %.3f deg'%(yb,min(ye)),'| pitch err %.3f'%pe.mean(),'| fov',set(q['fov'] for q in r))

"""Plain Python: python tests/smoke_shape_test.py"""
import os,sys; sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','addon','pov')); sys.dont_write_bytecode=True
import numpy as np,time,smoke_shape as S
a=np.zeros((32,)*3,bool); z,y,x=np.indices(a.shape); ball=(x-15)**2+(y-15)**2+(z-15)**2<=64; rng=np.random.default_rng(3); thin=ball&(rng.random(a.shape)<.35)
t=time.time(); d=S.shape(thin); print('seconds %.3f'%(time.time()-t))
assert d.min()>=0 and d.max()<=1 and d[ball&((x-15)**2+(y-15)**2+(z-15)**2<=36)].min()>.95,'gaps are filled'
assert S.shape(a).max()==0,'no smoke, nothing'
far=S.distance2(thin)>(4.7+3)**2; assert d[far].max()<.02,'nothing far from recorded smoke'
b=a.copy(); b[5:9,5:9,5:9]=b[22:26,22:26,22:26]=1; e=S.shape(b); assert e[15,15,15]<.01,'two puffs stay two'
brute=np.array([((np.argwhere(b)-p)**2).sum(1).min() for p in np.argwhere(~a)[::997]]); assert np.allclose(S.distance2(b).reshape(-1)[::997],brute),'distances'
w=a.copy(); w[:,:,:16]=ball[:,:,:16]; assert S.shape(w)[:,:,21:].max()<.1,'stays near its side of a wall'
class I: render_density=None
S.install(I,dict(pad=1.7,soft=1.1,reach=4.7)); assert np.allclose(I.render_density(np.packbits(thin).tobytes()),d); print('all passed')

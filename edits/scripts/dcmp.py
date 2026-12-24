import sys; sys.path.insert(0,'scripts'); import exr,zf,layers,numpy as np
for f in(0,191,373,489):
    Z=zf.load(f'chk/{f:05d}.z')[...,4].astype('f4')
    for o in(-1,0,1):
        D=exr.read(f'{layers.T}/depth/{f+o:05d}.exr')[1][:,0] if f+o>=0 else None
        if D is None: continue
        m=(Z<8000)&(D<8000); e=abs(D-Z)[m]; print(f,o,'median %.2f u within1%% %.3f'%(np.median(e),np.mean(e/Z[m]<.01)))

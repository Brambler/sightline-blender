import sys,numpy as np,cv2; sys.path.insert(0,'scripts'); from layers import *
for f in (40,88,130,200):
    L={k:one(k,f) for k in F}; m=one('main',f); a=L['viewModel'][...,3]; ed=(a>.05)&(a<.95)
    for pm in (True,False):
        r=stack(L['world'],L,pm); e=abs(r-m).max(-1)*255; print(f,'premul' if pm else 'straight','PSNR %.1f'%(-10*np.log10(((r-m)**2).mean())),'median err %.2f'%np.median(e),'p99 %.1f'%np.percentile(e,99),'gun edge mean err %.1f (n=%d)'%(e[ed].mean(),ed.sum()))
    # sync: gun layer from neighbours
    for o in (-1,1):
        L2=dict(L); L2['viewModel']=one('viewModel',f+o); r=stack(L['world'],L2,False); print('   gun frame',o,'PSNR %.1f'%(-10*np.log10(((r-m)**2).mean())))
    if f==88: cv2.imwrite('cmp/recon88.jpg',np.vstack([stack(L['world'],L,False),m,np.clip(abs(stack(L['world'],L,False)-m)*4,0,1)])[::2,::2,::-1]*255)

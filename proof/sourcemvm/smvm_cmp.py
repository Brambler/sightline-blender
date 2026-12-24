"""Blender's gun silhouette against CS2's own gun layer from the first proof (nearest frame in time), and side-by-side crops. smvm_cmp.py <render dir> <tick...>"""
import sys,glob,numpy as np; sys.path.insert(0,'scripts'); import layers as L,receipts
from PIL import Image
D=sys.argv[1]; ck=receipts.load(glob.glob('render/Blender_proof-*/01-*/receipt_clock.campath.xml')[0])[:,0]*64
off=np.round(ck[0]-111078)  # receipt time runs on the demo clock
for t in map(int,sys.argv[2:]):
    B=np.asarray(Image.open(f'{D}/fp-{t}.png').convert('RGBA')).astype(float)/255
    G=B[...,3]; best=[]
    for k in range(max(0,int((t-111078)*60/64)-3),min(243,int((t-111078)*60/64)+4)):
        v=L.one('viewModel',k); m=v[...,3]>.5; b=B[...,3]>.5; best.append(((m&b).sum()/max(1,(m|b).sum()),k,m.sum(),b.sum(),v))
    i,k,ma,ba,v=max(best,key=lambda x:x[0]); m=v[...,3]>.5; b=B[...,3]>.5; dt=(k*64/60+111078)-t
    im=np.zeros((1080,1920,3)); im[...,0]=m; im[...,1]=b; im[...,2]=m&b
    print(f'{t}: overlap {i:.3f} with CS2 frame {k} ({dt:+.1f} ticks); pixels CS2 {ma} Blender {ba}; all', ' '.join('%.3f'%x[0] for x in best))
    Image.fromarray((im*255).astype('uint8')).save(f'{D}/overlap-{t}.png')
    g=np.ones((1080,1920,3))*.35; c=L.over(g,v,True); d=B[...,:3]*B[...,3:]+g*(1-B[...,3:])
    Image.fromarray((np.clip(np.hstack([c,d])[400:],0,1)*255).astype('uint8')).resize((1920,340)).save(f'{D}/side-{t}.png')

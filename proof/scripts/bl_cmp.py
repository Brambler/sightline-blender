import sys,os,numpy as np,cv2; sys.path.insert(0,'scripts'); import exr
T=open('take.txt').read().strip(); tag=sys.argv[1] if len(sys.argv)>1 else 'cs2'
for f in [0,40,88,130,200,242]:
    a=np.load(f'bl/{tag}{f:05d}.npz'); 
    for o in (-1,0,1):
        if not 0<=f+o<243: continue
        D=exr.read(f'{T}/depth/{f+o:05}.exr')[1][:,0]; Z=a['z']/.0254
        m=(Z<8000)&(D<8000); e=abs(D-Z)[m]
        print(f'f{f} cs2{o:+d} ratio {np.median((D/Z)[m]):.5f} |dz| median {np.median(e):.3f}u within1% {np.mean(e/Z[m]<.01):.3f} cover {m.mean():.2f}')
    D=exr.read(f'{T}/depth/{f:05}.exr')[1][:,0]; bad=(abs(D-Z)/Z>.01); 
    if f in(0,88,200): cv2.imwrite(f'cmp/bl_{tag}{f}.jpg',cv2.resize(np.hstack([a['rgb'][...,::-1],np.repeat((bad*255).astype('u1')[...,None],3,2)]),None,fx=.5,fy=.5,interpolation=cv2.INTER_AREA))

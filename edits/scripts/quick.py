import sys,cv2,numpy as np; sys.path.insert(0,'scripts'); import zf
o,d=sys.argv[1:3]; ims=[]
for f in map(int,sys.argv[3].split(',')):
    a=zf.load(f'{d}/{f:05d}.z'); c=a[...,:3]+(1-a[...,3:4])*np.array([.02,.02,.05]); ims.append((zf.srgb(c)[...,::-1]*255).astype('u1'))
    ims[-1]=cv2.resize(ims[-1],(960,540),interpolation=cv2.INTER_AREA)
cv2.imwrite(o,np.vstack([np.hstack(ims[i:i+2]) for i in range(0,len(ims),2)]))

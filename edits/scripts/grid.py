import sys,cv2,numpy as np
o,d,n=sys.argv[1],sys.argv[2],int(sys.argv[4]); w=int(sys.argv[5]) if len(sys.argv)>5 else 960; crop=list(map(int,sys.argv[6].split(','))) if len(sys.argv)>6 else None; I=[]
for f in sys.argv[3].split(','):
    a=cv2.imread(f'{d}/{int(f):05d}.png'); 
    if crop: a=a[crop[1]:crop[1]+crop[3],crop[0]:crop[0]+crop[2]]
    a=cv2.resize(a,(w,w*a.shape[0]//a.shape[1]),interpolation=cv2.INTER_AREA); cv2.putText(a,f,(8,26),0,.8,(0,255,255),2); I.append(a)
I+=[I[-1]*0]*(-len(I)%n); cv2.imwrite(o,np.vstack([np.hstack(I[i:i+n]) for i in range(0,len(I),n)]),[1,90])

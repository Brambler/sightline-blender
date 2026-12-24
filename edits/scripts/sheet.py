import sys,numpy as np,cv2
from pathlib import Path
od,name,w,n,box,*F=sys.argv[1:];w,n=int(w),int(n);L=[]
for i in F or sorted(Path(od).glob('*.png')):
 a=cv2.imread(f'{od}/{int(i):05d}.png' if type(i)==str else str(i));
 if box!='-':x,y,u,v=map(int,box.split(','));a=a[y:v,x:u]
 L.append(cv2.resize(a,(w,round(w*a.shape[0]/a.shape[1])),interpolation=cv2.INTER_AREA))
while len(L)%n:L.append(np.zeros_like(L[0]))
cv2.imwrite(f'{name}.jpg',np.vstack([np.hstack(L[k:k+n]) for k in range(0,len(L),n)]),[cv2.IMWRITE_JPEG_QUALITY,94])

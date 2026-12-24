"""side.py's picture, cut to one part and enlarged. crop.py <in> <out> <x0> <y0> <x1> <y1> (shares of one frame)"""
import cv2,sys,numpy as np
i=cv2.imread(sys.argv[1]); x0,y0,x1,y1=map(float,sys.argv[3:]); R=[]
for r in range(i.shape[0]//540): R.append(np.hstack([cv2.resize(i[r*540+int(y0*540):r*540+int(y1*540),c*960+int(x0*960):c*960+int(x1*960)],None,fx=4,fy=4,interpolation=cv2.INTER_CUBIC) for c in(0,1)]))
cv2.imwrite(sys.argv[2],np.vstack(R))

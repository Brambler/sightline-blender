"""On which frame each shot's flame starts and ends in CS2's picture, against the shot list. <take> <shots json> <kind> <video offset> <x0,x1,y0,y1 around the muzzle, from the top>"""
import cv2,numpy as np,json,glob,sys,os
take,file,kind,off,box=sys.argv[1:6]; off=int(off); x0,x1,y0,y1=map(float,box.split(',')); v=cv2.VideoCapture(glob.glob(os.environ['SOURCEMVM']+f'/takes/capture-{take}/*/beauty/everything.mp4')[0]); A=[]
while True:
    ok,f=v.read()
    if not ok: break
    h,w=f.shape[:2]; q=f[int(y0*h):int(y1*h):2,int(x0*w):int(x1*w):2].astype(np.float32); A.append(int(((q[...,2]>200)&(q[...,2]-q[...,0]>45)&(q[...,1]>120)).sum()))
S=[s for s,k in json.load(open(file))['shots'] if k==kind]; print('shot: flame pixels in CS2 from one frame before to six after'); C={}
for s in S:
    r=[A[s+k+off] if 0<=s+k+off<len(A) else -1 for k in range(-1,7)]; t=max(r)*.25; first=next((k-1 for k,x in enumerate(r) if x>t and (k==0 or r[k-1]<=t)),None); C[first]=C.get(first,0)+1; print(s,r,'starts at',first)
print('starts, relative to the list:',C)

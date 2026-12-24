"""The AK flame's colour and size, CS2 against ours. <folder of vary.py pictures, crop [.45,.75,.25,.7]> [out.png]"""
import cv2,numpy as np,glob,sys,os
v=cv2.VideoCapture(glob.glob(os.environ['SOURCEMVM']+f'/takes/capture-nopredict/*/beauty/everything.mp4')[0]); D=sys.argv[1]; rows=[]; T={}
def st(a):   # the flame: bright and warm, left of the muzzle
    q=a[60:200,20:175].astype(np.float32); b,g,r=q[...,0],q[...,1],q[...,2]; m=(r>170)&(r-b>45); n=int(m.sum())
    if n<15: return None
    c=q[m]; core=c[c.sum(1)>=np.percentile(c.sum(1),75)]; return (n,*c.mean(0)[::-1],*core.mean(0)[::-1],100*float((c.min(1)>200).mean()))
for s in(83,96):
    A=[];B=[]
    for k in(0,1,2,3):
        v.set(1,s+k+32); c=v.read()[1]; h,w=c.shape[:2]; m=cv2.imread(f'{D}/{s+k:04d}-f.png')
        if m is None: continue
        c=cv2.resize(c[int(.30*h):int(.75*h),int(.45*w):int(.75*w)],(m.shape[1],m.shape[0]),interpolation=cv2.INTER_AREA); A.append(c); B.append(m)
        for n,i in(('CS2',c),('ours',m)):
            x=st(i); x and T.setdefault((n,k),[]).append(x)
    rows+= [np.hstack(A+B)]
for k in sorted(T,key=lambda t:(t[1],t[0])): x=np.mean(T[k],0); print(k,'pixels %4.0f | mean %3.0f %3.0f %3.0f | brightest quarter %3.0f %3.0f %3.0f | near white %2.0f%%'%tuple(x))
if len(sys.argv)>2: cv2.imwrite(sys.argv[2],np.vstack(rows))

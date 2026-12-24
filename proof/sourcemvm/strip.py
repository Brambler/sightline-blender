"""Every frame of a stretch side by side, cropped at the muzzle: <out.png> x0,x1,y0,y1 first last per_row [folder]. CS2's rows first (video frame f-SHIFT), ours under each."""
import cv2,numpy as np,glob,sys,os
out,c,a,b,n=sys.argv[1:6]; D=sys.argv[6:]; x0,x1,y0,y1=map(float,c.split(',')); a,b,n=int(a),int(b),int(n); v=cv2.VideoCapture(glob.glob(os.environ['SOURCEMVM']+'/takes/capture-'+os.environ.get('TAKE','mp9')+'/*/beauty/everything.mp4')[0]); sh=int(os.environ.get('SHIFT',1)); W=2000//n
shots={x[0] for x in __import__('json').load(open(os.environ.get('SHOTS','fx/shots-mp9.json')))['shots']}
def cell(I,f,cut=True):
    if I is None: I=np.zeros((90,160,3),np.uint8); cut=False
    h,w=I.shape[:2]; I=I[int(y0*h):int(y1*h),int(x0*w):int(x1*w)] if cut else I; I=cv2.resize(I,(W,int(W*(y1-y0)*9/((x1-x0)*16))),interpolation=cv2.INTER_AREA); cv2.putText(I,str(f)+('*' if f in shots else ''),(3,16),0,.5,(0,0,255),2); return I
def cs(f): v.set(1,f-sh); return v.read()[1]
R=[]
for s in range(a,b+1,n):
    F=[f for f in range(s,s+n)]; R.append(np.hstack([cell(cs(f),f) for f in F]))
    for d in D: R.append(np.hstack([cell(cv2.imread((glob.glob(f'{d}/{f:04d}*.png')+[''])[0]),f,os.environ.get('CUT')=='1') for f in F]))
cv2.imwrite(out,np.vstack(R)); print(out,R[0].shape,len(R))

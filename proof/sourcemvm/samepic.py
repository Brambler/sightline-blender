"""Two folders of the same frames, by numbers: <a> <b> [picture of the worst places]. A changed place is a 16x16 block whose average moved, so render noise doesn't count."""
import cv2,numpy as np,glob,os,sys
a,b=sys.argv[1:3]; worst=[]
for p in sorted(glob.glob(a+'/*.png')):
    n=os.path.basename(p); q=os.path.join(b,n)
    if not os.path.exists(q): print(n,'missing'); continue
    x,y=(cv2.imread(i).astype(np.float32) for i in(p,q)); d=np.abs(x-y).mean(2); B=np.abs(cv2.resize(x,(60,34),interpolation=cv2.INTER_AREA)-cv2.resize(y,(60,34),interpolation=cv2.INTER_AREA)).max(2); r,c=np.unravel_index(B.argmax(),B.shape)
    print(n,'mean %.3f'%d.mean(),'99.9%% %.0f'%np.percentile(d,99.9),'| blocks changed by over 3 of 255:',int((B>3).sum()),'of',B.size,'| worst block %.1f at'%B.max(),(int(c*16),int(r*16))); worst.append((B.max(),x,y,int(c*16),int(r*16),n))
if len(sys.argv)>3:
    R=[]
    for _,x,y,c,r,n in sorted(worst,key=lambda w:-w[0])[:3]: c,r=min(max(c-120,0),720),min(max(r-60,0),420); R.append(np.hstack([x[r:r+120,c:c+240],y[r:r+120,c:c+240]]))
    cv2.imwrite(sys.argv[3],cv2.resize(np.vstack(R).astype(np.uint8),None,fx=3,fy=3,interpolation=cv2.INTER_CUBIC))

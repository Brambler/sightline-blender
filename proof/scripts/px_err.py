"""Picture shift between Blender's depth and CS2's depth, in pixels: least squares on inverse depth (whole frame and 6x4 tiles). Sensitivity check: 1 px and CS2 one frame later."""
import sys,os,numpy as np,cv2; sys.path.insert(0,'scripts'); import exr
T=open('take.txt').read().strip(); tag=sys.argv[1] if len(sys.argv)>1 else 'cs2'
G=lambda Z:cv2.GaussianBlur(np.log(np.clip(Z,5,8000)).astype('f4'),(0,0),1.5)
def shift(A,B,ok):
    # solve B(x)=A(x-d), iterated
    d=np.zeros(2); h,w=A.shape; yy,xx=np.mgrid[:h,:w].astype('f4')
    for _ in range(12):
        W=cv2.remap(A,xx-d[0].astype('f4'),yy-d[1].astype('f4'),cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
        gx=cv2.Sobel(W,cv2.CV_32F,1,0,scale=1/8); gy=cv2.Sobel(W,cv2.CV_32F,0,1,scale=1/8); r=W-B; m=ok&(abs(r)<.35)
        g=np.hypot(gx,gy); m&=g>.004
        if m.sum()<400: return np.array([np.nan]*2)
        J=np.stack([gx[m],gy[m]],1); w_=1/(1+(r[m]/.05)**2); H=(J*w_[:,None]).T@J
        if np.linalg.cond(H)>60: return np.array([np.nan]*2)
        s=np.linalg.solve(H,(J*w_[:,None]).T@r[m]); d+=s
        if abs(s).max()<1e-3: break
    return d
if __name__=='__main__':
    for f in [0,40,88,130,200,242]:
        Z=np.load(f'bl/{tag}{f:05d}.npz')['z']/.0254; r=[]
        for o in (0,1):
            if f+o>242: continue
            D=exr.read(f'{T}/depth/{f+o:05}.exr')[1][:,0]; ok=cv2.erode(((Z<8000)&(D<8000)).astype('u1'),np.ones((7,7)))>0; A,B=G(Z),G(D)
            d=shift(A,B,ok); r.append(np.hypot(*d))
            if o==0:
                t=[np.hypot(*shift(A[y:y+270,x:x+320],B[y:y+270,x:x+320],ok[y:y+270,x:x+320])) for y in range(0,1080,270) for x in range(0,1920,320)]; t=np.array(t); t=t[np.isfinite(t)]
        A1=cv2.warpAffine(A,np.float32([[1,0,1],[0,1,0]]),(1920,1080),borderMode=cv2.BORDER_REPLICATE); c=np.hypot(*(shift(A1,G(exr.read(f'{T}/depth/{f:05}.exr')[1][:,0]),ok)))
        print(f'f{f}: whole frame {r[0]:.3f} px; tiles n={len(t)} median {np.median(t):.3f} worst {t.max():.3f}; check: Blender moved 1px reads {c:.3f}; CS2 next frame reads',f'{r[1]:.2f}' if len(r)>1 else '-')

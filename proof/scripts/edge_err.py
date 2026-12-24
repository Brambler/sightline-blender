"""Edge displacement (px) between a rendered depth map's geometry edges and a CS2 frame.
At each strong geometry edge, sample the frame's gradient along the edge normal within +-R px and take the peak."""
import numpy as np,cv2
def edges(Z,N):
    lz=np.log(np.minimum(Z,2e4)).astype(np.float32); 
    gx=cv2.Sobel(lz,cv2.CV_32F,1,0,ksize=3)/8; gy=cv2.Sobel(lz,cv2.CV_32F,0,1,ksize=3)/8
    nx=np.zeros_like(gx); ny=np.zeros_like(gy)
    # dominant normal-map channel gradient
    G=[(cv2.Sobel(N[...,k].astype(np.float32),cv2.CV_32F,1,0,ksize=3)/8,cv2.Sobel(N[...,k].astype(np.float32),cv2.CV_32F,0,1,ksize=3)/8) for k in range(3)]
    m=np.stack([np.hypot(a,b) for a,b in G]); k=m.argmax(0); yy,xx=np.indices(k.shape)
    ngx=np.stack([a for a,_ in G])[k,yy,xx]; ngy=np.stack([b for _,b in G])[k,yy,xx]; nm=m.max(0)
    dm=np.hypot(gx,gy)
    use_d=dm>.06; use=(use_d|(nm>.2))
    X=np.where(use_d,gx,ngx); Y=np.where(use_d,gy,ngy); L=np.hypot(X,Y)+1e-9; X/=L; Y/=L
    mag=np.where(use_d,dm*4,nm)
    # non-max suppression along the normal
    a=cv2.remap(mag.astype(np.float32),(xx+X).astype(np.float32),(yy+Y).astype(np.float32),1); b=cv2.remap(mag.astype(np.float32),(xx-X).astype(np.float32),(yy-Y).astype(np.float32),1)
    use&=(mag>=a)&(mag>b); use[:4]=use[-4:]=0; use[:,:4]=use[:,-4:]=0
    return use,X,Y
def measure(Z,N,img,mask=None,R=6,step=.25,seed=0,maxn=60000):
    use,X,Y=edges(Z,N)
    # drop cluttered places (foliage, grilles): too many edges nearby to say which is which
    use&=cv2.blur(use.astype(np.float32),(15,15))<.13
    if mask is not None: use&=mask
    g=cv2.GaussianBlur(cv2.cvtColor(img,cv2.COLOR_BGR2GRAY).astype(np.float32),(0,0),.8)
    y,x=np.nonzero(use); r=np.random.default_rng(seed); s=r.permutation(len(x))[:maxn]; x=x[s];y=y[s]; nx,ny=X[y,x],Y[y,x]
    d=np.arange(-R-1,R+1+step,step,dtype=np.float32)
    S=cv2.remap(g,(x[:,None]+nx[:,None]*d).astype(np.float32),(y[:,None]+ny[:,None]*d).astype(np.float32),cv2.INTER_LINEAR)
    D=abs(S[:,4:]-S[:,:-4]); dd=(d[4:]+d[:-4])/2
    k=D.argmax(1); pk=D.max(1); ok=(pk>14)&(k>0)&(k<len(dd)-1)
    return dd[k][ok],nx[ok],ny[ok],ok.mean() if len(ok) else 0
def shift(e,nx,ny,tol=3):
    m=abs(e)<tol; A=np.stack([nx[m],ny[m]],1)
    for _ in range(5):
        t=np.linalg.lstsq(A,e[m],rcond=None)[0]; res=abs(e[m]-A@t); w=1/np.maximum(res,.25); t=np.linalg.lstsq(A*w[:,None],e[m]*w,rcond=None)[0]
    return t

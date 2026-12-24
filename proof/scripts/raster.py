import numpy as np, numba as nb
def cam(v,W,H):
    """view row (t,x,y,z,fov,rx,ry,rz) -> eye, 3x3 rows (right, down, forward), focal px. FOV is horizontal at 4:3 (Hor+)."""
    r,p,y=np.radians(v[5:8]); cp,sp,cy,sy=np.cos(p),np.sin(p),np.cos(y),np.sin(y)
    f=np.array([cp*cy,cp*sy,-sp]); rt=np.array([sy,-cy,0.]); up=np.cross(rt,f)
    R=np.cos(r)*rt+(-np.sin(r))*up if r else rt; U=np.cross(R,f)
    foc=(H/2)/(np.tan(np.radians(v[4])/2)*0.75)
    return v[1:4],np.stack([R,-U,f]),foc
@nb.njit(cache=True,fastmath=False)
def raster(T,ids,eye,Rm,foc,W,H,near,Z,I):
    for t in range(T.shape[0]):
        c=np.zeros((3,3))
        for a in range(3):
            for b in range(3):
                c[a,b]=Rm[b,0]*(T[t,a,0]-eye[0])+Rm[b,1]*(T[t,a,1]-eye[1])+Rm[b,2]*(T[t,a,2]-eye[2])
        if c[0,2]<near and c[1,2]<near and c[2,2]<near: continue
        out=np.zeros((4,3)); n=0
        for a in range(3):
            p=c[a]; q=c[(a+1)%3]
            if p[2]>=near: out[n]=p; n+=1
            if (p[2]>=near)!=(q[2]>=near):
                k=(near-p[2])/(q[2]-p[2]); out[n]=p+k*(q-p); n+=1
        for f in range(1,n-1):
            A=out[0];B=out[f];C=out[f+1]
            x0=W/2+foc*A[0]/A[2];y0=H/2+foc*A[1]/A[2];x1=W/2+foc*B[0]/B[2];y1=H/2+foc*B[1]/B[2];x2=W/2+foc*C[0]/C[2];y2=H/2+foc*C[1]/C[2]
            ar=(x1-x0)*(y2-y0)-(x2-x0)*(y1-y0)
            if abs(ar)<1e-9: continue
            xa=max(0,int(np.floor(min(x0,x1,x2)-.5)));xb=min(W-1,int(np.ceil(max(x0,x1,x2)-.5)))
            ya=max(0,int(np.floor(min(y0,y1,y2)-.5)));yb=min(H-1,int(np.ceil(max(y0,y1,y2)-.5)))
            for y in range(ya,yb+1):
                for x in range(xa,xb+1):
                    px=x+.5;py=y+.5
                    w0=((x1-px)*(y2-py)-(x2-px)*(y1-py))/ar; w1=((x2-px)*(y0-py)-(x0-px)*(y2-py))/ar; w2=1-w0-w1
                    if w0<0 or w1<0 or w2<0: continue
                    z=1/(w0/A[2]+w1/B[2]+w2/C[2])
                    if z<Z[y,x]: Z[y,x]=z; I[y,x]=ids[t]
def render(T,ids,view,W=1920,H=1080,near=6.5):
    e,R,f=cam(view,W,H); Z=np.full((H,W),1e9); I=np.full((H,W),-1,np.int64)
    raster(T,ids,np.asarray(e),R,f,W,H,near,Z,I); return Z,I
def normals(Z,view):
    H,W=Z.shape; e,R,f=cam(view,W,H); x=(np.arange(W)+.5-W/2)/f; y=(np.arange(H)+.5-H/2)/f
    P=np.stack([x[None]*Z,y[:,None]*Z,Z],-1); n=np.cross(np.gradient(P,axis=1),np.gradient(P,axis=0)); return n/(np.linalg.norm(n,axis=-1,keepdims=True)+1e-9)

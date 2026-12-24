"""how much of the second victim bricks leave uncovered, per frame"""
import sys; sys.path.insert(0,'scripts'); import raster,json,numpy as np
CAM=json.load(open('camera.json'))['frames']; V=json.load(open('vic2.json')); d=np.load('poses.npz'); P,K,S=d['P'],d['k'],d['s']; W,H=1920,1080
def cam(f): c=CAM[f]; return raster.cam(np.array([0,*c['pos'],c['fov'],c['roll'],c['pitch'],c['yaw']],float),W,H)
def pts(f,b): e,R,fo=cam(f); x,y,w,h=b; g=np.array([((x+w*(i+.5)/6-W/2)/fo,(y+h*(j+.5)/6-H/2)/fo,1) for i in range(6) for j in range(6)])@R; return e+g*((-1690-e[1])/g[:,1])[:,None]
rest=pts(405,V['405'])
for f in (376,378,380,382,384,386,388,391,394,397,400,405,410,420,430,450,470,489):
    q=rest if f>405 else pts(f,V[str(f)]) if str(f) in V else pts(f,V[str(min((int(k) for k in V if int(k)<=405),key=lambda k:abs(k-f)))]); e=cam(f)[0]
    hit=np.zeros(len(q),bool); tob=lambda p:np.stack([p[...,1],-p[...,0],p[...,2]],-1)*.0254; A,B=tob(e),tob(q); j=min(f+1-367,len(P)-1)
    for i in range(P.shape[1]):
        M=np.linalg.inv(P[j,i]); o=M[:3,:3]@A+M[:3,3]; b=B@M[:3,:3].T+M[:3,3]; n=max(K[i],1); h=np.array([8.,n*4.,5.5])*.0254; v=b-o; v=np.where(abs(v)<1e-9,1e-9,v); t0=(-h-o)/v; t1=(h-o)/v; lo=np.minimum(t0,t1).max(1); hi=np.maximum(t0,t1).min(1); hit|=(lo<hi)&(hi>0)&(lo<1)
    print(f,'clear %.0f%%'%(100*(~hit).mean()))
if len(sys.argv)>1:
    for f in (391,405,450):
        q=rest if f>405 else pts(f,V.get(str(f),V['405'])); e=cam(f)[0]; A,B=tob(e),tob(q); j=f+1-367; L=[]
        print(f,'targets x %.0f..%.0f z %.0f..%.0f'%(q[:,0].min(),q[:,0].max(),q[:,2].min(),q[:,2].max()))
        for i in range(P.shape[1]):
            M=np.linalg.inv(P[j,i]); o=M[:3,:3]@A+M[:3,3]; b=B@M[:3,:3].T+M[:3,3]; n=max(K[i],1); h=np.array([8.,n*4.,5.5])*.0254*(1 if K[i] else S[i][0]); v=b-o; v=np.where(abs(v)<1e-9,1e-9,v); t0=(-h-o)/v; t1=(h-o)/v; lo=np.minimum(t0,t1).max(1); hi=np.maximum(t0,t1).min(1); c=((lo<hi)&(hi>0)&(lo<1)).mean()
            if c>.03: w=lambda m:(m[1,3]/.0254*1,)[0]; m0=P[0,i]; m1=P[j,i]; L.append((round(c,2),int(K[i]),'from x%.0f z%.0f'%(-0+(-m0[1,3]*-1)/.0254 if 0 else -m0[1,3]/.0254*-1 if 0 else (-m0[1,3]/.0254)*0+m0[0,3]/.0254*0+0,m0[2,3]/.0254),'src0',[round(float(v)) for v in(-m0[1,3]/.0254,m0[0,3]/.0254,m0[2,3]/.0254)],'now',[round(float(v)) for v in(-m1[1,3]/.0254,m1[0,3]/.0254,m1[2,3]/.0254)]))
        for l in sorted(L,key=lambda l:-l[0])[:14]: print('  ',l[0],l[1],l[4],l[6])

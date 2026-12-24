import sys,os,json,numpy as np,cv2,time,glob
sys.path.insert(0,os.path.dirname(__file__))
import glbmap,raster,receipts
mp,shot,out=sys.argv[1:4]; fr=[int(x) for x in sys.argv[4].split(',')]
os.makedirs(out,exist_ok=True)
v=receipts.load(shot+'/receipt_view.campath.xml')
t0=time.time(); g=glbmap.Glb(mp); T=[];ids=[];names=[]
for n,k,i,t in g.tris(): T.append(t); ids.append(np.full(len(t),len(names))); names.append(n)
T=np.concatenate(T); ids=np.concatenate(ids); print('tris',len(T),'prims',len(names),round(time.time()-t0,1),'s')
cap=cv2.VideoCapture(glob.glob(shot+'/take/*/video.mp4')[0])
for f in fr:
    cap.set(cv2.CAP_PROP_POS_FRAMES,f); ok,img=cap.read()
    Z,I=raster.render(T,ids,v[f]); N=raster.normals(Z,v[f]); sh=(0.35+0.65*np.clip(-(N@np.array([.4,-.6,-.7])) if 0 else abs(N@np.array([.36,.56,.74])),0,1))
    clay=(np.where(Z<1e8,sh,1)*255).astype(np.uint8)
    lz=np.log(np.minimum(Z,2e4)); e=(np.hypot(cv2.Sobel(lz,6,1,0),cv2.Sobel(lz,6,0,1))>.25)|(np.linalg.norm(np.gradient(N,axis=0),axis=-1)+np.linalg.norm(np.gradient(N,axis=1),axis=-1)>.35)
    o=img.copy(); o[e]=(0,255,0); cv2.imwrite(f'{out}/ov_{f:05}.jpg',o); cv2.imwrite(f'{out}/clay_{f:05}.jpg',clay); np.savez_compressed(f'{out}/z_{f:05}.npz',Z=Z.astype(np.float32)); cv2.imwrite(f'{out}/cs_{f:05}.png',img)
    print(f,'ok')

import sys,os,glob,numpy as np,cv2
sys.path.insert(0,os.path.dirname(__file__))
import glbmap,raster,receipts,edge_err
mp,shot=sys.argv[1:3]; fr=[int(x) for x in sys.argv[3].split(',')]; offs=[int(x) for x in sys.argv[4].split(',')]
v=receipts.load(shot+'/receipt_view.campath.xml'); g=glbmap.Glb(mp); T=[];ids=[]
for q,(n,k,i,t) in enumerate(g.tris()): T.append(t); ids.append(np.full(len(t),q))
T=np.concatenate(T);ids=np.concatenate(ids); cap=cv2.VideoCapture(glob.glob(shot+'/take/*/video.mp4')[0])
gun=np.ones((1080,1920),bool); gun[600:,1100:]=0; gun[:180,1500:]=0
for f in fr:
    cap.set(cv2.CAP_PROP_POS_FRAMES,f); ok,img=cap.read()
    dy=(v[f+1,7]-v[f-1,7])/2
    for o in offs:
        Z,I=raster.render(T,ids,v[f+o]); N=raster.normals(Z,v[f+o]); e,nx,ny,h=edge_err.measure(Z,N,img,gun); t=edge_err.shift(e,nx,ny)
        print(f'frame {f} row{o:+d} yaw/frame {dy:+.2f} n={len(e)} hit={h:.2f} median|e|={np.median(abs(e)):.2f} p75={np.percentile(abs(e),75):.2f} within1px={np.mean(abs(e)<=1):.2f} shift=({t[0]:+.2f},{t[1]:+.2f})')

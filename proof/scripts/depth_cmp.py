import os,sys,glob,json,numpy as np,cv2; sys.path.insert(0,'scripts')
import raster,receipts,timeline,exr
T=open('take.txt').read().strip(); shot=os.path.dirname(os.path.dirname(T))
v=receipts.load(shot+'/receipt_view.campath.xml')
tl=[timeline.load(c) for c in glob.glob('cache/*.sltimeline')]; tl=[x for x in tl if x['map']=='de_nuke'][0]; tk,s=timeline.track(tl,5)
q=v[:,0]*64-2
d=v.copy(); 
for k in range(3): d[:,1+k]=np.interp(q,tk,s['pos'][:,k])
d[:,3]+=np.interp(q,tk,s['eye']); d[:,6]=np.interp(q,tk,s['pitch']); d[:,7]=np.interp(q,tk,np.degrees(np.unwrap(np.radians(s['yaw'].astype(float))))); d[:,7]=(d[:,7]+180)%360-180
np.save('cmp/demo_view.npy',d)
pe=np.linalg.norm(d[:,1:4]-v[:,1:4],axis=1); ang=np.hypot(d[:,6]-v[:,6],(d[:,7]-v[:,7]+180)%360-180)
print(f'demo-only camera (2 tick lag): pos mean {pe.mean():.4f} max {pe.max():.4f} u; angle mean {ang.mean():.3f} max {ang.max():.3f} deg; frames within 0.05deg {np.mean(ang<.05):.2f}')
if __name__=='__main__':
    X=np.load('cmp/tris.npy'); ids=np.zeros(len(X),int)
    for f in [0,40,88,130,200,242]:
        D=exr.read(f'{T}/depth/{f:05}.exr')[1][:,0]
        for name,V in (('CS2 log',v),('demo only',d)):
            for o in ((-1,0,1) if name=='CS2 log' else (0,)):
                if not 0<=f+o<len(v): continue
                Z,_=raster.render(X,ids,V[f+o]); m=(Z<8000)&(D<8000); e=abs(D-Z)[m]
                print(f'f{f}{o:+d} {name:9} ratio {np.median((D/Z)[m]):.5f} |dz| median {np.median(e):.3f} p90 {np.percentile(e,90):.2f}u within1% {np.mean(e/Z[m]<.01):.3f} cover {m.mean():.2f}')

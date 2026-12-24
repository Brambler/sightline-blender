"""Enemy timing: regress the player-layer's sideways offset and depth offset on the enemy's own velocity; the slope is the lag in ticks."""
import sys,glob,os,subprocess,numpy as np,cv2; sys.path.insert(0,'scripts'); import timeline,receipts,raster,exr
from concurrent.futures import ProcessPoolExecutor,ThreadPoolExecutor
T=open('take.txt').read().strip()
def dep(f): return exr.read(f'{T}/depth/{f:05}.exr')[1][::2,0,::2].astype('f2' if False else 'f4')
def masks(a):
    p=subprocess.run(['ffmpeg','-v','error','-threads','3','-ss',f'{a/60:.6f}','-i',T+'/players/video.mov','-an','-vf','alphaextract,scale=960:540:flags=area,format=gray','-fps_mode','passthrough','-frames:v',str(min(61,243-a)),'-f','rawvideo','-'],capture_output=True).stdout
    return np.frombuffer(p,'u1').reshape(-1,540,960)
if __name__=='__main__':
    if not os.path.exists('cmp/pl.npz'):
        with ThreadPoolExecutor(4) as x: M=np.concatenate(list(x.map(masks,range(0,243,61))))
        with ProcessPoolExecutor(6) as x: D=np.stack(list(x.map(dep,range(243),chunksize=8)))
        np.savez('cmp/pl.npz',M=M,D=D)
    z=np.load('cmp/pl.npz'); M,D=z['M'],z['D']; print(M.shape,D.shape)
    d=os.path.dirname(os.path.dirname(T)); v=receipts.load(d+'/receipt_view.campath.xml'); c=receipts.load(d+'/receipt_clock.campath.xml'); q=c[:,0]*64
    t=[timeline.load(x) for x in glob.glob('cache/*.sltimeline')]; t=[x for x in t if x and x['map']=='de_nuke'][0]
    for p in range(len(t['ids'])):
        if p==5: continue
        k,s=timeline.track(t,p); P=lambda tk:np.stack([np.interp(tk,k,s['pos'][:,j]) for j in range(3)],1)
        X=P(q-2); V=(P(q-1)-P(q-3))/2; al=s['alive'][np.clip(np.searchsorted(k,q+5),0,len(k)-1)]>0; R=[]
        for f in range(243):
            if not al[f]: continue
            e,B,foc=raster.cam(v[f],960,540); a=B@(X[f]+[0,0,45]-e); w=B@V[f]
            if a[2]<30: continue
            x,y=480+foc*a[0]/a[2],270+foc*a[1]/a[2]; r=foc*28/a[2]; h=foc*18/a[2]
            if not(r<x<960-r and h<y<540-h): continue
            y0,y1,x0,x1=int(y-h),int(y+h),int(x-r),int(x+r); m=(M[f,y0:y1,x0:x1]>127)&(abs(D[f,y0:y1,x0:x1]-a[2])<45)
            if m.sum()<40 or m[:,0].mean()>.3 or m[:,-1].mean()>.3: continue
            yy,xx=np.nonzero(m); cx=x0+(xx.min()+xx.max()+1)/2; R.append((f,(cx-x)*a[2]/foc,w[0],np.median(D[f,y0:y1,x0:x1][m])-a[2],w[2]))
        if len(R)<20: continue
        R=np.array(R)
        for n,(i,j) in (('sideways',(1,2)),('depth',(3,4))):
            if np.ptp(R[:,j])<.4: print('player',p,n,'too little movement'); continue
            w=np.ones(len(R)); A=np.column_stack([R[:,j],np.ones(len(R))])
            for _ in range(20): b=np.linalg.lstsq(A*w[:,None]**.5,R[:,i]*w**.5,rcond=None)[0]; g=abs(R[:,i]-A@b); w=1/(1+(g/2)**2)
            print(f'player {p} {n}: frames {int(R[0,0])}-{int(R[-1,0])} n={len(R)} speed {R[:,j].min():+.2f}..{R[:,j].max():+.2f} u/tick -> enemy at {b[0]-2:+.2f} ticks (scatter {np.median(g):.2f}u, corr {np.corrcoef(R[:,i],R[:,j])[0,1]:.2f})')

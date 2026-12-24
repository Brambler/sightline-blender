import sys,glob,os,numpy as np; sys.path.insert(0,'scripts'); import timeline,receipts
T=open('take.txt').read().strip(); sh=os.path.dirname(os.path.dirname(T)); v=receipts.load(sh+'/receipt_view.campath.xml')
tl=[timeline.load(x) for x in glob.glob('cache/*.sltimeline')]; tl=[x for x in tl if x['map']=='de_nuke'][0]; tk,s=timeline.track(tl,5)
yaw=np.degrees(np.unwrap(np.radians(s['yaw'].astype(float))))
def demo(lag):
    q=v[:,0]*64+lag; d=v.copy()
    for k in range(3): d[:,1+k]=np.interp(q,tk,s['pos'][:,k])
    d[:,3]+=np.interp(q,tk,s['eye']); d[:,6]=np.interp(q,tk,s['pitch']); d[:,7]=(np.interp(q,tk,yaw)+180)%360-180; return d
def err(d):
    dy=(d[:,7]-v[:,7]+180)%360-180; dp=d[:,6]-v[:,6]; return np.linalg.norm(d[:,1:4]-v[:,1:4],axis=1),dy,dp
if __name__=='__main__':
    L=np.arange(3,6,.01); b=L[np.argmin([err(demo(l))[0].mean() for l in L])]; p,dy,dp=err(demo(b)); a=np.hypot(dy,dp)
    print('best lag %.2f'%b,'pos mean %.3f max %.3f u'%(p.mean(),p.max()),'yaw mean %.3f max %.3f'%(abs(dy).mean(),abs(dy).max()),'pitch mean %.3f max %.3f'%(abs(dp).mean(),abs(dp).max()))
    np.save('cmp/demo_view.npy',demo(b))
    foc=960/np.tan(np.radians(106.260205/2)); print('worst angle in px at centre %.1f, median %.2f'%(np.tan(np.radians(a.max()))*foc,np.tan(np.radians(np.median(a)))*foc))
    for f in range(0,243,12): print(f,'pos %.3f yaw %+.3f pitch %+.3f'%(p[f],dy[f],dp[f]))
    fr=tl['frames']['tick']; g=np.diff(fr); w=np.nonzero(g!=1)[0]; print('ticks',fr[0],fr[-1],'gaps',[(int(fr[i]),int(g[i])) for i in w[:12]],len(w))

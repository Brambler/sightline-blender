import sys,glob,os,json,numpy as np; sys.path.insert(0,'scripts'); import timeline,receipts
def P(t,pl):
    tk,s=timeline.track(t,pl); X=np.column_stack([s['pos'].astype(float),s['pitch'],np.degrees(np.unwrap(np.radians(s['yaw'].astype(float))))]); X[:,2]+=s['eye']; return tk,X
for name,f in(('nuke',glob.glob('cache/*.sltimeline')),('cache',['tl/'+os.path.basename(x) for x in glob.glob('tl/0b*')]),('dust2',glob.glob('tl/29*'))):
  for x in f:
    t=timeline.load(x)
    if not t: continue
    fr=t['frames']['tick']; g=np.diff(fr); w=np.nonzero(g!=1)[0]
    print(name,t['map'],'frames',len(fr),'range',fr[0],fr[-1],'missing total',int((g-1).sum()),'n gaps',len(w)); print('   ',[(int(fr[i]),int(g[i])) for i in w[:25]])
    print('    missing before 2961,6001,12668,111078:',[int((g-1)[fr[1:]<=k].sum()) for k in(2961,6001,12668,111078)])
d=os.path.dirname(glob.glob('render/**/receipt_view.campath.xml',recursive=True)[0]); v=receipts.load(d+'/receipt_view.campath.xml'); c=receipts.load(d+'/receipt_clock.campath.xml')
print('cur-demo spread',np.ptp(c[:,3]-c[:,0]))
t=[timeline.load(x) for x in glob.glob('cache/*.sltimeline')]; t=[x for x in t if x and x['map']=='de_nuke'][0]; tk,X=P(t,5); q=c[:,0]*64
m=(tk>=111075)&(tk<=111350); print('duplicate/still position samples in clip:',int((np.linalg.norm(np.diff(X[m][:,:3],axis=0),axis=1)==0).sum()),'of',m.sum())
sp=np.r_[0,np.linalg.norm(np.diff(v[:,1:4],axis=0),axis=1)]
for a in range(0,243,20):
    k=slice(a,a+20); L=np.arange(-12,14,.02)
    E=[np.linalg.norm(np.stack([np.interp(q[k]+l,tk,X[:,j]) for j in range(3)],1)-v[k,1:4],axis=1).mean() for l in L]; Y=[np.abs((np.interp(q[k]+l,tk,X[:,4])-v[k,7]+180)%360-180).mean() for l in L]
    print(f'frames {a:3d}+ moved {sp[k].sum():5.1f}u pos lag {L[np.argmin(E)]:+.2f} err {min(E):.3f} | yaw lag {L[np.argmin(Y)]:+.2f} err {min(Y):.3f}')

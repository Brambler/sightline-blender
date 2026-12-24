import sys,glob,os,json,numpy as np
sys.path.insert(0,os.path.dirname(__file__))
import timeline,receipts
C=sys.argv[1]
tls=[]
for f in glob.glob(C+'/*.sltimeline'):
    try: t=timeline.load(f)
    except Exception as e: print(os.path.basename(f),'ERR',e); continue
    if t: tls.append((os.path.basename(f),t)); print(os.path.basename(f),t['map'],t['hz'],t['patch'],len(t['ids']))
    else: print(os.path.basename(f),'other version')
for shot in sys.argv[2:]:
    job=json.load(open(shot+'/job.json',encoding='utf8')); sid=job['pov']['player']; st=job['pov']['start']
    v=receipts.load(shot+'/receipt_view.campath.xml'); c=receipts.load(shot+'/receipt_clock.campath.xml')
    print('\nSHOT',os.path.basename(shot)[:10],'frames',len(v),'ticks',c[0,2],c[-1,2],'tick step',np.diff(c[:,2])[:6])
    for n,t in tls:
        if sid not in t['ids']: continue
        tk,s=timeline.track(t,t['ids'].index(sid))
        # tick from demo time (x) is continuous; y is whole
        for lag in np.arange(-3,3.01,0.25):
            q=(v[:,0]*t['hz'])+lag
            eye=np.stack([np.interp(q,tk,s['pos'][:,k]) for k in range(3)],1); eye[:,2]+=np.interp(q,tk,s['eye'])
            d=np.linalg.norm(eye-v[:,1:4],axis=1)
            yaw=np.interp(q,tk,np.degrees(np.unwrap(np.radians(s['yaw'].astype(float))))); dy=(yaw-v[:,7]+180)%360-180
            dp=np.interp(q,tk,s['pitch'])-v[:,6]
            if lag==-3: print(n,t['map'],'| lag, pos mean/max u, yaw mean/max, pitch mean/max')
            print(f'{lag:+.2f}  {d.mean():8.3f} {d.max():8.3f} | {abs(dy).mean():.3f} {abs(dy).max():.3f} | {abs(dp).mean():.3f} {abs(dp).max():.3f}')

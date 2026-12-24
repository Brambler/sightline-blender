import sys,numpy as np
for p in sys.argv[1:]:
    a=np.loadtxt(p,delimiter=',',skiprows=1,dtype=np.int64); m=(a[:,0]!=13)&(a[:,2]>0); b=a[m]; d=b[:,2]-b[:,1]
    print(p,len(a),'normal',m.sum(),'demo ticks',b[0,1],b[-1,1],'| net-demo first',d[0],'last',d[-1],'min',d.min(),'max',d.max()); w=np.nonzero(np.diff(d))[0]
    print('  changes',len(w),[(int(b[i+1,1]),int(d[i+1]-d[i])) for i in w[:40]])
    e=a[(a[:,3]>0)&(a[:,0]!=13)]; u,c=np.unique(e[:,3]-e[:,2],return_counts=True); print('  server_tick-net',list(zip(u.tolist(),c.tolist()))[:8])
    for t in(2961,6001,12668,111078): i=np.searchsorted(b[:,1],t); print('  at',t,'net-demo',d[min(i,len(d)-1)])

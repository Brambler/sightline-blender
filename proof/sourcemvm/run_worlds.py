"""Render world layers: one render, a second when memory allows, restarted after a memory stop. Succeeds only when every frame opens.
run_worlds.py <blend>:<out>:<first>:<last> ..."""
import os,sys,time,subprocess,psutil,cv2,re
BASH=r'C:\Program Files\Git\bin\bash.exe'
def ok(D,f):
    p=f'smvm/bl/{D}/{f:04d}.png'; return os.path.exists(p) and cv2.imread(p) is not None
def todo(b,D,a,z): return [f for f in range(a,z+1) if not ok(D,f)]
free=lambda: psutil.virtual_memory().available/2**30
R=[(b,d,int(x),int(y)) for b,d,x,y in (a.split(':') for a in sys.argv[1:])]; P={}; began=0; t0=time.time()
while time.time()-t0<10000:
    left=[r for r in R if todo(*r)]
    for r in [r for r in P if P[r].poll() is not None]: print('ended',r,'left',len(todo(*r)),flush=True); del P[r]
    if not left and not P: break
    for r in left:
        if r in P or time.time()-began<60: continue
        if free()>(13 if not P else 14.5):   # an outdoor render grows to 9 GiB and the guard needs 3
            x=todo(*r); 
            for f in x:
                p=f'smvm/bl/{r[1]}/{f:04d}.png'
                if os.path.exists(p): os.remove(p)   # my own half-written frame
            print(time.strftime('%H:%M'),'start',r,x[0],'left',len(x),'free %.1f'%free(),flush=True)
            P[r]=subprocess.Popen([BASH,'smvm/world.sh',r[0],r[1],'32','50',str(x[0]),str(r[3]),'11','3600']); began=time.time()
    time.sleep(10)
m=[(r[1],f) for r in R for f in todo(*r)]; print('FINISHED' if not m else 'INCOMPLETE',m[:10]); sys.exit(bool(m))

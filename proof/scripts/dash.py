"""Run a render and show it on the owner's dashboard. dash.py <id> <title> <log> <total> <folder of pictures or -> -- cmd...
Counts RENDERED lines in the log; posts about every 10 s, and the last picture at the end. A failed post never stops the render."""
import sys,subprocess,time,json,os,glob,tempfile
i=sys.argv.index('--'); key,title,log,total,pics=sys.argv[1:6]; total=int(total); J=os.path.join(tempfile.gettempdir(),f'dash-{os.getpid()}.json'); C=os.path.expanduser('~/.config/mission-control/collector.mjs'); t0=time.time()
def send(kind,f,*x):
    try: subprocess.run(['node',C,'post',kind,f,*x],timeout=20,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    except Exception: pass
def state(s,n):
    json.dump(dict(id=key,title=title,state=s,done=n,total=total,heavy=True),open(J,'w')); send('render',J)
def done():
    try: return 0 if os.path.getmtime(log)<t0 else open(log,encoding='utf8',errors='replace').read().count('RENDERED ')
    except OSError: return 0
p=subprocess.Popen(sys.argv[i+1:]); last=(None,-1); n=0
while p.poll() is None:
    n=done(); now=('rendering' if os.path.exists(log) and os.path.getmtime(log)>=t0 else 'queued',n)
    if now!=last: state(*now); last=now
    for _ in range(10):
        if p.poll() is not None: break
        time.sleep(1)
n=done(); state('done' if p.returncode==0 else 'failed',n)
try: os.remove(J)
except OSError: pass
sys.exit(p.returncode)

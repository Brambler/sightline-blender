"""Run Blender (or any command) and stop only OUR processes above a memory cap. watch.py <cap GiB> <min free GiB> <timeout s> -- cmd...
Ours = the command's tree plus any blender.exe whose command line holds this scratch folder's name (the Store launcher detaches it)."""
import os,sys,subprocess,time,psutil
cap,free,to=map(float,sys.argv[1:4]); cmd=sys.argv[5:]; TAG=os.path.basename(os.getcwd()); t0=time.time()
p=subprocess.Popen(cmd); peak=0; low=99
def ours():
    r=set()
    try: r|={p.pid}|{c.pid for c in psutil.Process(p.pid).children(recursive=True)}
    except psutil.Error: pass
    for q in psutil.process_iter(['name','cmdline','create_time']):
        if (q.info['name'] or '').lower()=='blender.exe' and TAG in ' '.join(q.info['cmdline'] or []) and q.info['create_time']>=t0-2: r.add(q.pid)
    return r
while p.poll() is None or any(psutil.pid_exists(x) and psutil.Process(x).name().lower()=='blender.exe' for x in ours()-{p.pid}):
    time.sleep(1); m=0
    for x in ours():
        try: m+=psutil.Process(x).memory_info().rss/2**30
        except psutil.Error: pass
    a=psutil.virtual_memory().available/2**30; peak=max(peak,m); low=min(low,a)
    if m>cap or a<free or time.time()-t0>to:
        print(f'STOPPED mem {m:.1f} free {a:.1f} t {time.time()-t0:.0f}')
        for x in ours():
            try: psutil.Process(x).kill()
            except psutil.Error: pass
        sys.exit(9)
print(f'exit {p.returncode} in {time.time()-t0:.0f}s, peak {peak:.1f} GiB, lowest free {low:.1f} GiB'); sys.exit(p.returncode or 0)

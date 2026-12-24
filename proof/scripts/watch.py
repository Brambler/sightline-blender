"""Run a command and stop it above a memory cap. Counts and stops only this command's own process tree.
watch.py <cap GiB> <min free GiB> <timeout s> -- cmd...      or   ... --attach <pid>"""
import sys,time,subprocess,psutil
cap,free,to=map(float,sys.argv[1:4]); at=sys.argv[4]=='--attach'
p=psutil.Process(int(sys.argv[5])) if at else psutil.Popen(sys.argv[5:])
mine={p.pid:p}; t0=time.time(); peak=0; low=99
def alive(q):
    try: return q.is_running() and q.status()!=psutil.STATUS_ZOMBIE
    except psutil.Error: return False
def look():
    for q in list(mine.values()):
        try:
            for c in q.children(recursive=True): mine.setdefault(c.pid,c)
        except psutil.Error: pass
    m=0
    for q in mine.values():
        try: m+=q.memory_info().rss/2**30
        except psutil.Error: pass
    return m
while (any(alive(q) for q in mine.values()) if at else p.poll() is None):
    m=look(); a=psutil.virtual_memory().available/2**30; peak=max(peak,m); low=min(low,a)
    if m>cap or a<free or time.time()-t0>to:
        print(f'STOPPED own {m:.1f} free {a:.1f} t {time.time()-t0:.0f}')
        for q in mine.values():
            try: q.kill()
            except psutil.Error: pass
        sys.exit(9)
    time.sleep(1)
r=0 if at else p.returncode
print(f'exit {"?" if at else r} in {time.time()-t0:.0f}s, own peak {peak:.1f} GiB, lowest free {low:.1f} GiB'); sys.exit(r)

"""Run a command and stop it above a memory cap, or when free RAM stays under a floor for 10 s. Counts and stops only this command's own
process tree. A cap over 6 GiB first waits its turn for this PC's large-job slot, when SLOT (or its default folder) exists.
watch.py <cap GiB> <min free GiB> <timeout s> -- cmd...   or   ... --attach <pid>   MARGIN = GiB that must be free on top of the cap to start,
WAIT = seconds to wait for that much"""
import os,sys,time,subprocess,atexit,psutil
class Tree:
    """The root and what descends from it, by process identity (id and start time). Windows reuses ids: a dead child's id can belong to a
    stranger a moment later, so nothing is kept by id alone, and an ended process is dropped before its children are asked for."""
    def __init__(s,root): s.first=root.create_time(); s.m={(root.pid,s.first):root}
    def live(s):
        for k,q in list(s.m.items()):
            try: ok=q.is_running() and q.create_time()==k[1] and q.status()!=psutil.STATUS_ZOMBIE
            except psutil.Error: ok=False
            if not ok: del s.m[k]
        kids={}
        for q in psutil.process_iter(['pid','ppid','create_time']): kids.setdefault(q.info['ppid'],[]).append(q)
        todo=list(s.m)
        while todo:
            pid,born=todo.pop()
            for q in kids.get(pid,()):
                k=(q.info['pid'],q.info['create_time'])
                if k not in s.m and k[1] and k[1]>=born and k[1]>=s.first: s.m[k]=q; todo.append(k)
        return list(s.m.values())
    def stop(s):
        for q in s.live():
            try: print('  stopping',q.pid,q.name(),flush=True); q.kill()   # psutil checks again that the id was not reused
            except psutil.Error: pass
ram=lambda: psutil.virtual_memory().available/2**30
ME=os.environ.get('SLOT_NAME','recording-to-scene'); OWNER=os.environ.get('OWNER_FOLDER','render-in-blender-try')
def nextfile(slot): return os.path.join(os.path.dirname(slot),'HEAVY-NEXT.txt')
def reserved(slot):
    """Who is named as next in line, on the first line of HEAVY-NEXT.txt beside the slot; None if nobody."""
    try: return (open(nextfile(slot),encoding='utf-8-sig',errors='replace').readline().strip() or None)
    except OSError: return None
def owner_busy():
    """Is a Blender open that was started from the owner's own test copy? Theirs goes first."""
    for q in psutil.process_iter(['name']):
        if not (q.info['name'] or '').lower().startswith('blender'): continue
        for x in [q]+(q.parents() if q.is_running() else []):
            for get in(x.cwd,x.exe,lambda:' '.join(x.cmdline())):
                try:
                    if OWNER in get(): return True
                except (psutil.Error,OSError): pass
    return False
def hold(slot):
    """Why we may not take the slot just now, or None."""
    n=reserved(slot)
    if n and n!=ME: return f'reserved for {n}'
    return "the owner's Blender is open" if owner_busy() else None
def take(slot,cap,to):
    """One large job at a time: whoever creates the file holds the slot. Only our own file is removed again."""
    me=f'pid: {os.getpid()}'; t=time.time(); said=0; limit=float(os.environ.get('SLOT_LIMIT',7000)); poll=float(os.environ.get('SLOT_POLL',10))
    while True:
        why=hold(slot) if not os.path.exists(slot) else None
        if why:
            if time.time()-said>300: said=time.time(); print('waiting:',why,flush=True)
            if time.time()-t>limit: sys.exit('gave up waiting for the slot')
            time.sleep(poll); continue
        try: f=os.open(slot,os.O_CREAT|os.O_EXCL|os.O_WRONLY); break
        except FileExistsError:
            if time.time()-said>300: said=time.time(); print('waiting for the slot:',open(slot,errors='replace').read()[:200].replace('\n',' | '),flush=True)
            if time.time()-t>limit: sys.exit('gave up waiting for the slot')
            time.sleep(poll)
    os.write(f,f'holder: recording-to-scene\njob: Blender, up to {cap:.0f} GB\nstarted: {time.strftime("%H:%M")}, {os.environ.get("SLOT_NOTE") or f"at most {to/60:.0f} min"}\n{me}\n'.encode()); os.close(f)
    if reserved(slot)==ME: os.remove(nextfile(slot)); print('reservation used',flush=True)
    @atexit.register
    def give():
        try:
            if me in open(slot,errors='replace').read(): os.remove(slot)
        except OSError: pass
def main():
    cap,floor,to=map(float,sys.argv[1:4]); at=sys.argv[4]=='--attach'; margin=float(os.environ.get('MARGIN',4)); slot=os.environ.get('SLOT','D:/Sightline-Builds/HEAVY-JOB.txt')
    if not at:
        if cap>6 and os.path.isdir(os.path.dirname(slot)): take(slot,cap,to)
        t=time.time()   # other jobs come and go: with WAIT, give free RAM that many seconds to come back
        while ram()<cap+margin and time.time()-t<float(os.environ.get('WAIT',0)): time.sleep(3)
        if ram()<cap+margin: print(f'NOT STARTED: cap {cap:.1f} + {margin:.1f} GiB needed, free RAM {ram():.1f}'); sys.exit(8)
    p=None if at else psutil.Popen(sys.argv[5:]); tree=Tree(psutil.Process(int(sys.argv[5]) if at else p.pid)); t0=time.time(); peak=0; low=99; since=None
    while True:
        T=tree.live()
        if (not T) if at else p.poll() is not None: break
        m=0
        for q in T:
            try: m+=q.memory_info().private/2**30   # what it asked for, also when Windows has moved some of it to the page file
            except psutil.Error: pass
        a=ram(); peak=max(peak,m); low=min(low,a); since=(since or time.time()) if a<floor else None
        if m>cap or (since and time.time()-since>10) or time.time()-t0>to:
            print(f'STOPPED own {m:.1f} free {a:.1f} t {time.time()-t0:.0f}',flush=True); tree.stop(); sys.exit(9)
        time.sleep(1)
    r=0 if at else p.returncode
    print(f'exit {"?" if at else r} in {time.time()-t0:.0f}s, own peak {peak:.1f} GiB, lowest free {low:.1f} GiB'); sys.exit(r)
if __name__=='__main__': main()

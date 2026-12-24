"""Run a command, kill it (and children) above a memory cap. watch.py <cap GiB> <min free GiB> <timeout s> -- cmd..."""
import sys,subprocess,time,ctypes,json
cap,free,to=map(float,sys.argv[1:4]); cmd=sys.argv[5:]
class M(ctypes.Structure): _fields_=[('l',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(n,ctypes.c_ulonglong) for n in 'tp ap tpf apf tv av aev'.split()]
def avail(): m=M(); m.l=ctypes.sizeof(m); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)); return m.ap/2**30
import os
names=[os.path.basename(cmd[0]).lower()]+(['blender.exe'] if 'blender' in cmd[0].lower() else [])
def ws():
    t=0;pids=[]
    for n in names:
        for l in subprocess.run(['tasklist','/fi',f'imagename eq {n}','/fo','csv','/nh'],capture_output=True,text=True).stdout.splitlines():
            p=l.strip('"').split('","')
            if len(p)>4: t+=int(''.join(c for c in p[4] if c.isdigit()))/2**20; pids.append(p[1])
    return t,pids
t0=time.time(); before=set(ws()[1]); p=subprocess.Popen(cmd); peak=0; low=99
while p.poll() is None:
    time.sleep(1); m,pids=ws(); a=avail(); peak=max(peak,m); low=min(low,a)
    if m>cap or a<free or time.time()-t0>to:
        print(f'STOPPED mem {m:.1f} free {a:.1f} t {time.time()-t0:.0f}'); 
        for q in set(pids)-before: subprocess.run(['taskkill','/f','/pid',q],capture_output=True)
        p.wait(); sys.exit(9)
print(f'exit {p.returncode} in {time.time()-t0:.0f}s, peak {peak:.1f} GiB, lowest free {low:.1f} GiB'); sys.exit(p.returncode)

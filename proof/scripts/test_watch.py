import subprocess,sys,time,os,psutil,tempfile
here=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,here); import watch
W=os.path.join(here,'watch.py'); PY=sys.executable; env={**os.environ,'MARGIN':'0.1'}; d=tempfile.mkdtemp(prefix='watchtest-'); note=os.path.join(d,'pid'); slot=os.path.join(d,'slot.txt')
stranger=subprocess.Popen([PY,'-c','import time;time.sleep(60)'])
try:
    # a child that ends and leaves a grandchild: the grandchild is stopped, the stranger is not
    r=subprocess.run([PY,W,'1','0','4','--',PY,'-c',f"import subprocess,sys,time;q=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']);open(r'{note}','w').write(str(q.pid));time.sleep(60)"],env=env,capture_output=True,text=True); g=int(open(note).read()); time.sleep(.5)
    assert r.returncode==9 and not psutil.pid_exists(g) and stranger.poll() is None,(r.stdout,r.stderr); print('ok: own tree stopped, stranger alive')
    # a reused id: we remember the stranger's id from an earlier process of ours
    me=psutil.Process(); t=watch.Tree(psutil.Process(stranger.pid)); real=stranger.pid; q=next(iter(t.m.values())); t.m={(real,q.create_time()-50):q}; t.first=q.create_time()-60
    assert t.live()==[]; print('ok: a reused id is dropped, not counted')
    r=subprocess.run([PY,W,'0.1','0','20','--',PY,'-c','import time;x=bytearray(300<<20);time.sleep(20)'],env=env,capture_output=True,text=True); assert r.returncode==9; print('ok: memory cap')
    r=subprocess.run([PY,W,'900','0','20','--',PY,'-c','1'],env={**env,'SLOT':slot},capture_output=True,text=True); assert r.returncode==8 and not os.path.exists(slot),(r.stdout,r.stderr); print('ok: too big is refused, slot given back')
    r=subprocess.run([PY,W,'1','0','20','--',PY,'-c','raise SystemExit(3)'],env=env,capture_output=True,text=True); assert r.returncode==3; print('ok: exit code kept')
finally: stranger.kill(); [os.remove(p) for p in(note,slot) if os.path.exists(p)]; os.rmdir(d)

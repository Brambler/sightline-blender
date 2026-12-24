"""watch.py's rules for the shared slot, on a temporary folder."""
import os,subprocess,sys,tempfile,time
h=os.path.dirname(os.path.abspath(__file__))
def run(next_=None,slot_=None,limit='2',owner='no-such-owner-folder',cwd=None):
    with tempfile.TemporaryDirectory(prefix='slot-test-') as d:
        S=os.path.join(d,'HEAVY-JOB.txt'); N=os.path.join(d,'HEAVY-NEXT.txt')
        if next_: open(N,'w').write(next_)
        if slot_: open(S,'w').write(slot_)
        r=subprocess.run([sys.executable,'-u',os.path.join(h,'watch.py'),'7','0','30','--',sys.executable,'-c','print("RAN")'],capture_output=True,text=True,env=dict(os.environ,SLOT=S,SLOT_LIMIT=limit,SLOT_POLL='.3',MARGIN='-7',OWNER_FOLDER=owner))
        return 'RAN' in r.stdout,os.path.exists(N),os.path.exists(S),r.stdout+r.stderr
r=run(); assert r[:3]==(True,False,False),r
r=run('recording-to-scene\nreserved by someone\n'); assert r[:3]==(True,False,False),r            # ours: used and removed
r=run('another thread\n'); assert r[:3]==(False,True,False),r                                      # someone else's: left alone, not run
r=run(slot_='holder: another\n'); assert r[0] is False and r[2] is True,r                           # slot held: not ours to remove
r=run('recording-to-scene\n',slot_='holder: another\n'); assert r[:3]==(False,True,True),r          # reservation kept while we still wait
print('slot rules: 5 of 5 pass')

"""Run a Blender script with its output in a file (the Store launcher drops stdout). ... --python logrun.py -- <log> <script> args..."""
import sys,os,runpy,traceback,time,faulthandler
i=sys.argv.index('--'); log,script,rest=sys.argv[i+1],sys.argv[i+2],sys.argv[i+3:]
f=open(log,'w',buffering=1,encoding='utf8'); os.dup2(f.fileno(),1); os.dup2(f.fileno(),2); sys.stdout=sys.stderr=f; faulthandler.enable(f)
sys.argv=sys.argv[:i]+['--']+rest; sys.path.insert(0,os.path.dirname(script)); t=time.time(); r=0
try: runpy.run_path(script,run_name='__main__')
except SystemExit as e: r=e.code or 0
except BaseException: traceback.print_exc(); r=1
print('LOGRUN exit',r,'after %.0fs'%(time.time()-t)); f.flush(); os._exit(r if isinstance(r,int) else 1)

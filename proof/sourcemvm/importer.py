"""Run SourceMVM's importer, and save a copy as soon as the effects and colour are in, before its last memory-hungry texture steps.
If those are stopped, <name>-early.blend still holds the scene. The copy is removed once the real file is saved."""
import sys,os,runpy,builtins,time
i=sys.argv.index('--') if '--' in sys.argv else 0; real=builtins.print; out=sys.argv[sys.argv.index('--output')+1]; early=out[:-6]+'-early.blend'; src=os.environ['SOURCEMVM']+'/src/Python/blender/blender_take.py'; done=[0]
def say(*a,**k):
    real(*a,**k)
    if not done[0] and a and isinstance(a[0],str) and ("CS2 post processing" in a[0] or "no readable post processing" in a[0]):
        done[0]=1; import bpy; t=time.time()
        try: bpy.ops.wm.save_as_mainfile(filepath=early,copy=True,compress=False); real('EARLY copy saved in %.0fs'%(time.time()-t),flush=True)
        except Exception as e: real('EARLY copy failed',e,flush=True)
builtins.print=say; sys.path.insert(0,os.path.dirname(src))
try: runpy.run_path(src,run_name='__main__')
finally:
    if os.path.exists(out) and os.path.exists(early): os.remove(early)

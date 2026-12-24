"""Between two steps of a long turn: exit 75 when somebody else should have the slot now (HEAVY-NEXT.txt names them, or the owner's Blender is open)."""
import os,sys,watch
why=watch.hold(os.environ.get('REAL_SLOT','D:/Sightline-Builds/HEAVY-JOB.txt'))
if why: print('giving the slot back:',why,flush=True); sys.exit(75)

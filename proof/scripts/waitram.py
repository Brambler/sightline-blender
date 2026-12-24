"""Wait until this much RAM has been free for 20 s, then run a command. waitram.py <GiB> <give up after s> -- cmd..."""
import sys,time,subprocess,psutil
need,to=float(sys.argv[1]),float(sys.argv[2]); t0=time.time(); n=0; best=0
while n<5:
    a=psutil.virtual_memory().available/2**30; best=max(best,a); n=n+1 if a>=need else 0
    if time.time()-t0>to: print('GAVE UP, most free %.1f GiB'%best); sys.exit(7)
    time.sleep(2)
print('starting after %.0fs with %.1f GiB free'%(time.time()-t0,a),flush=True); sys.exit(subprocess.call(sys.argv[4:]))

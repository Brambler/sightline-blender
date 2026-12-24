import bpy,sys,numpy as np
a=sys.argv[sys.argv.index('--')+1:]; main=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); s=bpy.data.scenes['First-person models']; M=[]
for f in range(1,main.frame_end+1): main.frame_set(f); M.append(np.array(main.camera.matrix_world))
sun=next(o for o in s.objects if o.type=='LIGHT' and o.name.startswith('light_environment')); np.savez(a[0],M=np.array(M),sun=np.array(sun.matrix_world)); print('INFO',len(M),M[0][:3,3],'towards sun',np.array(sun.matrix_world)[:3,2].round(3))

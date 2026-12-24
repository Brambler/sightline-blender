"""For a .blend imported before the fix: put the gun camera exactly on the player camera, with one constant lens."""
import bpy,math
def fix(view_fov=60.0):
    main=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); fp=bpy.data.scenes['First-person models']; c=fp.camera; M=[]
    for f in range(1,main.frame_end+1): main.frame_set(f); M.append(main.camera.matrix_world.copy())
    c.animation_data_clear(); c.data.animation_data_clear(); c.parent=None; c.rotation_mode='QUATERNION'; last=None
    c.data.shift_x=c.data.shift_y=0; c.data.sensor_fit='HORIZONTAL'; c.data.angle=2*math.atan(math.tan(math.radians(view_fov)/2)*.75*16/9)
    for f,m in enumerate(M,1):
        p,q,_=m.decompose()
        if last and q.dot(last)<0: q.negate()
        last=q; c.location=p; c.rotation_quaternion=q; c.keyframe_insert('location',frame=f); c.keyframe_insert('rotation_quaternion',frame=f)
    print('STEADY',len(M),'keys, lens',round(c.data.angle,5))

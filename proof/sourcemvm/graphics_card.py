"""Which way Cycles uses the graphics card. CUDA before OptiX: on an RTX card OptiX lost parts of cut-out surfaces, such as a chain-link fence's
wires, that CUDA and a Mac both draw from the same file. Speed is the same. For a background job only; nothing is saved in Blender's preferences."""
import bpy
def enable(kinds=('CUDA','OPTIX','METAL','HIP','ONEAPI')):
    P=bpy.context.preferences.addons['cycles'].preferences
    for k in kinds:
        try: P.compute_device_type=k
        except TypeError: continue   # this Blender doesn't have it
        P.refresh_devices(); on=[d for d in P.devices if d.type==k]
        if on:
            for d in P.devices: d.use=d.type==k
            print('INFO drawing with',k,[d.name for d in on],flush=True); return k
    raise RuntimeError('No graphics card Cycles can use')

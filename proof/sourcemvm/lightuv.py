"""Where every decal face, prop and model takes its baked light from, written to a .json to compare two imports. <scene.blend> <out.json>"""
import bpy,sys,json,re
import numpy as np
f,out=sys.argv[sys.argv.index('--')+1:][:2]; bpy.ops.wm.open_mainfile(filepath=f,load_ui=False)
src=open(__import__('os').environ['SOURCEMVM']+'/src/Python/blender/blender_take_lightmaps.py',encoding='utf-8').read(); K={k:re.search(rf'^{k}\s*=\s*["\'](.+?)["\']',src,re.M).group(1) for k in('UV_LAYER','FACE_MASK','GROUND_LIGHT')}
faces={}; props={}; ground={}
for o in bpy.data.objects:
    if o.get(K['GROUND_LIGHT']) is not None and not (o.animation_data and o.animation_data.action): props[o.name]=[round(x,5) for x in o[K['GROUND_LIGHT']]]
    if o.type!='MESH': continue
    m=o.data; a=m.attributes.get(K['FACE_MASK']); u=m.uv_layers.get(K['UV_LAYER'])
    if a and u and 'overlay' in o.name:
        v=np.zeros(len(m.polygons),np.float32); a.data.foreach_get('value',v); w=np.zeros(len(m.loops)*2,np.float32); u.uv.foreach_get('vector',w); w=w.reshape(-1,2); s=np.zeros(len(m.polygons),np.int32); m.polygons.foreach_get('loop_start',s)
        faces[o.name]=[[round(float(x),5) for x in w[s[i]]] if v[i]>.5 else None for i in range(len(v))]
    g=m.attributes.get(K['GROUND_LIGHT'])
    if g: v=np.zeros(len(g.data)*3,np.float32); g.data.foreach_get('vector',v); ground[o.name]=[round(float(x),5) for x in v]
json.dump(dict(faces=faces,props=props,ground=ground),open(out,'w')); print('INFO decals',len(faces),'faces',sum(map(len,faces.values())),'lit',sum(x is not None for v in faces.values() for x in v),'props',len(props),'ground',len(ground))

"""A made-up corner: a floor and a glowing wall lit by 'stored light', and a box that is not. Checks stored_light.py. No map needed. <out folder>"""
import bpy,sys,os,math,numpy as np
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import stored_light as T
s=bpy.context.scene
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
g=bpy.data.node_groups.new('Source baked irradiance','ShaderNodeTree'); g.interface.new_socket('Irradiance',in_out='OUTPUT',socket_type='NodeSocketColor'); e=g.nodes.new('ShaderNodeRGB'); e.outputs[0].default_value=(.5,.5,.5,1); w=g.nodes.new('NodeGroupOutput'); g.links.new(e.outputs[0],w.inputs[0])
def mat(name,baked):
    m=bpy.data.materials.new(name); m.use_nodes=True; p=next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED'); p.inputs['Base Color'].default_value=(.5,.5,.5,1); p.inputs['Roughness'].default_value=.6
    if baked: x=m.node_tree.nodes.new('ShaderNodeGroup'); x.node_tree=g; m.node_tree.links.new(x.outputs[0],p.inputs['Emission Color']); p.inputs['Emission Strength'].default_value=1
    return m
def plane(name,at,rot,size,m): bpy.ops.mesh.primitive_plane_add(size=size,location=at,rotation=rot); o=bpy.context.object; o.name=name; o.data.materials.append(m); return o
B,U=mat('baked',1),mat('plain',0); floor=plane('floor',(0,0,0),(0,0,0),8,B); wall=plane('wall',(0,4,2),(math.pi/2,0,0),8,B); box=plane('box',(2.5,0,.02),(0,0,0),1.5,U)
def light(kind,energy,at,rot): d=bpy.data.lights.new(kind,kind); d.energy=energy; o=bpy.data.objects.new(kind,d); s.collection.objects.link(o); o.location=at; o.rotation_euler=rot; return o
sun=light('SUN',3,(0,0,9),(.9,0,0)); c=bpy.data.collections.new('no sun'); c.objects.link(floor); c.objects.link(wall)
for l in c.collection_objects: l.light_linking.link_state='EXCLUDE'
sun.light_linking.receiver_collection=c; lamp=light('POINT',60,(-2.5,0,1),(0,0,0))
d=bpy.data.cameras.new('c'); cam=bpy.data.objects.new('c',d); s.collection.objects.link(cam); cam.location=(0,-7,5); cam.rotation_euler=(.95,0,0); s.camera=cam
r=s.render; r.engine='CYCLES'; s.cycles.device='CPU'; s.cycles.samples=64; s.cycles.use_denoising=False; s.cycles.diffuse_bounces=0; r.resolution_x,r.resolution_y=160,120; r.resolution_percentage=100; s.world=bpy.data.worlds.new('w'); s.world.color=(0,0,0); [setattr(n.inputs['Strength'],'default_value',0) for n in (s.world.node_tree.nodes if s.world.node_tree else []) if n.type=='BACKGROUND']
L=s.view_layers[0]; L.use_pass_diffuse_direct=L.use_pass_glossy_direct=L.use_pass_emit=L.use_pass_object_index=True; floor.pass_index,wall.pass_index,box.pass_index=1,2,3; out=sys.argv[sys.argv.index('--')+1]; os.makedirs(out,exist_ok=True)
i=r.image_settings; i.media_type='MULTI_LAYER_IMAGE'; i.file_format='OPEN_EXR_MULTILAYER'; i.color_depth='32'
def draw(n,lampon):
    import OpenImageIO as I; lamp.hide_render=not lampon; r.filepath=f'{out}/{n}.exr'; bpy.ops.render.render(write_still=True); f=I.ImageInput.open(r.filepath); D={}; k=0
    while f.seek_subimage(k,0): q=f.spec(); a=f.read_image(k,0,0,q.nchannels,'float'); D.update({c:a[:,:,j] for j,c in enumerate(q.channelnames)}); k+=1
    f.close(); P=lambda n:next(v for c,v in D.items() if c.endswith(n)); X=np.round(P('Object Index.X')); return {(w,p):float(P(p+'.G')[X==j].mean()) for j,w in((1,'floor'),(2,'wall'),(3,'box')) for p in('Diffuse Direct','Glossy Direct','Emission')}
a,al=draw('before',False),draw('before-lamp',True); print('TEST',T.apply(s,dict(once=True,sun_shine=False))); h=draw('once',False); print('TEST',T.apply(s,dict(once=False,sun_shine=True))); b,bl=draw('after',False),draw('after-lamp',True); again=T.apply(s,dict(once=True,sun_shine=True)); bad=[]
def ok(n,x,note): print('TEST','pass' if x else 'FAIL',n,note); x or bad.append(n)
D='Diffuse Direct'; G='Glossy Direct'
ok('extra bounce was there',a['floor',D]>.02,'%.3f'%a['floor',D]); ok('extra bounce gone',b['floor',D]<.2*a['floor',D] and b['wall',D]<.2*a['wall',D],'%.4f %.4f'%(b['floor',D],b['wall',D]))
ok('stored light itself unchanged',abs(b['floor','Emission']-a['floor','Emission'])<1e-3,'%.3f'%b['floor','Emission']); x,y=al['floor',D]-a['floor',D],bl['floor',D]-b['floor',D]; ok('another lamp lights the floor as before',abs(x-y)<.05*x,'%.3f %.3f'%(x,y))
ok('floor gained shine',b['floor',G]>h['floor',G]*1.2,'%.4f -> %.4f'%(h['floor',G],b['floor',G])); g0=h['box',G]; ok('sun gives the floor no second light',abs(b['floor',D]-h['floor',D])<.003,'%.4f -> %.4f'%(h['floor',D],b['floor',D])); ok('box has no shine twice',abs(b['box',G]-g0)<.02*g0,'%.4f -> %.4f'%(g0,b['box',G])); ok('second run adds nothing',again==((0,1),0) ,str(again))
print('TEST note: rough surfaces mirror glowing walls less,','rough .6: %.3f -> %.3f'%(a['floor',G],h['floor',G])); print('TEST failed:',bad or 'none'); sys.exit(bool(bad))

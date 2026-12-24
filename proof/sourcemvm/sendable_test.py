"""Does sendable.py refuse what it should, and does userpaths.py clean a file Blender still opens the same? In Blender: <empty folder>"""
import bpy,sys,os,runpy,io,contextlib
h=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,h); import userpaths; d=sys.argv[sys.argv.index('--')+1]; os.makedirs(d); lib=d+'/lib.blend'
def says(f):
    b=io.StringIO(); a=sys.argv; sys.argv=['x','--',f]
    with contextlib.redirect_stdout(b): runpy.run_path(h+'/sendable.py',run_name='__main__')
    sys.argv=a; return 'NOT fit' in b.getvalue(),b.getvalue()
def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True); s=bpy.context.scene; s.render.engine='CYCLES'; s.render.use_simplify=True; s.cycles.texture_limit_render='OFF'; cam=bpy.data.objects.new('cam',bpy.data.cameras.new('cam')); s.collection.objects.link(cam); s.camera=cam; return s
s=fresh(); me=bpy.data.meshes.new('thing'); me.from_pydata([(0,0,0),(1,0,0),(0,1,0)],[],[(0,1,2)]); s.collection.objects.link(bpy.data.objects.new('thing',me)); bpy.ops.wm.save_as_mainfile(filepath=lib,compress=False)
for z in(True,False):
    s=fresh(); f=f'{d}/good{z:d}.blend'; bpy.ops.wm.append(directory=lib+'/Object/',filename='thing',do_reuse_local_id=True); w=[i for i in bpy.data.user_map() if i.library_weak_reference]; assert w,'the test needs a note'
    s['note']='C:\\Users\\Some Body\\models\\a.blend'; s['mac']='/Users/somebody/x'; bpy.ops.wm.save_as_mainfile(filepath=f,compress=z)
    a=userpaths.found(f); bad,_=says(f); assert a>=2 and bad,'user folders must be refused'
    n=userpaths.wipe(f); bad,t=says(f); assert n==a and userpaths.found(f)==0 and not bad,t; s=bpy.context.scene
    assert s['note'].endswith('\\models\\a.blend') and 'Some' not in s['note'] and s['mac'].endswith('/x') and len(bpy.data.objects['thing'].data.polygons)==1 and len([i for i in bpy.data.user_map() if i.library_weak_reference])==len(w); print('INFO cleaned',n,'compressed',z,'still opens the same')
    s.cycles.texture_limit_render='512'; g=f'{d}/limit{z:d}.blend'; bpy.ops.wm.save_as_mainfile(filepath=g,compress=z); userpaths.wipe(g); bad,_=says(g); assert bad,'a texture limit must be refused'
print('INFO all passed')

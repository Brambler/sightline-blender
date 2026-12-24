import bpy,sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import smoke_shape as S
s=bpy.context.scene; [bpy.data.objects.remove(o) for o in list(bpy.data.objects)]; s.frame_start,s.frame_end=1,50
def box(n,at,size): bpy.ops.mesh.primitive_cube_add(size=1,location=at); o=bpy.context.object; o.name=n; o.scale=size; return o
c=box('Smoke volume 1',(0,0,2),(9,9,9)); c.hide_render=True; c.keyframe_insert('hide_render',frame=1); c.hide_render=False; c.keyframe_insert('hide_render',frame=20); bpy.context.view_layer.update()
a=S.open_sky(s,c); box('sky dome',(0,0,50),(200,200,1)); b=S.open_sky(s,c); roof=box('roof',(5,0,8),(10,40,.2)); h=S.open_sky(s,c); roof.location.x=0; f=S.open_sky(s,c); s.frame_set(7); S.open_sky(s,c)
print('INFO open',a,'under a sky mesh',b,'half roof',h,'whole roof',f,'frame kept',s.frame_current); assert a==b==1 and f==0 and .3<h<.7 and s.frame_current==7; print('INFO all passed')

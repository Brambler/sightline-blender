"""Frames of a finished scene before and after stored_light.py, on the graphics card. Never saves. <out> <frames>  GUN=1.05 also lifts the gun's stored light"""
import bpy,sys,os,time
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import graphics_card,stored_light
out,frames=sys.argv[sys.argv.index('--')+1:][:2]; graphics_card.enable(); s=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); r=s.render; r.use_border=False; r.use_persistent_data=True; F=[int(f) for f in frames.split(',')]
sun=[o for o in s.objects if o.type=='LIGHT' and o.data.type=='SUN' and o.data.energy>1]; print('INFO suns',[(o.name,round(o.data.energy,2)) for o in sun])
def go(n):
    for f in F: t=time.time(); s.frame_set(f); r.filepath=f'{out}/{n}-{f:04d}.png'; bpy.ops.render.render(write_still=True,scene=s.name); print('INFO RENDERED',n,f,'%.1fs'%(time.time()-t),flush=True)
go('before'); R=[o for o in s.objects if o.type=='LIGHT' and not o.hide_render]; stored_light.apply(s,dict(once=True,sun_shine=True))
new=bpy.data.objects.get(stored_light.SUN); a={o.name for o,l in zip(sun[0].light_linking.receiver_collection.objects,sun[0].light_linking.receiver_collection.collection_objects) if l.light_linking.link_state=='EXCLUDE'}; b={o.name for o in new.light_linking.receiver_collection.objects}; print('INFO shine twice on',len(b-a),'left without',len(a-b),'of',len(a)); go('after')

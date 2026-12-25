"""A flame card fades out where it meets the ground, and isn't thinned by another card behind it. Run in Blender."""
import bpy,sys,os,math,tempfile; R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0]=[os.path.join(R,'addon','pov'),os.path.join(R,'addon','sourcemvm','Python','blender')]
import impacts; from mathutils import Matrix,Vector; U=impacts.U
bpy.ops.wm.read_factory_settings(use_empty=True); s=bpy.context.scene; s.render.engine='CYCLES'; s.cycles.device='CPU'; s.cycles.samples=4; s.cycles.use_denoising=False; s.cycles.transparent_max_bounces=32; s.render.resolution_x=s.render.resolution_y=200; s.view_settings.view_transform='Raw'; s.render.image_settings.file_format='OPEN_EXR'
def new(name,data): o=bpy.data.objects.new(name,data); s.collection.objects.link(o); return o
def quad(name,V): m=bpy.data.meshes.new(name); m.from_pydata(V,[],[(0,1,2,3)]); return new(name,m)
quad('Ground',[(-50,-50,0),(50,-50,0),(50,50,0),(-50,50,0)]); quad('Player',[(-9,1,-9),(9,1,-9),(9,1,9),(-9,1,9)]); quad('Far away',[(900,900,0),(901,900,0),(901,901,0),(900,901,0)])
c=bpy.data.cameras.new('c'); c.angle=math.radians(40); C=new('c',c); C.matrix_world=Matrix.Translation((0,-4,1.7))@Matrix.Rotation(math.radians(70),4,'X'); s.camera=C; bpy.context.view_layer.update()
white=bpy.data.images.new('white',8,8,float_buffer=True); white.pixels=[1.]*256
class Files:
    def picture(s,n): return white,1,[1]
def card(x,soft=20.): return (dict(kind='sprite',soft=soft,x=[a/U for a in x],r=30.,a=.1,c=(1,1,1),power=1.,add=True,tex='t',seq=0,frame=0.,roll=.4,rnd=0.,fresh=0.,lit=0.,small=0.,big=1e9,fade=(1e9,2e9),flip=False,ramp=None,lum=False,blood=True),[(1,)*3]*6)
Q=dict(sparks=1.,pull=False,dust=1.); solid=impacts.Solid(s,[(0,0,0)]); assert solid.faces==2,solid.faces   # the ground, not the player or what is far off
eye=C.matrix_world.translation; d=(Vector((0,0,0))-eye).normalized(); assert abs(solid.room(eye,Vector((0,0,0))-d*.25,.5)-.5)<1e-4 and abs(solid.room(eye,Vector((0,0,0))+d*.25,.5)+.5)<1e-4 and solid.room(eye,Vector((0,0,3)),.05)==impacts.Solid.MOST
box=[(-1,-1.6,.5),(1,-1.6,.5),(1,-1,.5),(-1,-1,.5)]; quad('Box top',box); quad('Box back',[(-1,-1,0),(1,-1,0),(1,-1,.5),(-1,-1,.5)]); bpy.context.view_layer.update(); boxed=impacts.Solid(s,[(0,0,0)]); assert boxed.faces==6
low=Vector((0,.5,.05)); assert boxed.room(eye,low,.5)>.05 and abs(boxed.room(eye,low,.5)-solid.room(eye,low,.5))<1e-3   # hidden by a box in front, but it stands clear of the ground
assert boxed.room(eye,Vector((0,1,-.3)),.5)<-1   # under the ground
for n in('Box top','Box back'): bpy.data.objects.remove(bpy.data.objects[n])
bpy.context.view_layer.update()
def shot(cards,solid):
    m,at=impacts.draw(cards,C.matrix_world,2*math.tan(c.angle/2),Files(),{},dict(Q,solid=solid)); o=new('Fire',m); o.location=at; impacts.plain(o); s.render.filepath=os.path.join(tempfile.gettempdir(),'sightline-fire-ground-%d.exr'%os.getpid()); bpy.ops.render.render(write_still=True); i=bpy.data.images.load(s.render.filepath); p=list(i.pixels); w=[p[4*(y*200+100)] for y in range(200)]; bpy.data.images.remove(i); os.remove(s.render.filepath); bpy.data.objects.remove(o); return w
step=lambda w,n:max(abs(a-b) for a,b in zip(w[:n],w[1:n]))   # the renderer itself spreads an edge over three pixels
hard=shot([card((0,0,.3))],None); soft=shot([card((0,0,.3))],solid); two=shot([card((0,0,.3)),card((0,.2,.3))],solid); back=shot([card((0,.2,.3))],solid)
first=next(i for i,v in enumerate(hard) if v>.05); print('hard edge',[round(v,3) for v in hard[first-2:first+4]],'soft',[round(v,3) for v in soft[first-2:first+40:4]])
assert step(hard,first+60)>.04 and step(soft,first+60)<.02,'the edge at the ground is still hard'
assert abs(max(soft)-max(hard))<.002   # higher up nothing changes
assert max(abs(a+b-t) for a,b,t in zip(soft,back,two))<.004,'one card thins the other'
# the glow lies on the ground instead of ending there: every point is in front of the ground, and where it was free it stays
W,F_=impacts.drape(solid,eye,Vector((0,0,.3)),Vector((3,0,0)),Vector((0,0,3))); assert len(F_)==256 and min(v.z for v in W)>0,min(v.z for v in W); assert abs(max(v.z for v in W)-3.3)<1e-6
# CS2 keeps a burst's cards their own radius, times RadiusScale, off the ground, also while they grow
import random; F=impacts.F
class Blast(F.Burst): full=True
doc=lambda scale:dict(m_flConstantRadius=10.,m_flConstantLifespan=1.,m_Initializers=[dict(_class='C_INIT_CreateWithinSphereTransform',m_fRadiusMax=1.)],m_Emitters=[dict(_class='C_OP_InstantaneousEmitter',m_nParticlesToEmit=5)],m_Operators=[dict(_class='C_OP_BasicMovement',m_Gravity=[0.,0.,-400.]),dict(_class='C_OP_InterpolateRadius',m_flEndScale=5.)],m_Constraints=[dict(_class='C_OP_WorldTraceConstraint',**scale)],m_Renderers=[])
for scale,much in(({},1.),(dict(m_flRadiusScale=2.),2.)):
    b=Blast(doc(scale),[0,0,0],[0,0,1],[0,0,1],random.Random(1),fades=True)
    for k in range(30): b.step(1/64)
    assert all(p['x'][2]>=much*10*(1+4*p['age'])-.01 for p in b.parts),(much,[p['x'][2] for p in b.parts])
old=F.Burst(doc({}),[0,0,0],[0,0,1],[0,0,1],random.Random(1),fades=True); [old.step(1/64) for k in range(30)]; assert max(p['x'][2] for p in old.parts)<2   # sparks and chips from a bullet stay as they were
# a burst: white-hot, then dark smoke, then gone
import fire,settings; E=settings.DEFAULTS['fire']; hot,smoke,over=[fire.cooling(x,E) for x in(.3,.7,1.)]; assert hot==(1,1) and smoke[0]<.01 and smoke[1]>.9 and over[1]==0,(hot,smoke,over)
print('fire ground: all passed')

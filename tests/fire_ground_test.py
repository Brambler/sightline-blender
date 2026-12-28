"""A flame card fades out where it meets the ground, and isn't thinned by another card behind it. Run in Blender."""
import bpy,sys,os,math,tempfile; R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0]=[os.path.join(R,'addon','worker'),os.path.join(R,'addon','pov'),os.path.join(R,'addon','sourcemvm','Python','blender')]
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
    m,at=impacts.draw(cards,C.matrix_world,Files(),{},dict(Q,solid=solid)); o=new('Fire',m); o.location=at; impacts.plain(o); s.render.filepath=os.path.join(tempfile.gettempdir(),'sightline-fire-ground-%d.exr'%os.getpid()); bpy.ops.render.render(write_still=True); i=bpy.data.images.load(s.render.filepath); p=list(i.pixels); w=[p[4*(y*200+100)] for y in range(200)]; bpy.data.images.remove(i); os.remove(s.render.filepath); bpy.data.objects.remove(o); return w
step=lambda w,n:max(abs(a-b) for a,b in zip(w[:n],w[1:n]))   # the renderer itself spreads an edge over three pixels
hard=shot([card((0,0,.3))],None); soft=shot([card((0,0,.3))],solid); two=shot([card((0,0,.3)),card((0,.2,.3))],solid); back=shot([card((0,.2,.3))],solid)
first=next(i for i,v in enumerate(hard) if v>.05); print('hard edge',[round(v,3) for v in hard[first-2:first+4]],'soft',[round(v,3) for v in soft[first-2:first+40:4]])
assert step(hard,first+60)>.04 and step(soft,first+60)<.02,'the edge at the ground is still hard'
assert abs(max(soft)-max(hard))<.002   # higher up nothing changes
assert max(abs(a+b-t) for a,b,t in zip(soft,back,two))<.004,'one card thins the other'
# a card that is big for its distance fades: radius by distance, half gone between the file's two numbers, whatever the lens
def seen(r,angle):
    c.angle=angle; bpy.context.view_layer.update(); k,q=card((0,0,3)); l=(Vector((0,0,3))-eye).length/U; m,_=impacts.draw([(dict(k,r=r*l,a=.8,fade=(.3,.9)),q)],C.matrix_world,Files(),{},dict(Q)); return m.color_attributes['fx'].data[0].color[3]
wide=c.angle; assert abs(seen(.2,1.)-.8)<1e-3 and abs(seen(.6,1.)-.4)<1e-3 and abs(seen(.6,2.)-.4)<1e-3,(seen(.2,1.),seen(.6,1.),seen(.6,2.)); c.angle=wide; bpy.context.view_layer.update()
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
# a flame's size follows the fire's age along the file's curve: big at first, then smaller, sooner where the fire burns shorter
import random  # noqa: E402

import fire  # noqa: E402

AGE = {"_class": "C_INIT_SetAttributeToScalarExpression", "m_nExpression": "SCALAR_EXPRESSION_DIVIDE", "m_nOutputField": 27,
       "m_flOutputRemap": {"m_nMapType": "PF_MAP_TYPE_CURVE", "m_Curve": {"m_spline": [{"x": 0.2, "y": 1.0}, {"x": 0.9, "y": 0.0}]}}}
SIZE = {"_class": "C_INIT_InitFloat", "m_nSetMethod": "PARTICLE_SET_SCALE_CURRENT_VALUE",
        "m_InputValue": {"m_nType": "PF_TYPE_PARTICLE_FLOAT", "m_nMapType": "PF_MAP_TYPE_REMAP", "m_nScalarAttribute": 27, "m_flOutput0": 0.35, "m_flOutput1": 1.0}}
flame = lambda age, lasts: fire.Flame({"m_flConstantRadius": 10.0, "m_Initializers": [AGE, SIZE]}, [0, 0, 0], [0, 0, 1], random.Random(1), age, 0, 0.0, lasts).parts[0][fire.F.RADIUS]
sizes = [round(flame(age, 7.0), 2) for age in (0.5, 3.85, 6.9)]
assert sizes == [10.0, 6.75, 3.5] and flame(3.85, 5.5) < 6.0, (sizes, flame(3.85, 5.5))
# the tall gas flames stand once in the middle of a fire, for as long as anything burns; the low ones on every patch
THREE = [((0, 0, 0), 5, 90), ((60, 0, 0), 9, 120), ((0, 70, 0), 20, 60)]
core, low, edge, mid = fire.spots(THREE, random.Random(1))
# CS2 lays 71 points round each patch, evenly far from its middle to 60 units, bigger towards the middle; the edge is where no other patch burns
assert len(low) == 213, len(low)
one_, = [fire.spots(THREE[:1], random.Random(2))]
away = sorted(p[2] for p in one_[1])
assert len(away) == 71 and away[-1] <= 60 and 22 < away[35] < 38, (len(away), away[35], away[-1])
assert all(abs(p[3] - max(10, 30 * (1 - p[2] / 60))) < 1e-6 for p in one_[1])
assert len(one_[2]) == 70 and all(abs(p[2] - 60) < 1e-6 for p in one_[2])
assert 0 < len(edge) < 210 and all(math.dist(p[0][:2], q[:2]) > 59 for p in edge for q, a, b in THREE if min(b, p[5]) > max(a, p[4]))
# however big the fire, never more points than the files hold; the same fire has the same points each time; one behind a wall isn't there
many = [((60 * k, 0, 0), 1, 90) for k in range(16)]
assert abs(len(fire.spots(many, random.Random(3))[1]) - 500) < 16
assert fire.spots(THREE, random.Random(4)) == fire.spots(THREE, random.Random(4))
assert all(p[0][0] < 20 for p in fire.spots(THREE[:1], random.Random(5), lambda p, x: x if x[0] < 20 else None)[1])
assert len(core) == 3 and fire.plume([]) == []
one, = fire.plume(core)
assert list(one[0]) == [0, 0, 0] and one[4:] == (5, 120) and one[:4] == core[0][:4], one
print('fire ground: all passed')

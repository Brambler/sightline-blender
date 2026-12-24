"""Swap the first-person gun for another model on the same bones. A model only has to sit where the original sits and name the
bone each part follows (weapon_offset, bolt/slide, clip/magazine, trigger): the recording then moves it, recoil and reload included."""
import bpy,bmesh,math
from mathutils import Matrix,Vector
class Model:
    def __init__(s): s.V=[];s.F=[];s.MI=[];s.G={};s.mats=[]
    def take(s,bm,bone,mat,M=Matrix()):
        if mat not in s.mats: s.mats.append(mat)
        bmesh.ops.recalc_face_normals(bm,faces=bm.faces); bm.verts.index_update(); n=len(s.V); s.V+=[M@v.co for v in bm.verts]; s.F+=[[n+v.index for v in f.verts] for f in bm.faces]; s.MI+=[s.mats.index(mat)]*len(bm.faces); s.G.setdefault(bone,[]).extend(range(n,len(s.V))); bm.free()
    def bev(s,bm,b,seg=2):
        if b: bmesh.ops.bevel(bm,geom=[e for e in bm.edges if e.calc_face_angle(0)>.5],offset=b,segments=seg,affect='EDGES',clamp_overlap=True)
    def box(s,bone,mat,c,d,b=.002,M=Matrix()):
        bm=bmesh.new(); bmesh.ops.create_cube(bm,size=1); bmesh.ops.scale(bm,vec=d,verts=bm.verts); s.bev(bm,b); s.take(bm,bone,mat,Matrix.Translation(c)@M)
    def slab(s,bone,mat,yz,x0,x1,b=.003):   # a side profile (y,z) given width
        bm=bmesh.new(); f=bm.faces.new([bm.verts.new((x0,y,z)) for y,z in yz]); r=bmesh.ops.extrude_face_region(bm,geom=[f]); bmesh.ops.translate(bm,vec=(x1-x0,0,0),verts=[v for v in r['geom'] if isinstance(v,bmesh.types.BMVert)]); bmesh.ops.recalc_face_normals(bm,faces=bm.faces); s.bev(bm,b); s.take(bm,bone,mat)
    def rod(s,bone,mat,a,b,r,r2=None,n=32,bv=.001):   # a round bar from a to b
        a,b=Vector(a),Vector(b); bm=bmesh.new(); bmesh.ops.create_cone(bm,cap_ends=True,segments=n,radius1=r,radius2=r if r2 is None else r2,depth=(b-a).length); s.bev(bm,bv); s.take(bm,bone,mat,Matrix.Translation((a+b)/2)@(b-a).to_track_quat('Z','Y').to_matrix().to_4x4())
    def ring(s,bone,mat,c,R,r,axis=(0,1,0),n=40,m=12):
        bm=bmesh.new(); g=[[bm.verts.new(((R+r*math.cos(q))*math.cos(p),(R+r*math.cos(q))*math.sin(p),r*math.sin(q))) for q in [2*math.pi*j/m for j in range(m)]] for p in [2*math.pi*i/n for i in range(n)]]
        for i in range(n):
            for j in range(m): bm.faces.new((g[i][j],g[(i+1)%n][j],g[(i+1)%n][(j+1)%m],g[i][(j+1)%m]))
        s.take(bm,bone,mat,Matrix.Translation(c)@Vector(axis).to_track_quat('Z','Y').to_matrix().to_4x4())
    def finish(s,gun,name):
        me=bpy.data.meshes.new(name); me.from_pydata(s.V,[],s.F); [me.materials.append(m) for m in s.mats]; me.polygons.foreach_set('material_index',s.MI); me.polygons.foreach_set('use_smooth',[True]*len(s.F)); me.set_sharp_from_angle(angle=math.radians(32)); me.update()
        o=bpy.data.objects.new(name,me); [c.objects.link(o) for c in gun.users_collection]; o.parent=gun.parent; o.matrix_parent_inverse=gun.matrix_parent_inverse.copy(); o.matrix_basis=gun.matrix_basis.copy()
        for b,i in s.G.items(): o.vertex_groups.new(name=b).add(i,1,'REPLACE')
        a=next(m for m in gun.modifiers if m.type=='ARMATURE'); m=o.modifiers.new('Armature','ARMATURE'); m.object=a.object
        copy_light(gun,o); return o
def copy_light(src,o):
    """The original's animation: the map light sampled under the player, and when this gun is out."""
    for k in src.keys():
        if k=='source_ground_light': o[k]=tuple(src[k])
    if src.animation_data and src.animation_data.action:
        d=o.animation_data_create(); d.action=src.animation_data.action.copy(); d.action_slot=d.action.slots[0]
def vanish(gun): gun.data=bpy.data.meshes.new('gone')   # its own show/hide keys would bring it back
def paint(gun,name,col,metal,rough,coat=0):
    """The gun's own material (so the map lights it the same way) with a plain colour in place of its pictures."""
    m=next(x for x in gun.data.materials if x and x.name.startswith('weapon')).copy(); m.name=name; t=m.node_tree; c=(*col,1)
    P=next(n for n in t.nodes if n.type=='BSDF_PRINCIPLED')
    def fixed(i,v):
        for l in list(i.links): t.links.remove(l)
        i.default_value=v
    fixed(P.inputs['Base Color'],c); fixed(P.inputs['Metallic'],metal); fixed(P.inputs['Roughness'],rough); [t.links.remove(l) for l in list(P.inputs['Normal'].links)]; P.inputs['Coat Weight'].default_value=coat; P.inputs['Coat Roughness'].default_value=.08
    for n in t.nodes:
        if n.type=='GROUP' and 'Diffuse colour' in n.inputs: fixed(n.inputs['Diffuse colour'],c); fixed(n.inputs['Metallic'],metal*.75); fixed(n.inputs['Occlusion'],1.)
    return m
def glow(name,col,power):
    m=bpy.data.materials.new(name); m.use_nodes=True; t=m.node_tree; t.nodes.clear(); e=t.nodes.new('ShaderNodeEmission'); e.inputs[0].default_value=(*col,1); e.inputs[1].default_value=power; o=t.nodes.new('ShaderNodeOutputMaterial'); t.links.new(e.outputs[0],o.inputs[0]); return m
def lamp(gun,bone,p,col,watts,size=.03):   # light from the glowing parts, carried by a bone
    d=bpy.data.lights.new('gun glow','POINT'); d.color=col; d.energy=watts; d.shadow_soft_size=size; o=bpy.data.objects.new('gun glow',d); gun.users_collection[0].objects.link(o); a=next(m for m in gun.modifiers if m.type=='ARMATURE').object; b=a.data.bones[bone]; o.parent=a; o.parent_type='BONE'; o.parent_bone=bone; o.matrix_basis=(b.matrix_local@Matrix.Translation((0,b.length,0))).inverted()@Matrix.Translation(p); copy_light(gun,o)   # and goes out when this gun is put away
def comet(gun):
    """A rifle modelled from nothing, sized to the AK's grip and handguard. Forward is -y, up is z, metres."""
    m=Model(); W=paint(gun,'shell',(.40,.41,.45),0,.34,.5); K=paint(gun,'plate',(.11,.12,.15),.3,.42); D=paint(gun,'frame',(.035,.04,.055),.6,.38); O=paint(gun,'accent',(.95,.22,.02),0,.3,.5); S=paint(gun,'steel',(.45,.47,.52),1,.22); C=glow('core',(.05,.75,1),9); w='weapon_offset'
    m.slab(w,D,[(.075,.028),(.06,.066),(-.235,.066),(-.235,.012),(-.13,.006),(-.09,.012),(.0,.012)],-.019,.019)                      # frame
    m.slab(w,W,[(.105,.052),(.085,.098),(.02,.113),(-.09,.113),(-.09,.098),(-.205,.098),(-.235,.082),(-.235,.056),(-.06,.05),(-.03,.036),(.06,.036)],-.024,.024,.005)   # shell
    m.slab(w,O,[(.045,.0725),(-.035,.0725),(-.04,.0675),(.05,.0675)],-.0258,.0258,.0008)                                                    # stripe
    m.slab(w,W,[(-.225,.074),(-.43,.066),(-.445,.05),(-.43,.02),(-.27,.012),(-.225,.018)],-.024,.024,.007)                              # handguard, where the left hand holds
    for y in(-.27,-.30,-.33,-.36,-.39): m.box(w,D,(0,y,.045),(.0505,.009,.03),.002)
    m.rod(w,C,(0,-.53,.093),(0,-.225,.093),.0085)                                                                                         # glowing core and its coils
    for i in range(9): m.ring(w,S if i%2 else O,(0,-.25-.03*i,.093),.0155,.0042)
    for x in(-.017,.017): m.rod(w,S,(x,-.545,.074),(x,-.225,.074),.004)
    m.slab(w,W,[(-.44,.112),(-.70,.104),(-.715,.092),(-.52,.081),(-.505,.1),(-.44,.1)],-.011,.011,.003); m.slab(w,D,[(-.42,.05),(-.69,.056),(-.71,.066),(-.52,.074),(-.42,.066)],-.011,.011,.003)   # two rails
    m.rod(w,C,(0,-.70,.0785),(0,-.52,.0785),.0032); m.ring(w,O,(0,-.655,.079),.0275,.005); m.ring(w,D,(0,-.60,.079),.0275,.004)
    m.slab(w,D,[(-.012,.02),(.028,.02),(.052,-.078),(.045,-.09),(.016,-.088),(.006,-.075)],-.0145,.0145,.005)                            # grip, where the right hand holds
    m.slab(w,D,[(-.012,.014),(-.092,.014),(-.092,.008),(-.082,-.014),(-.012,-.014),(-.012,-.008),(-.077,-.008),(-.085,.008),(-.012,.008)][:6]+[(-.012,-.008),(-.077,-.008),(-.084,.008),(-.012,.008)],-.005,.005,0)
    m.slab('trigger',O,[(-.05,.03),(-.06,.03),(-.066,.0),(-.058,-.006),(-.052,.006)],-.004,.004,.001)
    m.slab(w,W,[(.09,.086),(.27,.092),(.285,.08),(.285,-.02),(.262,-.028),(.262,.06),(.1,.058)],-.0125,.0125,.004); m.slab(w,D,[(.07,.04),(.262,-.018),(.262,-.004),(.085,.054)],-.008,.008,.002); m.box(w,O,(0,.291,.032),(.032,.012,.118),.004)   # stock
    m.slab('clip',D,[(-.125,.045),(-.215,.045),(-.23,-.09),(-.222,-.1),(-.148,-.1),(-.138,-.09)],-.012,.012,.004)                          # energy cell, comes out in a reload
    for i in range(4): m.box('clip',C,(0,-.176-.0035*i,.0-.024*i),(.0255,.055,.009),.002)
    m.box('clip',O,(0,-.185,-.103),(.029,.092,.009),.003)
    m.slab('bolt',O,[(-.10,.112),(-.10,.124),(-.185,.124),(-.2,.112),(-.2,.099),(-.10,.099)],-.0135,.0135,.003)                            # slider, kicks back with every shot
    for y in(-.118,-.128,-.138): m.box('bolt',D,(0,y,.1245),(.022,.0045,.003),.001)
    m.box(w,D,(0,-.02,.118),(.018,.075,.01),.002); m.ring(w,D,(0,-.045,.144),.0195,.0035); m.ring(w,C,(0,-.045,.144),.0145,.0009); m.rod(w,C,(0,-.0455,.144),(0,-.0445,.144),.0013,bv=0)   # sight
    for q in(1,-1):   # panels, vents and screws on both sides
        X=lambda a,b:(min(q*a,q*b),max(q*a,q*b))
        m.slab(w,K,[(.07,.062),(.055,.079),(-.05,.079),(-.062,.066),(-.05,.056)],*X(.0235,.0253),.0008); m.slab(w,K,[(-.085,.093),(-.2,.093),(-.222,.08),(-.222,.062),(-.1,.056),(-.075,.07)],*X(.0235,.0252),.0008)
        for k in range(5): m.slab(w,C,[(-.105-.02*k,.086),(-.111-.02*k,.086),(-.119-.02*k,.066),(-.113-.02*k,.066)],*X(.0245,.0257),.0004)
        for y,z in((.062,.0705),(-.054,.0705),(.085,.066),(.008,.104),(-.075,.104),(-.075,.06),(-.226,.09)): m.rod(w,S,(q*.0235,y,z),(q*.0256,y,z),.0026,n=6,bv=.0004)
        m.slab(w,O,[(.098,.09),(.03,.108),(.022,.108),(.09,.09)],*X(.0235,.0246),.0004); m.slab(w,W,[(-.02,.05),(-.03,.034),(-.2,.028),(-.215,.05)],*X(.0185,.0215),.0015); m.box(w,O,(q*.0222,-.16,.039),(.002,.05,.004),.0006)
    lamp(gun,w,(0,-.36,.135),(.05,.75,1),.22); lamp(gun,'clip',(.03,-.18,-.04),(.05,.75,1),.05); o=m.finish(gun,'comet rifle'); vanish(gun); return o
def parts_ak(gun):
    """CS2's own AK with its magazine swapped for a drum, plus a suppressor, a sight and new paint on the old metal."""
    m=Model(); D=paint(gun,'black',(.02,.02,.024),.5,.36); G=paint(gun,'gold',(1,.62,.16),1,.2); P=paint(gun,'purple',(.13,.02,.34),.5,.3,.7); R=glow('dot',(1,.03,.02),14); w='weapon_offset'
    m.rod(w,P,(0,-.90,.0585),(0,-.655,.0585),.0215); [m.ring(w,G,(0,y,.0585),.0215,.0022) for y in(-.885,-.70,-.672)]; m.rod(w,D,(0,-.904,.0585),(0,-.90,.0585),.009)
    m.rod('clip',P,(-.031,-.205,-.075),(.031,-.205,-.075),.066,n=64,bv=.004)
    for x in(-.032,.032): m.ring('clip',G,(x,-.205,-.075),.05,.0028,(1,0,0)); m.rod('clip',G,(x*.97,-.205,-.075),(x*1.12,-.205,-.075),.013)
    for k in range(6): a=k*math.pi/3; [m.rod('clip',D,(x*.97,-.205+.034*math.cos(a),-.075+.034*math.sin(a)),(x*1.06,-.205+.034*math.cos(a),-.075+.034*math.sin(a)),.0055,n=20) for x in(-.032,.032)]
    m.box(w,D,(0,-.10,.098),(.02,.075,.012),.002); m.rod(w,P,(0,-.135,.118),(0,-.07,.118),.0145,n=48,bv=.0015); [m.ring(w,G,(0,y,.118),.0143,.0014) for y in(-.133,-.072)]; m.rod(w,D,(0,-.0705,.118),(0,-.0685,.118),.012); m.ring(w,R,(0,-.0684,.118),.0055,.0005); m.rod(w,R,(0,-.0685,.118),(0,-.0678,.118),.0013,bv=0)
    # the original mesh: lower magazine cut away, wood and steel recoloured through its own pictures
    me=gun.data=gun.data.copy(); bm=bmesh.new(); bm.from_mesh(me); g=gun.vertex_groups['clip'].index; dl=bm.verts.layers.deform.active; bmesh.ops.delete(bm,geom=[v for v in bm.verts if v[dl].get(g,0)>.5 and v.co.z<-.03],context='VERTS'); bm.to_mesh(me); bm.free()
    mt=next(x for x in me.materials if x and x.name.startswith('weapon')).copy(); me.materials[[i for i,x in enumerate(me.materials) if x and x.name.startswith('weapon')][0]]=mt; t=mt.node_tree
    for l in list(t.links):
        if l.from_node.type=='TEX_IMAGE' and l.to_socket.name in('Base Color','Diffuse colour'):
            h=t.nodes.new('ShaderNodeHueSaturation'); h.inputs['Hue'].default_value=.22; h.inputs['Saturation'].default_value=2.1; h.inputs['Value'].default_value=1.7; t.links.new(l.from_socket,h.inputs['Color']); t.links.new(h.outputs[0],l.to_socket)
    return m.finish(gun,'ak parts')
def recolour(gun,hue,sat,val,cut=None):
    """The original mesh, painted through its own pictures; cut(vertex, weight per bone) says which parts go."""
    me=gun.data=gun.data.copy()
    if cut:
        bm=bmesh.new(); bm.from_mesh(me); dl=bm.verts.layers.deform.active; N={g.index:g.name for g in gun.vertex_groups}; bmesh.ops.delete(bm,geom=[v for v in bm.verts if cut(v.co,N[max(v[dl].items(),key=lambda q:q[1])[0]])],context='VERTS'); bm.to_mesh(me); bm.free()
    k=next(i for i,x in enumerate(me.materials) if x and x.name.startswith('weapon')); mt=me.materials[k]=me.materials[k].copy(); t=mt.node_tree
    for l in list(t.links):
        if l.from_node.type=='TEX_IMAGE' and l.to_socket.name in('Base Color','Diffuse colour'):
            n=t.nodes.new('ShaderNodeMix'); n.data_type='RGBA'; n.blend_type='MULTIPLY'; n.inputs['Factor'].default_value=1; h=t.nodes.new('ShaderNodeHueSaturation'); h.inputs['Saturation'].default_value=sat; h.inputs['Value'].default_value=val; t.links.new(l.from_socket,h.inputs['Color']); c=[i for i in n.inputs if i.type=='RGBA']; c[1].default_value=(*hue,1); t.links.new(h.outputs[0],c[0]); t.links.new(next(o for o in n.outputs if o.type=='RGBA'),l.to_socket)
def parts_mp9(gun):
    """CS2's own MP9 with a clear magazine full of lit rounds, a suppressor, a sight and new paint."""
    m=Model(); D=paint(gun,'black',(.02,.02,.024),.5,.36); G=paint(gun,'gold',(1,.62,.16),1,.2); T=paint(gun,'teal',(.0,.30,.29),.2,.3,.6); A=glow('rounds',(1,.33,.03),7); R=glow('dot',(1,.03,.02),14); w='weapon_offset'
    m.rod(w,T,(0,-.495,.1305),(0,-.315,.1305),.0185); [m.ring(w,G,(0,y,.1305),.0186,.002) for y in(-.485,-.335)]; [m.ring(w,D,(0,-.36-.02*k,.1305),.0183,.0016) for k in range(6)]; m.rod(w,D,(0,-.499,.1305),(0,-.495,.1305),.008)
    for x in(-.0125,.0125): m.slab('clip',T,[(-.150,.01),(-.108,.01),(-.106,-.115),(-.148,-.115)],x-.0015,x+.0015,.0006)                      # two cheeks, open at front and back
    m.box('clip',D,(0,-.1475,-.052),(.022,.004,.122),.001); m.box('clip',D,(0,-.1085,-.052),(.022,.004,.122),.001); m.box('clip',G,(0,-.128,-.119),(.031,.05,.011),.003)
    for k in range(9):
        z=.0-.0125*k
        for x in(-.0142,.0142): m.box('clip',A,(x,-.128,z),(.0012,.026,.006),.0005)
        m.box('clip',A,(0,-.1498,z),(.012,.0012,.006),.0005)
    m.box(w,D,(0,-.17,.166),(.022,.06,.010),.002); m.ring(w,D,(0,-.165,.189),.0185,.0032); m.ring(w,G,(0,-.1622,.189),.0185,.0012); m.ring(w,R,(0,-.165,.189),.0045,.0005); m.rod(w,R,(0,-.1655,.189),(0,-.1645,.189),.0011,bv=0)
    lamp(gun,'clip',(.03,-.13,-.05),(1,.33,.03),.05); recolour(gun,(.25,1.,.95),.5,1.9,lambda c,b:b=='clip' and c.z<.012); return m.finish(gun,'mp9 parts')
def pulse(gun):
    """A pistol modelled from nothing on the Glock's bones: the slide kicks back, the cell drops out in the reload."""
    m=Model(); W=paint(gun,'shell',(.40,.41,.45),0,.34,.5); D=paint(gun,'frame',(.035,.04,.055),.6,.38); O=paint(gun,'accent',(.95,.22,.02),0,.3,.5); S=paint(gun,'steel',(.45,.47,.52),1,.22); C=glow('core',(.05,.75,1),9); w='weapon_offset'
    m.slab(w,D,[(.038,.05),(-.165,.05),(-.172,.043),(-.165,.030),(-.095,.030),(-.075,.036),(-.03,.036),(.012,.036),(.036,.042)],-.0125,.0125,.002)                 # frame
    m.slab(w,W,[(-.168,.047),(-.178,.041),(-.17,.026),(-.10,.026),(-.09,.034),(-.10,.047)],-.0145,.0145,.003); m.box(w,C,(0,-.135,.0255),(.012,.05,.0016),.0006)
    m.slab(w,D,[(-.036,.04),(.012,.04),(.017,.02),(.037,-.027),(.027,-.031),(-.018,-.034)],-.0145,.0145,.005)                                                    # grip, where the hand closes
    for x in(-.0143,.0143): m.slab(w,O,[(-.022,.026),(.006,.026),(.024,-.02),(-.004,-.024)],min(x,x*1.06),max(x,x*1.06),.0004)
    m.slab(w,D,[(-.036,.012),(-.036,.007),(-.088,.007),(-.093,.012),(-.089,.034),(-.084,.034),(-.0875,.012)],-.004,.004,0)                                             # trigger guard
    m.slab('trigger',O,[(-.043,.036),(-.052,.036),(-.055,.013),(-.050,.012),(-.045,.026)],-.0035,.0035,.0008)
    m.slab('slide',W,[(.036,.0535),(.038,.066),(.03,.077),(-.06,.080),(-.150,.077),(-.166,.066),(-.164,.0535)],-.0135,.0135,.003)                                # slide
    m.slab('slide',O,[(.012,.0785),(.012,.083),(-.05,.085),(-.14,.081),(-.14,.076)],-.004,.004,.001); m.rod('slide',S,(0,-.171,.0655),(0,-.150,.0655),.0085); m.rod('slide',C,(0,-.1715,.0655),(0,-.168,.0655),.0052,bv=0)
    for q in(1,-1):
        for k in range(6): m.box('slide',D,(q*.0136,.028-.006*k,.0655),(.0012,.0028,.016),.0003)
        m.box('slide',C,(q*.0137,-.085,.066),(.0012,.075,.0035),.0004); m.box('slide',O,(q*.0137,-.085,.0585),(.0010,.075,.002),.0003)
    m.box('slide',D,(0,.026,.082),(.014,.006,.008),.001); [m.box('slide',C,(x,.0293,.0835),(.0022,.0008,.0022),0) for x in(-.0042,.0042)]
    m.slab('magazine',S,[(-.037,.048),(-.009,.052),(.019,-.028),(-.009,-.032)],-.009,.009,.002); m.slab('magazine',C,[(-.0375,.03),(-.034,.03),(-.012,-.03),(-.0155,-.03)],-.0055,.0055,.0005)
    for q in(1,-1): m.slab('magazine',C,[(-.02,.030),(-.012,.031),(.009,-.026),(.001,-.027)],min(q*.0088,q*.0098),max(q*.0088,q*.0098),.0003)
    m.slab('magazine',O,[(-.014,-.031),(.025,-.026),(.028,-.034),(-.012,-.053),(-.017,-.047)],-.0135,.0135,.003)
    lamp(gun,'magazine',(.02,.01,-.05),(.05,.75,1),.02); lamp(gun,w,(0,-.13,.0),(.05,.75,1),.03); o=m.finish(gun,'pulse pistol'); vanish(gun); return o
DESIGNS={'comet':comet,'parts_ak':parts_ak,'parts_mp9':parts_mp9,'pulse':pulse}; ON={'parts_mp9':'mp9','pulse':'glock'}

"""Every effect and fix has its own switch and values here. The defaults aim at CS2's picture. A JSON file changes only what it names:
{"flash": {"on": false}, "render": {"samples": 128}}"""
import json,copy
DEFAULTS=dict(
 map=dict(tint_masks=True,second_layer=True,steam=True,metal=True,overlay_tint=True,no_tint=True,self_lit=True,doubled_cards=False),  # map material layers the importer leaves out; doubled_cards: part fences and grass whose two sides lie in one place; the worker does that for every kind of shot
 gun=dict(on=True,shrink=None,custom=None),                 # shrink: depth squeeze, None = from the two lenses
 # light. samples: the light CS2 stores through the map, for the gun, players and props; off = the ground below them. gun: its strength on the
 # gun. smooth: frames. bounces: 0, because the stored light already holds what the walls give back
 # once: don't let walls lit by stored light light their neighbours again. sun_shine: the sun's shine on those walls (stored_light.py)
 # tree: Cycles' light tree. Among a map's two hundred lamps it all but misses the flash's light on the gun: a third of it on the glove, a tenth on the thumb
 light=dict(gun_apart=False,samples=True,gun=1.,smooth=9,bounces=0,once=True,sun_shine=True,tree=False),
 # shadows in the map's baked sunlight. reach: how far to look towards the sun, lift: gap above the surface, both in metres
 sun_shadows=dict(on=True,players=True,props=True,cables=True,world=True,cutouts=['chainlink','fence','grating','railing','wires'],through=4,edge=[.1,.45],reach=150.,lift=.01),
 # smoke. shape: the outline the recorded cells give, padded and softened by so many cells, never further than `reach` cells from one; false: the importer's round dome
 # tint: how much of the team colour in the recording to keep; CS2's own picture shows none of it. density: times the importer's. edge: where the soft rim starts and where the smoke is full
 # white: how much sun it passes on, red green blue; sun: the sun's strength on smoke alone. sky, fill: the light it gives off by itself, at its top and everywhere, in `color`; more of it hides the sun's shading
 # top: how closely that light keeps to the top. indoors: how much of `sky` is left for a cloud with a ceiling above it
 # local: how much of CS2's stored light at the cloud goes into its colours, 0 to 1, against the daylight they were measured in. room: the soft light from above that a cloud under a roof gets, how wide it is in degrees, and its even glow. shape.opens: seconds from the demo's mark until the first puff, how big the first ball gets (cells) and how fast, and from when to when it spreads
 # detail, drift: how fine the billows are and how far they push the rim. wisps: loose streaks CS2 doesn't show
 smoke=dict(on=True,wisps=False,shape=dict(on=True,flat=1.7,reach=16.,pad=2.,soft=1.1,opens=dict(on=True,wait=.5,ball=7.2,rise=.12,wide=[.7,1.6])),edge=[0.,.65],tint=0.,density=2.4,white=[.615,.765,1.],sun=1.65,sky=1.2,top=6.,indoors=.18,fill=0.,color=[.53,.56,.62],bright=1.,detail=5.,drift=1.3,local=1.,pocket=[.3,.95],team=.8,daylight=[.428,.562,.704],room=dict(on=True,light=12.,lamplit=.35,wide=35.,fill=.18)),
 # a molotov's flames from CS2's files (cs2), else the importer's. strength: how bright one flame is, indoors: how many times that in lamplight, burst_strength when the bottle breaks. clear: how far you see through a flame, 0-1
 # fill, edge: how many flames between the patches and round the edge; size: 1 is what CS2's files say, burst_size: the same when the bottle breaks, ground_size: how big those between are; light: watts of each patch's lamp, shine: how much of it shows as a highlight
 fire=dict(on=True,cs2=True,strength=.9,tint=[1.,1.04,.55],indoors=1.,burst_strength=4.,edge_strength=.1,halo=1.,size=1.,burst_size=.75,ground_size=1.,clear=0.,glow=2.,fill=1.,edge=1.,pull=False,soft=True,burst=True,cools=[.45,.7],gone=[.7,.95],light=25.,shine=.15,light_color=[1.,.62,.32],light_up=20.,flicker=.2,seed=6),
 # cs2: the gun's own effect from the game, a new pick of flames and streaks each shot; its strength, size, wide halo and how long to follow it. simple: one round flame, set by the second line
 flash=dict(on=True,cs2=dict(on=True,strength=.75,size=.9,drift=.3,glow=.05,steady=0.,play=1.,late=1.,late_size=1.,tint=[1.,1.,1.],first=.75,first_pistol=.35,smoke_light=.35,streak=[.6,2.4],streak_pale=0.,streak_start=.5,streak_life=0.,haze=0.,haze_size=8.,haze_color=[1.,.45,.25],weak=0.,weak_look=dict(strength=.13,size=2.3,tint=[1.,.5,.4]),weak_first=dict(strength=.04,tint=[1.,.75,.25]),haze_vary=[.5,1.2],near=None,seconds=.12,seed=4,always=['ak47'],
  guns=dict(ak47=dict(size=.57,drift=.08,glow=0.,steady=.062,play=.55,late=.3,late_size=.6,tint=[1.,1.2,.8],haze=.5,haze_size=10.,haze_color=[1.,.72,.32],weak=.3),
   mp9=dict(strength=.6,glow=0.,near=[1.9,3.],steady=.031,late=.3,streak=[.65,3.5],streak_pale=.3,streak_start=.05,streak_life=.05,seconds=.063))),   # what was matched to CS2 for one gun; steady: seconds its flame stands before it drops; streak: size and brightness of the pale side streaks, streak_pale: how much whiter, near: size and brightness of the short yellow streak at the muzzle (None: as the side streaks), streak_start: how far on they are in the first frame, streak_life: seconds they last at least; weak: share of the shots that only give a large, dim, red puff, weak_look: how that looks
  silenced=.2,strength=2.8,size=.085,power=[.55,1,1,.8,.3,.12],grow=[.6,1,1.15,1.1,.9,.8],cards=[[0,1.],[.75,.7],[1.5,.45]],seed=4),
 # the flash's light, as CS2's own effect files have it: at the muzzle or beside it (`at`, in units: ahead, left, up; None: read from the gun's effect, with a new place each shot), no shadows. watts, color and fade: beside CS2 on the full map, MP9 (the default) and AK; Linear watts and Quadratic watts can't be compared
 # power: its strength in each frame from the shot on, at 64 frames a second.
 flash_light=dict(on=True,watts=8.,power=[0.,1.,1.,1.],guns=dict(ak47=dict(watts=40.,color=[1,.32,.12],fade='Linear')),color=[1,.38,.1],radius=.02,fade='Quadratic',gun_only=True,shadow=False,at=None),
 # path: where a casing is in the picture (right, down; 0 to 1), frame by frame. later: the same for a gun's shots within `burst` seconds of the last one, when it has kicked up; vary: how much they differ
 casing=dict(on=True,none=['revolver'],later=dict(ak47=[[.816,.595],[.878,.526],[.937,.460],[.980,.404],[1.03,.350],[1.08,.300],[1.13,.250]]),burst=.2,vary=.12,delay=2,distance=.46,drift=.02,spin=.55,path=[[.800,.667],[.840,.550],[.877,.430],[.925,.325],[.975,.230],[1.03,.140],[1.09,.06]],color=[.42,.27,.09],
   sizes=dict(ak47=[.039,.0057,.0043],mp9=[.019,.0050,.0049],glock=[.019,.0050,.0049],ssg08=[.051,.0060,.0044]),default=[.045,.0048,.0034]),   # length, radius, neck radius in metres
 tracer=dict(on=True,color=[1,.86,.6],strength=2.2,radius=.0065,taper=.12,parts=[[.08,.99,.8],[.5,1,.15]],others=True,late=1,ticks_ahead=1,others_radius=.0026,others_speed=20500.,others_first=1.9,others_trail=[5.5,8.5,10.],others_strength=.26),   # parts: from, to (share of the way), opacity, per frame. taper keeps the near end as thin in the picture as the far one. others: the other players' shots too, `late` frames after the shot; ticks_ahead: from the demo's bullet to the picture. others_speed: units a second, from CS2's rifle streak; others_first: how many frames it has flown when it first shows; others_trail: its length in metres, frame by frame
 # bullet hits from CS2's own particle files. sparks: brightness; glow: how much of the wide halo CS2 only draws for its bloom; layers: how many see-through cards may overlap; seconds: how long to follow each hit
 impacts=dict(on=True,particles=True,holes=True,hole_size=1.,sparks=1.,glow=.2,chip_size=1.2,dust=.5,seconds=1.5,layers=64,seed=5),
 explosion=dict(on=True,bloom=.6,fire=1.,hot=30.,light=400.,light_color=[1.,.2,.03],light_seconds=.225,light_walls=False,cools=[.3,.72],thins=None,glow=.2,soft=True,reach=14.,seconds=3.,seed=8),   # a grenade's blast: soft: fades out in front of the ground and walls as in CS2, reach: for what lies this many metres round it; how bright its fire is, how much brighter in its first moments, the light it throws (watts) and for how long, from when to when it dies down and its smoke thins out (seconds after the bang, measured from a recording), its wide halo
 scorch=dict(on=True,strength=1.,seed=3),
 blood=dict(on=True,cs2=True,brightness=6.,cloud_size=1.6,cloud_time=1.5,wall=2,floor=1,size_on_wall=1.8,spread=.07,reach=14.,   # cs2: the game's own effect and splatter; False: the simple one, set by what follows
  color=[.27,.003,.005],front=17,size=.50,density=1.9,frames=14,drops=22,drop_size=.018,drop_frames=30,seed=7),
 render=dict(samples=32,percent=50,denoise=True,textures=0))   # textures: Blender's own limit, largest side in pixels, 0 = none. Only for a scene without a map: it shrinks the map's stored light too, which gives blue patches
GUNS=(('flash.cs2.guns.',DEFAULTS['flash']['cs2']),('flash_light.guns.',DEFAULTS['flash_light']))   # a gun may have its own value for anything in its group
def merge(d=None):
    """The defaults with d's values over them, however deep. A name that isn't a setting is an error."""
    def over(a,b,where):
        for k,v in b.items():
            if k not in a and where not in('casing.sizes.','flash.cs2.guns.','flash_light.guns.','casing.later.') and not any(where.startswith(w) and k in g and k!='guns' for w,g in GUNS): raise ValueError(f'unknown setting {where}{k}')
            if k not in a and any(where==w for w,_ in GUNS): a[k]={}
            if isinstance(a.get(k),dict) and isinstance(v,dict): over(a[k],v,where+k+'.')
            else: a[k]=v
        return a
    return over(copy.deepcopy(DEFAULTS),d or {},'')
def load(file=None): return merge(json.load(open(file,encoding='utf8')) if file else None)

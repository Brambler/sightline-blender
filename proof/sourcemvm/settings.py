"""Every effect and fix has its own switch and values here. The defaults aim at CS2's picture. A JSON file changes only what it names:
{"flash": {"on": false}, "render": {"samples": 128}}"""
import json,copy
DEFAULTS=dict(
 map=dict(tint_masks=True,second_layer=True,steam=True),      # map material layers the importer leaves out
 gun=dict(on=True,shrink=None,custom=None),                 # shrink: depth squeeze, None = from the two lenses
 # light. samples: the light CS2 stores through the map, for the gun, players and props; off = the ground below them. gun: its strength on the
 # gun. smooth: frames. bounces: 0, because the stored light already holds what the walls give back
 light=dict(samples=True,gun=1.,smooth=9,bounces=0),
 # smoke. tint: how much of the team colour in the recording to keep; CS2's own picture shows none of it. density: times the importer's.
 # white: how much sun it passes on. sky, fill: the light it gives off by itself, at its top and everywhere, in `color`; more of it hides the sun's shading
 smoke=dict(on=True,tint=0.,density=4.,white=.95,sky=.4,fill=0.,color=[.88,1.,1.15],bright=1.), fire=dict(on=True),
 flash=dict(on=True,silenced=.2,strength=2.8,size=.085,power=[.55,1,1,.8,.3,.12],grow=[.6,1,1.15,1.1,.9,.8],cards=[[0,1.],[.75,.7],[1.5,.45]],seed=4),
 flash_light=dict(on=True,watts=14.,color=[1,.5,.18],radius=.02),
 casing=dict(on=True,none=['revolver'],delay=2,distance=.46,drift=.02,spin=.55,path=[[.800,.667],[.840,.550],[.877,.430],[.925,.325],[.975,.230],[1.03,.140],[1.09,.06]],color=[.42,.27,.09],
   sizes=dict(ak47=[.039,.0057,.0043],mp9=[.019,.0050,.0049],glock=[.019,.0050,.0049],ssg08=[.051,.0060,.0044]),default=[.045,.0048,.0034]),   # length, radius, neck radius in metres
 tracer=dict(on=True,color=[1,.86,.6],strength=2.2,radius=.0065,taper=.12,parts=[[.08,.99,.8],[.5,1,.15]]),   # parts: from, to (share of the way), opacity, per frame. taper keeps the near end as thin in the picture as the far one
 blood=dict(on=True,color=[.27,.003,.005],front=17,size=.50,density=1.9,frames=14,drops=22,drop_size=.018,drop_frames=30,seed=7),
 render=dict(samples=32,percent=50,denoise=True,textures=0))   # textures: largest side in pixels, 0 = as imported
def merge(d=None):
    s=copy.deepcopy(DEFAULTS)
    for k,v in (d or {}).items():
        if k not in s: raise ValueError(f'unknown setting "{k}"; known: {", ".join(s)}')
        bad=set(v)-set(s[k])
        if bad: raise ValueError(f'unknown value(s) {sorted(bad)} in "{k}"; known: {", ".join(s[k])}')
        s[k].update(v)
    return s
def load(file=None): return merge(json.load(open(file,encoding='utf8')) if file else None)

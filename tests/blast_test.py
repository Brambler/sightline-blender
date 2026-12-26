"""A blast's cards: how big ones fade near the camera, the holes in the smoke, and its first moments. Plain Python: python tests/blast_test.py"""
import os,sys,math,types
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','addon','pov'))
for m in('bpy','impacts','fire'): sys.modules.setdefault(m,types.ModuleType(m))
sys.modules['fire'].cooling=lambda age,E:(1,1); sys.modules['fire'].halo=lambda *a:a
import fx_sim as F,explosion as X
def layer(**k): return dict(m_vecTexturesInput=[dict(m_hTexture='smoke.vtex'),dict(m_hTexture='smoke_wisp_breakup_01_tile.vtex',m_nTextureBlendMode='SPRITECARD_TEXTURE_BLEND_SUBTRACT',m_flTextureBlend=dict(m_nType='PF_TYPE_COLLECTION_AGE',m_nMapType='PF_MAP_TYPE_REMAP_BIASED',m_flInput0=0.,m_flInput1=1.5,m_flOutput0=.125,m_flOutput1=1.,m_flBiasParameter=.5),m_TextureControls=dict(m_flFinalTextureUVRotation=40.,m_nPerParticleRotation='SPRITECARD_TEXTURE_PP_SCALE_SHADER_EXTRA_DATA1',m_nPerParticleScale='SPRITECARD_TEXTURE_PP_SCALE_SHADER_EXTRA_DATA1',m_bRandomizeOffsets=True),**k)])
w=[F.wisps(layer(),a,.3,1.5) for a in(0,.3,.75,1.5,9)]; much=[x[2] for x in w]
assert w[0][1] and much[0]==.125 and much[-1]==much[-2]==1 and much==sorted(much) and much[2]>.6,much   # fast at first
assert w[0][3]==1.5 and abs(w[0][4]-math.radians(60))<1e-9 and all(0<=v<1 for v in w[0][5]),w[0]
assert F.wisps(layer(),1,.3)[5]!=F.wisps(layer(),1,.31)[5]   # each card its own place in the picture
assert F.wisps(layer(m_bEnabled=False),1,.3) is None and F.wisps({},1,.3) is None and F.wisps(dict(m_vecTexturesInput=None),1,.3) is None
h=[X.hot(a,30.) for a in(0,.1,.2,.4)]; assert h[0]==31 and h==sorted(h,reverse=True) and h[-1]<1.5,h
assert F.Burst.wisps is False   # other effects go on without it
print('blast: ok')

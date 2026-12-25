"""Needs only Python. python lamp_shine_test.py [a map's default_ents.vents]"""
import sys,math,lamp_shine as s
T='''====0====
classname light_rect
directlight 1
bakespeculartocubemaps "true"
size_params [ 12.0449, 44.0, 0.15 ]
origin [ 1.0, 2.0, -3.5 ]
angles [ 90.0, 0.0, 0.0 ]
brightness -0.738281
colormode 1
colortemperature 13071.0
====1====
classname light_barn
directlight 1
bakespeculartocubemaps 1
bakespeculartocubemaps_size [ 5.0, 30.0, 0.0 ]
size_params [ 5.6, 31.0, 0.5 ]
origin [ 0.0, 0.0, 0.0 ]
angles [ 90.0, 0.0, 0.0 ]
brightness 1.0
colormode 0
color [ 255, 0, 0 ]
====2====
classname light_barn
directlight 3
bakespeculartocubemaps 1
bakespeculartocubemaps_size [ 5.0, 30.0, 0.0 ]
size_params [ 5.6, 31.0, 0.5 ]
origin [ 0.0, 0.0, 0.0 ]
angles [ 90.0, 0.0, 0.0 ]
'''
L=s.lamps(T); assert len(L)==2,L; a,b=L; assert a[0]==[1.,2.,-3.5] and a[2:4]==(12.0449,44.) and a[4]==0 and a[6]==13071.; assert abs(48/35-4*a[2]*a[3]*.0254**2)<.02   # candelas / nits of that lamp on Nuke: the sides are half widths
assert b[4]==2 and b[5]==2 and b[6]==[1.,0,0] and abs(s.glow(*b[2:6])-math.pi*2*102**2/600)<1e-9
if len(sys.argv)>1: L=s.lamps(open(sys.argv[1],encoding='utf8',errors='replace').read()); g=sorted(s.glow(*x[2:6]) for x in L); print('lamps',len(L),'glow from %.1f by way of %.1f to %.1f'%(g[0],g[len(g)//2],g[-1])) if L else print('no lamps')
print('lamp_shine: all passed')

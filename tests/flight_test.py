"""An opponent's streak over the frames it shows, against what CS2's recordings showed. Run with plain Python."""
import os,sys; sys.path.insert(0,os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),'addon','pov'))
from unittest.mock import MagicMock
for n in('bpy','mathutils'): sys.modules.setdefault(n,MagicMock())
import hits,settings
T=settings.DEFAULTS['tracer']; step=T['others_speed']*.0254/64; go=lambda L,k=1:[(a*L,b*L) for a,b in hits.flight(L,step*k,T['others_first'],T['others_trail'])]
assert abs(step-8.14)<.01                                    # metres a frame at 64 frames a second
far=go(60); assert 9.5<=far[0][0]<=11 and 15<=far[0][1]<=16   # seen from 16.7 m away: 10 to 15.5 m on its first frame
assert 14.5<=far[1][0]<=15.5 and far[1][1]>16.7              # and from about 15 m to past the camera on the next
assert all(b[1]<=60 for b in far) and all(a[0]<b[0] for a,b in zip(far,far[1:])) and far[-1][1]==60
assert len(go(14))==1 and go(14)[0][1]==14                   # a shooter 14 m off, as in the AK clip: one frame
assert go(5)==[(0,5)]                                        # one that lands at once still shows once
print('flight ok',[tuple(round(x,1) for x in p) for p in far])

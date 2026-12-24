"""Shots and bullets must pair up shot for shot, also when the clip starts in the middle of a burst. python tests/line_up_test.py"""
import ast,glob,json,math,os
s=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','addon','pov','impacts.py'),encoding='utf8').read(); g={'math':math}
exec(compile(ast.Module([n for n in ast.parse(s).body if isinstance(n,ast.FunctionDef) and n.name=='line_up'],[]),'impacts','exec'),g); line_up=g['line_up']
def bullet(i,t): return (t,(i*2.,0.,0.),(0.,90+i*.3))
ticks=[1000+round(i*6.4) for i in range(17)]; B=[bullet(i,t) for i,t in enumerate(ticks)]
for off in (0,1,3,13,20):
    S=[(t+off,(i*2.+.1,0.,0.),(0.,92+i*.3)) for i,t in enumerate(ticks)]
    for a,b in ((0,17),(4,17),(0,9),(5,8)):
        got,o,w=line_up(S[a:b],B); assert w is None and got==list(range(a,b)) and abs(o-off)<=1,(off,a,b,got,o,w)
# someone else's gun at the same beat, and a shot the demo has no bullet for
other=[(t+1,(500.,0.,0.),(0.,90.)) for t in ticks]; got,o,w=line_up([(t+1,(i*2.,0.,0.),(0.,90.)) for i,t in enumerate(ticks)],sorted(other+B)); assert w is None and len(set(got))==17 and all(sorted(other+B)[i][1][0]<100 for i in got)
S=[(t+1,(i*2.,0.,0.),(0.,90+i*.3)) for i,t in enumerate(ticks)]; got,o,w=line_up(S+[(1500,(0.,0.,0.),(0.,90.))],B); assert w is None and got==list(range(17))+[None],got
# standing still: a whole burst is certain by its ends, the middle of one is not, and then nothing is guessed
still=[(t,(0.,0.,0.),(0.,90.)) for t in range(1000,1100,6)]; got,o,w=line_up([(t+1,p,a) for t,p,a in still],still); assert w is None and got==list(range(len(still))),(got,o,w)
got,o,w=line_up([(t+1,p,a) for t,p,a in still[5:9]],still); assert w and got==[None]*4,(got,o,w)
# the wrong demo, and most shots without a bullet
got,o,w=line_up([(t,(900.,0.,0.),a) for t,p,a in B],B); assert w and got==[None]*17; got,o,w=line_up(S,B[:5]); assert w and got==[None]*17,(got,w)
assert line_up([],[])==([],1,None)
# real recordings, if they are here: every shot its own bullet. LINE_UP_DATA: folder with <name>.json = [shots, bullets, first bullet's number]
for f in glob.glob(os.path.join(os.environ.get('LINE_UP_DATA','-'),'*.json')):
    S,B,first=json.load(open(f)); got,o,w=line_up(S,B); assert w is None and None not in got and len(set(got))==len(got) and got[0]==first,(f,got,w); print(os.path.basename(f),len(got),'of',len(S),'shots,',o,'ticks')
print('line_up: all passed')

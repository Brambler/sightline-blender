"""The player's own shots and hits in a clip, with the muzzle per frame. No IDs are written. -- <take> <in tick> <out tick> <out.json> <weapon> ..."""
import json,glob,os,sys,collections
t,a,b,out,*W=sys.argv[1:]; a,b=int(a),int(b); S=[]; M=[]; H=[]; who=collections.Counter(); P={}
for l in open(glob.glob(f'{os.environ["SOURCEMVM"]}/takes/fixed-{t}/*/scene.jsonl')[0],encoding='utf8'):
    r=json.loads(l)
    if not a<=r.get('tick',-1)<b: continue
    M.append(next((e.get('muzzle') for e in r['entities'] if e['role']=='viewWeapon'),None)); f=len(M)
    for e in r.get('events',[]):
        if e['kind']=='weapon_fire' and e['weapon'][7:] in W: S.append((f,e['weapon'][7:],e['userid'])); who[e['userid']]+=1
        if e['kind']=='player_hurt' and e['weapon'] in W: H.append((f,e['attacker']))
        if e['kind']=='player_hurt': P[f]=[x['world'][:3] for x in r['entities'] if x['role']=='player']
me=who.most_common(1)[0][0]; S=[s[:2] for s in S if s[2]==me]; H=[dict(frame=f,players=P[f]) for f,u in H if u==me]   # everyone's place; the one nearest the aim was hit
json.dump(dict(shots=S,hits=H,muzzle=M),open(out,'w')); print(t,len(M),'frames, shots',len(S),'hits at',[h['frame'] for h in H])

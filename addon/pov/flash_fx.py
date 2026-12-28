"""The muzzle flash each gun plays in CS2, from the game's own files: the gun's model names its effect, and every shot picks its flames and side
streaks anew. Worked out in the muzzle's own directions, so the flash stays on the barrel as the gun kicks."""
import bpy,json,math,os,random,re,subprocess
import impacts,fx_sim as F
U=.0254
KNOWN=dict(ak47='uweapon_muzflsh_ak47',mp9='uweapon_muzzleflash_subm',glock='uweapon_muzzleflash_pist',ssg08='weapon_muzzleflash_snip')
def effect(kind,files):
    """Path of a gun's flash effect. Guns not listed are looked up in their own model."""
    if kind in KNOWN: return f'particles/unified_weapon_fx/{KNOWN[kind]}.vpcf'
    keep=os.path.join(files.d,'flashes.json'); K=json.load(open(keep)) if os.path.exists(keep) else {}
    if kind not in K:
        run=lambda *a:subprocess.run([files.cli,'-i',files.pak,*a],capture_output=True,text=True,errors='ignore',timeout=300).stdout; name=kind.replace('_silencer','').replace('_off','')
        L=[l.split()[0] for l in run('-l','-e','vmdl_c').splitlines() if l.startswith('weapons/models/') and name in l and '/weapon_' in l]
        t=run('-f',L[0],'-a') if L else ''; m=[x for x in re.findall(r'particles/[a-z0-9_/]+\.vpcf',t) if 'casing' not in x and ('muz' in x)]; silent=[x for x in m if 'silenc' in x]; K[kind]=(silent if 'silencer' in kind and 'off' not in kind and silent else [x for x in m if 'silenc' not in x] or m or ['particles/unified_weapon_fx/uweapon_muzzleflash_pist.vpcf'])[0]; json.dump(K,open(keep,'w'))
    return K[kind]
def lamp(kind,files):
    """Where the effect's own light may sit, seen from the muzzle (ahead, left, up; units): the lowest and highest corner. The AK's is two back, two up and up to two to either side, new for each shot, and that alone decides how much of the gun glows."""
    for n in files.tree(effect(kind,files)):
        if any('StandardLight' in r['_class'] or 'OmniLight' in r['_class'] for r in F.on(files.read(n),'Renderers')):
            o=[x for x in F.on(files.read(n),'Initializers') if x['_class']=='C_INIT_PositionOffset']; add_=lambda k:[sum(F.vec(x.get(k),random)[i] for x in o) for i in range(3)]; return add_('m_OffsetMin'),add_('m_OffsetMax')
    return [0.]*3,[0.]*3
def add(shots,muzzle,view,files,Q,ALL,new,fps,slow=1.):
    """shots: [(frame, gun)]. muzzle(frame): the muzzle's matrix with +x along the barrel, or None. view(frame): (camera matrix, picture width at 1 m).
    new(name, mesh): makes the object. Returns frames drawn."""
    R=random.Random(ALL['seed']); G=random.Random(ALL['seed']+1); H=random.Random(ALL['seed']+2); mats={}; n=0; dt=1/fps/slow; steps=max(1,math.ceil(dt*480)); most=0
    files.ahead([effect(k,files) for k in dict.fromkeys(k for _,k in shots)],skip=('smoke','fakelight','_empty.'))
    for num,(f0,kind) in enumerate(shots):
        F_={**ALL,**ALL['guns'].get(kind,{})}; E_=effect(kind,files); L=[f for f in F.choice(E_,files.read,R,('smoke','fakelight','_empty.'),kind in F_['always']) if files.read(f).get('m_Renderers')]; B=[F.Burst(files.read(f),[0,0,0],[1,0,0],[1,0,0],R,{0:F.along([1,0,0])},True,F_['first_pistol' if '_pist' in E_ else 'first']) for f in L]
        for b,g in zip(B,L):
            b.near='primarybeam' in g   # the short yellow streak at the muzzle itself
            if not any('Trails' in r['_class'] for r in files.read(g).get('m_Renderers') or []):   # flames cling to the muzzle
                b.flame=True
                for p in b.parts: p['v']=[x*F_['drift'] for x in p['v']]; p[F.LIFE]=max(p[F.LIFE],F_['steady']+dt if F_['steady'] else 0)   # CS2's flame stands for four frames, then drops at once
            else:
                for p in b.parts: p[F.LIFE]=max(p[F.LIFE],F_['streak_life'])
        much=G.uniform(*F_['haze_vary']); weak=H.random()<F_['weak']; k_=F_['weak_look'] if weak else dict(strength=1.,size=1.,tint=F_['tint'])   # some shots only give a large, dim, red puff
        for f in range(f0,f0+math.ceil(F_['seconds']/dt)):
            m=muzzle(f); k_=({**F_['weak_look'],**F_['weak_first']} if f==f0 else F_['weak_look']) if weak else k_   # a weak shot starts as a faint tan puff
            for b in B:
                for _ in range(steps): b.step(dt*((.5 if getattr(b,'flame',False) else F_['streak_start']) if f==f0 else 1)/steps)
            if m is None: break
            S=[]; late=F_['steady'] and (f-f0+.5)*dt>F_['steady']; dim,small=(F_['late'],F_['late_size']) if late else (1.,1.)
            for b in B:
                if b.near and F_['near'] and f==f0: continue   # CS2 shows it from the second frame on
                for s in b.shapes(F_['glow']):
                    if s['bloom'] and not F_['glow']: continue   # drawn as one soft glow below
                    e_=getattr(b,'flame',False); s=dict(s,blood=False,power=s['power']*F_['strength']*(k_['strength'] if e_ else 1),a=s['a']*(dim if e_ else 1),c=tuple(x*y for x,y in zip(s['c'],k_['tint'] if e_ else F_['tint'])),r=s['r']*F_['size']*(small*k_['size'] if e_ else 1),frame=s['frame']*(F_['play'] if e_ else 1),small=0.,big=s['big'] or 9e9)
                    z,pw=(F_['near'] or F_['streak'] if b.near else F_['streak']) if s['kind']=='trail' and 'steam' in str(s['tex']) else (1.,1.); s['r']*=z; s['power']*=pw; w_=.22 if b.near and F_['near'] else F_['streak_pale']; long=s['kind']=='trail' and 'steam' in str(s['tex']); s['c']=tuple(1-(1-x)*.55 if z!=1. else x for x in s['c'])   # pale side streaks
                    if long and w_: s['ends']=[(tuple(1-(1-x)*(1-w_) for x in c_),a_) for c_,a_ in s['ends']]
                    for k in('x','tail'):
                        if k in s: v=m@impacts.Vector([a*U*F_['size']*z*(small*k_['size'] if e_ else 1) for a in s[k]]); s[k]=[a/U for a in v]
                    S.append((s,[(F_['smoke_light'],)*3]*6))
            if F_['haze'] and not late and not weak and any(getattr(b,'flame',False) for b in B):
                e=view(f)[0].translation; x=e.lerp(m@impacts.Vector((2*U,0,0)),.75); S.append((dict(kind='sprite',tex='soft',x=[a/U for a in x],r=F_['haze_size']*.75,a=1.,c=tuple(F_['haze_color']),power=F_['haze']*much*(.35 if f==f0 else 1.),add=True,lum=False,ramp=None,flip=False,seq=0,frame=0.,roll=0.,rnd=0.,fresh=0.,lit=0.,small=0.,big=9e9,fade=(9e9,1e10),blood=False),[(1,)*3]*6))
            if not S: continue
            z=impacts.draw(S,view(f)[0],files,mats,dict(Q,pull=False,sparks=1.),name='Muzzle flash')
            if z: o=new(f'Flash {num} {f}',z[0]); o.location=z[1]; impacts.plain(o); impacts.show(o,f,f); n+=1; most=max(most,len(z[0].polygons))
    print('ONE flashes',len(shots),'frames drawn',n,'most cards',most); return n

"""Takes are tag:<steamid file>:<in>:<out>[:<frames a second, 64>]. Drive SourceMVM's recorder over CS2's local console port. Prints no ids or names."""
import socket,time,sys,os,re,glob,json
W=os.path.dirname(os.path.abspath(__file__)).replace('\\','/'); T=[(t.split(':')[0],open(t.split(':')[1]).read().strip(),int(t.split(':')[2]),int(t.split(':')[3]),int((t.split(':')+['64'])[4])) for t in sys.argv[1:]];  demo=os.path.abspath(W+'/../demo/d1').replace('\\','/')
log=open(W+'/console.log','a',encoding='utf8')
def hide(x):
    for q in T: x=x.replace(q[1],'<id>')
    return x
def say(*a): print(time.strftime('%H:%M:%S'),*[hide(str(x)) for x in a],flush=True)
t0=time.time(); s=None
while s is None:
    try: s=socket.create_connection(('127.0.0.1',29010),2)
    except OSError:
        if time.time()-t0>120: sys.exit('console port never opened')
        time.sleep(1)
s.settimeout(.1); say('connected')
def rd(sec):
    e=time.time()+sec; b=b''
    while time.time()<e:
        try:
            d=s.recv(65536)
            if not d: break
            b+=d
        except socket.timeout: pass
    x=b.decode('utf8','replace'); log.write(x); log.flush(); return x
def do(c,sec=.7): log.write('\n>>> '+c+'\n'); s.sendall((c+'\n').encode()); return rd(sec)
def quit_():
    try: do('quit',1)
    except OSError: pass
try:
    rd(1); do('mirv_filmmaker mouse free'); do(f'playdemo "{demo}"'); t0=last=time.time()
    while True:
        p=do('mirv_filmmaker demoprobe',.8)
        if 'IsPlayingDemo=1' in p and re.search(r"level = '[^']+'",p): break
        if time.time()-t0>150: raise SystemExit('demo did not load: '+p[-400:])
        if 'IsPlayingDemo=1' not in p and time.time()-last>10: do(f'playdemo "{demo}"'); last=time.time()
    say('demo ready after',round(time.time()-t0),'s'); h=do('mirv_filmmaker health',1.5); say('health:',re.findall(r'=>.*',h)[:2])
    say('predict:',do('cl_demo_predict').strip()[-160:])
    say('set predict',do('cl_demo_predict 0; cl_demo_predict').strip()[-160:])
    FMT=os.environ.get('FMT','mp4')   # tga: SourceMVM's FFmpeg check gives up after 5 s on a busy computer; pictures need no FFmpeg inside CS2
    for tag,sid,IN,OUT,FPS in T:
        root=f'{W}/capture-{tag}'; os.makedirs(root)
        for c in ('editor on','render open',f'render output path "{root}"','render output project Blender','render output format '+FMT,f'render output fps {FPS}','render pass hud none','render pass killfeed 0','render pass clear','render pass add beauty all','render camera pov',f'render range custom {IN-32} {OUT}'): do('mirv_filmmaker '+c,.4)
        a=do(f'mirv_filmmaker render scenedata 1 {sid}'); say(tag,'armed','scenedata=1' in a); do('mirv_filmmaker render start',1); t=time.time(); done=None
        while time.time()-t<420:
            time.sleep(1); rd(.1); m=glob.glob(root+'/Blender_*/manifest.json')
            if m:
                try: done=json.load(open(m[0],encoding='utf-8-sig'))
                except ValueError: continue
                if done.get('status')!='rendering': break
        say(tag,'status',done and done.get('status'),'frames',done and done.get('framesWritten'),'in',round(time.time()-t),'s',(done or {}).get('notes',''))
        if done and 'FFmpeg' in done.get('notes','') and done.get('status')=='failed': raise SystemExit('FFmpeg not usable in this CS2: stopping, nothing recorded')
        if not done or done.get('status')!='completed': say(do('mirv_filmmaker render status',1.5)[-900:]); do('mirv_filmmaker render cancel',2)
        else:
            rd(2)
            if FMT=='tga':
                import subprocess
                P=sorted(glob.glob(root+'/Blender_*/beauty/**/*.tga',recursive=True)); d=os.path.dirname(P[0]); a=os.path.basename(P[0]); w=len(a)-4-len(a[:-4].rstrip('0123456789')); pre=a[:-4-w]; out=os.path.join(glob.glob(root+'/Blender_*')[0],'beauty','everything.mp4')
                e=subprocess.run(['ffmpeg','-v','error','-framerate',str(FPS),'-start_number',a[len(pre):-4],'-i',f'{d}/{pre}%0{w}d.tga','-c:v','libx264','-crf','12','-preset','fast','-pix_fmt','yuv420p','-y',out],capture_output=True,text=True); n=subprocess.run(['ffprobe','-v','error','-count_packets','-select_streams','v','-show_entries','stream=nb_read_packets','-of','csv=p=0',out],capture_output=True,text=True).stdout.strip()
                say(tag,'pictures',len(P),'in the film',n,e.stderr[-200:])
                if n.isdigit() and int(n)==len(P): [os.remove(p) for p in P]   # only this take's own pictures, once the film holds them all
finally: say('quitting'); quit_()

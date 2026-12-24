"""Frames and the recording's own sound to one MP4, tagged bt709 throughout. <frames folder> <take folder> <first frame's place in the take's video, from 0> <out.mp4> [fps]
The take's sound starts with its video, so the first drawn frame's place there is all that is needed to line them up."""
import subprocess,sys,os,glob,re,wave
import numpy as np
PEAK=float(os.environ.get('PEAK','-3'))   # dB; the recording is quiet, so one fixed gain brings its loudest peak here. No compression
FF=os.environ.get('FFMPEG','C:/Program Files (x86)/HLAE FFMPEG/ffmpeg/bin/ffmpeg.exe'); src,take,at,out=sys.argv[1:5]; at=int(at); fps=int(sys.argv[5]) if len(sys.argv)>5 else 64
P=sorted(os.listdir(src)); P=[p for p in P if p.endswith('.png')]; n=[int(re.search(r'(\d+)\.png$',p)[1]) for p in P]; assert n==list(range(n[0],n[0]+len(n))),'frames missing'; m=re.search(r'^(.*?)(\d+)\.png$',P[0]); w=os.path.join(take,'audio.wav'); snd=os.path.exists(w); gain=0.
if snd:
    a=wave.open(w); r=a.getframerate(); x=np.frombuffer(a.readframes(a.getnframes()),'<i2').reshape(-1,a.getnchannels())/32768; x=x[int(at/fps*r):int((at+len(P))/fps*r)]; dB=lambda v:20*np.log10(max(v,1e-6)); gain=PEAK-dB(abs(x).max())
    q=np.sqrt((x[:len(x)//2205*2205].reshape(-1,2205,x.shape[1])**2).mean((1,2))); print('sound: peak %.1f dB, gain %+.1f dB, quietest twentieth of a second then %.1f dB, middle %.1f dB'%(dB(abs(x).max()),gain,dB(q.min())+gain,dB(np.median(q))+gain))
c=[FF,'-v','error','-y','-framerate',str(fps),'-start_number',str(n[0]),'-i',f'{src}/{m[1]}%0{len(m[2])}d.png']+(['-ss',f'{at/fps:.6f}','-t',f'{len(P)/fps:.6f}','-i',w] if snd else [])
c+=['-vf','scale=in_range=pc:out_range=tv:out_color_matrix=bt709:flags=accurate_rnd+full_chroma_int,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709','-c:v','libx264','-crf','14','-preset','slow','-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709']+(['-c:a','aac','-b:a','256k','-af',f'volume={gain:.2f}dB:precision=double,afade=t=in:d=0.01,apad','-shortest'] if snd else [])+['-movflags','+faststart',out]
subprocess.run(c,check=True); print(out,round(os.path.getsize(out)/2**20,1),'MB',len(P),'frames','with sound' if snd else 'no sound')

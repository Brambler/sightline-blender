//! What the Blender scene needs from the demo besides the recording: every bullet between two ticks, and the grenades that left a mark up to 40 s
//! before, and which grenade each fire came from. extras <demo copy> <first tick> <last tick> <out.json>. No names or ids in it.
use awpy_proto::proto::*;use prost::Message;use serde_json::json;
struct B<'a>{d:&'a[u8],p:usize}
impl B<'_>{fn left(&self)->usize{self.d.len()*8-self.p}
 fn bits(&mut self,n:usize)->u32{let mut v=0u64;for i in 0..n{v|=(((self.d[self.p>>3]>>(self.p&7))&1) as u64)<<i;self.p+=1}v as u32}
 fn ubit(&mut self)->u32{let r=self.bits(6);match r&48{16=>(r&15)|(self.bits(4)<<4),32=>(r&15)|(self.bits(8)<<4),48=>(r&15)|(self.bits(28)<<4),_=>r}}
 fn var(&mut self)->u32{let mut v=0u32;for i in 0..5{let b=self.bits(8);v|=(b&127)<<(7*i);if b&128==0{break}}v}
 fn bytes(&mut self,n:usize)->Vec<u8>{if self.p&7==0{let s=self.p>>3;self.p+=n*8;self.d[s..s+n].to_vec()}else{(0..n).map(|_|self.bits(8) as u8).collect()}}}
fn var(d:&[u8],p:&mut usize)->u32{let mut v=0u32;for i in 0..5{let b=d[*p];*p+=1;v|=((b&127) as u32)<<(7*i);if b&128==0{break}}v}
fn main(){let a:Vec<String>=std::env::args().collect();let d=std::fs::read(&a[1]).unwrap();let(lo,hi):(i32,i32)=(a[2].parse().unwrap(),a[3].parse().unwrap());let mut p=16;let mut out=vec![];let mut kinds=std::collections::BTreeMap::<u32,usize>::new();
 while p<d.len(){let c=var(&d,&mut p);let t=var(&d,&mut p) as i32;let n=var(&d,&mut p) as usize;let z=c&64!=0;let c=c&!64;if c==0{break}let raw=&d[p..p+n];p+=n;if !(7..=8).contains(&c)||t<lo-4||t>hi+4{if t>hi+4&&t<i32::MAX/2{break}continue}
  let body=if z{snap::raw::Decoder::new().decompress_vec(raw).unwrap()}else{raw.to_vec()};let pk=CDemoPacket::decode(&body[..]).unwrap();let mut b=B{d:pk.data(),p:0};
  while b.left()>=16{let k=b.ubit();let s=b.var() as usize;if b.left()<s*8{break}let m=b.bytes(s);*kinds.entry(k).or_default()+=1;
   if k==452{let m=CMsgTeFireBullets::decode(&m[..]).unwrap();let o=m.origin.clone().unwrap_or_default();let g=m.angles.clone().unwrap_or_default();let x=m.extra.clone().unwrap_or_default();let u=x.aim_punch.clone().unwrap_or_default();
    out.push(json!({"packet_tick":t,"tick":m.tick(),"pawn":m.player()&0x7fff,"origin":[o.x(),o.y(),o.z()],"angles":[g.x(),g.y(),g.z()],"punch":[u.x(),u.y(),u.z()],"seed":m.seed(),"inaccuracy":m.inaccuracy(),"spread":m.spread(),"recoil":m.recoil_index(),"item":m.item_def_index(),"mode":m.mode(),"attack":[x.attack_tick_count(),x.render_tick_count()],"frac":[x.attack_tick_frac(),x.render_tick_frac()]}))}}}
 let mut m=vec![];for e in awpy::Parser::from_file(std::path::Path::new(&a[1])).unwrap().events(None).unwrap(){let kind=match e.name.as_str(){"flashbang_detonate"=>"flash","hegrenade_detonate"=>"he",_=>continue};if e.tick<lo-40*64||e.tick>hi{continue}
  let k=|n:&str|e.keys.iter().find(|k|k.0==n).map(|k|format!("{:?}",k.1).trim_matches(|c:char|!c.is_ascii_digit()&&c!='-').parse::<f64>().unwrap()).unwrap();m.push(json!({"kind":kind,"tick":e.tick,"at":[k("x"),k("y"),k("z")]}))}
 // Every fire: which bottle it came from, as CS2 draws an incendiary grenade's with files of its own, and each patch with its first and last tick.
 // The first patch is where the bottle broke; SourceMVM's journal leaves it out.
 struct Fire{kind:i64,cells:std::collections::BTreeMap<usize,([f32;3],i32,i32)>}
 let mut f=std::collections::BTreeMap::<(i32,u32),Fire>::new();let ps=awpy::Parser::from_file(std::path::Path::new(&a[1])).unwrap();
 let tables=ps.parse_send_tables().unwrap();let only=std::collections::HashSet::from(["CInferno"]);
 if let Some(s)=tables.get("CInferno"){let kind=s.resolve_field_key("m_nInfernoType");let key=|n:&str,i:usize|s.resolve_field_key(&format!("{n}.{i:04}")).or(s.resolve_field_key(&format!("{n}.{i}")));
  let keys:Vec<_>=(0..64).map(|i|(key("m_bFireIsBurning",i),key("m_firePositions",i))).collect();
  ps.run_to_end_filtered(&only,|c|{let t=c.tick();if (lo-640..=hi).contains(&t){for(_,e)in c.entities().iter(){if &*e.class_name=="CInferno"{let z=f.entry((e.index,e.serial)).or_insert(Fire{kind:e.get_i64(kind),cells:Default::default()});
   for(i,(on,at))in keys.iter().enumerate(){if on.is_some()&&(e.get_bool(*on)||e.get_i64(*on)!=0){z.cells.entry(i).or_insert((e.get_vector3(*at),t,t)).2=t;}}}}}}).unwrap();}
 let f:Vec<_>=f.into_iter().map(|((i,s),k)|json!({"entity":i,"serial":s,"incendiary":k.kind==1,"patches":k.cells.into_values().map(|(p,a,b)|json!({"at":p,"first":a,"last":b})).collect::<Vec<_>>()})).collect();
 let out:Vec<_>=out.into_iter().map(|b|json!({"packet_tick":b["packet_tick"],"origin":b["origin"],"angles":b["angles"],"item":b["item"],"spread":b["inaccuracy"]})).collect();println!("{} bullets, {} marks, {} fires",out.len(),m.len(),f.len());let _=kinds;std::fs::write(&a[4],serde_json::to_string(&json!({"bullets":out,"marks":m,"fires":f})).unwrap()).unwrap();}

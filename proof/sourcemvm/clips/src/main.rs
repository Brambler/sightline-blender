//! Scratch: spans with finished reloads and weapon switches. Read-only on a copied demo. Prints player numbers, never names or ids.
use std::collections::{BTreeMap,HashSet};
use awpy::{Parser,PlayerState};
#[derive(Default)] struct C(Vec<(i32,u64,bool,&'static str,bool,bool,f32,f32)>);
impl Extend<PlayerState> for C{fn extend<I:IntoIterator<Item=PlayerState>>(&mut self,it:I){for s in it{let Some(id)=s.steamid else{continue};self.0.push((s.tick,id,s.health>0,s.active_weapon.unwrap_or(""),s.is_reloading==Some(true),s.is_scoped,s.x.unwrap_or(0.),s.y.unwrap_or(0.)))}}}
fn main(){
 let a:Vec<String>=std::env::args().collect();let sid:u64=std::fs::read_to_string(&a[2]).unwrap().trim().parse().unwrap();
 let p=Parser::from_file(std::path::Path::new(&a[1])).unwrap();let mut by:BTreeMap<u64,Vec<_>>=BTreeMap::new();
 for c in p.snapshots_query_chunks::<C>(None,&HashSet::new(),i32::MIN,i32::MAX).unwrap(){for r in c.0{by.entry(r.1).or_default().push(r)}}
 let mut shots:BTreeMap<u64,Vec<(i32,String)>>=BTreeMap::new();for s in p.shots().unwrap(){if let Some(i)=s.steamid{shots.entry(i).or_default().push((s.tick,s.weapon))}}
 let mut out=vec![];
 for(n,(id,v)) in by.iter_mut().enumerate(){v.sort_by_key(|r|r.0);let e=shots.remove(id).unwrap_or_default();let mut i=1;
  while i<v.len(){ if v[i].4&&!v[i-1].4&&v[i].2{let mut j=i;while j+1<v.len()&&v[j+1].4&&v[j+1].3==v[i].3&&v[j+1].2{j+=1}
    if j+1<v.len()&&v[j+1].2&&v[j+1].3==v[i].3&&j-i>60{let(lo,hi)=(v[i].0-256,v[j].0+256);let w:Vec<_>=v.iter().filter(|r|r.0>=lo&&r.0<=hi).collect();
      if w.iter().all(|r|r.2)&&w.len()>500{let sw:Vec<_>=w.windows(2).filter(|q|q[0].3!=q[1].3).map(|q|(q[1].0,q[0].3,q[1].3)).collect();let sh:Vec<_>=e.iter().filter(|s|s.0>=lo&&s.0<=hi).collect();
        let g:HashSet<_>=sh.iter().map(|s|s.1.as_str()).collect();out.push((g.len(),sw.len(),n,*id==sid,v[i].3,v[i].0,v[j].0,sw,sh.len(),format!("{g:?}")))}}
    i=j+1}else{i+=1}}}
 if let Some(n)=a.get(3){let n:usize=n.parse().unwrap();std::fs::write(&a[4],by.keys().nth(n).unwrap().to_string()).unwrap();println!("written");return}
 println!("{} finished reloads",out.len());out.sort_by_key(|o|(!o.3,std::cmp::Reverse(o.0),std::cmp::Reverse(o.1.min(3))));
 for own in [true,false]{println!("same player: {own}");for o in out.iter().filter(|o|o.3==own&&o.1>0).take(26){println!("p{} {} reload {}-{} shots {} {} switches {:?}",o.2,o.4,o.5,o.6,o.8,o.9,o.7)}}
}

//! Scratch: per demo packet, the demo tick, net_Tick's tick and PacketEntities' server_tick. Read-only on a copied demo. CSV to stdout.
use std::io::{Write,BufWriter};
fn var(b:&[u8],i:&mut usize)->u64{let mut r=0u64;let mut s=0;loop{let c=b[*i];*i+=1;r|=((c&0x7f) as u64)<<s;s+=7;if c&0x80==0{return r}}}
struct Bits<'a>{b:&'a[u8],p:usize}
impl Bits<'_>{
 fn left(&self)->usize{self.b.len()*8-self.p}
 fn get(&mut self,n:usize)->u32{let mut r=0u32;for k in 0..n{let q=self.p+k;r|=(((self.b[q>>3]>>(q&7))&1) as u32)<<k;}self.p+=n;r}
 fn ubitvar(&mut self)->u32{let r=self.get(6);match r&0x30{16=>(r&15)|(self.get(4)<<4),32=>(r&15)|(self.get(8)<<4),48=>(r&15)|(self.get(28)<<4),_=>r}}
 fn varint(&mut self)->u32{let mut r=0u32;let mut s=0;loop{let c=self.get(8);r|=(c&0x7f)<<s;s+=7;if c&0x80==0||s>=35{return r}}}
 fn bytes(&mut self,n:usize)->Vec<u8>{let sh=self.p&7;let o=self.p>>3;let v=if sh==0{self.b[o..o+n].to_vec()}else{(0..n).map(|k|(self.b[o+k]>>sh)|(self.b[o+k+1]<<(8-sh))).collect()};self.p+=n*8;v}
}
fn fields(b:&[u8],want:u64)->(Option<u64>,Option<(usize,usize)>){let mut i=0;while i<b.len(){let t=var(b,&mut i);match t&7{0=>{let v=var(b,&mut i);if t>>3==want{return(Some(v),None)}},1=>i+=8,2=>{let n=var(b,&mut i) as usize;if t>>3==want{return(None,Some((i,i+n)))}i+=n},5=>i+=4,_=>break}}(None,None)}
fn main(){
 let f=std::fs::read(std::env::args().nth(1).unwrap()).unwrap();assert_eq!(&f[..7],b"PBDEMS2");
 let mut o=BufWriter::new(std::io::stdout().lock());writeln!(o,"cmd,demo_tick,net_tick,server_tick").unwrap();
 let mut i=16;
 while i<f.len(){
  let c=var(&f,&mut i);let t=var(&f,&mut i) as u32 as i32;let n=var(&f,&mut i) as usize;if i+n>f.len(){break}
  let raw=&f[i..i+n];i+=n;let k=c&!64;
  if !matches!(k,7|8|13){continue}
  let d=if c&64!=0{snap::raw::Decoder::new().decompress_vec(raw).unwrap()}else{raw.to_vec()};
  let p:&[u8]=if k==13{match fields(&d,2).1{Some((a,b))=>&d[a..b],None=>continue}}else{&d};
  let Some((a,b))=fields(p,3).1 else{continue};
  let mut r=Bits{b:&p[a..b],p:0};let (mut nt,mut st)=(-1i64,-1i64);
  while r.left()>8{let ty=r.ubitvar();let sz=r.varint() as usize;if sz*8>r.left(){break}
   if ty==4{nt=fields(&r.bytes(sz),1).0.map_or(-1,|v|v as i64)}else if ty==55{st=fields(&r.bytes(sz),12).0.map_or(-1,|v|v as i64)}else{r.p+=sz*8}}
  writeln!(o,"{k},{t},{nt},{st}").unwrap();
 }
}

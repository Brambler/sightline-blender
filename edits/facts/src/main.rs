//! Scratch: kills, damages, shots and bullet/impact events of a copied demo as JSON lines.
use std::collections::HashSet;
fn main() {
    let p = awpy::Parser::from_file(std::path::Path::new(&std::env::args().nth(1).unwrap())).unwrap();
    for k in p.kills().unwrap() { println!("K {}", serde_json::to_string(&k).unwrap()); }
    for k in p.damages().unwrap() { println!("D {}", serde_json::to_string(&k).unwrap()); }
    for k in p.shots().unwrap() { println!("S {}", serde_json::to_string(&k).unwrap()); }
    let _ = HashSet::<&str>::new();
}

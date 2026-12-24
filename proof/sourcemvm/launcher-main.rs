//! Scratch: start CS2 with SourceMVM's hook through Sightline's own launch path.
//! The command line comes only from `Cs2CommandLine` (always -insecure); CS2's settings
//! are snapshotted first and put back once it has closed. `dry` prints and starts nothing.
use anyhow::{Result, bail};
use sightline_hlae::{Cs2CommandLine, guard, launch::{self, InstallPaths, Installs}};
use std::{path::PathBuf, process::Command, thread::sleep, time::{Duration, Instant}};
fn main() -> Result<()> {
    let a: Vec<String> = std::env::args().collect();
    let (dll, work, dry) = (PathBuf::from(&a[1]), PathBuf::from(&a[2]), a.get(3).is_some_and(|s| s == "dry"));
    if !dll.is_file() { bail!("no hook at {}", dll.display()) }
    let inst = Installs::locate(&InstallPaths::default())?;
    let mut cmd = Cs2CommandLine::with_window(1920, 1080)?;
    for s in ["+sv_lan", "1", "-netconport", "29010", "-afxFixNetCon", "-afxFreeMouse"] { cmd.push(s); }
    let mut args = launch::hlae_args(&inst, &cmd);
    let i = args.iter().position(|x| x == "-hookDllPath").unwrap();
    args[i + 1] = dll.clone().into_os_string();
    let line = cmd.to_string();
    assert!(line.split(' ').any(|x| x == "-insecure"));
    println!("{line}\nhook {}", dll.display());
    if dry { println!("settings files {}", guard::SettingsGuard::snapshot(&inst.steam_dir).len()); return Ok(()) }
    if launch::cs2_running() { bail!("CS2 is already running") }
    let gd = work.join("guard");
    let (g, _) = guard::recover_then_persist(&gd, &inst.steam_dir, "sourcemvm")?;
    let roam = work.join("roaming"); std::fs::create_dir_all(&roam)?;
    let st = Command::new(inst.hlae_exe()).args(&args).current_dir(&inst.hlae_dir).env("APPDATA", &roam).status()?;
    println!("loader {st}");
    let t = Instant::now(); let mut pid = None;
    loop {
        match launch::cs2_pids() {
            Ok(p) if !p.is_empty() => { if pid.is_none() { pid = Some(p[0]); println!("cs2 {}", p[0]); } let _ = guard::touch_pending(&gd, pid); }
            Ok(_) if pid.is_some() || t.elapsed() > Duration::from_secs(60) => break,
            _ => {}
        }
        if t.elapsed() > Duration::from_secs(1500) { println!("still running after 25 min; settings stay pending"); return Ok(()) }
        sleep(Duration::from_secs(2));
    }
    sleep(Duration::from_secs(3));
    let w = g.restore(true)?; guard::clear_pending(&gd)?;
    println!("closed after {:.0}s; settings files put back: {}", t.elapsed().as_secs_f32(), w.len());
    Ok(())
}

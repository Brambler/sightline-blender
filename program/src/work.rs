//! One run: the folder is taken, Blender works in it, and `progress.json`
//! says how it went. Blender's side writes that file; this writes the first
//! one, before Blender is up, and the last word when Blender can't.

use std::ffi::OsString;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Child;
use std::time::{Duration, Instant};

use serde_json::{Value, json};

use crate::request::{Asked, Away, Task, is_id, read_json};
use crate::{BUSY, DONE, FAILED, NOT_UNDERSTOOD, blender, cache, given, home};

const POLL: Duration = Duration::from_millis(200);
/// Blender's side sees `cancel` by itself, once it is up. This long after
/// one it hasn't answered, it is ended.
const DEAF: Duration = Duration::from_secs(20);
/// How long Blender may take to close after its last word.
const CLOSE: Duration = Duration::from_secs(45);

struct Run {
    folder: PathBuf,
    /// Sightline's name for this run, copied into every `progress.json`.
    id: Option<String>,
    /// Held as long as this program works in the folder.
    _lock: fs::File,
    /// This PC's paths and the changed settings, which stay out of the
    /// render folder. Removed at the end.
    notes: PathBuf,
}

impl Drop for Run {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.notes);
        clear_half_made(&self.folder);
        clean_log(&self.folder.join("log.txt"));
        if let Some(cache) = cache::folder() {
            cache::tidy(&cache);
        }
    }
}

/// A link or junction inside a render folder, by its place in it. What is
/// written or cleared there would be the player's own files elsewhere.
fn link_in(folder: &Path) -> Option<PathBuf> {
    let mut todo = vec![folder.to_path_buf()];
    while let Some(dir) = todo.pop() {
        for e in fs::read_dir(dir).into_iter().flatten().flatten() {
            match e.file_type() {
                Ok(t) if t.is_symlink() => {
                    return e.path().strip_prefix(folder).ok().map(Into::into);
                }
                Ok(t) if t.is_dir() => todo.push(e.path()),
                _ => {}
            }
        }
    }
    None
}

const MOST_LOG: u64 = 64_000_000;

/// `~` for the player's own folder. The worker does that when it ends by
/// itself; a render folder may be handed on after a hard stop too.
fn clean_log(log: &Path) {
    let Some(home) = std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" }) else {
        return;
    };
    let Ok(bytes) = fs::read(log) else { return };
    let text = String::from_utf8_lossy(&bytes);
    let clean = without_home(&text, &home.to_string_lossy());
    if clean != text {
        let _ = fs::write(log, clean);
    }
}

/// However its slashes are written, and in any case of letters.
fn without_home(text: &str, home: &str) -> String {
    let parts: Vec<&str> = home.split(['\\', '/']).filter(|p| !p.is_empty()).collect();
    if parts.len() < 2 {
        return text.to_owned();
    }
    let mut out = text.to_owned();
    for slash in ["\\\\", "\\", "/"] {
        let lead = if home.starts_with('/') { "/" } else { "" };
        let own = format!("{lead}{}", parts.join(slash)).to_ascii_lowercase();
        let mut from = 0;
        while let Some(at) = out[from..].to_ascii_lowercase().find(&own) {
            out.replace_range(from + at..from + at + own.len(), "~");
            from += at + 1;
        }
    }
    out
}

/// Clear a half-made import. A worker that ends normally does that itself;
/// one that was stopped for a full disk can't, and there it matters most.
fn clear_half_made(folder: &Path) {
    let left = || {
        fs::read_dir(folder)
            .into_iter()
            .flatten()
            .flatten()
            .filter(|e| e.file_name().to_string_lossy().starts_with(".work-"))
            .map(|e| e.path())
    };
    // Windows lets go of a program's files a moment after it ends.
    for _ in 0..20 {
        if left().filter(|p| fs::remove_dir_all(p).is_err()).count() == 0 {
            return;
        }
        std::thread::sleep(Duration::from_millis(100));
    }
}

/// Written beside its place and renamed, so nobody reads half of it.
fn write_whole(file: &Path, v: &Value) -> std::io::Result<()> {
    let part = file.with_extension(format!("json.{}.part", std::process::id()));
    fs::write(&part, format!("{v:#}\n"))?;
    // A reader that has the file open makes this fail for a moment.
    for _ in 0..50 {
        if fs::rename(&part, file).is_ok() {
            return Ok(());
        }
        std::thread::sleep(Duration::from_millis(20));
    }
    let last = fs::rename(&part, file);
    if last.is_err() {
        let _ = fs::remove_file(&part);
    }
    last
}

/// Somebody else's run that is still going: its process is there, and it is
/// a Blender or this program.
fn at_work(progress: &Value) -> bool {
    progress["status"] == "working"
        && progress["pid"]
            .as_u64()
            .and_then(|p| u32::try_from(p).ok())
            .filter(|p| *p != std::process::id())
            .is_some_and(is_ours)
}

/// A Blender or this program: Windows gives an ended one's number to others.
pub fn is_ours(pid: u32) -> bool {
    program_of(pid).is_some_and(|p| p.to_ascii_lowercase().contains("blender"))
}

/// The file name of a running process's program.
fn program_of(pid: u32) -> Option<String> {
    use windows_sys::Win32::Foundation::{CloseHandle, WAIT_TIMEOUT};
    use windows_sys::Win32::System::Threading::{
        OpenProcess, PROCESS_QUERY_LIMITED_INFORMATION, PROCESS_SYNCHRONIZE,
        QueryFullProcessImageNameW, WaitForSingleObject,
    };
    let mut name = vec![0u16; 1024];
    let mut length = name.len() as u32;
    // SAFETY: the handle is closed below; the buffer has the length told.
    let found = unsafe {
        let p = OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_SYNCHRONIZE,
            0,
            pid,
        );
        if p.is_null() {
            return None;
        }
        let ok = WaitForSingleObject(p, 0) == WAIT_TIMEOUT
            && QueryFullProcessImageNameW(p, 0, name.as_mut_ptr(), &mut length) != 0;
        CloseHandle(p);
        ok
    };
    let path = found.then(|| PathBuf::from(String::from_utf16_lossy(&name[..length as usize])))?;
    Some(path.file_name()?.to_string_lossy().into_owned())
}

/// Sightline's lock on the folder is this program's standard input. A child
/// that got a copy of it would keep the folder busy for as long as it runs.
fn keep_own_handles() {
    use windows_sys::Win32::Foundation::{HANDLE_FLAG_INHERIT, SetHandleInformation};
    use windows_sys::Win32::System::Console::{
        GetStdHandle, STD_ERROR_HANDLE, STD_INPUT_HANDLE, STD_OUTPUT_HANDLE,
    };
    for which in [STD_INPUT_HANDLE, STD_OUTPUT_HANDLE, STD_ERROR_HANDLE] {
        // SAFETY: only a flag of this process's own handle is changed.
        unsafe { SetHandleInformation(GetStdHandle(which), HANDLE_FLAG_INHERIT, 0) };
    }
}

fn say(folder: &Path, run: &Option<String>, status: &str, message: &str) -> std::io::Result<()> {
    let file = folder.join("progress.json");
    let mut said = json!({"format": "sightline-blender-progress", "version": 1, "status": status,
        "step": "Starting", "message": message, "run": run, "pid": std::process::id()});
    // Once said it stays said for the whole run: Sightline deletes the
    // recording by it.
    let old = read_json(&file).unwrap_or_default();
    if run.is_some() && old["run"].as_str() == run.as_deref() && old["recording_used"] == true {
        said["recording_used"] = true.into();
    }
    write_whole(&file, &said)
}

impl Run {
    /// Take the folder and say so, within the second Sightline waits for.
    fn begin(folder: &Path) -> Result<Self, u8> {
        keep_own_handles();
        if !folder.join("shot").join("shot.json").is_file() {
            return Err(NOT_UNDERSTOOD);
        }
        if let Some(link) = link_in(folder) {
            // Written beside its place and renamed, so not through a link.
            let why = format!(
                "{} in this render folder is a link that leads somewhere else. Remove it and try again.",
                link.display()
            );
            let _ = say(
                folder,
                &std::env::var("SIGHTLINE_ADDON_RUN").ok(),
                "failed",
                &why,
            );
            return Err(FAILED);
        }
        let lock = fs::File::create(folder.join(".busy")).map_err(|_| FAILED)?;
        let old = read_json(&folder.join("progress.json")).unwrap_or_default();
        if lock.try_lock().is_err() || at_work(&old) {
            return Err(BUSY);
        }
        let _ = fs::remove_file(folder.join("cancel"));
        if let Some(cache) = cache::folder() {
            cache::tidy(&cache);
            if !cache::enter(&cache) {
                let why = "What is kept of the maps is being cleared. Try again in a moment.";
                let id = std::env::var("SIGHTLINE_ADDON_RUN").ok();
                let _ = say(folder, &id, "failed", why);
                return Err(FAILED);
            }
        }
        let log = folder.join("log.txt");
        if fs::metadata(&log).is_ok_and(|m| m.len() > MOST_LOG) {
            let _ = fs::remove_file(log); // of earlier runs; it is read as a whole when this one ends
        }
        let me = std::process::id();
        let run = Self {
            folder: folder.to_path_buf(),
            id: std::env::var("SIGHTLINE_ADDON_RUN").ok(),
            _lock: lock,
            notes: match given("SIGHTLINE_ADDON_CACHE") {
                Some(cache) => cache.join(format!("run-{me}")),
                None => std::env::temp_dir().join(format!("sightline-blender-run-{me}")),
            },
        };
        run.tell("working", "Starting Blender")
            .map_err(|_| FAILED)?;
        Ok(run)
    }

    fn tell(&self, status: &str, message: &str) -> std::io::Result<()> {
        say(&self.folder, &self.id, status, message)
    }

    fn fail(&self, why: &str) -> u8 {
        let _ = self.tell("failed", why);
        FAILED
    }

    /// `progress.json`, if it is this run's and by Blender's side.
    fn progress(&self) -> Option<Value> {
        let p = read_json(&self.folder.join("progress.json")).ok()?;
        (p["run"].as_str() == self.id.as_deref() && p["pid"] != std::process::id()).then_some(p)
    }

    fn note(&self, name: &str, v: &Value) -> std::io::Result<PathBuf> {
        fs::create_dir_all(&self.notes)?;
        let file = self.notes.join(name);
        fs::write(&file, v.to_string())?;
        Ok(file)
    }

    /// One command of `worker/run.py`, to its end.
    fn blender(&self, mut args: Vec<OsString>, paths: &Value) -> Result<Value, u8> {
        let home = home();
        let data = given("SIGHTLINE_ADDON_DATA");
        let found = blender::find(&home, data.as_deref()).map_err(|why| self.fail(&why))?;
        let mut local = json!({
            "sourcemvm": home.join("sourcemvm"),
            "map_data_tool": home.join("tools").join("MapDataTool.exe"),
            "cache": given("SIGHTLINE_ADDON_CACHE"),
            "presets": data.map(|d| d.join("presets")),
        });
        for (k, v) in paths.as_object().into_iter().flatten() {
            local[k] = v.clone();
        }
        let local = self.note("local.json", &local).map_err(|e| {
            self.fail(&format!(
                "The add-on's cache folder can't be written to: {e}."
            ))
        })?;
        args.extend(["--local".into(), local.into()]);
        let worker = home.join("worker").join("run.py");
        self.stages(args, |args, may_stop| {
            let mut c = blender::background(&found.program, &worker, args);
            if may_stop {
                c.env(blender::AGAIN, "1");
            }
            c.spawn()
                .map_err(|e| self.fail(&format!("Blender couldn't be started: {e}.")))
        })
    }

    /// One Blender, or one that makes the scene and then one that draws it,
    /// both this program's own children: ended by force, it takes them along.
    /// It holds its own standard input all the while, so to Sightline the
    /// folder is busy in between too.
    fn stages(
        &self,
        args: Vec<OsString>,
        start: impl Fn(&[OsString], bool) -> Result<Child, u8>,
    ) -> Result<Value, u8> {
        let said = self.follow(&mut start(&args, true)?, true)?;
        self.gone(&said);
        if said["status"] == "done" {
            return Ok(said);
        }
        let cancel = self.folder.join("cancel");
        if cancel.exists() {
            let _ = self.tell("cancelled", "Cancelled.");
            let _ = fs::remove_file(&cancel);
            return Err(FAILED);
        }
        let said = self.follow(&mut start(&self.drawing(args, &said)?, false)?, false)?;
        self.gone(&said);
        Ok(said)
    }

    /// Wait for the Blender that said this. What was started may be a
    /// launcher, which could end before it. One that has said its last word
    /// and doesn't go is ended: two would share the folder and the memory.
    fn gone(&self, said: &Value) {
        let pid = said["pid"].as_u64().and_then(|p| u32::try_from(p).ok());
        let since = Instant::now();
        while pid.is_some_and(is_ours) && since.elapsed() < CLOSE {
            std::thread::sleep(POLL);
        }
        if let Some(pid) = pid.filter(|p| is_ours(*p)) {
            blender::end_all(pid);
        }
    }

    /// What draws the version whose scene a `make` left behind. Everything
    /// else it was asked for is in the version by now.
    fn drawing(&self, made: Vec<OsString>, said: &Value) -> Result<Vec<OsString>, u8> {
        let version = said["version"].as_str().unwrap_or("");
        let mut names = Path::new(version).components();
        if !matches!(names.next(), Some(std::path::Component::Normal(_))) || names.next().is_some()
        {
            return Err(self.fail("The version whose scene was made isn't in this folder."));
        }
        let quick = made.iter().any(|a| a == "--preview" || a == "preview");
        let mut args = of(self, if quick { "preview" } else { "render" }, version)?.to_vec();
        args.extend(made.into_iter().skip_while(|a| a != "--local"));
        Ok(args)
    }

    /// To Blender's last word: `done`, or with `may_stop` that a new Blender
    /// is to draw what this one made.
    fn follow(&self, child: &mut Child, may_stop: bool) -> Result<Value, u8> {
        let cancel = self.folder.join("cancel");
        let (mut asked, mut over) = (None, None);
        loop {
            let ended = child.try_wait().ok().flatten();
            let said = self.progress();
            let status = said
                .as_ref()
                .and_then(|p| p["status"].as_str())
                .unwrap_or("");
            let last = matches!(status, "done" | "failed" | "cancelled");
            if last {
                let since = *over.get_or_insert_with(Instant::now);
                if ended.is_none() && since.elapsed() < CLOSE {
                    std::thread::sleep(POLL);
                    continue;
                }
                blender::end(child);
                return if status == "done" {
                    Ok(said.unwrap_or_default())
                } else {
                    Err(FAILED)
                };
            }
            if let Some(code) = ended {
                if let Some(said) = said.as_ref().filter(|p| may_stop && p["again"] == true) {
                    return Ok(said.clone());
                }
                return Err(self.fail(&stopped(said.is_some(), code.code())));
            }
            if cancel.exists() {
                if asked.get_or_insert_with(Instant::now).elapsed() > DEAF {
                    blender::end(child);
                    let _ = self.tell("cancelled", "Cancelled.");
                    let _ = fs::remove_file(&cancel);
                    return Err(FAILED);
                }
            } else {
                asked = None;
            }
            std::thread::sleep(POLL);
        }
    }
}

/// Blender is gone and its last word wasn't one.
fn stopped(began: bool, code: Option<i32>) -> String {
    match (began, code) {
        (true, _) => "Blender stopped by itself. The end of log.txt in the render's folder says how far it got. \
                      Finished frames are kept."
            .into(),
        (false, Some(c)) => format!("Blender closed before it began (code {c}). Check that it opens by itself."),
        (false, None) => "Blender closed before it began. Check that it opens by itself.".into(),
    }
}

fn with(run: Result<Run, u8>, work: impl FnOnce(&Run) -> Result<u8, u8>) -> u8 {
    match run {
        Ok(run) => work(&run).unwrap_or_else(|code| code),
        Err(code) => code,
    }
}

/// A command for a version that has to be there.
fn of(run: &Run, command: &str, version: &str) -> Result<[OsString; 3], u8> {
    if !run.folder.join("versions").join(version).is_dir() {
        return Err(run.fail(&format!("{version} isn't in this folder any more.")));
    }
    Ok([command.into(), run.folder.clone().into(), version.into()])
}

fn away(to: &Away) -> [OsString; 4] {
    let folder = to.folder.clone().into();
    ["--into".into(), folder, "--way".into(), to.way.into()]
}

pub fn render(asked: &Asked) -> u8 {
    with(Run::begin(&asked.folder), |run| {
        let mut args: Vec<OsString> = Vec::new();
        match &asked.task {
            Task::Make {
                quick,
                into,
                look,
                quality,
                settings,
                anew,
            } => {
                args.extend(["make".into(), asked.folder.clone().into()]);
                for preset in look {
                    args.extend(["--preset".into(), preset.into()]);
                }
                if let Some(q) = quality {
                    args.extend(["--quality".into(), q.into()]);
                }
                let file = run.note("settings.json", settings).map_err(|e| {
                    run.fail(&format!(
                        "The add-on's cache folder can't be written to: {e}."
                    ))
                })?;
                args.extend(["--settings".into(), file.into()]);
                if *quick {
                    args.push("--preview".into());
                }
                if *anew {
                    args.push("--anew".into());
                }
                if let Some(into) = into {
                    args.extend(away(into));
                }
                if let Some((dir, ahead)) = &asked.recording {
                    args.extend(["--recording".into(), dir.into()]);
                    args.push(format!("--recording-ahead={ahead}").into());
                }
            }
            Task::Finish(version) => args.extend(of(run, "render", version)?),
            Task::Pack { version, into } => {
                args.extend(of(run, "pack", version)?);
                args.extend(away(into));
            }
            Task::Collect { version, from } => {
                args.extend(of(run, "collect", version)?);
                args.extend(["--pictures".into(), from.into()]);
            }
        }
        run.blender(args, &json!(asked.paths)).map(|_| DONE)
    })
}

/// A copy of the version, scene and all, opened in Blender's window.
pub fn edit(folder: &Path, version: &str) -> u8 {
    with(Run::begin(folder), |run| {
        let args = [
            "new".into(),
            folder.into(),
            "--from".into(),
            version.into(),
            "--copy-scene".into(),
        ];
        let made = run.blender(args.to_vec(), &json!({}))?;
        let scene = made["version"]
            .as_str()
            .map(|v| folder.join("versions").join(v).join("scene.blend"))
            .filter(|s| s.is_file())
            .ok_or_else(|| run.fail("The copy has no scene to open."))?;
        let found = blender::find(&home(), given("SIGHTLINE_ADDON_DATA").as_deref())
            .map_err(|why| run.fail(&why))?;
        // The window is the player's. It stays when this program ends, and
        // that is the next thing that happens.
        match blender::window(&found.program, &scene).spawn() {
            Ok(_) => Ok(DONE),
            Err(e) => Err(run.fail(&format!("Blender's window couldn't be opened: {e}."))),
        }
    })
}

pub fn save_look(folder: &Path, version: &str, name: &str, id: &str, into: &Path) -> u8 {
    let empty = into.is_absolute() && fs::read_dir(into).is_ok_and(|mut d| d.next().is_none());
    if name.trim().is_empty() || !(is_id(id) && id.starts_with("my-")) || !empty {
        return NOT_UNDERSTOOD;
    }
    with(Run::begin(folder), |run| {
        let args = [
            "save-look".into(),
            folder.into(),
            version.into(),
            // One argument each, so a name that begins with a dash stays one.
            format!("--name={name}").into(),
            format!("--id={id}").into(),
            "--into".into(),
            into.into(),
        ];
        run.blender(args.to_vec(), &json!({})).map(|_| DONE)
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_new_blender_draws_the_version_that_was_made() {
        let dir =
            std::env::temp_dir().join(format!("sightline-blender-again-{}", std::process::id()));
        fs::create_dir_all(dir.join("shot")).unwrap();
        fs::create_dir_all(dir.join("versions/001-night")).unwrap();
        fs::write(dir.join("shot/shot.json"), "{}").unwrap();
        let run = Run::begin(&dir).unwrap();
        let made = |quick: bool| -> Vec<OsString> {
            let mut a: Vec<OsString> = ["make", "x", "--recording", "r"].map(Into::into).into();
            a.extend(quick.then(|| "--preview".into()));
            a.extend(["--local".into(), "l.json".into()]);
            a
        };
        let folder = dir.to_str().unwrap();
        for (quick, command) in [(true, "preview"), (false, "render")] {
            let args = run.drawing(made(quick), &json!({"version": "001-night"}));
            assert_eq!(
                args.unwrap(),
                [command, folder, "001-night", "--local", "l.json"]
            );
        }
        for bad in ["", "..", "../shot", "001-night/..", "002-gone", "C:/"] {
            assert_eq!(
                run.drawing(made(true), &json!({"version": bad})),
                Err(FAILED),
                "{bad}"
            );
        }
        drop(run);
        fs::remove_dir_all(&dir).unwrap();
    }

    /// What a Blender says, and one that ends at once.
    fn says(dir: &Path, v: Value) -> Result<Child, u8> {
        fs::write(dir.join("progress.json"), v.to_string()).unwrap();
        let (shell, flag) = if cfg!(windows) {
            ("cmd", "/C")
        } else {
            ("sh", "-c")
        };
        let mut c = std::process::Command::new(shell);
        Ok(c.args([flag, "exit 0"]).spawn().unwrap())
    }

    #[test]
    fn between_two_blenders() {
        let dir =
            std::env::temp_dir().join(format!("sightline-blender-gap-{}", std::process::id()));
        fs::create_dir_all(dir.join("shot")).unwrap();
        fs::create_dir_all(dir.join("versions/001-night")).unwrap();
        fs::write(dir.join("shot/shot.json"), "{}").unwrap();
        let run = Run::begin(&dir).unwrap();
        let args = || -> Vec<OsString> {
            ["make", "x", "--preview", "--local", "l"]
                .map(Into::into)
                .into()
        };
        let again =
            || json!({"status": "working", "again": true, "version": "001-night", "pid": 1});
        let done = || json!({"status": "done", "pid": 1});
        let seen = std::cell::RefCell::new(Vec::new());
        let note = |a: &[OsString], may_stop: bool| {
            seen.borrow_mut()
                .push((a[0].to_str().unwrap().to_owned(), may_stop));
            seen.borrow().len()
        };
        let both = [("make".to_owned(), true), ("preview".to_owned(), false)];

        let end = run.stages(args(), |a, m| {
            says(&dir, if note(a, m) == 1 { again() } else { done() })
        });
        assert_eq!(end.unwrap()["status"], "done");
        assert_eq!(seen.take(), both);

        // One that needs no second, as every `pack`.
        assert!(
            run.stages(args(), |a, m| says(&dir, {
                note(a, m);
                done()
            }))
            .is_ok()
        );
        assert_eq!(seen.take(), both[..1]);

        // The second may not ask for a third.
        assert_eq!(
            run.stages(args(), |a, m| says(&dir, {
                note(a, m);
                again()
            })),
            Err(FAILED)
        );
        assert_eq!(seen.take(), both);

        // A cancel that comes while neither is there: no second one starts.
        let end = run.stages(args(), |a, m| {
            note(a, m);
            fs::write(dir.join("cancel"), "").unwrap();
            says(&dir, again())
        });
        assert_eq!((end, seen.take()), (Err(FAILED), both[..1].to_vec()));
        let said = read_json(&dir.join("progress.json")).unwrap();
        assert!(said["status"] == "cancelled" && !dir.join("cancel").exists());
        drop(run);
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn a_half_made_import_goes_and_nothing_else() {
        let dir =
            std::env::temp_dir().join(format!("sightline-blender-work-{}", std::process::id()));
        let elsewhere = dir.join("elsewhere");
        for d in [".work-12/base", "versions/001", ".imported", "elsewhere"] {
            fs::create_dir_all(dir.join(d)).unwrap();
        }
        fs::write(dir.join(".work-12/base/scene.blend"), "x").unwrap();
        fs::write(elsewhere.join("mine"), "x").unwrap();
        #[cfg(windows)]
        let linked = std::process::Command::new("cmd")
            .args(["/C", "mklink", "/J"])
            .args([dir.join(".work-13"), elsewhere.clone()])
            .output()
            .unwrap()
            .status
            .success();
        #[cfg(not(windows))]
        let linked = std::os::unix::fs::symlink(&elsewhere, dir.join(".work-13")).is_ok();
        assert!(linked);
        assert_eq!(link_in(&dir), Some(PathBuf::from(".work-13")));
        clear_half_made(&dir);
        assert_eq!(link_in(&dir), None);
        let has = |n: &str| dir.join(n).symlink_metadata().is_ok();
        assert!(!has(".work-12") && !has(".work-13"));
        assert!(has("versions/001") && has(".imported") && has("elsewhere/mine"));
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn the_players_own_folder_is_not_named() {
        let text =
            r"a C:\Users\Some One\x b c:/users/some one/y C:\\Users\\Some One\\z é C:\Users\Other";
        assert_eq!(
            without_home(text, r"C:\Users\Some One"),
            r"a ~\x b ~/y ~\\z é C:\Users\Other"
        );
        assert_eq!(without_home("/home/me/x /homes", "/home/me"), "~/x /homes");
        assert_eq!(without_home("C:\\x", "C:\\"), "C:\\x");
    }
}

//! Player views: what a demo has and CS2's recording of it lacks, and the
//! library CS2's recorder needs (Sightline's recorder contract).

use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

use serde_json::{Value, json};

use crate::request::read_json;
use crate::{DONE, FAILED, NOT_UNDERSTOOD, blender, home};

/// The files of Microsoft's Visual C++ runtime the recorder is built on, and
/// the version it was built with: an older one can end CS2.
const RUNTIME: [&str; 3] = ["msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"];
const RUNTIME_MIN: (u32, u32) = (14, 44);

/// `recorder read`: smoke and fire, and where bullets went, as new files in
/// the recording. The line this prints when it fails is shown to the player.
pub fn read(demo: &Path, first: &str, last: &str, recording: &Path) -> u8 {
    let ticks = (first.parse::<u32>(), last.parse::<u32>());
    if !matches!(ticks, (Ok(a), Ok(b)) if a <= b)
        || !demo.is_file()
        || !recording.is_absolute()
        || !recording.join("frames.csv").is_file()
    {
        return NOT_UNDERSTOOD;
    }
    let tools = home().join("tools");
    // What the two put aside for a moment stays inside the recording.
    let work = recording.join("work");
    let _ = fs::remove_dir_all(&work);
    if fs::create_dir(&work).is_err() {
        println!("The recording's folder can't be written to.");
        return FAILED;
    }
    let quiet = |program: &str| at_work(quiet(&tools.join(program)), &work);
    let smoke = || {
        let mut c = quiet("BlenderSmokeDemo.exe");
        c.arg(demo).args([first, last]);
        c.stdout(fs::File::create(recording.join("smoke-journal.json"))?);
        c.status()
    };
    let bullets = || {
        let mut c = quiet("extras.exe");
        c.arg(demo).args([first, last]);
        c.arg(recording.join("extras.json")).stdout(Stdio::null());
        c.status()
    };
    // Each reads the whole demo, so both at once.
    let (smoke, bullets) = std::thread::scope(|s| {
        let other = s.spawn(bullets);
        (
            smoke(),
            other
                .join()
                .unwrap_or_else(|_| Err(io::ErrorKind::Other.into())),
        )
    });
    let _ = fs::remove_dir_all(&work);
    for (what, how) in [("smoke and fire", smoke), ("bullets", bullets)] {
        match how {
            Ok(s) if s.success() => {}
            Err(e) if e.kind() == io::ErrorKind::NotFound => {
                println!("A part of Render in Blender is missing. Install it again.");
                return FAILED;
            }
            _ => {
                println!("The demo's {what} couldn't be read.");
                return FAILED;
            }
        }
    }
    DONE
}

/// What a program puts aside for a moment goes to `work`.
fn at_work(mut c: Command, work: &Path) -> Command {
    c.env("TEMP", work).env("TMP", work);
    c
}

fn quiet(program: &Path) -> Command {
    use std::os::windows::process::CommandExt;
    use windows_sys::Win32::System::Threading::CREATE_NO_WINDOW;
    let mut c = Command::new(program);
    c.stdin(Stdio::null()).stderr(Stdio::null());
    // Windows looks for libraries there too.
    if let Some(own) = program.parent() {
        c.current_dir(own);
    }
    c.creation_flags(CREATE_NO_WINDOW);
    c
}

/// The setup row for the runtime, in a package that has a recorder.
pub fn row() -> Option<Value> {
    let addon = read_json(&home().join("addon.json")).ok()?;
    addon["recorder"].is_object().then(|| {
        let root =
            std::env::var_os("SystemRoot").map_or_else(|| "C:/Windows".into(), PathBuf::from);
        runtime_row(&root.join("System32"))
    })
}

fn runtime_row(system: &Path) -> Value {
    let mut row = json!({"id": "vcruntime", "label": "Microsoft Visual C++ runtime", "blocks": false, "state": "ok",
        "detail": "Found. Player views are recorded in CS2 with it"});
    let found: Vec<_> = RUNTIME
        .iter()
        .map(|f| blender::file_version(&system.join(f)))
        .collect();
    if found.iter().all(|v| v.is_some_and(|v| v >= RUNTIME_MIN)) {
        return row;
    }
    let why = if found.contains(&None) {
        "Not found"
    } else {
        "Too old"
    };
    row["state"] = "todo".into();
    row["detail"] = format!(
        "{why}. Only player views need it: get the X64 version from Microsoft and install it"
    )
    .into();
    row["link"] = "https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist".into();
    row
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_runtime_is_looked_for_where_windows_has_it() {
        let nowhere = runtime_row(Path::new("C:\\no such folder"));
        assert_eq!(
            (&nowhere["state"], &nowhere["blocks"]),
            (&json!("todo"), &json!(false))
        );
        assert!(nowhere["detail"].as_str().unwrap().starts_with("Not found"));
        // A file of Windows' own has a version of its own numbering.
        let one = blender::file_version(Path::new("C:\\Windows\\System32\\kernel32.dll"));
        assert!(one.is_some_and(|v| v.0 >= 6));
    }

    #[test]
    fn a_reader_puts_its_files_aside_in_the_recording() {
        let work = Path::new("C:\\recording\\work");
        let c = at_work(quiet(Path::new("C:\\tools\\a.exe")), work);
        let of: Vec<_> = c.get_envs().collect();
        assert_eq!(of.len(), 2);
        assert!(of.iter().all(|(_, to)| *to == Some(work.as_os_str())));
    }

    #[test]
    fn a_reading_without_a_recording_is_not_understood() {
        let demo = std::env::current_exe().unwrap();
        let here = std::env::temp_dir();
        for (first, last) in [("5", "4"), ("a", "9"), ("-1", "9"), ("1", "9")] {
            assert_eq!(read(&demo, first, last, &here), NOT_UNDERSTOOD);
        }
    }
}

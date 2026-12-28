//! The program Sightline runs. It starts the real one, in `program\`, and
//! stays until that has ended.
//!
//! In this first stage the real one runs with the Python of the Store's
//! Blender, which can only be started through a launcher that returns at
//! once and passes no input on. So the two talk over a named pipe with a
//! random name, for this account only and for one reader, and only that name
//! is on a command line. Down goes one line of JSON (`request`), back come a
//! line with the exit code, a line for standard error and then what goes to
//! standard output (`program\sharing\starter_line.py`).
//!
//! What the player typed can be a code that opens a computer: it is never
//! printed and never on a command line.

#[cfg(windows)]
mod windows;

use std::path::{Path, PathBuf};
use std::process::ExitCode;

/// The longest line the player can type is 100 characters.
const LONGEST_LINE: u64 = 1024;
/// As much as Sightline reads of an answer.
const LONGEST_ANSWER: u64 = 256 * 1024;

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let words: Vec<&str> = args.iter().map(String::as_str).collect();
    let known = matches!(
        words[..],
        ["setup", "list" | "undo"] | ["setup", "do", _] | ["share", "look"] | ["share", "draw", _]
    );
    if !known {
        eprintln!("Sightline starts this program. Settings > Add-ons has its buttons.");
        return ExitCode::from(2);
    }
    match run(&args) {
        Ok(code) => ExitCode::from(code),
        Err(why) => ExitCode::from(tell(args[0] == "setup", &why)),
    }
}

/// Say why nothing was done, and give the exit code. For `setup` Sightline
/// shows the player only what is in an answer.
fn tell(setup: bool, why: &str) -> u8 {
    if setup {
        println!("{}", no_setup(why));
        0
    } else {
        eprintln!("{why}");
        1
    }
}

fn folder(name: &str) -> Result<PathBuf, String> {
    let dir = std::env::var_os(name).map(PathBuf::from);
    dir.filter(|d| d.is_absolute())
        .ok_or_else(|| format!("{name} isn't set. Sightline starts this program."))
}

#[cfg(windows)]
fn cut() -> String {
    "Render on stopped before it was done.".into()
}

#[cfg(windows)]
fn run(args: &[String]) -> Result<u8, String> {
    use std::io::{Read, Write};

    let data = folder("SIGHTLINE_ADDON_DATA")?;
    let me = std::env::current_exe().map_err(|e| format!("Its own folder isn't known: {e}"))?;
    let program = me.with_file_name("program");
    let mut typed = None;
    if args[1] == "do" {
        let mut line = String::new();
        std::io::stdin()
            .take(LONGEST_LINE)
            .read_to_string(&mut line)
            .map_err(|_| "What you typed couldn't be read.")?;
        typed = Some(line.trim().to_owned()).filter(|l| !l.is_empty());
    }
    // Not `LOCALAPPDATA`: a Sightline with settings of its own changes that,
    // and all of them have to take the same lock.
    let local = windows::local_app_data()?;
    if args[1] == "draw" {
        one_lock(&local)?;
    }
    let pipe = windows::Pipe::new()?;
    windows::launch(&program.join(r"sharing\boot.py"), &pipe.name)?;
    let setup = args[0] == "setup";
    let mut line =
        pipe.wait(move || tell(setup, "Blender didn't start within a minute. Try again.").into())?;
    if args[1] == "draw" {
        // Sightline goes on when nobody has this file open any more, so the
        // program that does the work has to have it, not only this one.
        line.hand_over_stdin()?;
    }
    let run = std::env::var("SIGHTLINE_ADDON_RUN").unwrap_or_default();
    let data = data.to_str().ok_or("The add-on's folder isn't text.")?;
    let local = local.to_str().ok_or("AppData isn't text.")?;
    let ask = request(args, data, local, &run, typed.as_deref());
    line.file.write_all(ask.as_bytes()).map_err(|_| cut())?;

    let mut answer = Vec::new();
    // The end of the pipe is an error too, for Windows.
    let read = (&mut line.file)
        .take(LONGEST_ANSWER + 1)
        .read_to_end(&mut answer);
    if read.is_err() && !windows::ended(&read) || answer.len() as u64 > LONGEST_ANSWER {
        return Err(cut());
    }
    let (code, error, out) = split(&answer).ok_or_else(cut)?;
    if !error.is_empty() {
        eprintln!("{error}");
    }
    let mut stdout = std::io::stdout().lock();
    // Nobody may be listening any more, which is no failure of the work.
    let _ = stdout.write_all(out).and_then(|()| stdout.flush());
    Ok(code)
}

#[cfg(not(windows))]
fn run(_: &[String]) -> Result<u8, String> {
    let _ = (
        LONGEST_LINE,
        LONGEST_ANSWER,
        folder,
        one_lock,
        request,
        split,
    );
    Err("This program is for Windows.".into())
}

/// Two programs draw on this PC, and a lock file keeps them from doing it at
/// once. Windows gives a file that a program from the Store makes under
/// AppData a private place, which that program looks at first from then on,
/// and any other never sees it. One that is there already it opens where it
/// is. So this program, which isn't from the Store, makes the empty file.
/// Nobody writes into it or deletes it.
/// <https://learn.microsoft.com/en-us/windows/msix/desktop/desktop-to-uwp-behind-the-scenes>
fn one_lock(local: &Path) -> Result<(), String> {
    use std::io::ErrorKind::{AlreadyExists, NotFound};

    const FILE: &str = "render-on-this-pc.lock";
    let unknown = |e| format!("Whether this PC is free to draw can't be told just now: {e}");
    let packages = match std::fs::read_dir(local.join("Packages")) {
        Ok(all) => all.collect::<Result<Vec<_>, _>>().map_err(unknown)?,
        Err(e) if e.kind() == NotFound => Vec::new(),
        Err(e) => return Err(unknown(e)),
    };
    for package in packages {
        let name = package.file_name();
        if !name
            .to_string_lossy()
            .starts_with("BlenderFoundation.Blender_")
        {
            continue;
        }
        let own = package.path().join("LocalCache").join("Local");
        match own.join("Sightline").join(FILE).symlink_metadata() {
            Err(e) if e.kind() == NotFound => {}
            Err(e) => return Err(unknown(e)),
            Ok(_) => {
                return Err(format!(
                    "Blender from the Store has a file of its own called {FILE}, so two programs could draw at once. \
                     Nothing was drawn. It is in {}\\LocalCache\\Local\\Sightline.",
                    name.to_string_lossy()
                ));
            }
        }
    }
    let ours = local.join("Sightline");
    std::fs::create_dir_all(&ours).map_err(unknown)?;
    let new = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(ours.join(FILE));
    match new {
        Err(e) if e.kind() != AlreadyExists => Err(unknown(e)),
        _ => Ok(()),
    }
}

/// The one line that goes down the pipe.
fn request(args: &[String], data: &str, local: &str, run: &str, typed: Option<&str>) -> String {
    let args: Vec<String> = args.iter().map(|a| json(a)).collect();
    format!(
        "{{\"format\":\"sightline-render-on starter 1\",\"args\":[{}],\"data\":{},\"local\":{},\"run\":{},\"typed\":{}}}\n",
        args.join(","),
        json(data),
        json(local),
        json(run),
        typed.map_or("null".into(), json)
    )
}

/// The answer to `setup` when the program itself couldn't be started.
/// Without `registered`, so Sightline keeps the list it has.
fn no_setup(why: &str) -> String {
    format!(
        "{{\"format\":\"sightline-setup\",\"rows\":[],\"error\":{}}}",
        json(why)
    )
}

/// `text` as JSON, all of it ASCII.
fn json(text: &str) -> String {
    let mut out = String::from("\"");
    for c in text.encode_utf16() {
        match u8::try_from(c) {
            Ok(b @ (b'"' | b'\\')) => out.extend(['\\', char::from(b)]),
            Ok(b @ b' '..=b'~') => out.push(char::from(b)),
            _ => out.push_str(&format!("\\u{c:04x}")),
        }
    }
    out.push('"');
    out
}

/// The exit code, the words for standard error, and standard output.
fn split(answer: &[u8]) -> Option<(u8, &str, &[u8])> {
    let mut parts = answer.splitn(3, |b| *b == b'\n');
    let code = std::str::from_utf8(parts.next()?).ok()?.parse().ok()?;
    let error = std::str::from_utf8(parts.next()?).ok()?;
    Some((code, error, parts.next()?))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_request_is_one_line_of_plain_json() {
        let args = ["setup", "do", "connect-code"].map(str::to_owned);
        assert_eq!(
            request(&args, r"C:\Zoë", r"C:\L", "", Some("a \"b\"\n\u{1f600}")),
            "{\"format\":\"sightline-render-on starter 1\",\"args\":[\"setup\",\"do\",\"connect-code\"],\
             \"data\":\"C:\\\\Zo\\u00eb\",\"local\":\"C:\\\\L\",\"run\":\"\",\"typed\":\"a \\\"b\\\"\\u000a\\ud83d\\ude00\"}\n"
        );
        assert!(
            request(&args, "", "", "run-1", None).ends_with("\"run\":\"run-1\",\"typed\":null}\n")
        );
    }

    #[test]
    fn the_lock_is_one_file_for_both() {
        let local = std::env::temp_dir().join(format!("render-on-lock-{}", std::process::id()));
        std::fs::create_dir(&local).unwrap();
        let file = local.join("Sightline").join("render-on-this-pc.lock");
        assert_eq!(one_lock(&local), Ok(()));
        assert_eq!(std::fs::read(&file).unwrap(), b"");
        // It is never written to.
        std::fs::write(&file, b"x").unwrap();
        assert_eq!(one_lock(&local), Ok(()));
        assert_eq!(std::fs::read(&file).unwrap(), b"x");

        let packages = local.join("Packages");
        let own = |package: &str| packages.join(package).join("LocalCache/Local/Sightline");
        std::fs::create_dir_all(own("BlenderFoundation.Blender_x")).unwrap();
        std::fs::create_dir_all(own("Another_x")).unwrap();
        std::fs::write(own("Another_x").join("render-on-this-pc.lock"), b"").unwrap();
        assert_eq!(one_lock(&local), Ok(()));
        let private = own("BlenderFoundation.Blender_x").join("render-on-this-pc.lock");
        std::fs::write(&private, b"").unwrap();
        assert!(
            one_lock(&local)
                .unwrap_err()
                .contains("BlenderFoundation.Blender_x")
        );
        assert!(private.exists());
        std::fs::remove_dir_all(&local).unwrap();
    }

    #[test]
    fn a_failed_start_is_an_answer_too() {
        assert_eq!(
            no_setup("It isn't \"there\"."),
            r#"{"format":"sightline-setup","rows":[],"error":"It isn't \"there\"."}"#
        );
    }

    #[test]
    fn an_answer_is_taken_apart() {
        assert_eq!(split(b"0\n\n{}\n"), Some((0, "", &b"{}\n"[..])));
        assert_eq!(split(b"1\nNo.\n"), Some((1, "No.", &b""[..])));
        for bad in ["", "0", "0\n", "x\n\n", "300\n\n", "-1\n\n"] {
            assert_eq!(split(bad.as_bytes()), None, "{bad}");
        }
    }
}

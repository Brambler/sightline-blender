//! What Sightline runs for Render in Blender (its docs/addons.md, "Renderer,
//! version 1"). The work itself is done in Blender by `worker/run.py`; this
//! finds Blender, checks and translates the request, and stays until Blender
//! has ended.
//!
//! ```text
//! sightline-blender setup list | do <row> | undo
//! sightline-blender render run <request file>
//! sightline-blender recorder read <demo> <first tick> <last tick> <recording>
//! sightline-blender render action edit|save-look <folder> <version> [--name= --id= --into=]
//! ```

mod blender;
mod cache;
#[cfg(feature = "recorder")]
mod recorder;
mod request;
mod schema;
mod setup;
mod work;

use std::path::{Path, PathBuf};
use std::process::ExitCode;

/// The exit codes Sightline knows.
pub const DONE: u8 = 0;
pub const FAILED: u8 = 1;
pub const NOT_UNDERSTOOD: u8 = 2;
pub const BUSY: u8 = 5;

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args_os()
        .skip(1)
        .map(|a| a.to_string_lossy().into_owned())
        .collect();
    let args: Vec<&str> = args.iter().map(String::as_str).collect();
    let code = match args[..] {
        ["setup", "list"] => setup::list(),
        ["setup", "do", row] => setup::act(row),
        ["setup", "undo"] => setup::undo(),
        ["render", "run", file] => run(Path::new(file)),
        #[cfg(feature = "recorder")]
        ["recorder", "read", demo, first, last, recording] => {
            recorder::read(Path::new(demo), first, last, Path::new(recording))
        }
        ["render", "action", id, folder, version, ref more @ ..] => {
            action(id, Path::new(folder), version, more)
        }
        _ => NOT_UNDERSTOOD,
    };
    ExitCode::from(code)
}

/// The add-on's own folder: where this program is.
pub fn home() -> PathBuf {
    std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(Path::to_path_buf))
        .unwrap_or_default()
}

/// The folders Sightline gives an add-on.
pub fn given(name: &str) -> Option<PathBuf> {
    std::env::var_os(name)
        .filter(|v| !v.is_empty())
        .map(PathBuf::from)
}

fn run(file: &Path) -> u8 {
    let asked = std::fs::read(file)
        .map_err(|e| e.to_string())
        .and_then(|b| serde_json::from_slice(&b).map_err(|e| e.to_string()))
        .and_then(|v| request::understand(&v, &home(), given("SIGHTLINE_ADDON_DATA").as_deref()));
    match asked {
        Ok(asked) => work::render(&asked),
        Err(why) => {
            eprintln!("{why}");
            NOT_UNDERSTOOD
        }
    }
}

fn action(id: &str, folder: &Path, version: &str, more: &[&str]) -> u8 {
    if !request::is_version(version) {
        return NOT_UNDERSTOOD;
    }
    match (id, more) {
        ("edit", []) => work::edit(folder, version),
        ("save-look", [name, id, into]) => {
            match (
                name.strip_prefix("--name="),
                id.strip_prefix("--id="),
                into.strip_prefix("--into="),
            ) {
                (Some(name), Some(id), Some(into)) => {
                    work::save_look(folder, version, name, id, Path::new(into))
                }
                _ => NOT_UNDERSTOOD,
            }
        }
        _ => NOT_UNDERSTOOD,
    }
}

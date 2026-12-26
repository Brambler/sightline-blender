//! What the worker keeps so that a map's next import is quicker, in
//! `SIGHTLINE_ADDON_CACHE`. Nothing is removed from any other folder: the
//! file Sightline puts there shows that it is the add-on's own.

use std::fs;
use std::path::{Path, PathBuf};

const MARK: &str = "sightline-folder.json";

/// Made by the importer and taken away by it, unless it is ended.
const HALF_MADE: [&str; 6] = [
    "map-export-",
    "lightmap-export-",
    "light-probe-export-",
    "probe-export-",
    "sky-export-",
    "material-texture-",
];

pub fn folder() -> Option<PathBuf> {
    crate::given("SIGHTLINE_ADDON_CACHE").filter(|d| d.join(MARK).is_file())
}

fn entries(dir: &Path) -> impl Iterator<Item = (String, PathBuf)> {
    fs::read_dir(dir)
        .into_iter()
        .flatten()
        .flatten()
        .map(|e| (e.file_name().to_string_lossy().into_owned(), e.path()))
}

/// Clear what ended runs left: their notes, and half-made exports, which
/// can be several GB. Those don't say whose they are, so they stay while a
/// run is at work. Says whether none is.
pub fn tidy(dir: &Path) -> bool {
    let mut free = true;
    for (name, path) in entries(dir) {
        if let Some(pid) = name.strip_prefix("run-").and_then(|p| p.parse().ok()) {
            if crate::work::is_ours(pid) {
                free = false;
            } else {
                let _ = fs::remove_dir_all(path);
            }
        }
    }
    if free {
        for (name, path) in entries(dir) {
            if HALF_MADE.iter().any(|h| name.starts_with(h)) {
                let _ = fs::remove_dir_all(path);
            }
        }
    }
    free
}

pub fn size(dir: &Path) -> u64 {
    entries(dir)
        .filter_map(|(_, p)| fs::symlink_metadata(&p).ok().map(|m| (p, m)))
        .map(|(p, m)| if m.is_dir() { size(&p) } else { m.len() })
        .sum()
}

pub fn clear(dir: &Path) -> Result<(), String> {
    if !tidy(dir) {
        return Err("A render is using them. Try again when it has finished.".into());
    }
    let mut left = None;
    for (name, path) in entries(dir).filter(|(n, _)| n != MARK) {
        let gone = match fs::symlink_metadata(&path) {
            Ok(m) if m.is_dir() => fs::remove_dir_all(&path),
            _ => fs::remove_file(&path),
        };
        if let Err(e) = gone {
            left = Some(format!("{name} couldn't be removed: {e}."));
        }
    }
    left.map_or(Ok(()), Err)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_what_is_ours_goes() {
        let dir =
            std::env::temp_dir().join(format!("sightline-blender-cache-{}", std::process::id()));
        let has = |n: &str| dir.join(n).exists();
        let me = format!("run-{}", std::process::id());
        for d in [
            "map-export-a1/assets",
            "my-map-export-b",
            "de_x-0123",
            "run-4294967290",
            &me,
        ] {
            fs::create_dir_all(dir.join(d)).unwrap();
        }
        fs::write(dir.join(MARK), "{}").unwrap();
        fs::write(dir.join("de_x-0123/a.glb"), [0; 100]).unwrap();
        assert_eq!(size(&dir), 102);
        // A run at work (this test's process) keeps everything but the dead one's notes.
        assert!(!tidy(&dir) && has("map-export-a1") && !has("run-4294967290"));
        assert!(clear(&dir).is_err() && has("de_x-0123"));
        fs::remove_dir(dir.join(&me)).unwrap();
        // A dead run's number may be some other program's by now.
        let mut other = std::process::Command::new("ping")
            .args(["-n", "30", "127.0.0.1"])
            .stdout(std::process::Stdio::null())
            .spawn()
            .unwrap();
        let its = format!("run-{}", other.id());
        fs::create_dir(dir.join(&its)).unwrap();
        assert!(tidy(&dir) && !has(&its));
        other.kill().unwrap();
        other.wait().unwrap();
        assert!(!has("map-export-a1") && has("my-map-export-b") && has("de_x-0123"));
        clear(&dir).unwrap();
        assert!(!has("de_x-0123") && has(MARK));
        fs::remove_dir_all(&dir).unwrap();
    }
}

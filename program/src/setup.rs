//! The rows under Settings > Add-ons: Blender, what the recorder needs, and
//! the map files kept.

use std::fs;
use std::path::Path;

use serde_json::json;

use crate::{DONE, NOT_UNDERSTOOD, blender, cache, given, home};

fn tell(error: Option<&str>) -> u8 {
    let data = given("SIGHTLINE_ADDON_DATA");
    let name = blender::Wanted::read(&home()).map_or("Blender".into(), |w| w.name());
    let mut row = match blender::find(&home(), data.as_deref()) {
        Ok(b) => json!({"state": "ok", "detail": format!("Found: {}", b.from)}),
        Err(why) => json!({"state": "todo", "detail": why, "action": "Choose blender.exe…",
            "link": "https://www.blender.org/download/"}),
    };
    row["id"] = "blender".into();
    row["label"] = name.into();
    let mut rows = vec![row];
    #[cfg(feature = "recorder")]
    rows.extend(crate::recorder::row());
    if let Some((dir, size)) = cache::folder().map(|d| (d.clone(), cache::size(&d)))
        && size > 50_000_000
    {
        let drive = dir.to_string_lossy().chars().take(2).collect::<String>();
        rows.push(json!({"id": "cache", "label": "Kept map files", "state": "ok", "blocks": false, "action": "Clear",
            "detail": format!("{:.1} GB on {drive}. A map's next render starts minutes sooner with them",
                size as f64 / 1e9)}));
    }
    let mut out = json!({"format": "sightline-setup", "rows": rows, "registered": []});
    if let Some(e) = error {
        out["error"] = e.into();
    }
    println!("{out}");
    DONE
}

pub fn list() -> u8 {
    tell(None)
}

pub fn act(row: &str) -> u8 {
    if row == "cache" {
        let done = cache::folder().map_or(Ok(()), |d| cache::clear(&d));
        return tell(done.err().as_deref());
    }
    if row != "blender" {
        return NOT_UNDERSTOOD;
    }
    let Some(data) = given("SIGHTLINE_ADDON_DATA") else {
        return NOT_UNDERSTOOD;
    };
    let before = blender::find(&home(), Some(&data)).is_ok();
    let error = blender::ask().and_then(|p| blender::choose(&data, &p).err());
    let error = error.map(|e| format!("Your choice couldn't be saved: {e}."));
    // One that is too old or too new isn't kept.
    if !before && blender::find(&home(), Some(&data)).is_err() {
        let there = blender::all(Some(&data))
            .first()
            .is_some_and(|b| b.from == "the one you chose");
        blender::forget(&data);
        if there {
            let name = blender::Wanted::read(&home()).map_or(String::new(), |w| w.name());
            return tell(Some(&format!("That one isn't {name}.")));
        }
    }
    tell(error.as_deref())
}

/// Nothing was put into another program. The player's choice goes too.
pub fn undo() -> u8 {
    if let Some(data) = given("SIGHTLINE_ADDON_DATA") {
        blender::forget(&data);
    }
    // What the graphics card's driver prepared for Blender (`programs.py`). A
    // Sightline being tried out has a LOCALAPPDATA of its own and leaves it be.
    if let Some(local) = given("LOCALAPPDATA") {
        forget_programs(&local.join("Sightline").join("blender-programs"));
    }
    list()
}

/// Only OptiX's own files go, as in `programs.py`, and what is empty then.
fn forget_programs(place: &Path) {
    let folder = |p: &Path| fs::symlink_metadata(p).is_ok_and(|m| m.file_type().is_dir());
    let inside = |p: &Path| fs::read_dir(p).into_iter().flatten().flatten();
    if !folder(place) {
        return;
    }
    for each in inside(place).map(|e| e.path()).filter(|p| folder(p)) {
        let name = each.file_name().unwrap_or_default().to_string_lossy();
        if !(name.starts_with("blender-") && name.contains("-driver-")) {
            continue;
        }
        for file in inside(&each) {
            let name = file.file_name().to_string_lossy().to_lowercase();
            if name.starts_with("optix") && name.contains("cache.db")
                || name == "ready-blur"
                || name == "ready-still"
            {
                let _ = fs::remove_file(file.path());
            }
        }
        let _ = fs::remove_dir(&each);
    }
    let _ = fs::remove_dir(place);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_prepared_programs_go() {
        let place = std::env::temp_dir().join(format!("sightline-programs-{}", std::process::id()));
        let (one, two) = ("blender-5.3.1-driver-1", "blender-5.3.1-driver-2");
        for name in [one, two, "mine"] {
            fs::create_dir_all(place.join(name)).unwrap();
            fs::write(place.join(name).join("optix7cache.db"), "x").unwrap();
            fs::write(place.join(name).join("ready-blur"), "").unwrap();
        }
        fs::write(place.join(two).join("mine.txt"), "x").unwrap();
        forget_programs(&place);
        assert!(!place.join(one).exists());
        assert!(
            !place.join(two).join("optix7cache.db").exists()
                && !place.join(two).join("ready-blur").exists()
        );
        assert!(place.join(two).join("mine.txt").exists());
        assert!(place.join("mine").join("optix7cache.db").exists());
        fs::remove_file(place.join(two).join("mine.txt")).unwrap();
        fs::remove_dir_all(place.join("mine")).unwrap();
        // One that a Blender has open stays, as does what a link leads to.
        fs::write(place.join(two).join("optix7cache.db"), "x").unwrap();
        #[cfg(windows)]
        {
            use std::os::windows::fs::OpenOptionsExt;
            let mut open = fs::OpenOptions::new();
            let held = open
                .read(true)
                .share_mode(1)
                .open(place.join(two).join("optix7cache.db"));
            forget_programs(&place);
            assert!(held.is_ok() && place.join(two).join("optix7cache.db").exists());
            drop(held);
            let away = place.with_extension("away");
            fs::create_dir_all(&away).unwrap();
            fs::write(away.join("optix7cache.db"), "x").unwrap();
            let link = place.join("blender-5.3.1-driver-3");
            let made = std::process::Command::new("cmd")
                .args(["/c", "mklink", "/J"])
                .arg(&link)
                .arg(&away)
                .output();
            assert!(made.is_ok_and(|m| m.status.success()));
            forget_programs(&place);
            assert!(away.join("optix7cache.db").exists());
            fs::remove_dir(&link).unwrap();
            fs::remove_dir_all(&away).unwrap();
        }
        forget_programs(&place);
        assert!(!place.exists());
        forget_programs(&place);
    }
}

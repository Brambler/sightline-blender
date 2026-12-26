//! The rows under Settings > Add-ons: Blender, what the recorder needs, and
//! the map files kept.

use serde_json::json;

use crate::{DONE, NOT_UNDERSTOOD, blender, cache, given, home, recorder};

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
    rows.extend(recorder::row());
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
    list()
}

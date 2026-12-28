//! The request Sightline writes. Anything in it this program doesn't know
//! refuses the whole of it: an option must never be left out without a word.

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

use serde_json::Value;

use crate::schema;

#[derive(Debug, PartialEq)]
pub enum Task {
    /// A new version: every frame, or a few quick ones, or, with `into`, none
    /// here: it is written into that empty folder for other computers.
    Make {
        quick: bool,
        into: Option<Away>,
        /// Preset ids, in the order of the kinds.
        look: Vec<String>,
        quality: Option<String>,
        settings: Value,
        /// The shot is imported again, though the folder has its scene.
        anew: bool,
    },
    /// The frames this version lacks, as it was made.
    Finish(String),
    /// This version, as it was made, for other computers.
    Pack { version: String, into: Away },
    /// The pictures other computers drew for this version, in that folder.
    Collect { version: String, from: PathBuf },
}

/// The empty folder a version is written into for other computers, and the kind
/// of card all of them draw it with.
#[derive(Debug, PartialEq)]
pub struct Away {
    pub folder: PathBuf,
    pub way: &'static str,
}

#[derive(Debug, PartialEq)]
pub struct Asked {
    pub folder: PathBuf,
    pub task: Task,
    /// CS2's recording of a player's view, and how many ticks its frames are
    /// named ahead of what they show. Only for a shot without a scene yet.
    pub recording: Option<(PathBuf, i64)>,
    /// `game`, `models`, `source2viewer`: what Sightline told.
    pub paths: BTreeMap<String, String>,
}

/// A version's folder name and nothing else: no way out of `versions`.
pub fn is_version(name: &str) -> bool {
    !name.is_empty()
        && name.len() <= 120
        && !name.starts_with(['.', '-'])
        && !name.ends_with('.')
        && name
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || "-_.".contains(c))
}

/// A preset's id, the same letters as in Sightline.
pub fn is_id(id: &str) -> bool {
    !id.is_empty()
        && id.len() <= 100
        && id
            .bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b"-_".contains(&b))
}

fn only(v: &Value, what: &str, known: &[&str]) -> Result<(), String> {
    match v {
        Value::Null => Ok(()),
        Value::Object(o) => match o.keys().find(|k| !known.contains(&k.as_str())) {
            Some(k) => Err(format!("{what} has {k}, which this add-on doesn't know.")),
            None => Ok(()),
        },
        _ => Err(format!("{what} isn't a list.")),
    }
}

fn empty(v: &Value) -> bool {
    v.is_null() || v.as_object().is_some_and(|o| o.is_empty())
}

pub fn read_json(file: &Path) -> Result<Value, String> {
    let size = std::fs::metadata(file).map_or(0, |m| m.len());
    if size > 16_000_000 {
        return Err(format!("{}: too big", file.display()));
    }
    let bytes = std::fs::read(file).map_err(|e| format!("{}: {e}", file.display()))?;
    let bytes = bytes.strip_prefix(b"\xef\xbb\xbf").unwrap_or(&bytes);
    serde_json::from_slice(bytes).map_err(|e| format!("{}: {e}", file.display()))
}

/// A new version's look, quality and settings, and what becomes of it.
fn new_version(
    r: &Value,
    home: &Path,
    data: Option<&Path>,
    quick: bool,
    into: Option<Away>,
) -> Result<Task, String> {
    let doc = read_json(&home.join("settings.json"))?;
    let mut look = Vec::new();
    let picked = r["look"].as_object().cloned().unwrap_or_default();
    if !(r["look"].is_null() || r["look"].is_object()) {
        return Err("The look isn't a list.".into());
    }
    for (kind, id) in &picked {
        let id = id.as_str().filter(|i| is_id(i));
        let id = id.ok_or_else(|| format!("The look's {kind} isn't a preset's name."))?;
        let own = data.map(|d| d.join("presets"));
        let there = |d: &Path| d.join(kind).join(format!("{id}.json")).is_file();
        if !schema::has(&doc, "kinds", kind)
            || !(there(&home.join("presets")) || own.as_deref().is_some_and(there))
        {
            return Err(format!("There is no {kind} called {id}."));
        }
        look.push(id.to_owned());
    }
    let quality = match &r["quality"] {
        Value::Null => None,
        Value::String(q) if schema::has(&doc, "qualities", q) => Some(q.clone()),
        q => return Err(format!("There is no quality {q}.")),
    };
    let settings = match &r["settings"] {
        Value::Null => serde_json::json!({}),
        s => s.clone(),
    };
    schema::check(&doc, &settings)?;
    let anew = match &r["anew"] {
        Value::Null => false,
        Value::Bool(b) => *b,
        _ => return Err("anew is neither true nor false.".into()),
    };
    Ok(Task::Make {
        quick,
        into,
        look,
        quality,
        settings,
        anew,
    })
}

/// A folder of Sightline's that a task names.
fn full_path(v: &Value, what: &str) -> Result<PathBuf, String> {
    let path = v.as_str().map(PathBuf::from).filter(|p| p.is_absolute());
    path.ok_or_else(|| format!("{what} isn't a full path."))
}

fn away(pack: &Value) -> Result<Away, String> {
    let way = match pack["way"].as_str() {
        Some("cuda") => "cuda",
        Some("metal") => "metal",
        _ => return Err(
            "Only computers with an NVIDIA card (CUDA) and Macs (Metal) can draw parts of a clip."
                .into(),
        ),
    };
    let folder = full_path(&pack["into"], "pack's folder")?;
    Ok(Away { folder, way })
}

/// `home` is the add-on's folder, `data` the player's own presets' parent.
pub fn understand(r: &Value, home: &Path, data: Option<&Path>) -> Result<Asked, String> {
    if !r.is_object() || r["format"] != "sightline-render-request" || r["request"] != 1 {
        return Err("This isn't a request this add-on knows.".into());
    }
    only(
        r,
        "The request",
        &[
            "format",
            "request",
            "task",
            "folder",
            "look",
            "quality",
            "settings",
            "anew",
            "paths",
            "recording",
            "recording_ahead",
        ],
    )?;
    let folder = PathBuf::from(r["folder"].as_str().ok_or("There is no folder.")?);
    if !folder.is_absolute() {
        return Err("The folder isn't a full path.".into());
    }
    only(&r["paths"], "paths", &["game", "models", "source2viewer"])?;
    let mut paths = BTreeMap::new();
    for (k, v) in r["paths"].as_object().into_iter().flatten() {
        let v = v
            .as_str()
            .ok_or_else(|| format!("The path {k} isn't text."))?;
        // Blender works from another folder, where a shorter path would lead nowhere.
        if !Path::new(v).is_absolute() {
            return Err(format!("The path {k} isn't a full path."));
        }
        paths.insert(k.clone(), v.to_owned());
    }
    let recording = match (&r["recording"], &r["recording_ahead"]) {
        (Value::Null, Value::Null) => None,
        (Value::String(dir), Value::Number(ahead)) => {
            let (dir, ahead) = (PathBuf::from(dir), ahead.as_i64());
            let ahead = ahead.filter(|a| dir.is_absolute() && a.abs() <= 10_000);
            Some((dir, ahead.ok_or("The recording isn't told rightly.")?))
        }
        _ => return Err("The recording isn't told rightly.".into()),
    };
    let task = match &r["task"] {
        Value::String(t) if t == "make" || t == "preview" => {
            new_version(r, home, data, t == "preview", None)?
        }
        Value::Object(t)
            if t.len() == 1 && t.contains_key("pack") && t["pack"]["version"].is_null() =>
        {
            let pack = &t["pack"];
            only(pack, "pack", &["version", "into", "way"])?;
            if pack.get("version").is_none() {
                return Err("pack doesn't say which version.".into());
            }
            new_version(r, home, data, false, Some(away(pack)?))?
        }
        Value::Object(t) if t.len() == 1 => {
            let (name, about) = t.iter().next().expect("one");
            only(
                about,
                name,
                match name.as_str() {
                    "finish" => &["version"],
                    "pack" => &["version", "into", "way"],
                    "collect" => &["version", "from"],
                    _ => return Err(format!("This add-on doesn't know the task {name}.")),
                },
            )?;
            if !(empty(&r["look"]) && empty(&r["settings"]) && r["quality"].is_null()) {
                return Err(
                    "A version is finished as it was made, without a look of its own.".into(),
                );
            }
            if !r["anew"].is_null() {
                return Err("Only a new version can be prepared again.".into());
            }
            if recording.is_some() {
                return Err(
                    "A version is finished from its own scene, without a recording.".into(),
                );
            }
            let version = about["version"].as_str().filter(|v| is_version(v));
            let version = version.ok_or_else(|| format!("{name} names no version."))?;
            let version = version.to_owned();
            match name.as_str() {
                "finish" => Task::Finish(version),
                "pack" => Task::Pack {
                    version,
                    into: away(about)?,
                },
                _ => Task::Collect {
                    version,
                    from: full_path(&about["from"], "collect's folder")?,
                },
            }
        }
        t => return Err(format!("This add-on doesn't know the task {t}.")),
    };
    Ok(Asked {
        folder,
        task,
        recording,
        paths,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn addon() -> PathBuf {
        Path::new(env!("CARGO_MANIFEST_DIR")).join("../addon")
    }

    fn good() -> Value {
        json!({"format": "sightline-render-request", "request": 1, "task": "make",
            "folder": "C:\\Renders\\one", "look": {"mood": "night", "camera": "film"},
            "quality": "good", "settings": {"light": {"height": 10}},
            "paths": {"game": "C:\\game\\csgo"}})
    }

    #[test]
    fn a_request_is_taken_apart() {
        let a = understand(&good(), &addon(), None).unwrap();
        assert_eq!(a.folder, Path::new("C:\\Renders\\one"));
        assert_eq!(a.paths["game"], "C:\\game\\csgo");
        let Task::Make {
            quick,
            into,
            mut look,
            quality,
            settings,
            anew,
        } = a.task
        else {
            panic!()
        };
        look.sort();
        assert_eq!((quick, look), (false, vec!["film".into(), "night".into()]));
        assert_eq!((into, anew), (None, false));
        assert_eq!(
            (quality.as_deref(), settings),
            (Some("good"), json!({"light": {"height": 10}}))
        );
        let mut r = good();
        r["task"] = json!("preview");
        r["quality"] = Value::Null;
        let a = understand(&r, &addon(), None).unwrap();
        assert!(matches!(
            a.task,
            Task::Make {
                quick: true,
                quality: None,
                ..
            }
        ));
    }

    #[test]
    fn a_new_version_can_have_the_shot_prepared_again() {
        let ask = |task: Value, anew: Value| {
            let mut r = good();
            (r["task"], r["anew"]) = (task, anew);
            understand(&r, &addon(), None).map(|a| matches!(a.task, Task::Make { anew: true, .. }))
        };
        for task in ["make", "preview"] {
            assert_eq!(ask(json!(task), json!(true)), Ok(true));
            assert_eq!(ask(json!(task), json!(false)), Ok(false));
            assert!(ask(json!(task), json!("yes")).is_err());
        }
        // A version that is there is finished from its own scene.
        let mut r = good();
        (r["task"], r["anew"]) = (json!({"finish": {"version": "001-dusk"}}), json!(true));
        (r["look"], r["settings"], r["quality"]) = (json!({}), json!({}), Value::Null);
        let why = understand(&r, &addon(), None).map(|_| ()).unwrap_err();
        assert!(why.contains("prepared again"), "{why}");
        r["anew"] = Value::Null;
        assert!(understand(&r, &addon(), None).is_ok());
    }

    #[test]
    fn a_recording_comes_with_its_number_or_not_at_all() {
        let ask = |more: Value| {
            let mut r = good();
            for (k, v) in more.as_object().unwrap() {
                r[k] = v.clone();
            }
            understand(&r, &addon(), None).map(|a| a.recording)
        };
        let dir = "C:\\Sightline\\recordings\\ab\\view-1";
        assert_eq!(ask(json!({})), Ok(None));
        for n in [56, 0, -3] {
            let told = ask(json!({"recording": dir, "recording_ahead": n}));
            assert_eq!(told, Ok(Some((dir.into(), n))));
        }
        for bad in [
            json!({"recording": dir}),
            json!({"recording_ahead": 56}),
            json!({"recording": "view-1", "recording_ahead": 56}),
            json!({"recording": dir, "recording_ahead": 0.5}),
            json!({"recording": dir, "recording_ahead": 56, "task": {"finish": {"version": "001-a"}},
                "look": null, "quality": null, "settings": null}),
        ] {
            assert!(ask(bad).is_err());
        }
    }

    #[test]
    fn finish_takes_nothing_but_the_version() {
        let finish = |look: Value, version: &str| {
            json!({"format": "sightline-render-request", "request": 1,
                "task": {"finish": {"version": version}}, "folder": "C:\\Renders\\one",
                "look": look, "quality": null, "settings": {}, "paths": {}})
        };
        let ask = |r: Value| understand(&r, &addon(), None);
        assert_eq!(
            ask(finish(json!({}), "001-night")).unwrap().task,
            Task::Finish("001-night".into())
        );
        assert!(ask(finish(json!({"mood": "night"}), "001-night")).is_err());
        for bad in [
            "",
            "..",
            "a/b",
            "a\\b",
            "C:x",
            ".hidden",
            "a b",
            "--preview",
        ] {
            assert!(ask(finish(json!({}), bad)).is_err(), "{bad:?}");
        }
    }

    #[test]
    fn a_version_goes_to_other_computers_and_its_pictures_come_back() {
        let folder = "C:\\Sightline\\part-1\\into";
        let ask = |r: &Value| understand(r, &addon(), None);
        // A new one, as make begins it: with a look, and maybe a recording.
        let mut r = good();
        r["task"] = json!({"pack": {"version": null, "into": folder, "way": "cuda"}});
        r["recording"] = json!("C:\\Sightline\\recordings\\ab\\view-1");
        r["recording_ahead"] = json!(56);
        let a = ask(&r).unwrap();
        assert!(a.recording.is_some());
        let Task::Make {
            quick: false,
            into: Some(into),
            look,
            ..
        } = a.task
        else {
            panic!()
        };
        let away = |way| Away {
            folder: folder.into(),
            way,
        };
        assert_eq!((into, look.len()), (away("cuda"), 2));
        // One that is there, and what came back for it: as it was made.
        let plain = |task: Value| {
            json!({"format": "sightline-render-request", "request": 1, "task": task,
                "folder": "C:\\Renders\\one", "look": {}, "quality": null, "settings": {}, "paths": {}})
        };
        let version = || "001-night".to_owned();
        assert_eq!(
            ask(&plain(
                json!({"pack": {"version": "001-night", "into": folder, "way": "metal"}})
            ))
            .map(|a| a.task),
            Ok(Task::Pack {
                version: version(),
                into: away("metal")
            })
        );
        assert_eq!(
            ask(&plain(
                json!({"collect": {"version": "001-night", "from": folder}})
            ))
            .map(|a| a.task),
            Ok(Task::Collect {
                version: version(),
                from: folder.into()
            })
        );
        for bad in [
            json!({"pack": {"version": "001-night", "way": "cuda"}}),
            json!({"pack": {"into": folder, "way": "cuda"}}),
            json!({"pack": {"version": "../x", "into": folder, "way": "cuda"}}),
            json!({"pack": {"version": 1, "into": folder, "way": "cuda"}}),
            json!({"pack": {"version": null, "into": "into", "way": "cuda"}}),
            json!({"pack": {"version": null, "into": folder, "way": "cuda", "also": 1}}),
            json!({"pack": {"version": null, "into": folder}}),
            json!({"pack": {"version": "001-night", "into": folder}}),
            json!({"pack": {"version": "001-night", "into": folder, "way": "optix"}}),
            json!({"pack": {"version": "001-night", "into": folder, "way": "--way"}}),
            json!({"collect": {"version": "001-night", "from": folder, "way": "cuda"}}),
            json!({"pack": null}),
            json!({"collect": {"version": null, "from": folder}}),
            json!({"collect": {"version": "001-night", "into": folder}}),
            json!({"collect": {"version": "001-night", "from": "from"}}),
            json!({"collect": {"version": "001-night", "from": folder}, "finish": {"version": "001-night"}}),
            json!({}),
        ] {
            assert!(ask(&plain(bad.clone())).is_err(), "{bad}");
        }
        for (key, v) in [
            ("look", json!({"mood": "night"})),
            ("quality", json!("good")),
        ] {
            let mut r = plain(json!({"collect": {"version": "001-night", "from": folder}}));
            r[key] = v;
            assert!(ask(&r).is_err(), "{key}");
        }
    }

    #[test]
    fn anything_unknown_refuses_it() {
        for (at, v) in [
            ("/extra", json!(1)),
            ("/request", json!(2)),
            ("/format", json!("other")),
            ("/task", json!("draw")),
            ("/task", json!({"finish": {"version": "001-a"}, "also": 1})),
            ("/folder", json!("relative")),
            ("/look/mood", json!("no-such-mood")),
            ("/look/mood", json!("../mood/night")),
            ("/look/weather", json!("night")),
            ("/quality", json!("huge")),
            ("/settings/light/height", json!("high")),
            ("/settings/light/glitter", json!(1)),
            ("/paths/demo", json!("C:\\x")),
            ("/paths/models", json!("models")),
            ("/paths/models", json!("\\models")),
        ] {
            let mut r = good();
            let (parent, key) = at.rsplit_once('/').unwrap();
            r.pointer_mut(parent).unwrap()[key] = v;
            assert!(understand(&r, &addon(), None).is_err(), "{at}");
        }
    }
}

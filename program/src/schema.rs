//! `settings.json`: which values fit. The table is Sightline's, in its
//! docs/addons.md, "Settings and presets".

use serde_json::Value;

/// The setting `group.id`, as `settings.json` describes it.
fn setting<'a>(doc: &'a Value, group: &str, id: &str) -> Option<&'a Value> {
    let named = |v: &&Value, name: &str| v["id"] == name;
    let group = doc["groups"].as_array()?.iter().find(|g| named(g, group))?;
    group["settings"].as_array()?.iter().find(|s| named(s, id))
}

fn fits(setting: &Value, v: &Value) -> bool {
    let within = |n: f64| {
        setting["min"].as_f64().is_some_and(|a| n >= a)
            && setting["max"].as_f64().is_some_and(|b| n <= b)
    };
    match setting["type"].as_str() {
        Some("number") => v.as_f64().is_some_and(within),
        Some("int") => v.as_f64().is_some_and(|n| n.fract() == 0.0 && within(n)),
        Some("bool") => v.is_boolean(),
        Some("choice") => setting["options"]
            .as_array()
            .is_some_and(|o| o.iter().any(|o| o[0] == *v)),
        Some("colour") => v.as_array().is_some_and(|c| {
            c.len() == 3
                && c.iter()
                    .all(|x| x.as_f64().is_some_and(|x| (0.0..=1.0).contains(&x)))
        }),
        _ => false,
    }
}

/// Every value in `{group: {setting: value}}` is one of ours and fits.
pub fn check(doc: &Value, values: &Value) -> Result<(), String> {
    let groups = values.as_object().ok_or("The settings aren't a list.")?;
    for (group, items) in groups {
        let items = items
            .as_object()
            .ok_or_else(|| format!("{group} isn't a list of settings."))?;
        for (id, v) in items {
            let s = setting(doc, group, id)
                .ok_or_else(|| format!("There is no setting {group}.{id}."))?;
            if !fits(s, v) {
                return Err(format!("{v} doesn't fit {group}.{id}."));
            }
        }
    }
    Ok(())
}

pub fn has(doc: &Value, list: &str, id: &str) -> bool {
    doc[list]
        .as_array()
        .is_some_and(|a| a.iter().any(|x| x["id"] == id))
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn only_values_that_fit_are_taken() {
        let doc = json!({"groups": [{"id": "a", "settings": [
            {"id": "n", "type": "number", "min": 0.0, "max": 2.0},
            {"id": "i", "type": "int", "min": 1, "max": 90},
            {"id": "b", "type": "bool"},
            {"id": "c", "type": "choice", "options": [["game", "CS2's own"], [24, "Film"]]},
            {"id": "k", "type": "colour"}]}]});
        let fits = |id: &str, v: Value| check(&doc, &json!({"a": {id: v}})).is_ok();
        for (id, v) in [
            ("n", json!(0)),
            ("n", json!(2.0)),
            ("i", json!(48.0)),
            ("b", json!(false)),
            ("c", json!("game")),
            ("c", json!(24)),
            ("k", json!([0, 0.5, 1])),
        ] {
            assert!(fits(id, v.clone()), "{id} {v}");
        }
        for (id, v) in [
            ("n", json!(2.1)),
            ("n", json!(true)),
            ("n", json!("1")),
            ("i", json!(1.5)),
            ("i", json!(0)),
            ("b", json!(1)),
            ("c", json!("clay")),
            ("k", json!([0, 1])),
            ("k", json!([0, 1, 1.1])),
            ("other", json!(1)),
        ] {
            assert!(!fits(id, v.clone()), "{id} {v}");
        }
        assert!(check(&doc, &json!({"b": {"n": 1}})).is_err());
        assert!(check(&doc, &json!({"a": 1})).is_err());
    }
}

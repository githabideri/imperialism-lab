// town-rename: give historical placeholder town names ("Frog City" /
// "FrogCity") proper generated names, using the core's own generator and
// the town_names LCG stream of the document. Round-trips the checkpoint
// document through serde_json with preserve_order so ordered maps keep
// their key order (the P5 continuation-critical property).
//
// The tool verifies before writing: the output document must differ from
// the input ONLY in the renamed town names and the town_names stream
// state. Any other difference (value, key, or key order) aborts.
//
// usage: town-rename <checkpoint.json> <output.json>

use serde_json::Value;

fn main() {
    let args: Vec<String> = std::env::args().collect();
    assert_eq!(args.len(), 3, "usage: town-rename <checkpoint.json> <output.json>");
    let raw = std::fs::read_to_string(&args[1]).expect("read checkpoint");
    let original: Value = serde_json::from_str(&raw).expect("parse checkpoint");
    let mut doc: Value = original.clone();
    let stream = doc["state"]["rng"]["town_names"]
        .as_u64()
        .map(|v| v as u32)
        .unwrap_or_else(imperialism_core::rng_default_town_names_state);
    let mut lcg = imperialism_core::RetailLcg::from_state(stream);

    let majors = doc["state"]["nations"]["majors"]
        .as_object_mut()
        .expect("majors is a map");
    let mut keys: Vec<String> = majors.keys().cloned().collect();
    keys.sort_by(|a, b| {
        let ia: u32 = a.parse().unwrap_or(0);
        let ib: u32 = b.parse().unwrap_or(0);
        ia.cmp(&ib)
    });
    let mut renamed = Vec::new();
    for k in &keys {
        let major = majors.get_mut(k.as_str()).expect("major entry");
        let Some(towns) = major.get_mut("towns").and_then(Value::as_object_mut) else {
            continue;
        };
        for (tile, town) in towns.iter_mut() {
            let name = town.get("name").and_then(Value::as_str).unwrap_or("").to_string();
            if name != "FrogCity" && name != "Frog City" {
                continue;
            }
            let nation = town
                .get("owner_nation")
                .and_then(Value::as_u64)
                .unwrap_or(u64::MAX) as u8;
            let fresh =
                imperialism_core::generate_town_name(&mut lcg, imperialism_core::NationId::new(nation));
            town["name"] = Value::String(fresh.clone());
            renamed.push((format!("state.nations.majors.{k}.towns.{tile}.name"),
                          format!("{name:?} -> {fresh:?}")));
        }
    }
    doc["state"]["rng"]["town_names"] = Value::from(lcg.state());

    if renamed.is_empty() {
        println!("nothing to rename (no placeholder town names found)");
        return;
    }

    // Verify: the only permitted differences are the renames and the
    // town_names stream state.
    let mut diffs = Vec::new();
    diff_values(&original, &doc, "", &mut diffs);
    let mut unexpected = Vec::new();
    for d in &diffs {
        let allowed = renamed.iter().any(|(p, _)| p == d)
            || d == "state.rng.town_names";
        if !allowed {
            unexpected.push(d.clone());
        }
    }
    if !unexpected.is_empty() {
        eprintln!("REFUSING to write: unexpected document changes:");
        for u in &unexpected {
            eprintln!("  {u}");
        }
        std::process::exit(1);
    }

    let out = serde_json::to_vec_pretty(&doc).expect("serialize output");
    std::fs::write(&args[2], &out).expect("write output");
    for (_, r) in &renamed {
        println!("renamed {r}");
    }
    println!("verified: only the {} renames + town_names stream changed", renamed.len());
    println!("wrote {}", args[2]);
}

/// Collect the JSON paths where a and b differ (value, key set, or key
/// order). With preserve_order, object iteration order is part of the
/// comparison.
fn diff_values(a: &Value, b: &Value, path: &str, out: &mut Vec<String>) {
    match (a, b) {
        (Value::Object(x), Value::Object(y)) => {
            let xa: Vec<&str> = x.keys().map(|s| s.as_str()).collect();
            let ya: Vec<&str> = y.keys().map(|s| s.as_str()).collect();
            if xa != ya {
                out.push(format!("{path} (key order/set)"));
                return;
            }
            for k in &xa {
                diff_values(&x.get(*k).expect("key present in a"), &y.get(*k).expect("key present in b"), &format!("{path}.{k}"), out);
            }
        }
        (Value::Array(x), Value::Array(y)) => {
            if x.len() != y.len() {
                out.push(format!("{path} (array length)"));
                return;
            }
            for (i, (u, v)) in x.iter().zip(y.iter()).enumerate() {
                diff_values(u, v, &format!("{path}[{i}]"), out);
            }
        }
        _ => {
            if a != b {
                out.push(path.to_owned());
            }
        }
    }
}

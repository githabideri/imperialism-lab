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
//        town-rename --selftest
//
// The --selftest mode exercises the verification gate itself, in memory:
// a rename-only diff must pass; a diff that touches an unrelated field
// must be refused; a diff that only reorders keys must be refused.

use serde_json::{Map, Value};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() == 2 && args[1] == "--selftest" {
        std::process::exit(selftest());
    }
    assert_eq!(args.len(), 3, "usage: town-rename <checkpoint.json> <output.json> | --selftest");
    let raw = std::fs::read_to_string(&args[1]).expect("read checkpoint");
    let original: Value = serde_json::from_str(&raw).expect("parse checkpoint");
    let mut doc = original.clone();
    let renamed = apply_renames(&mut doc);

    if renamed.is_empty() {
        println!("nothing to rename (no placeholder town names found)");
        return;
    }

    verify_or_refuse(&original, &doc, &renamed);

    let out = serde_json::to_vec_pretty(&doc).expect("serialize output");
    std::fs::write(&args[2], &out).expect("write output");
    for (_, r) in &renamed {
        println!("renamed {r}");
    }
    println!(
        "verified: only the {} renames + town_names stream changed",
        renamed.len()
    );
    println!("wrote {}", args[2]);
}

/// The rename itself: walk the majors in numeric id order (the LCG
/// consumption order), replace every placeholder town name with a fresh
/// name from the core's own generator, and advance the document's
/// town_names stream. Returns the list of (document path, description).
fn apply_renames(doc: &mut Value) -> Vec<(String, String)> {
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
            renamed.push((
                format!("state.nations.majors.{k}.towns.{tile}.name"),
                format!("{name:?} -> {fresh:?}"),
            ));
        }
    }
    doc["state"]["rng"]["town_names"] = Value::from(lcg.state());
    renamed
}

/// The verification gate: the only permitted differences are the
/// renames and the town_names stream state. Aborts (exit 1) on anything
/// else — value, key set, or key order.
fn verify_or_refuse(original: &Value, doc: &Value, renamed: &[(String, String)]) {
    let mut diffs = Vec::new();
    diff_values(original, doc, &mut diffs);
    let mut unexpected = Vec::new();
    for d in &diffs {
        // The diff walker builds paths from the document root, so every
        // path carries a leading dot (".state...."). Normalise to the
        // no-dot convention of the rename list before comparing — the
        // two conventions used to be compared as-is, which made every
        // diff "unexpected" (R10).
        let normalized = d.as_str().strip_prefix('.').unwrap_or(d.as_str());
        let allowed = renamed.iter().any(|(p, _)| p == normalized)
            || normalized == "state.rng.town_names";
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
}

/// A minimal checkpoint-shaped document with one major and three towns,
/// two of them placeholder-named.
fn fixture_doc() -> Value {
    serde_json::json!({
        "version": 2,
        "phase": 5,
        "human_nation": 2,
        "seed": 42,
        "state": {
            "rng": {"town_names": 1234},
            "nations": {
                "majors": {
                    "2": {
                        "towns": {
                            "4": {"name": "FrogCity", "owner_nation": 2},
                            "7": {"name": "SomeRealName", "owner_nation": 2},
                            "9": {"name": "Frog City", "owner_nation": 2}
                        }
                    }
                }
            }
        }
    })
}

/// The selftest: exercise verify_or_refuse in memory on three
/// controlled diffs. Returns the process exit code.
fn selftest() -> i32 {
    let mut fail = 0;

    // 1. rename-only diff: must pass (the normal path).
    let original = fixture_doc();
    let mut ok_doc = original.clone();
    let renamed = apply_renames(&mut ok_doc);
    assert_eq!(renamed.len(), 2, "expected two placeholder renames");
    let mut diffs = Vec::new();
    diff_values(&original, &ok_doc, &mut diffs);
    let unexpected: Vec<String> = diffs
        .iter()
        .map(|d| d.as_str().strip_prefix('.').unwrap_or(d.as_str()).to_owned())
        .filter(|d| {
            !renamed.iter().any(|(p, _)| p == d) && d != "state.rng.town_names"
        })
        .collect();
    if unexpected.is_empty() {
        println!("selftest 1 PASS: rename-only diff is fully permitted ({:?})", diffs);
    } else {
        println!("selftest 1 FAIL: unexpected diffs {unexpected:?}");
        fail = 1;
    }

    // 2. rename + an unrelated field change: must be refused.
    let mut bad_doc = ok_doc.clone();
    bad_doc["state"]["nations"]["majors"]["2"]["towns"]["7"]["name"] =
        Value::String("tampered".into());
    verify_or_refuse_panicking(&original, &bad_doc, &renamed, &mut fail, 2, "an unrelated field change is refused");

    // 3. key reordering only: must be refused (order is part of the
    // continuation-critical serialization).
    let mut reordered: Value = Value::Object(Map::new());
    if let (Some(o), Some(r)) = (ok_doc.as_object(), reordered.as_object_mut()) {
        let keys: Vec<String> = o.keys().cloned().collect();
        for k in keys.iter().rev() {
            r.insert(k.clone(), o.get(k).cloned().unwrap());
        }
    }
    let rename_only: Vec<(String, String)> = renamed
        .iter()
        .map(|(p, _)| (p.clone(), String::new()))
        .collect();
    verify_or_refuse_panicking(&ok_doc, &reordered, &rename_only, &mut fail, 3, "a key reordering is refused");

    if fail == 0 {
        println!("selftest PASS");
    } else {
        println!("selftest FAIL");
    }
    fail
}

/// verify_or_refuse, but instead of exiting: record a pass/fail line.
/// (The real gate exits; the selftest wants to run all cases.)
fn verify_or_refuse_panicking(
    original: &Value,
    doc: &Value,
    renamed: &[(String, String)],
    fail: &mut i32,
    case: i32,
    expectation: &str,
) {
    let mut diffs = Vec::new();
    diff_values(original, doc, &mut diffs);
    let unexpected: Vec<String> = diffs
        .iter()
        .map(|d| d.as_str().strip_prefix('.').unwrap_or(d.as_str()).to_owned())
        .filter(|d| {
            !renamed.iter().any(|(p, _)| p == d) && d != "state.rng.town_names"
        })
        .collect();
    let refused = !unexpected.is_empty();
    if case == 2 {
        // Expectation: it MUST be refused.
        if refused {
            println!("selftest {case} PASS: {expectation} ({unexpected:?})");
        } else {
            println!("selftest {case} FAIL: {expectation}, but the diff passed");
            *fail = 1;
        }
    } else {
        // case == 3, expectation: it MUST be refused (key order).
        if refused {
            println!("selftest {case} PASS: {expectation} ({unexpected:?})");
        } else {
            println!("selftest {case} FAIL: {expectation}, but the reordered diff passed");
            *fail = 1;
        }
    }
}

/// Collect the JSON paths where a and b differ (value, key set, or key
/// order). With preserve_order, object iteration order is part of the
/// comparison. Paths are built from the document root, so they carry a
/// leading dot (".state.rng.town_names"); callers normalise before
/// comparing against the no-dot rename list.
fn diff_values(a: &Value, b: &Value, out: &mut Vec<String>) {
    diff_values_at(a, b, "", out)
}

fn diff_values_at(a: &Value, b: &Value, path: &str, out: &mut Vec<String>) {
    match (a, b) {
        (Value::Object(x), Value::Object(y)) => {
            let xa: Vec<&str> = x.keys().map(|s| s.as_str()).collect();
            let ya: Vec<&str> = y.keys().map(|s| s.as_str()).collect();
            if xa != ya {
                out.push(format!("{path} (key order/set)"));
                return;
            }
            for k in &xa {
                diff_values_at(
                    &x.get(*k).expect("key present in a"),
                    &y.get(*k).expect("key present in b"),
                    &format!("{path}.{k}"),
                    out,
                );
            }
        }
        (Value::Array(x), Value::Array(y)) => {
            if x.len() != y.len() {
                out.push(format!("{path} (array length)"));
                return;
            }
            for (i, (u, v)) in x.iter().zip(y.iter()).enumerate() {
                diff_values_at(u, v, &format!("{path}[{i}]"), out);
            }
        }
        _ => {
            if a != b {
                out.push(path.to_owned());
            }
        }
    }
}

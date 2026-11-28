// town-rename: give historical placeholder town names ("Frog City" /
// "FrogCity") proper generated names, using the core's own generator and
// the document's own town_names LCG stream (the serde default for
// pre-patch documents). Round-trips the checkpoint document through
// serde_json only; nothing else in the document is touched.
//
// usage: town-rename <checkpoint.json> <output.json>

fn main() {
    let args: Vec<String> = std::env::args().collect();
    assert_eq!(args.len(), 3, "usage: town-rename <checkpoint.json> <output.json>");
    let raw = std::fs::read_to_string(&args[1]).expect("read checkpoint");
    let mut doc: serde_json::Value =
        serde_json::from_str(&raw).expect("parse checkpoint");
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
        let Some(towns) = major.get_mut("towns").and_then(serde_json::Value::as_object_mut) else {
            continue;
        };
        for (_tile, town) in towns.iter_mut() {
            let name = town.get("name").and_then(serde_json::Value::as_str).unwrap_or("").to_string();
            if name != "FrogCity" && name != "Frog City" {
                continue;
            }
            let nation = town
                .get("owner_nation")
                .and_then(serde_json::Value::as_u64)
                .unwrap_or(u64::MAX) as u8;
            let fresh =
                imperialism_core::generate_town_name(&mut lcg, imperialism_core::NationId::new(nation));
            town["name"] = serde_json::Value::String(fresh.clone());
            renamed.push(format!("major {k}: {name:?} -> {fresh:?}"));
        }
    }
    doc["state"]["rng"]["town_names"] = serde_json::json!(lcg.state());
    let out = serde_json::to_vec_pretty(&doc).expect("serialize output");
    std::fs::write(&args[2], &out).expect("write output");
    if renamed.is_empty() {
        println!("nothing to rename (no placeholder town names found)");
    }
    for r in &renamed {
        println!("renamed {r}");
    }
    println!("wrote {}", args[2]);
}

use imperialism_formats::{RetailAssets, StringResourceId};
fn main() {
    let dir = std::env::var("IMPERIALISM_RETAIL_DIR").unwrap_or("/srv/imperialism/retail".to_owned());
    let assets = RetailAssets::open(&dir).expect("open retail");
    println!("== direct ids around 7250");
    for id in 7240..=7262u16 {
        match assets.string(StringResourceId::new(id)) {
            Ok(s) => println!("  {id}: {:?} (len {})", s, s.len()),
            Err(_) => println!("  {id}: --"),
        }
    }
    println!("== exe table direct ids 7250-ish (via get_string groups)");
    for g in [72u16, 73] {
        for o in 0..12u16 {
            let id = imperialism_formats::StringGroup::new(g).offset(o);
            match assets.string(id) {
                Ok(s) if !s.is_empty() => println!("  g{g} off{o} id={}: {:?}", id.get(), s),
                _ => {}
            }
        }
    }
}

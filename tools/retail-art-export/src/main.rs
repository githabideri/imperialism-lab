//! Extract the retail picture archives (Data/pict*.gob) into plain BMP files
//! plus an inventory JSON.
//!
//! The GOB files are resource-only PE archives: a standard Windows resource
//! tree (type -> name -> language -> data). BITMAP resources (type 2) are
//! DIB payloads; a standard BMP file is a 14-byte file header plus the DIB,
//! so we just prepend the header. Browsers decode BMP natively.
//!
//! LICENSE: the output is copyrighted game art. It is written to a directory
//! OUTSIDE the git repository (/srv/imperialism-lab-assets by default) and
//! must never be committed. Only this tool and its output schema are code
//! written for this lab; the PE/DIB formats it parses are documented
//! Microsoft formats, implemented here from the documentation.

use pelite::pe32::{Pe, PeFile};
use pelite::resources::{FindError, Name};
use std::fs;
use std::path::Path;
use std::process::exit;

const ARCHIVES: [&str; 7] = [
    "pictwv0.gob",
    "pictwv1.gob",
    "pictwv2.gob",
    "pictwv3.gob",
    "pictuniv.gob",
    "pictenu.gob",
    "pictpaid.gob",
];

const ENGLISH: u32 = 1033;
const NEUTRAL: u32 = 0;

fn read_u16(b: &[u8], off: usize) -> u16 {
    u16::from_le_bytes([b[off], b[off + 1]])
}
fn read_u32(b: &[u8], off: usize) -> u32 {
    u32::from_le_bytes([b[off], b[off + 1], b[off + 2], b[off + 3]])
}
fn read_i32(b: &[u8], off: usize) -> i32 {
    i32::from_le_bytes([b[off], b[off + 1], b[off + 2], b[off + 3]])
}

/// (width, height, bpp, palette_count, bottom_up, pixel_offset_in_dib)
fn parse_dib(dib: &[u8]) -> Option<(u32, u32, u16, u32, bool, u32)> {
    if dib.len() < 40 {
        return None;
    }
    let hdr = read_u32(dib, 0);
    let (w, h, bpp, npal, bottom_up, extra) = if hdr == 12 {
        let bpp = read_u16(dib, 10);
        (
            u32::from(read_u16(dib, 4)),
            u32::from(read_u16(dib, 6)),
            bpp,
            if bpp == 1 { 2 } else { 0 },
            true,
            0usize,
        )
    } else if hdr >= 40 {
        let w = read_i32(dib, 4).unsigned_abs();
        let h = read_i32(dib, 6);
        let bpp = read_u16(dib, 14);
        let compression = read_u32(dib, 16);
        let used = read_u32(dib, 32);
        let npal = if used != 0 {
            used
        } else {
            match bpp {
                1 => 2,
                8 => 256,
                _ => 0,
            }
        };
        (w, h.unsigned_abs(), bpp, npal, h >= 0, usize::from(compression == 3) * 12)
    } else {
        return None;
    };
    let stride = if hdr == 12 { 3usize } else { 4usize };
    let pal_bytes = usize::try_from(npal).unwrap_or(0) * stride;
    let pxoff = hdr as usize + extra + pal_bytes;
    if pxoff > dib.len() {
        return None;
    }
    Some((w, h, bpp, npal, bottom_up, pxoff as u32))
}

fn sanitize(s: &str) -> String {
    s.chars()
        .map(|c| if c.is_ascii_alphanumeric() || c == '.' || c == '_' || c == '-' { c } else { '_' })
        .collect()
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let retail = args
        .get(1)
        .map(String::as_str)
        .unwrap_or("/srv/imperialism/retail");
    let out = args
        .get(2)
        .map(String::as_str)
        .unwrap_or("/srv/imperialism-lab-assets/art");
    let out = Path::new(out);
    fs::create_dir_all(out).unwrap_or_else(|e| {
        eprintln!("cannot create {out:?}: {e}");
        exit(1);
    });

    let mut inventory: Vec<String> = Vec::new();
    let mut total = 0usize;
    for arch in ARCHIVES {
        let path = format!("{retail}/Data/{arch}");
        let bytes = match fs::read(&path) {
            Ok(b) => b,
            Err(e) => {
                eprintln!("skip {path}: {e}");
                continue;
            }
        };
        let stem = arch.trim_end_matches(".gob");
        let pe = match PeFile::from_bytes(&bytes) {
            Ok(p) => p,
            Err(e) => {
                eprintln!("PE parse failed for {path}: {e:?}");
                continue;
            }
        };
        let root = match pe.resources().and_then(|r| r.root()) {
            Ok(d) => d,
            Err(e) => {
                eprintln!("no resource tree in {path}: {e:?}");
                continue;
            }
        };
        for type_entry in root.entries() {
            let is_bitmap = matches!(type_entry.name().ok(), Some(Name::Id(2)));
            if !is_bitmap {
                continue;
            }
            let names = match type_entry.entry().ok().and_then(|e| e.dir()) {
                Some(d) => d,
                _ => continue,
            };
            for name_entry in names.entries() {
                let name = match name_entry.name().ok() {
                    Some(Name::Id(id)) => format!("id{id}"),
                    Some(Name::Wide(w)) => match String::from_utf16(w) {
                        Ok(s) => s,
                        Err(_) => continue,
                    },
                    Some(Name::Str(s)) => s.to_owned(),
                    _ => continue,
                };
                let langs = match name_entry.entry().ok().and_then(|e| e.dir()) {
                    Some(d) => d,
                    _ => continue,
                };
                let data = match langs.get_data(Name::Id(ENGLISH)) {
                    Ok(d) => d,
                    Err(FindError::NotFound) => match langs.get_data(Name::Id(NEUTRAL)) {
                        Ok(d) => d,
                        _ => continue,
                    },
                    _ => continue,
                };
                let dib = match data.bytes() {
                    Ok(b) => b,
                    _ => continue,
                };
                let Some((w, h, bpp, npal, bottom_up, pxoff)) = parse_dib(dib) else {
                    eprintln!("  {stem}: {name}: DIB header not understood (skipped)");
                    continue;
                };
                let mut bmp = Vec::with_capacity(dib.len() + 14);
                bmp.extend_from_slice(b"BM");
                let filesize = (dib.len() + 14) as u32;
                bmp.extend_from_slice(&filesize.to_le_bytes());
                bmp.extend_from_slice(&0u16.to_le_bytes());
                bmp.extend_from_slice(&0u16.to_le_bytes());
                let offset = (pxoff + 14) as u32;
                bmp.extend_from_slice(&offset.to_le_bytes());
                bmp.extend_from_slice(dib);
                let fname = format!("{stem}_{}.bmp", sanitize(&name));
                if fs::write(out.join(&fname), &bmp).is_err() {
                    eprintln!("write failed {fname}");
                }
                total += 1;
                inventory.push(format!(
                    "{{\"file\":\"{fname}\",\"archive\":\"{stem}\",\"name\":\"{name}\",\"w\":{w},\"h\":{h},\"bpp\":{bpp},\"palette\":{npal},\"bottom_up\":{bottom_up},\"bytes\":{}}}",
                    dib.len()
                ));
            }
        }
    }
    let inv = format!("[\n{}\n]", inventory.join(",\n"));
    let inv_path = out.join("inventory.json");
    if fs::write(&inv_path, &inv).is_err() {
        eprintln!("inventory write failed");
    }
    println!("wrote {total} bmp files + inventory to {out:?}");
    let mut counts: std::collections::BTreeMap<String, usize> = Default::default();
    for line in &inventory {
        if let Some(pos) = line.find("\"archive\":\"") {
            let rest = &line[pos + 11..];
            if let Some(end) = rest.find('"') {
                *counts.entry(rest[..end].to_owned()).or_insert(0) += 1;
            }
        }
    }
    for (a, c) in &counts {
        println!("  {a}: {c}");
    }
}

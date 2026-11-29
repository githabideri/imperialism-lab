//! The compile-time build identity (R09), shared by the `/v1/health`
//! endpoint and the v2 checkpoint provenance header: the verified
//! source identity THIS binary was compiled from, not whatever the
//! checkout says now. scripts/build-gateway.sh writes build_stamp.json
//! next to this file before each build; include_str! bakes it in, so a
//! running binary reports what it was built from. A committed default
//! keeps the crate buildable even outside build-gateway.sh.

/// Pinned upstream commit the path deps must resolve to
/// (docs/UPSTREAM_FINDINGS.md).
pub const UPSTREAM_COMMIT: &str = "a46830297f984167c4e0bfb9633030b284476e19";

/// Compile-time build stamp (R09).
const BUILD_STAMP: &str = include_str!("build_stamp.json");

/// The build identity object: the upstream pin, the expected tree hash,
/// the build-host class, and the ordered patch hashes. Parsed once,
/// lazily, from the compile-time stamp — no per-request file reads.
pub fn build_identity() -> serde_json::Value {
    static ONCE: std::sync::OnceLock<serde_json::Value> = std::sync::OnceLock::new();
    let stamp = ONCE.get_or_init(|| match serde_json::from_str::<serde_json::Value>(BUILD_STAMP) {
        Ok(v) => v,
        Err(e) => panic!("malformed compile-time build stamp: {e}"),
    });
    let mut obj = serde_json::json!({
        "upstream_pin": UPSTREAM_COMMIT,
        "tree": stamp.get("expected_tree").and_then(|v| v.as_str()).unwrap_or(""),
        "build_host_class": stamp.get("build_host_class").and_then(|v| v.as_str()).unwrap_or(""),
    });
    if let Some(arr) = stamp.get("patches").and_then(|v| v.as_array()) {
        let mut m = serde_json::Map::new();
        for p in arr {
            if let (Some(name), Some(sha)) = (
                p.get("name").and_then(|v| v.as_str()),
                p.get("sha256").and_then(|v| v.as_str()),
            ) {
                m.insert(name.to_owned(), serde_json::Value::String(sha.to_owned()));
            }
        }
        obj["patches"] = serde_json::Value::Object(m);
    }
    obj
}

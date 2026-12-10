// Public synthetic test vector from tauri-apps/plugins-workspace,
// updater-v2.14.1, plugins/updater/src/updater.rs (MIT OR Apache-2.0).
// No private key, actual installer, network access or production endpoint.
use serde_json::{json, Value};
use tauri::test::{mock_builder, mock_context, noop_assets};
use tauri_plugin_updater::UpdaterExt;

const PUBLIC_KEY: &str = "dW50cnVzdGVkIGNvbW1lbnQ6IG1pbmlzaWduIHB1YmxpYyBrZXk6IEE0OUVGNDc0NkZBNkU2RDcKUldUWDVxWnZkUFNlcERHV2cyYno4bjZBclFuQk13Z1FLMWdlVm9zb3JjYkx6Y3VuRCtLSitjWWU=";
const SIGNATURE: &str = "dW50cnVzdGVkIGNvbW1lbnQ6IHNpZ25hdHVyZSBmcm9tIHRhdXJpIHNlY3JldCBrZXkKUlVUWDVxWnZkUFNlcFBGMnpzanZQL0wvVFF0QkxSbldSdmFxKzRvbUsxVUV1Z3RRcC9VU3JHaUkxdjc2MnNEeTNpZDNhb3I3YlJDOUVUeWVvdDZsTUhIcldvWjVoalVNMVFjPQp0cnVzdGVkIGNvbW1lbnQ6IHRpbWVzdGFtcDoxNzkxNjQ5MDUxCWZpbGU6cGF5bG9hZAl2ZXJzaW9uOjIuMC4wCkREcTJDTE9FbDVjUW1DMmVKUkhsblpQVlZpT1pzdTFDanBQS1FvZWk0QS9YQmZrRHFHTzBCK1FNcmNySGdFUTVxVjNtbmU3NXRkRldoSnBxVVhoOUFBPT0=";

#[test]
fn desktop_updater_verifies_version_bound_bytes_and_rejects_tampering() {
    let original: Value = serde_json::from_str(include_str!("../tauri.conf.json")).unwrap();
    let mut config = original["plugins"]["updater"].clone();
    assert_eq!(config["requireSignedVersion"], true);
    assert_eq!(config["allowDowngrades"], false);
    assert_eq!(original["app"]["security"]["capabilities"], json!(["setup"]));
    let capability: Value = serde_json::from_str(include_str!("../capabilities/setup.json")).unwrap();
    assert_eq!(capability["windows"], json!(["setup"]));
    assert!(capability.get("remote").is_none());
    config["pubkey"] = json!(PUBLIC_KEY);
    config["endpoints"] = json!(["https://example.invalid/latest.json"]);
    let mut context = mock_context(noop_assets());
    context.config_mut().plugins.0.insert("updater".into(), config);
    let app = mock_builder()
        .plugin(tauri_plugin_updater::Builder::new().build())
        .build(context).unwrap();
    let updater = app.updater_builder()
        .target("test-target")
        .executable_path("runtime-path/app.exe")
        .configure_client(|_| panic!("No network access allowed in this test"))
        .build().unwrap();
    let metadata = json!({"version":"2.0.0","platforms":{"test-target":{
        "url":"https://example.invalid/payload","signature":SIGNATURE
    }}});
    let update = updater.restore_update(metadata.clone()).unwrap().unwrap();
    update.verify(b"test").unwrap();
    assert!(update.verify(b"tampered").is_err());
    assert!(update.install(b"tampered").is_err());

    let mut relabelled = metadata.clone();
    relabelled["version"] = json!("3.0.0");
    assert!(updater.restore_update(relabelled).unwrap().unwrap().verify(b"test").is_err());

    let mut bad_signature = metadata.clone();
    bad_signature["platforms"]["test-target"]["signature"] = json!("invalid signature");
    assert!(updater.restore_update(bad_signature).unwrap().unwrap().verify(b"test").is_err());

    let mut downgrade = metadata;
    downgrade["version"] = json!("0.0.1");
    assert!(updater.restore_update(downgrade).unwrap().is_none());
}

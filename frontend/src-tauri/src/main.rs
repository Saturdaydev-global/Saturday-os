#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::{fs, sync::atomic::{AtomicBool, Ordering}, time::Duration};
use sha2::{Digest, Sha256};
use serde_json::{json, Value};
use tauri::{menu::{Menu, MenuItem, Submenu}, AppHandle, Manager, WebviewUrl, WebviewWindow, WebviewWindowBuilder};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons};
use tauri_plugin_updater::UpdaterExt;

static UPDATING: AtomicBool = AtomicBool::new(false);
static CONNECTING: AtomicBool = AtomicBool::new(false);

#[derive(Clone, Debug)]
struct Server {
    url: String,
    instance: String,
}

fn canonical_url(input: &str) -> Result<tauri::Url, String> {
    let mut url = tauri::Url::parse(input.trim()).map_err(|_| "Enter a valid HTTPS address.")?;
    if url.scheme() != "https" || url.host_str().is_none() || !url.username().is_empty()
        || url.password().is_some() || url.query().is_some() || url.fragment().is_some()
        || !matches!(url.path(), "/" | "/sat" | "/sat/") {
        return Err("Use https://your-server.example/sat/ (without credentials, query or fragment).".into());
    }
    url.set_path("/sat/");
    Ok(url)
}

fn config_file(app: &AppHandle) -> Result<std::path::PathBuf, String> {
    Ok(app.path().app_config_dir().map_err(|e| e.to_string())?.join("approved-server.json"))
}

fn saved_server(app: &AppHandle) -> Option<Server> {
    let data: Value = serde_json::from_slice(&fs::read(config_file(app).ok()?).ok()?).ok()?;
    let url = canonical_url(data.get("url")?.as_str()?).ok()?.to_string();
    let instance = data.get("instance")?.as_str()?.to_owned();
    if !valid_instance(&instance) { return None; }
    Some(Server { url, instance })
}

fn valid_instance(value: &str) -> bool {
    value.len() == 36 && value.bytes().enumerate().all(|(i, c)| {
        if [8, 13, 18, 23].contains(&i) { c == b'-' } else { c.is_ascii_hexdigit() }
    })
}

fn save_server(app: &AppHandle, server: &Server) -> Result<(), String> {
    let path = config_file(app)?;
    fs::create_dir_all(path.parent().ok_or("Invalid configuration directory")?).map_err(|e| e.to_string())?;
    let temporary = path.with_extension("tmp");
    fs::write(&temporary, serde_json::to_vec(&json!({
        "url": server.url, "instance": server.instance, "protocol": 1
    })).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?;
    fs::rename(temporary, path).map_err(|e| e.to_string())
}

async fn inspect_server(address: &str) -> Result<Server, String> {
    let mut url = canonical_url(address)?;
    let display = url.to_string();
    url.set_path("/sat/api/desktop-identity");
    let client = reqwest::Client::builder()
        .timeout(Duration::from_secs(10))
        .redirect(reqwest::redirect::Policy::none())
        .build().map_err(|_| "Could not initialize HTTPS verification.")?;
    let response = client.get(url.as_str()).send().await.map_err(|_| {
        "Server unreachable or TLS certificate invalid. Check the address and connection."
    })?;
    if !response.status().is_success() {
        return Err("Server did not return a compatible Saturday OS identity.".into());
    }
    let identity: Value = response.json().await.map_err(|_| "Invalid server identity response.")?;
    if identity.get("product").and_then(Value::as_str) != Some("saturday-os")
        || identity.get("protocol").and_then(Value::as_u64) != Some(1) {
        return Err("This server does not support Saturday OS desktop protocol 1.".into());
    }
    let instance = identity.get("instance").and_then(Value::as_str)
        .ok_or("Server instance identity missing.")?.to_string();
    if !valid_instance(&instance) { return Err("Server instance identity is invalid.".into()); }
    Ok(Server { url: display, instance })
}

fn require_setup(window: &WebviewWindow) -> Result<(), String> {
    let url = window.url().map_err(|e| e.to_string())?;
    if window.label() != "setup"
        || !matches!((url.scheme(), url.host_str(), url.path()),
            ("http", Some("tauri.localhost"), "/setup.html")
            | ("tauri", Some("localhost"), "/setup.html")) {
        return Err("Only the bundled local setup screen may change server settings.".into());
    }
    Ok(())
}

#[tauri::command]
fn desktop_config(window: WebviewWindow) -> Result<Value, String> {
    require_setup(&window)?;
    Ok(match saved_server(window.app_handle()) {
        Some(s) => json!({"url": s.url, "instance": s.instance}),
        None => json!({"url": "", "instance": ""}),
    })
}

fn make_menu(app: &AppHandle) -> tauri::Result<Menu<tauri::Wry>> {
    let change = MenuItem::with_id(app, "change-server", "Change server…", true, None::<&str>)?;
    let update = MenuItem::with_id(app, "check-update", "Check for updates", true, None::<&str>)?;
    let sales = MenuItem::with_id(app, "return-to-sales", "Return to sales from PDF", true, None::<&str>)?;
    let submenu = Submenu::with_items(app, "Saturday OS", true, &[&change, &update, &sales])?;
    Menu::with_items(app, &[&submenu])
}

fn show_remote(app: &AppHandle, server: &Server) -> Result<(), String> {
    let url = canonical_url(&server.url)?;
    let origin = url.origin();
    // A separate WebView2 profile for every verified URL and Odoo database identity.
    // No native Tauri capability is assigned to the remote business window.
    let mut hash = Sha256::new();
    hash.update(server.url.as_bytes());
    hash.update([0]);
    hash.update(server.instance.as_bytes());
    let digest = hash.finalize();
    let profile = format!("server-{}", digest.iter().map(|byte| format!("{byte:02x}")).collect::<String>());
    let directory = app.path().app_local_data_dir().map_err(|e| e.to_string())?.join(profile);
    let mut sales_url = url.clone();
    sales_url.set_query(Some("view=sales"));
    WebviewWindowBuilder::new(app, "main", WebviewUrl::External(url))
        .title("Saturday OS")
        .inner_size(1100.0, 800.0)
        .data_directory(directory)
        .menu(make_menu(app).map_err(|e| e.to_string())?)
        .on_navigation(move |next| next.origin() == origin)
        .on_new_window(|_, _| tauri::webview::NewWindowResponse::Deny)
        .on_menu_event(move |window, event| {
            match event.id().as_ref() {
                "change-server" => {
                    if let Some(setup) = window.app_handle().get_webview_window("setup") {
                        let _ = setup.show();
                        let _ = setup.set_focus();
                    }
                }
                "return-to-sales" => {
                    if let Some(view) = window.app_handle().get_webview_window("main") {
                        if view.url().is_ok_and(|current| current.path().starts_with("/sat/api/sales/bill/")) {
                            if let Err(error) = view.navigate(sales_url.clone()) {
                                eprintln!("Could not return to sales: {error}");
                            }
                        }
                    }
                }
                "check-update" => {
                    if UPDATING.swap(true, Ordering::SeqCst) { return; }
                    let app = window.app_handle().clone();
                    tauri::async_runtime::spawn(async move {
                        if let Err(error) = check_update(app.clone(), false).await {
                            eprintln!("Update check failed: {error}");
                            app.dialog().message("Update unavailable. Try again later or contact your administrator.")
                                .title("Saturday OS").show(|_| {});
                        }
                        UPDATING.store(false, Ordering::SeqCst);
                    });
                }
                _ => {}
            }
        })
        .build().map_err(|e| e.to_string())?;
    if let Some(setup) = app.get_webview_window("setup") { let _ = setup.hide(); }
    Ok(())
}

#[tauri::command]
async fn desktop_connect(window: WebviewWindow, address: String) -> Result<Value, String> {
    require_setup(&window)?;
    if CONNECTING.swap(true, Ordering::SeqCst) { return Err("Connection already in progress.".into()); }
    let result = async {
        let app = window.app_handle().clone();
        let verified = inspect_server(&address).await?;
        let previous = saved_server(&app);
        if let Some(current) = &previous {
            if current.url == verified.url && current.instance != verified.instance {
                return Err("This address now identifies a different database. Contact your administrator before replacing the saved connection.".into());
            }
        }
        // The user explicitly confirmed changing server on the local setup page.
        // Close the old WebView before creating the new one, preventing session crossover.
        if let Some(old) = app.get_webview_window("main") { old.close().map_err(|e| e.to_string())?; }
        if let Err(error) = show_remote(&app, &verified) {
            if let Some(prior) = previous { let _ = show_remote(&app, &prior); }
            return Err(error);
        }
        save_server(&app, &verified)?;
        Ok(json!({"url": verified.url, "instance": verified.instance}))
    }.await;
    CONNECTING.store(false, Ordering::SeqCst);
    result
}

async fn check_update(app: AppHandle, automatic: bool) -> Result<(), Box<dyn std::error::Error>> {
    match app.updater()?.check().await? {
        Some(update) => {
            if update.download_url.scheme() != "https" {
                return Err("Desktop release requires HTTPS".into());
            }
            // The pinned updater verifies the signed package before returning its bytes.
            let bytes = update.download(|_, _| {}, || {}).await?;
            let install = app.dialog()
                .message(format!("Install version {} and restart? Save any unfinished work first.", update.version))
                .title("Saturday OS update")
                .buttons(MessageDialogButtons::YesNo)
                .blocking_show();
            if install {
                update.install(bytes)?;
            }
        }
        None if !automatic => app.dialog().message("No update available.").title("Saturday OS").show(|_| {}),
        None => {},
    }
    Ok(())
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .invoke_handler(tauri::generate_handler![desktop_config, desktop_connect])
        .setup(|app| {
            let setup = WebviewWindowBuilder::new(app, "setup", WebviewUrl::App("setup.html".into()))
                .title("Connect Saturday OS")
                .inner_size(520.0, 420.0)
                .on_navigation(|url| matches!((url.scheme(), url.host_str(), url.path()),
                    ("http", Some("tauri.localhost"), "/setup.html")
                    | ("tauri", Some("localhost"), "/setup.html")))
                .on_new_window(|_, _| tauri::webview::NewWindowResponse::Deny)
                .build()?;
            if let Some(saved) = saved_server(app.handle()) {
                let app = app.handle().clone();
                tauri::async_runtime::spawn(async move {
                    if let Ok(verified) = inspect_server(&saved.url).await {
                        if verified.instance == saved.instance {
                            if let Err(error) = show_remote(&app, &verified) {
                                eprintln!("Could not open saved server: {error}");
                            }
                        }
                    }
                    // On offline, TLS or identity failure, local setup remains visible.
                });
            } else { let _ = setup.show(); }
            let updater_app = app.handle().clone();
            if !UPDATING.swap(true, Ordering::SeqCst) {
                tauri::async_runtime::spawn(async move {
                    if let Err(error) = check_update(updater_app, true).await {
                        eprintln!("Automatic update check unavailable: {error}");
                    }
                    UPDATING.store(false, Ordering::SeqCst);
                });
            }
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("Could not start Saturday OS");
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn rejects_untrusted_address_forms() {
        for value in ["http://example.com/sat/", "https://user:pass@example.com/sat/",
            "https://example.com/sat/?next=evil", "https://example.com/other",
            "https://example.com/sat/#frag", "javascript:alert(1)"] {
            assert!(canonical_url(value).is_err(), "{value}");
        }
        assert_eq!(canonical_url("https://example.com").unwrap().as_str(), "https://example.com/sat/");
    }
    #[test]
    fn requires_strict_database_identity() {
        assert!(valid_instance("12345678-1234-1234-1234-123456789abc"));
        assert!(!valid_instance("../../../../../../../../etc/passwd"));
        assert!(!valid_instance("not-an-instance"));
    }
}

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::sync::atomic::{AtomicBool, Ordering};
use tauri::{menu::{Menu, MenuItem, Submenu}, AppHandle, Manager, WebviewUrl, WebviewWindowBuilder};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons};
use tauri_plugin_updater::UpdaterExt;

static UPDATING: AtomicBool = AtomicBool::new(false);

async fn check_update(app: AppHandle) -> Result<(), Box<dyn std::error::Error>> {
    match app.updater()?.check().await? {
        Some(update) => {
            let install = app.dialog()
                .message(format!("Install version {} and restart? Save any unfinished work first.", update.version))
                .title("Saturday OS update")
                .buttons(MessageDialogButtons::YesNo)
                .blocking_show();
            if install {
                update.download_and_install(|_, _| {}, || {}).await?;
                app.restart();
            }
        }
        None => {
            app.dialog().message("No update available.").title("Saturday OS").show(|_| {});
        }
    }
    Ok(())
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .setup(|app| {
            let url: tauri::Url = env!("SAT_APP_URL").parse()?;
            if url.scheme() != "https" || url.host_str().is_none() || !url.username().is_empty()
                || url.password().is_some() || url.path() != "/sat/" || url.query().is_some() || url.fragment().is_some() {
                return Err("SAT_APP_URL must be an HTTPS /sat/ URL without credentials".into());
            }
            let origin = url.origin();
            let check = MenuItem::with_id(app, "check-update", "Check for updates", true, None::<&str>)?;
            let return_to_sales = MenuItem::with_id(app, "return-to-sales", "Return to sales from PDF", true, None::<&str>)?;
            let mut sales_url = url.clone();
            sales_url.set_query(Some("view=sales"));
            let tools = Submenu::with_items(app, "Saturday OS", true, &[&check, &return_to_sales])?;
            let menu = Menu::with_items(app, &[&tools])?;
            WebviewWindowBuilder::new(app, "main", WebviewUrl::External(url))
                .title("Saturday OS")
                .inner_size(1100.0, 800.0)
                .menu(menu)
                .on_navigation(move |next| next.origin() == origin)
                .on_new_window(|_, _| tauri::webview::NewWindowResponse::Deny)
                .on_menu_event(move |window, event| {
                    if event.id().as_ref() == "return-to-sales" {
                        if let Some(view) = window.app_handle().get_webview_window("main") {
                            if view.url().is_ok_and(|current| current.path().starts_with("/sat/api/sales/bill/")) {
                                if let Err(error) = view.navigate(sales_url.clone()) {
                                    eprintln!("Could not return to sales: {error}");
                                }
                            }
                        }
                        return;
                    }
                    if event.id().as_ref() != "check-update" || UPDATING.swap(true, Ordering::SeqCst) {
                        return;
                    }
                    let app = window.app_handle().clone();
                    tauri::async_runtime::spawn(async move {
                        if let Err(error) = check_update(app.clone()).await {
                            eprintln!("Update check failed: {error}");
                            app.dialog().message("Update unavailable. Try again later or contact your administrator.")
                                .title("Saturday OS").show(|_| {});
                        }
                        UPDATING.store(false, Ordering::SeqCst);
                    });
                })
                .build()?;
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("Could not start Saturday OS");
}

fn main() {
    println!("cargo:rerun-if-env-changed=SAT_APP_URL");
    tauri_build::build()
}

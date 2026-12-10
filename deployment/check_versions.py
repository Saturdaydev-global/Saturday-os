import json
import re
import tomllib
from pathlib import Path

frontend = Path("frontend")
package = json.loads((frontend / "package.json").read_text())
lock = json.loads((frontend / "package-lock.json").read_text())
desktop = json.loads((frontend / "src-tauri/tauri.conf.json").read_text())
cargo = tomllib.loads((frontend / "src-tauri/Cargo.toml").read_text())
server_version, desktop_version = package["version"], desktop["version"]
assert all(re.fullmatch(r"\d+\.\d+\.\d+", value) for value in (server_version, desktop_version)), "Use numeric release versions"
assert server_version == lock["version"] == lock["packages"][""]["version"], "Server versions differ"
assert desktop_version == cargo["package"]["version"], "Desktop versions differ"
cargo_lock = tomllib.loads((frontend / "src-tauri/Cargo.lock").read_text())
root = [p for p in cargo_lock["package"] if p["name"] == cargo["package"]["name"]]
assert len(root) == 1 and root[0]["version"] == desktop_version, "Desktop lockfile version differs"
print(f"Server {server_version}; independent desktop {desktop_version}")

import json
import re
import tomllib
from pathlib import Path

frontend = Path("frontend")
package = json.loads((frontend / "package.json").read_text())
lock = json.loads((frontend / "package-lock.json").read_text())
desktop = json.loads((frontend / "src-tauri/tauri.conf.json").read_text())
cargo = tomllib.loads((frontend / "src-tauri/Cargo.toml").read_text())
version = package["version"]
assert re.fullmatch(r"\d+\.\d+\.\d+", version), "Use a numeric release version"
assert version == lock["version"] == lock["packages"][""]["version"] == desktop["version"] == cargo["package"]["version"], "Release versions differ"
print(f"Web and desktop versions agree: {version}")

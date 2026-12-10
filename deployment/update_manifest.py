import json
import os
from pathlib import Path
from shutil import copyfile
from urllib.parse import quote

version = json.loads(Path("src-tauri/tauri.conf.json").read_text())["version"]
installers = list(Path("src-tauri/target/release/bundle/nsis").glob("*.exe"))
if len(installers) != 1:
    raise SystemExit("Expected one signed NSIS installer")
installer = installers[0]
signature = installer.with_name(installer.name + ".sig")
if not signature.is_file() or not signature.read_text().strip():
    raise SystemExit("Updater signature missing")
output = Path("release-output")
output.mkdir(exist_ok=False)
name = f"Saturday-OS-{version}-x64-setup.exe"
copyfile(installer, output / name)
copyfile(signature, output / (name + ".sig"))
base = os.environ["SAT_UPDATE_BASE_URL"].rstrip("/")
manifest = {"version": version, "notes": "Saturday OS approved release",
            "platforms": {"windows-x86_64": {"signature": signature.read_text().strip(),
                                          "url": f"{base}/{quote(name)}"}}}
(output / "latest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

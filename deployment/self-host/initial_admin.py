# Executed only by the private first-install Odoo shell, never on normal startup.
import os
from pathlib import Path
from uuid import UUID

parameters = env["ir.config_parameter"]
identity = str(UUID(parameters.get_param("database.uuid")))
if parameters.get_param("saturday.install.admin_ready"):
    raise RuntimeError("Administrator already initialized")
admin = env.ref("base.user_admin")
if admin.login != "admin" or not admin.active:
    raise RuntimeError("Unexpected initial administrator")
password = Path("/run/saturday-initial-admin").read_text(encoding="ascii").strip()
if len(password) != 64:
    raise RuntimeError("Invalid generated administrator password")
admin.write({"password": password})
parameters.set_param("saturday.install.admin_ready", identity)
marker = Path("/var/lib/odoo/filestore/saturday/.saturday-identity")
marker.parent.mkdir(parents=True, exist_ok=True)
with marker.open("x", encoding="ascii") as stream:
    stream.write(identity + "\n")
    stream.flush()
    os.fsync(stream.fileno())
env.cr.commit()

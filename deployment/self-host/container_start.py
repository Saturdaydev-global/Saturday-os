import ast
import configparser
import json
import os
from pathlib import Path
import sys
import urllib.request
import uuid

import psycopg2

from extension_policy import validate

class ReadinessError(ValueError):
    """Fixed safe readiness diagnostic; never includes credentials or database contents."""


CONFIG = "/etc/odoo/odoo.conf"
CONTROL = Path("/run/saturday-control")


def connect(database):
    config = configparser.ConfigParser(interpolation=None)
    with open(CONFIG, encoding="utf-8") as source:
        config.read_file(source)
    options = config["options"]
    return psycopg2.connect(
        dbname=database, host=options["db_host"], port=options["db_port"],
        user=options["db_user"], password=options["db_password"], connect_timeout=5,
    )


def catalog():
    addons = Path('/mnt/extra-addons')
    entries = {}
    for directory in sorted(addons.glob('sat_ext_*')):
        if not directory.is_dir():
            raise ReadinessError('Invalid extension directory')
        data = json.loads((directory / 'saturday-extension.json').read_text())
        manifest = ast.literal_eval((directory / '__manifest__.py').read_text())
        if (manifest['version'] != '19.0.' + data['version']
                or 'saturday_ops' not in manifest['depends']
                or manifest.get('auto_install', False) is not False
                or not manifest.get('installable', True)):
            raise ReadinessError('Extension manifest mismatch')
        entries[directory.name] = data
    return validate(entries, os.environ['SATURDAY_RELEASE_VERSION'])


def probe():
    with connect("postgres") as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolcanlogin FROM pg_roles WHERE rolname = current_user")
        if cursor.fetchone() != (False, False, False, False, True):
            raise ReadinessError("Database application role has unexpected privileges")
        cursor.execute("SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = %s", ("saturday",))
        owner = cursor.fetchone()
        if not owner:
            return "absent"
        if owner != ("odoo",):
            raise ReadinessError("Unexpected database owner")
    with connect("saturday") as connection, connection.cursor() as cursor:
        cursor.execute("SELECT state, latest_version FROM ir_module_module WHERE name = %s", ("saturday_ops",))
        manifest = ast.literal_eval(Path("/mnt/extra-addons/saturday_ops/__manifest__.py").read_text())
        if cursor.fetchone() != ("installed", manifest["version"]):
            raise ReadinessError("Saturday OS module is not installed")
        cursor.execute("SELECT name, state, latest_version FROM ir_module_module "
                       "WHERE left(name, 8) = 'sat_ext_' "
                       "AND state IN ('installed', 'to install', 'to upgrade', 'to remove')")
        actual = {name: (state, version) for name, state, version in cursor.fetchall()}
        expected = {name: ('installed', '19.0.' + info['version'])
                    for name, info in catalog().items()}
        if actual != expected:
            raise ReadinessError('Installed extension versions differ from reviewed image')
        cursor.execute(
            "SELECT key, value FROM ir_config_parameter WHERE key IN (%s, %s)",
            ("database.uuid", "saturday.install.admin_ready"),
        )
        values = dict(cursor.fetchall())
        identity = str(uuid.UUID(values["database.uuid"]))
        if values.get("saturday.install.admin_ready") != identity:
            raise ReadinessError("Private administrator initialization is incomplete")
        marker = Path("/var/lib/odoo/filestore/saturday/.saturday-identity")
        if marker.read_text(encoding="ascii").strip() != identity:
            raise ReadinessError("Filestore identity does not match the database")
        return identity


def ready():
    if (CONTROL / "maintenance").exists():
        raise ReadinessError("Maintenance is active")
    release = os.environ["SATURDAY_RELEASE_VERSION"] + "\n" + os.environ["SATURDAY_RELEASE_REVISION"] + "\n"
    if (CONTROL / "release").read_text(encoding="ascii") != release:
        raise ReadinessError("Image release differs from the active installation")
    expected = (CONTROL / "identity").read_text(encoding="ascii").strip()
    actual = probe()
    if not expected or actual != expected:
        raise ReadinessError("Database identity does not match the installation")
    return actual


def main():
    mode = sys.argv[1]
    if mode == "catalog":
        print(json.dumps(catalog()))
    elif mode == "probe":
        print(probe())
    elif mode == "ready":
        print(ready())
    elif mode == "serve":
        ready()
        os.execvp("odoo", ["odoo", "-c", CONFIG])
    elif mode == "health":
        expected = ready()
        with urllib.request.urlopen(
            "http://127.0.0.1:8069/sat/api/desktop-identity", timeout=5,
        ) as response:
            identity = json.load(response)
        if identity != {"product": "saturday-os", "protocol": 1, "instance": expected}:
            raise ReadinessError("Application identity mismatch")
    else:
        raise ReadinessError("Invalid startup mode")


if __name__ == "__main__":
    try:
        main()
    except ReadinessError as error:
        print("Saturday OS readiness check failed: " + str(error), file=sys.stderr)
        sys.exit(1)
    except Exception:
        # Database drivers and configuration parsers may include secrets in errors.
        print("Saturday OS readiness check failed; inspect private installation state.", file=sys.stderr)
        sys.exit(1)

import ast
import configparser
import json
import os
from pathlib import Path
import sys
import urllib.request
import uuid

import psycopg2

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


def probe():
    with connect("postgres") as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolcanlogin FROM pg_roles WHERE rolname = current_user")
        if cursor.fetchone() != (False, False, False, False, True):
            raise ValueError("Database application role has unexpected privileges")
        cursor.execute("SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = %s", ("saturday",))
        owner = cursor.fetchone()
        if not owner:
            return "absent"
        if owner != ("odoo",):
            raise ValueError("Unexpected database owner")
    with connect("saturday") as connection, connection.cursor() as cursor:
        cursor.execute("SELECT state, latest_version FROM ir_module_module WHERE name = %s", ("saturday_ops",))
        manifest = ast.literal_eval(Path("/mnt/extra-addons/saturday_ops/__manifest__.py").read_text())
        if cursor.fetchone() != ("installed", manifest["version"]):
            raise ValueError("Saturday OS module is not installed")
        cursor.execute(
            "SELECT key, value FROM ir_config_parameter WHERE key IN (%s, %s)",
            ("database.uuid", "saturday.install.admin_ready"),
        )
        values = dict(cursor.fetchall())
        identity = str(uuid.UUID(values["database.uuid"]))
        if values.get("saturday.install.admin_ready") != identity:
            raise ValueError("Private administrator initialization is incomplete")
        marker = Path("/var/lib/odoo/filestore/saturday/.saturday-identity")
        if marker.read_text(encoding="ascii").strip() != identity:
            raise ValueError("Filestore identity does not match the database")
        return identity


def ready():
    if (CONTROL / "maintenance").exists():
        raise ValueError("Maintenance is active")
    release = os.environ["SATURDAY_RELEASE_VERSION"] + "\n" + os.environ["SATURDAY_RELEASE_REVISION"] + "\n"
    if (CONTROL / "release").read_text(encoding="ascii") != release:
        raise ValueError("Image release differs from the active installation")
    expected = (CONTROL / "identity").read_text(encoding="ascii").strip()
    actual = probe()
    if not expected or actual != expected:
        raise ValueError("Database identity does not match the installation")
    return actual


def main():
    mode = sys.argv[1]
    if mode == "probe":
        print(probe())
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
            raise ValueError("Application identity mismatch")
    else:
        raise ValueError("Invalid startup mode")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Database drivers and configuration parsers may include secrets in errors.
        print("Saturday OS readiness check failed; inspect private installation state.", file=sys.stderr)
        sys.exit(1)

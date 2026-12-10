"""Disposable real HTTPS + signed package rehearsal; called only by package CI."""
import argparse
from datetime import datetime, timedelta, timezone
import functools
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import threading
import zipfile


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runner", type=Path)
    parser.add_argument("state", type=Path)
    parser.add_argument("project")
    parser.add_argument("archive", type=Path)
    parser.add_argument("--fail-migration", action="store_true")
    args = parser.parse_args()
    if not args.project.startswith("sat-package-"):
        raise ValueError("Disposable package project required")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        cert, tls_key = root / "cert.pem", root / "tls.pem"
        signer, pub = root / "signer.pem", root / "public.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                        "-keyout", str(tls_key), "-out", str(cert), "-days", "1",
                        "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"],
                       check=True, capture_output=True)
        subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(signer)], check=True)
        subprocess.run(["openssl", "pkey", "-in", str(signer), "-pubout", "-out", str(pub)], check=True)
        served = root / "public"
        served.mkdir()
        server = ThreadingHTTPServer(("127.0.0.1", 0),
                                     functools.partial(SimpleHTTPRequestHandler, directory=str(served)))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, tls_key)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = "https://localhost:" + str(server.server_port)
            active = json.loads((args.state / "release.json").read_text())
            with zipfile.ZipFile(args.archive) as archive:
                release = json.loads(archive.read("release.json"))
            payload = args.archive.read_bytes()
            bundle = served / "server.zip"
            manifest_path = served / "release.json"
            signature_path = served / "release.sig"
            manifest = dict(schema=1, server_version=release["version"], desktop_version="0.1.0",
                            channel="stable", notes="Synthetic disposable upgrade",
                            image=release["app"], postgres_image=release["postgres"],
                            odoo_major=19, postgres_major=16, min_server_version=active["version"],
                            min_desktop_version="0.1.0", migration_required=args.fail_migration,
                            security=True, bundle_url=base + "/server.zip",
                            bundle_sha256=hashlib.sha256(payload).hexdigest(),
                            expires_at=(datetime.now(timezone.utc) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"))
            data = json.dumps(manifest).encode()
            manifest_path.write_bytes(data)
            signature = subprocess.check_output(["openssl", "pkeyutl", "-sign", "-inkey", str(signer),
                                                 "-rawin", "-in", str(manifest_path)])
            signature_path.write_bytes(signature)
            bundle.write_bytes(payload)
            config = root / "config.json"
            config.write_text(json.dumps(dict(manifest_url=base + "/release.json",
                                             signature_url=base + "/release.sig", public_key=str(pub),
                                             channel="stable", policy="manual", maintenance_hour_utc=0)))
            env = dict(os.environ, SSL_CERT_FILE=str(cert), NO_PROXY="localhost,127.0.0.1",
                       no_proxy="localhost,127.0.0.1")
            fingerprint = hashlib.sha256(data).hexdigest()

            def call(action, *extra, success=True):
                result = subprocess.run(["python3", str(args.runner), "--state", str(args.state),
                                         "--project", args.project, "--config", str(config), action, *extra],
                                        env=env, timeout=900)
                assert (result.returncode == 0) == success, (action, result.returncode)

            def unchanged():
                assert json.loads((args.state / "release.json").read_text()) == active
                assert not (args.state / "control/maintenance").exists()

            if not args.fail_migration:
                call("check")
                call("scheduled")
                call("apply", "--approve", "0" * 64, success=False)
                unchanged()
                signature_path.write_bytes(bytes(64))
                call("apply", "--approve", fingerprint, success=False)
                signature_path.write_bytes(signature)
                unchanged()
                bundle.write_bytes(payload[:len(payload) // 2])
                call("apply", "--approve", fingerprint, success=False)
                unchanged()
                bundle.write_bytes(payload)
                call("apply", "--approve", fingerprint)
                assert json.loads((args.state / "release.json").read_text()) == release
                assert json.loads((args.state / "update-status.json").read_text())["status"] == "installed"
                call("apply", "--approve", fingerprint)
                assert json.loads((args.state / "update-status.json").read_text())["status"] == "current"
                print("Real HTTPS signed update, denied approval/signature/truncated package, successful N+1 and repeat verified")
            else:
                call("apply", "--approve", fingerprint, success=False)
                assert (args.state / "control/maintenance").exists()
                assert json.loads((args.state / "update-status.json").read_text())["status"] == "failed"
                print("Signed migration failure retained maintenance and recorded failure")
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    run()

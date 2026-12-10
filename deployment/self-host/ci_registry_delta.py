"""Measure actual compressed missing blobs from the disposable local registry."""
import argparse
import hashlib
import json
from urllib.request import Request, urlopen

from layer_delta import blobs, delta

REGISTRY = "http://127.0.0.1:5000/v2/saturday-os/"
ACCEPT = ", ".join(("application/vnd.oci.image.manifest.v1+json",
                    "application/vnd.docker.distribution.manifest.v2+json",
                    "application/vnd.oci.image.index.v1+json",
                    "application/vnd.docker.distribution.manifest.list.v2+json"))


def manifest(reference):
    with urlopen(Request(REGISTRY + "manifests/" + reference, headers={"Accept": ACCEPT}), timeout=30) as response:
        value = json.load(response)
    if "manifests" in value:
        matches = [m for m in value["manifests"] if m.get("platform", {}).get("os") == "linux"
                   and m.get("platform", {}).get("architecture") == "amd64"]
        if len(matches) != 1:
            raise ValueError("Expected a single linux/amd64 image")
        return manifest(matches[0]["digest"])
    return value


def measure(old, new):
    prior, candidate = manifest(old), manifest(new)
    result = delta(prior, candidate)
    previous, missing = blobs(prior), blobs(candidate)
    received = 0
    for digest in missing.keys() - previous.keys():
        with urlopen(REGISTRY + "blobs/" + digest, timeout=60) as response:
            count, checksum = 0, hashlib.sha256()
            while chunk := response.read(1024 * 1024):
                count += len(chunk)
                checksum.update(chunk)
        if count != missing[digest] or "sha256:" + checksum.hexdigest() != digest:
            raise ValueError("Registry blob differs from manifest")
        received += count
    if received != result["missing_blob_bytes"] or not result["reused_blob_bytes"]:
        raise ValueError("Incremental transfer did not match expected shared layers")
    result["actual_missing_blob_payload_bytes"] = received
    result["baseline"] = old
    result["candidate"] = new
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old")
    parser.add_argument("new")
    args = parser.parse_args()
    measure(args.old, args.new)

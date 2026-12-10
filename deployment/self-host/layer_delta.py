"""Compare compressed OCI layer/config descriptor bytes for two real image manifests."""
import argparse
import json
import subprocess


def blobs(manifest):
    result = {}
    for entry in [manifest["config"], *manifest["layers"]]:
        digest, size = entry["digest"], entry["size"]
        if type(size) is not int or size < 0 or (digest in result and result[digest] != size):
            raise ValueError("Invalid image descriptor")
        result[digest] = size
    return result


def image_manifest(reference):
    def inspect(ref):
        return json.loads(subprocess.check_output(["docker", "buildx", "imagetools", "inspect",
                                                    "--raw", ref]))
    data = inspect(reference)
    if "manifests" in data:
        matches = [item for item in data["manifests"] if item.get("platform", {}).get("os") == "linux"
                   and item.get("platform", {}).get("architecture") == "amd64"]
        if len(matches) != 1:
            raise ValueError("Expected exactly one linux/amd64 image")
        repository = reference.split("@")[0]
        if ":" in repository.rsplit("/", 1)[-1]:
            repository = repository.rsplit(":", 1)[0]
        data = inspect(repository + "@" + matches[0]["digest"])
    return data


def delta(old, new):
    previous, candidate = blobs(old), blobs(new)
    for digest in previous.keys() & candidate.keys():
        if previous[digest] != candidate[digest]:
            raise ValueError("Inconsistent content descriptor")
    return {"candidate_blob_bytes": sum(candidate.values()),
            "reused_blob_bytes": sum(candidate[k] for k in candidate.keys() & previous.keys()),
            "missing_blob_bytes": sum(candidate[k] for k in candidate.keys() - previous.keys())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old")
    parser.add_argument("new")
    args = parser.parse_args()
    print(json.dumps(delta(image_manifest(args.old), image_manifest(args.new)), indent=2))

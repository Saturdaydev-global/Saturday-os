"""Host/image contract for native Saturday addon versions; no module engine."""
import re

NAME = re.compile(r"sat_ext_[a-z][a-z0-9_]{0,47}")
VERSION = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")


def version(value):
    if not isinstance(value, str) or not VERSION.fullmatch(value):
        raise ValueError("Expected numeric extension/core version")
    return tuple(map(int, value.split(".")))


def validate(catalog, core):
    if not isinstance(catalog, dict) or len(catalog) > 50:
        raise ValueError("Invalid extension inventory")
    for name, data in catalog.items():
        if not NAME.fullmatch(name) or not isinstance(data, dict) or set(data) != {
                "version", "min_core", "max_core_exclusive"}:
            raise ValueError("Invalid extension metadata")
        version(data["version"])
        if not version(data["min_core"]) <= version(core) < version(data["max_core_exclusive"]):
            raise ValueError("Extension incompatible with candidate core: " + name)
    return catalog


def plan(active, candidate, core):
    validate(candidate, core)
    if not active.keys() <= candidate.keys():
        raise ValueError("Installed extension removal refused")
    install = sorted(candidate.keys() - active.keys())
    upgrade = []
    for name in sorted(active):
        before, after = active[name], candidate[name]
        if version(after["version"]) < version(before["version"]):
            raise ValueError("Extension downgrade refused")
        if after != before:
            if version(after["version"]) == version(before["version"]):
                raise ValueError("Extension version reused with changed compatibility")
            upgrade.append(name)
    return install, upgrade

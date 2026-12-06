import gzip
from pathlib import Path

files = [p for p in Path("frontend/dist").rglob("*") if p.is_file() and p.suffix in {".js", ".css"}]
if not files:
    raise SystemExit("No compiled assets")
size = sum(len(gzip.compress(p.read_bytes())) for p in files)
print(f"All compressed JS/CSS: {size:,} bytes")
if size >= 500_000:
    raise SystemExit("Frontend exceeds 500 KB compressed budget")

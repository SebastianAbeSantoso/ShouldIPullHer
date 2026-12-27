"""Writes inputs/SHA256SUMS again. Run it only after changing an input on purpose, because the build trusts this list."""
from hashlib import sha256
from pathlib import Path

folder = Path(__file__).resolve().parent / "inputs"
files = sorted(p for p in folder.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
(folder / "SHA256SUMS").write_text("".join(f"{sha256(p.read_bytes()).hexdigest()}  {p.relative_to(folder).as_posix()}\n" for p in files))
print(len(files), "inputs listed")

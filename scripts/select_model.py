"""Select a public GGUF model by exact filename, including all numbered shards."""
import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path

os.chdir(Path(__file__).resolve().parents[1])
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("repo", nargs="?", default="ggml-org/Qwen4-35B-A3B-GGUF")
parser.add_argument("file", nargs="?", default="Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf")
args = parser.parse_args()
if not re.fullmatch(r"[\w-][\w.-]*/[\w-][\w.-]*", args.repo) or not re.fullmatch(
    r"(?:[\w-][\w.-]*/)*[\w-][\w.-]*\.gguf", args.file
):
    parser.error("Expected owner/repository and a relative GGUF filename")
curl = ["curl", "-fsSL", "--retry", "5", "--connect-timeout", "20"]
info = json.loads(subprocess.check_output(curl + [
    f"https://huggingface.co/api/models/{args.repo}?blobs=true"
]))
revision = info["sha"]
files = {item["rfilename"]: item for item in info["siblings"]}
names = [args.file]
match = re.fullmatch(r"(.*)-\d{5}-of-(\d{5})\.gguf", args.file)
if match:
    prefix, count = match.groups()
    names = [f"{prefix}-{i:05}-of-{count}.gguf" for i in range(1, int(count)+1)]
if not names or any(n not in files or "lfs" not in files[n] for n in names):
    parser.error("Missing file or SHA-256 metadata for this selection")
root = Path("models") / args.repo / revision
root.mkdir(parents=True, exist_ok=True)
needed = 0
for name in names:
    path = root / name
    if not path.exists():
        path = path.with_suffix(".gguf.part")
    needed += files[name]["size"] - (path.stat().st_size if path.exists() else 0)
if shutil.disk_usage(root).free < needed + 2**30:
    raise SystemExit("Insufficient disk space")
for name in names:
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    path = target if target.exists() else target.with_suffix(".gguf.part")
    print("Preparing", path, flush=True)
    if not path.exists() or path.stat().st_size < files[name]["size"]:
        subprocess.run(curl + ["-C", "-", "-o", str(path),
            f"https://huggingface.co/{args.repo}/resolve/{revision}/{name}"], check=True)
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != files[name]["lfs"]["sha256"]:
        raise SystemExit(f"Checksum mismatch. Move {path} aside and retry.")
    path.replace(target)
if not Path("api-key").exists():
    with open("api-key", "x", opener=lambda p, f: os.open(p, f, 0o600)) as key:
        print(secrets.token_hex(32), file=key)
with tempfile.NamedTemporaryFile("w", dir=".", delete=False) as config:
    print(f"MODEL=/{root / names[0]}", file=config)
    print(f"HOST_UID={os.getuid()}\nHOST_GID={os.getgid()}", file=config)
    device = Path("/dev/dri/renderD128")
    if device.exists():
        print(f"RENDER_GID={device.stat().st_gid}", file=config)
os.replace(config.name, ".env")
print("Selected", names[0])

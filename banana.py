#!/usr/bin/env python3
"""Single command to start Banana after a `git pull`.

Rebuilds the frontend if its source changed since the last build (a release
download ships it built, so Node.js is not needed there), offers to download uv
if it is missing, then hands off to the backend (`uv run banana`), which syncs
its own virtualenv from the lockfile and applies every pending database migration on startup by itself -
neither needs a manual `make build`/`make migrate` step first.
"""

import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT / "frontend"
BACKEND = ROOT / "backend"
LOCAL_UV = ROOT / ".uv" / "uv"


def newest_mtime(*paths: Path) -> float:
    newest = 0.0
    for path in paths:
        if path.is_file():
            newest = max(newest, path.stat().st_mtime)
        elif path.is_dir():
            for file in path.rglob("*"):
                if file.is_file():
                    newest = max(newest, file.stat().st_mtime)
    return newest


def run(cmd: list[str], cwd: Path) -> None:
    print(f"+ {' '.join(cmd)}  (in {cwd.relative_to(ROOT)})", flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)


def build_frontend_if_needed() -> None:
    lockfile = FRONTEND / "package-lock.json"
    dist_index = FRONTEND / "dist" / "index.html"
    source_mtime = newest_mtime(
        FRONTEND / "src",
        FRONTEND / "public",
        FRONTEND / "index.html",
        FRONTEND / "package.json",
        lockfile,
        FRONTEND / "vite.config.ts",
        FRONTEND / "tsconfig.json",
        FRONTEND / "tsconfig.app.json",
        FRONTEND / "tsconfig.node.json",
    )
    if dist_index.is_file() and source_mtime <= dist_index.stat().st_mtime:
        print("Frontend is up to date, skipping build.")
        return
    if shutil.which("npm") is None:
        sys.exit("Building the web pages needs Node.js 20 or newer. The release download has them built already.")
    install_marker = FRONTEND / "node_modules" / ".package-lock.json"
    if not install_marker.is_file() or lockfile.stat().st_mtime > install_marker.stat().st_mtime:
        run(["npm", "install"], cwd=FRONTEND)
    run(["npm", "run", "build"], cwd=FRONTEND)


def find_or_install_uv() -> str:
    uv = shutil.which("uv") or shutil.which(LOCAL_UV)
    if uv:
        return uv
    # Ask first: this downloads and runs a program. uv goes in .uv/; nothing is added to the PATH.
    print("uv is not installed. Banana needs it to run.")
    question = "Download it from astral.sh into this folder? [Y/n] "
    if not sys.stdin.isatty() or input(question).strip().lower() not in ("", "y", "yes"):
        sys.exit("Get uv from https://docs.astral.sh/uv/ and run this again.")
    # astral.sh answers 403 to Python's default User-Agent.
    request = urllib.request.Request("https://astral.sh/uv/install.sh", headers={"User-Agent": "banana"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            installer = response.read()
    except OSError as exc:
        sys.exit(f"Could not download uv: {exc}")
    env = {**os.environ, "UV_UNMANAGED_INSTALL": str(LOCAL_UV.parent)}
    subprocess.run(["sh"], input=installer, env=env, check=True)
    return str(LOCAL_UV)


def main() -> None:
    uv = find_or_install_uv()
    build_frontend_if_needed()
    print("+ uv run banana  (in backend)", flush=True)
    os.chdir(BACKEND)
    os.execv(uv, [uv, "run", "banana"])


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)

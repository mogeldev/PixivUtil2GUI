#!/usr/bin/env python3
"""Build the portable Windows release: dist/PixivUtil2GUI-<version>-win64.zip

The zip holds the app, its own Python (with tkinter) with every dependency
installed into it, and ffmpeg. Unzip anywhere and run "PixivUtil2 GUI.bat":
nothing gets installed on the machine and the folder can be moved freely.

Downloads are cached in build/cache and checked against the pinned SHA-256.
IrfanView is not bundled: its license forbids redistribution. The GUI detects
an installed copy or one unzipped into tools/IrfanView.

Usage (Windows, Python 3.11+, git): python build_release.py
"""
import hashlib
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "build" / "cache"
NAME = "PixivUtil2GUI"

# (url, sha256) - bump both together
PYTHON = ("https://github.com/astral-sh/python-build-standalone/releases/download/20261211/"
          "cpython-3.12.16%2B20261211-x86_64-pc-windows-msvc-install_only.tar.gz",
          "f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82")
FFMPEG = ("https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip",
          "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd")
GUI_PACKAGES = ["pywebview"]  # embedded login browser
SKIP = ("test/", "test_data/", ".github/", "Dockerfile", "ISSUE_TEMPLATE.md", "uv.lock", "build_release.py", ".gitignore",
        "release-constraints.txt", "setup.py", "MANIFEST.in", "pyproject.toml",  # pip packaging only
        "freeimage-3.15.4-win32.dll")  # unused, and 32-bit: the bundled 64-bit Python cannot load it

LAUNCHERS = {
    "PixivUtil2 GUI.bat": 'start "" "%~dp0python\\pythonw.exe" "%~dp0PixivUtilGUI.py"',
    "PixivUtil2 (console).bat": 'cd /d "%~dp0"\nset "PATH=%~dp0tools\\ffmpeg;%PATH%"\n"%~dp0python\\python.exe" PixivUtil2.py %*',
}
README = """PixivUtil2 GUI {version} - portable

Start:   PixivUtil2 GUI.bat           (the original text menu: PixivUtil2 (console).bat)
Sign in: Settings tab > "Log in to Pixiv (browser)..."

Everything lives in this folder: config.ini, db.sqlite and, unless you change
rootDirectory, your downloads. Move or copy the folder freely; delete it to uninstall.

  python\\         Python {python} with all dependencies (python.org PSF license, python\\LICENSE.txt)
  tools\\ffmpeg\\   ffmpeg {ffmpeg} by gyan.dev, GPLv3 (tools\\ffmpeg\\LICENSE); source: https://ffmpeg.org/download.html
  tools\\IrfanView\\  optional, not included (its license forbids redistribution):
                  unzip the 64-bit IrfanView zip from https://www.irfanview.com/64bit.htm here,
                  or install it normally, then click Settings > IrfanView > Detect.

The login browser needs Microsoft Edge WebView2, which Windows 10 and 11 already have.
Keep the folder at a short path (e.g. C:\\PixivUtil2GUI or your Desktop): in a deeply nested folder
Windows' 260-character path limit stops some parts from loading.
"""


def fetch(url, sha256):
    target = CACHE / url.rsplit("/", 1)[1].replace("%2B", "+")
    if target.exists() and sha(target) == sha256:
        return target
    CACHE.mkdir(parents=True, exist_ok=True)
    print("Downloading", url)
    part = target.with_name(target.name + ".part")
    with urllib.request.urlopen(url) as response, open(part, "wb") as out:
        shutil.copyfileobj(response, out)
    if sha(part) != sha256:
        part.unlink()
        sys.exit(f"SHA-256 mismatch for {url}: refusing to use it")
    part.replace(target)
    return target


def sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def main():
    version = re.search(r"PIXIVUTIL_VERSION\s*=\s*['\"]([^'\"]+)", (ROOT / "common" / "PixivConstant.py").read_text()).group(1)
    out = ROOT / "dist" / NAME
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)

    print("Copying the app")
    # tracked files only: the working folder may hold downloads, list.txt and other personal files
    files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT,
                           capture_output=True, text=True, check=True).stdout.split("\0")
    for name in filter(None, files):
        if not name.startswith(SKIP) and (ROOT / name).is_file():
            (out / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, out / name)

    print("Unpacking Python")
    with tarfile.open(fetch(*PYTHON)) as tar:
        tar.extractall(out, filter="data")  # creates out/python
    python = out / "python" / "python.exe"
    subprocess.run([python, "-m", "pip", "install", "--no-warn-script-location", "--disable-pip-version-check",
                    "-r", out / "requirements.txt", *GUI_PACKAGES, "-c", ROOT / "release-constraints.txt"], check=True)
    shutil.rmtree(out / "python" / "Scripts", ignore_errors=True)  # pip's .exe launchers hold this machine's paths

    print("Unpacking ffmpeg")
    tools = out / "tools" / "ffmpeg"
    tools.mkdir(parents=True)
    (out / "tools" / "IrfanView").mkdir()
    with zipfile.ZipFile(fetch(*FFMPEG)) as z:
        for member in z.namelist():
            if member.endswith(("/bin/ffmpeg.exe", "/LICENSE", "/README.txt")):
                (tools / Path(member).name).write_bytes(z.read(member))

    for name, body in LAUNCHERS.items():
        (out / name).write_text(f"@echo off\n{body}\n", newline="\r\n")
    python_version = re.search(r"cpython-([\d.]+)", PYTHON[0]).group(1)
    ffmpeg_version = re.search(r"ffmpeg-([\d.]+)-", FFMPEG[0]).group(1)
    (out / "README-portable.txt").write_text(
        README.format(version=version, python=python_version, ffmpeg=ffmpeg_version), newline="\r\n")

    archive = ROOT / "dist" / f"{NAME}-{version}-win64.zip"
    print("Zipping", archive)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for path in sorted(out.rglob("*")):
            z.write(path, Path(NAME) / path.relative_to(out))
    print(f"Done: {archive} ({archive.stat().st_size / 2**20:.0f} MiB)")


if __name__ == "__main__":
    if sys.platform != "win32":
        sys.exit("The portable release bundles Windows builds of Python and ffmpeg: build it on Windows.")
    main()

"""Puts ngspice into src/simplespice/_ngspice, so that it is shipped with the app.

    python tools/bundle_ngspice.py

Windows: downloads the official 64 bit packages of ngspice and checks them
against the checksums below (needs py7zr and zstandard, part of the "build" extra).
Linux: copies the installed library and logic models (on Debian and Ubuntu:
sudo apt-get install ngspice libngspice0).
"""

import ctypes.util
import hashlib
import io
import shutil
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

TARGET = Path(__file__).resolve().parents[1] / "src" / "simplespice" / "_ngspice"
VERSION = "47"
URL = "https://sourceforge.net/projects/ngspice/files/ng-spice-rework/{0}/{1}/download"
MODELS = ["analog.cm", "digital.cm", "spice2poly.cm", "table.cm", "xtradev.cm", "xtraevt.cm"]
# The DLL package lacks sndfile.dll and samplerate.dll, which ngspice.dll needs;
# they are in the application package.
PACKAGES = {
    f"ngspice-{VERSION}_dll_64.7z": (
        "5bf5eec7db989f74849cdb32f7df62693f4f149cceeebcbd222eb35c2bb821eb",
        ["Spice64_dll/dll-vs/ngspice.dll"]
        + [f"Spice64_dll/lib/ngspice/{name}" for name in MODELS]),
    f"ngspice-{VERSION}_64.7z": (
        "59225971bd68cdd1199443649aa4615a9e6d684933f205ab49006a3942518f5a",
        ["Spice64/bin/sndfile.dll", "Spice64/bin/samplerate.dll", "Spice64/docs/COPYING"]),
}
# ngspice comes with Microsoft's build of LLVM's OpenMP library, which must not be passed on
# ("debug_nonredist" in Visual Studio). This is LLVM's own, under the Apache License, built by
# conda-forge. It has the same functions, so it takes the place under the name ngspice.dll needs.
OPENMP = "llvm-openmp-22.1.8-h4fa8253_3"
OPENMP_URL = f"https://conda.anaconda.org/conda-forge/win-64/{OPENMP}.conda"
OPENMP_SHA256 = "36951e53e6e6f75d390d04bdd460ecd055ef7c4e2167bfdc12e310efe936378a"
OPENMP_FILES = {"pkg": ("Library/bin/libomp.dll", "libomp140.x86_64.dll"),
                "info": ("info/licenses/openmp/LICENSE.TXT", "LICENSE-libomp.txt")}


def download(name: str, sha256: str, folder: Path, url: str = "") -> Path:
    # SourceForge sends a web page instead of the file to browsers, so say curl.
    request = urllib.request.Request(url or URL.format(VERSION, name),
                                     headers={"User-Agent": "curl/8"})
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read()
    found = hashlib.sha256(data).hexdigest()
    if found != sha256:
        sys.exit(f"{name}: unexpected checksum {found}")
    path = folder / name
    path.write_bytes(data)
    return path


def bundle_windows() -> None:
    import py7zr

    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        for name, (sha256, files) in PACKAGES.items():
            with py7zr.SevenZipFile(download(name, sha256, folder)) as archive:
                archive.extract(path=folder, targets=files)
            for file in files:
                shutil.copy2(folder / file, TARGET)
        bundle_openmp(download("openmp.conda", OPENMP_SHA256, folder, OPENMP_URL))


def bundle_openmp(package: Path) -> None:
    import zstandard

    with zipfile.ZipFile(package) as outer:
        for part, (file, name) in OPENMP_FILES.items():
            packed = outer.read(f"{part}-{OPENMP}.tar.zst")
            data = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(packed)).read()
            with tarfile.open(fileobj=io.BytesIO(data)) as inner:
                (TARGET / name).write_bytes(inner.extractfile(file).read())


def bundle_linux() -> None:
    models = next((p for p in [*sorted(Path("/usr/lib").glob("*/ngspice")),
                               Path("/usr/lib/ngspice"), Path("/usr/lib64/ngspice"),
                               Path("/usr/local/lib/ngspice")]
                   if (p / "digital.cm").exists()), None)
    name = ctypes.util.find_library("ngspice")
    library = name and next((d / name for d in ([models.parent] if models else [])
                             if (d / name).exists()), None)
    if not library:
        sys.exit("ngspice's library or logic models are not installed. On Debian and Ubuntu: "
                 "sudo apt-get install ngspice libngspice0")
    shutil.copy2(library.resolve(), TARGET / "libngspice.so.0")
    for file in MODELS:
        shutil.copy2(models / file, TARGET)
    terms = Path("/usr/share/doc/ngspice/copyright")
    if terms.exists():
        shutil.copy2(terms, TARGET / "COPYING")


def main() -> None:
    shutil.rmtree(TARGET, ignore_errors=True)
    TARGET.mkdir(parents=True)
    bundle_windows() if sys.platform == "win32" else bundle_linux()
    print(f"{TARGET}:")
    for path in sorted(TARGET.iterdir()):
        print(f"  {path.name}  {path.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()

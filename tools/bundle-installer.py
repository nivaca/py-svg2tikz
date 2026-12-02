#!/usr/bin/env python3
"""Hace los instaladores de py-svg2tikz para Windows y macOS, con un Python propio:

    uv run python tools/bundle-installer.py --system windows|macos [--arch ARQ] [-o CARPETA]
                                            [--stage-only] [--iscc ISCC]

Cada uno lleva un Python 3.14 del proyecto python-build-standalone
(https://github.com/astral-sh/python-build-standalone), sin lo que el programa no usa, con py-svg2tikz y sus
extras gui (PySide6, recortado como en la AppImage) y text (fontTools) instalados dentro, en las versiones de
uv.lock:

* Windows: build/installers/py-svg2tikz-VERSIÓN-windows-x64-setup.exe, hecho con Inno Setup
  (packaging/installer/py-svg2tikz.iss): para el usuario (sin permisos de administrador) o para todos, con la
  ventana en el menú Inicio, un ícono en el escritorio si se pide, py-svg2tikz en «Abrir con» de los .svg y
  los .svgz, la línea de comandos (py-svg2tikz.cmd) en el PATH y el desinstalador en Configuración >
  Aplicaciones. Necesita ISCC, es decir, Windows.
* macOS: build/installers/py-svg2tikz-VERSIÓN-macos-ARQ.dmg (arm64 o x86_64; PySide6 trae ruedas universal2
  para macOS 14 o posterior), una imagen de disco con py-svg2tikz.app, que se arrastra a Aplicaciones. Su
  ejecutable abre la ventana sin argumentos (o con un solo SVG), y si no es la línea de comandos:
  /Applications/py-svg2tikz.app/Contents/MacOS/py-svg2tikz dibujo.svg -o dibujo.tex. Necesita macOS (hdiutil
  y codesign, para una firma ad hoc).

Los instaladores no se publican con las versiones: quien quiera uno lo hace con este guion en Windows o en
macOS, desde el código, con Python 3.14, uv e internet (y en Windows, Inno Setup). No llevan firma GPG ni
Authenticode. .github/workflows/installers.yml, corrido a mano, comprueba que todavía se hacen.

Los paquetes de Python se instalan con el Python del instalador cuando este corre en el sistema para el que es
(así se hace en GitHub, en .github/workflows/installers.yml); en otro sistema, con --stage-only, uv los instala
para esa plataforma, y queda solo la carpeta del instalador, para revisarla. El Python se descarga la primera
vez, se comprueba con su SHA-256 y se guarda en ~/.cache/py-svg2tikz-build. Los íconos (.ico, .icns) se dibujan
del SVG del paquete, como el de la AppImage (tools/bundle-appimage.py).
"""

from __future__ import annotations

import argparse
import compileall
import hashlib
import importlib.util
import os
import platform
import plistlib
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Como la AppImage, no van a dist/ (que guarda solo el RPM, el .tar.gz y el .zip)
OUTPUT = ROOT / "build" / "installers"
INSTALLER = ROOT / "packaging" / "installer"
ICON = ROOT / "src" / "py_svg2tikz" / "icons" / "py-svg2tikz.svg"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
APP = "py-svg2tikz"
BUNDLE_ID = "io.github.nivaca.py-svg2tikz"
MACOS_MINIMUM = "14.0"  # (the macOS wheels of PySide6 6.12 are for macOS 14 or later)
EXTRAS = "gui,text"

# El Python de los instaladores: una versión fija de python-build-standalone, sin símbolos de depuración, con la
# suma SHA-256 de cada tarball (de su SHA256SUMS). Para cambiarla, cambiar las tres cosas juntas.
PYTHON_VERSION = "3.14.10"
PBS_RELEASE = "20261123"
PBS_URL = ("https://github.com/astral-sh/python-build-standalone/releases/download/{release}/"
           "cpython-{version}+{release}-{triple}-install_only_stripped.tar.gz")
TRIPLES = {
    ("windows", "x64"): "x86_64-pc-windows-msvc",
    ("macos", "arm64"): "aarch64-apple-darwin",
    ("macos", "x86_64"): "x86_64-apple-darwin",
}
PBS_SHA256 = {
    "x86_64-pc-windows-msvc": "a0fb3d44b5c890c45679b398a685bd4a9e885d6a6100d9565de17545d5ef985c",
    "aarch64-apple-darwin": "f4b4683e628b86490baccd466d9fb9d4f1e73d57c96690634b6a1c0e91f3c5f7",
    "x86_64-apple-darwin": "6441b7990a38e4050149da626ce263766bd11a6017779f45382820bbe91cb7b0",
}
PYTHON_MINOR = ".".join(PYTHON_VERSION.split(".")[:2])

# Lo que se quita del Python: las pruebas, IDLE, Tk (la ventana es de Qt), los archivos para compilar...
STDLIB_LEFT_OUT = ("test", "idlelib", "turtledemo", "tkinter", "turtle.py", "ensurepip", "lib2to3", "pydoc_data")
UNIX_LEFT_OUT = ("include", "share/man", "lib/pkgconfig", f"lib/python{PYTHON_MINOR}/config-*", "bin/idle*",
                 "bin/pydoc*", "bin/2to3*", "bin/*-config", "lib/tcl*", "lib/tk*", "lib/itcl*", "lib/thread*",
                 "lib/libtcl*", "lib/libtk*", f"lib/python{PYTHON_MINOR}/lib-dynload/_tkinter*")
WINDOWS_LEFT_OUT = ("include", "libs", "tcl", "DLLs/_tkinter.pyd", "DLLs/tcl*.dll", "DLLs/tk*.dll")

# The macOS executable: the window with no arguments (or a single SVG), the command line otherwise
MACOS_LAUNCHER = r"""#!/bin/sh
# Starts py-svg2tikz with the Python inside the application (see tools/bundle-installer.py).
# No arguments, or a single SVG: the window; anything else: the command line.
here=$(cd -- "$(dirname -- "$0")/../Resources" && pwd -P)
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
unset PYTHONPATH PYTHONHOME PYTHONSTARTUP VIRTUAL_ENV
window=0
if [ $# -eq 0 ]; then
    window=1
elif [ $# -eq 1 ]; then
    case $(printf '%s' "$1" | tr '[:upper:]' '[:lower:]') in
        -*) ;;
        *.svg | *.svgz) window=1 ;;
    esac
fi
if [ $window = 1 ]; then
    exec "$here/python/bin/python3" -s -c 'import sys; from py_svg2tikz.gui import main; sys.exit(main())' "$@"
fi
exec "$here/python/bin/python3" -s -m py_svg2tikz "$@"
"""

# En Windows: la línea de comandos, que el instalador pone en el PATH
WINDOWS_COMMAND = """@echo off
rem py-svg2tikz, the command line, with the Python inside its folder (see tools/bundle-installer.py)
setlocal
set "PYTHONPATH="
set "PYTHONHOME="
"%~dp0python\\python.exe" -s -m py_svg2tikz %*
exit /b %ERRORLEVEL%
"""
# ...y la ventana, que corre pythonw.exe (los accesos directos y «Abrir con»)
WINDOWS_GUI = """# py-svg2tikz, the window (run by pythonw.exe; see tools/bundle-installer.py)
import sys

from py_svg2tikz.gui import main

sys.exit(main())
"""

# Los tamaños de los íconos de Windows y de macOS (los de macOS, por su tipo en el .icns)
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
ICNS_TYPES = {16: b"icp4", 32: b"icp5", 64: b"icp6", 128: b"ic07", 256: b"ic08", 512: b"ic09", 1024: b"ic10"}


def say(text: str):
    print(text, file=sys.stderr, flush=True)


def appimage_tool():
    """tools/bundle-appimage.py, for its lists of what to leave out of Qt and its drawing of the icon."""
    spec = importlib.util.spec_from_file_location("bundle_appimage", ROOT / "tools" / "bundle-appimage.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def host() -> tuple[str, str]:
    system = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    machine = platform.machine().lower()
    arch = {"amd64": "x64", "x86_64": "x86_64" if system == "macos" else "x64", "arm64": "arm64",
            "aarch64": "arm64"}.get(machine, machine)
    return system, arch


def default_arch(system: str) -> str:
    here_system, here_arch = host()
    if system == "windows":
        return "x64"
    return here_arch if here_system == "macos" else "arm64"


def name(system: str, arch: str) -> str:
    return {"windows": f"{APP}-{VERSION}-windows-{arch}-setup.exe",
            "macos": f"{APP}-{VERSION}-macos-{arch}.dmg"}[system]


def cache_dir() -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    path = base / "py-svg2tikz-build"
    path.mkdir(parents=True, exist_ok=True)
    return path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def python_tarball(system: str, arch: str) -> Path:
    """The Python of the installer, downloaded once and checked by its SHA-256."""
    triple = TRIPLES[system, arch]
    url = PBS_URL.format(release=PBS_RELEASE, version=PYTHON_VERSION, triple=triple)
    path = cache_dir() / url.rsplit("/", 1)[1]
    if not path.is_file():
        say(f"Downloading {url}")
        tmp = path.with_name(path.name + ".tmp")
        with urllib.request.urlopen(url, timeout=300) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f)
        os.replace(tmp, path)
    found = sha256(path)
    if found != PBS_SHA256[triple]:
        path.unlink()
        raise OSError(f"{path.name}: its SHA-256 is {found}, not the one expected; it was deleted (try again)")
    return path


def remove(path: Path):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()


def interpreter(python: Path, system: str) -> Path:
    return python / "python.exe" if system == "windows" else python / "bin" / "python3"


def site_packages(python: Path, system: str) -> Path:
    if system == "windows":
        return python / "Lib" / "site-packages"
    return python / "lib" / f"python{PYTHON_MINOR}" / "site-packages"


def unpack_python(tarball: Path, into: Path, system: str) -> Path:
    """The Python of TARBALL in INTO/python, without what the program doesn't use."""
    with tarfile.open(tarball) as tar:
        tar.extractall(into, filter="data")
    python = into / "python"
    stdlib = python / "Lib" if system == "windows" else python / "lib" / f"python{PYTHON_MINOR}"
    for entry in STDLIB_LEFT_OUT:
        remove(stdlib / entry)
    for pattern in WINDOWS_LEFT_OUT if system == "windows" else UNIX_LEFT_OUT:
        for path in python.glob(pattern):
            remove(path)
    return python


def wheel(folder: Path) -> Path:
    if not shutil.which("uv"):
        raise OSError("uv is needed to make the wheel (https://docs.astral.sh/uv/)")
    subprocess.run(["uv", "build", "--wheel", "--out-dir", str(folder)], cwd=ROOT, check=True,
                   stdout=subprocess.DEVNULL)
    return next(folder.glob(f"py_svg2tikz-{VERSION}-*.whl"))


def locked(folder: Path) -> Path:
    """The versions of uv.lock (with the extras), as a file of constraints."""
    target = folder / "constraints.txt"
    subprocess.run(["uv", "export", "--frozen", "--no-dev", "--all-extras", "--no-hashes", "--no-emit-project",
                    "--no-header", "--no-annotate", "-o", str(target)], cwd=ROOT, check=True,
                   stdout=subprocess.DEVNULL)
    return target


def install_packages(python: Path, system: str, arch: str, whl: Path, native: bool):
    """py-svg2tikz, with its extras, and the packages they need, into the Python of the installer."""
    site = site_packages(python, system)
    constraints = locked(whl.parent)
    if native:
        # En su propio sistema: el pip del Python del instalador elige los paquetes justos
        subprocess.run([str(interpreter(python, system)), "-s", "-m", "pip", "install", "--isolated",
                        "--no-cache-dir", "--no-warn-script-location", "--disable-pip-version-check", "--quiet",
                        "-c", str(constraints), f"{whl}[{EXTRAS}]"], check=True, env=clean_env())
    else:
        # In another system (--stage-only), uv picks them for the target one (for macOS, of the oldest
        # version the app runs on)
        env = dict(os.environ, MACOSX_DEPLOYMENT_TARGET=MACOS_MINIMUM)
        subprocess.run(["uv", "pip", "install", "--quiet", "--target", str(site), "--python-platform",
                        TRIPLES[system, arch], "--python-version", PYTHON_MINOR, "--only-binary", ":all:",
                        "-c", str(constraints), f"{whl}[{EXTRAS}]"], check=True, env=env)
    prune(site, system)
    remove(site / "bin")  # (las órdenes que uv --target deja, para otro sistema)
    # Las órdenes que pip escribe llevan la ruta de este Python, que no es la de la instalación: fuera
    for folder in (python / "Scripts",) if system == "windows" else ():
        remove(folder)
    for path in (python / "bin").glob("*") if system == "macos" else ():
        if not path.name.startswith("python"):
            remove(path)
    remove(site / "pip")
    for path in site.glob("pip-*.dist-info"):
        remove(path)


# Las mismas partes de Qt que deja fuera la AppImage, con los nombres de sus archivos en Windows y en macOS
QT_LEFT_OUT = {
    "windows": ("PySide6/Qt6Qml*.dll", "PySide6/Qt6Quick*.dll", "PySide6/Qt6Designer*.dll",
                "PySide6/Qt6ShaderTools*.dll", "PySide6/Qt6Help*.dll", "PySide6/designer.exe",
                "PySide6/assistant.exe", "PySide6/linguist.exe", "PySide6/lrelease.exe", "PySide6/lupdate.exe",
                "PySide6/qml*.exe", "PySide6/qsb.exe", "PySide6/balsam*.exe", "PySide6/svgtoqml.exe",
                "PySide6/rcc.exe", "PySide6/uic.exe",
                # (en Windows, Qt no está en PySide6/Qt/: sus bibliotecas y sus plugins van con otros nombres)
                "PySide6/Qt6Labs*.dll", "PySide6/Qt6Lottie*.dll", "PySide6/Qt6UiTools*.dll", "PySide6/Qt6Test*.dll",
                "PySide6/Qt6Sql*.dll", "PySide6/pyside6qml*", "PySide6/*.lib", "PySide6/lib", "PySide6/qml",
                "PySide6/metatypes", "PySide6/plugins/sqldrivers", "PySide6/plugins/qmltooling",
                "PySide6/plugins/designer", "PySide6/plugins/vectorimageformats",
                "PySide6/plugins/imageformats/qpdf.dll",
                "PySide6/plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll"),
    "macos": ("PySide6/Qt/lib/QtQml*.framework", "PySide6/Qt/lib/QtQuick*.framework",
              "PySide6/Qt/lib/QtDesigner*.framework", "PySide6/Qt/lib/QtShaderTools.framework",
              "PySide6/Qt/lib/QtHelp.framework", "PySide6/Designer.app", "PySide6/Assistant.app",
              "PySide6/Linguist.app",
              # (y lo demás que la AppImage deja fuera, con los nombres de macOS)
              "PySide6/Qt/lib/QtLabs*.framework", "PySide6/Qt/lib/QtLottie*.framework",
              "PySide6/Qt/lib/QtSql.framework", "PySide6/Qt/lib/QtTest.framework",
              "PySide6/Qt/lib/QtUiTools.framework", "PySide6/lib",
              "PySide6/Qt/plugins/vectorimageformats", "PySide6/Qt/plugins/imageformats/libqpdf.dylib",
              "PySide6/Qt/plugins/platforminputcontexts/libqtvirtualkeyboardplugin.dylib"),
}


def prune(site: Path, system: str):
    """Out with the parts of PySide6 the program doesn't use (the lists of the AppImage)."""
    appimage = appimage_tool()
    for rel in appimage.PRUNE:
        remove(site / rel)
    for pattern in appimage.PRUNE_GLOBS + list(QT_LEFT_OUT[system]):
        for path in site.glob(pattern):
            remove(path)
    # Los textos de Qt, solo en las lenguas del programa (en Windows están en PySide6/translations)
    for folder in (site / "PySide6" / "Qt" / "translations", site / "PySide6" / "translations"):
        for path in folder.glob("*.qm"):
            if path.stem.rsplit("_", 1)[-1] not in appimage.LANGUAGES:
                path.unlink()
    # The manual pages fontTools puts beside the packages
    remove(site / "share")


def clean_env(**extra) -> dict:
    """The environment without anything that would make a Python look outside its own folders."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("PYTHON", "PIP_", "VIRTUAL_ENV", "UV_", "CONDA"))}
    env.update(PYTHONNOUSERSITE="1", **extra)
    return env


def check(python: Path, system: str):
    """Stop unless the Python of the installer can, on its own, convert an SVG, draw it with QtSvg and make the
    window (packaging/installer/check.py, offscreen)."""
    result = subprocess.run([str(interpreter(python, system)), "-s", str(INSTALLER / "check.py")],
                            capture_output=True, text=True, check=False,
                            env=clean_env(QT_QPA_PLATFORM="offscreen"))
    if result.returncode != 0:
        raise OSError(f"the Python of the installer cannot run the program:\n{result.stdout}{result.stderr}")
    say(result.stdout.strip())


# --------------------------------------------------------------------------- los íconos


def draw_icons(sizes, folder: Path, python: Path | None) -> dict[int, bytes]:
    """The icon of the package as PNG data of each size, drawn as the AppImage's is."""
    folder.mkdir(parents=True, exist_ok=True)
    paths = {size: folder / f"{size}.png" for size in sizes}
    drawn = appimage_tool().render_icons(ICON, paths, python)
    say(f"The icons drawn by {drawn}.")
    return {size: path.read_bytes() for size, path in paths.items()}


def ico(pngs: dict[int, bytes]) -> bytes:
    """A Windows .ico holding each PNG as it is (Windows Vista and later read PNG entries)."""
    sizes = sorted(pngs)
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries, data = b"", b""
    for size in sizes:
        png = pngs[size]
        # (256 se escribe 0 en el directorio)
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset + len(data))
        data += png
    return header + entries + data


def icns(pngs: dict[int, bytes]) -> bytes:
    """A macOS .icns holding each PNG as it is, by its type (icp4, ic07, ic10...)."""
    body = b"".join(ICNS_TYPES[size] + struct.pack(">I", 8 + len(png)) + png
                    for size, png in sorted(pngs.items()))
    return b"icns" + struct.pack(">I", 8 + len(body)) + body


# ---------------------------------------------------------------------------


def make_image(work: Path, system: str, arch: str, native: bool) -> Path:
    """The folder of the installed program: python/ (with py-svg2tikz inside), its icon and its launchers."""
    image = work / "image"
    image.mkdir()
    python = unpack_python(python_tarball(system, arch), image, system)
    install_packages(python, system, arch, wheel(work / "wheel"), native)
    if native:
        check(python, system)
        # (compilado de antemano: en Archivos de programa o en /Applications no se puede escribir el caché)
        compileall.compile_dir(str(site_packages(python, system)), quiet=1, workers=0)
    shutil.copy2(ROOT / "LICENSE", image / "LICENSE.txt")
    # Para dibujar los íconos sin rsvg-convert ni Inkscape: el QtSvg de este Python, o el del entorno de uv
    drawer = interpreter(python, system) if native else Path(sys.executable)
    if system == "windows":
        (image / f"{APP}.ico").write_bytes(ico(draw_icons(ICO_SIZES, work / "icons", drawer)))
        (image / f"{APP}.cmd").write_text(WINDOWS_COMMAND.replace("\n", "\r\n"), encoding="ascii", newline="")
        (image / f"{APP}-gui.pyw").write_text(WINDOWS_GUI, encoding="utf-8")
    else:
        (image / f"{APP}.icns").write_bytes(icns(draw_icons(ICNS_TYPES, work / "icons", drawer)))
    return image


# --------------------------------------------------------------------------- Windows: Inno Setup


def find_iscc() -> str | None:
    for command in ("iscc", "ISCC"):
        if shutil.which(command):
            return shutil.which(command)
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if base:
            found = sorted(Path(base).glob("Inno Setup */ISCC.exe"))
            if found:
                return str(found[-1])
    return None


def file_version() -> str:
    numbers = [n for n in VERSION.split(".") if n.isdigit()]
    return ".".join((numbers + ["0"] * 4)[:4])


def build_windows(image: Path, output: Path, arch: str, iscc: str | None) -> Path:
    iscc = iscc or find_iscc()
    if not iscc:
        raise OSError("Inno Setup (ISCC.exe) is not installed; it makes the installer for Windows "
                      "(choco install innosetup), or use --stage-only")
    out_name = name("windows", arch)[: -len(".exe")]
    subprocess.run([iscc, "/Q", f"/DAppVersion={VERSION}", f"/DFileVersion={file_version()}",
                    f"/DSourceDir={image}", f"/DOutputDir={output}", f"/DOutputName={out_name}",
                    str(INSTALLER / f"{APP}.iss")], check=True)
    return output / name("windows", arch)


# --------------------------------------------------------------------------- macOS: py-svg2tikz.app in a .dmg


def info_plist() -> dict:
    # (sin tipos de documento: la ventana recibe el archivo por argv, no por los eventos de Apple del Finder)
    return {
        "CFBundleName": APP,
        "CFBundleDisplayName": APP,
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleVersion": VERSION,
        "CFBundleShortVersionString": VERSION,
        "CFBundlePackageType": "APPL",
        "CFBundleExecutable": APP,
        "CFBundleIconFile": APP,
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleDevelopmentRegion": "en",
        "CFBundleLocalizations": ["en", "es"],
        "LSMinimumSystemVersion": MACOS_MINIMUM,
        "LSApplicationCategoryType": "public.app-category.graphics-design",
        "NSHighResolutionCapable": True,
        "NSHumanReadableCopyright": "© 2026 Nicolas Vaughan. GPL-3.0-or-later.",
    }


def make_app(image: Path, work: Path) -> Path:
    app = work / "dmg" / f"{APP}.app"
    contents = app / "Contents"
    (contents / "MacOS").mkdir(parents=True)
    resources = contents / "Resources"
    resources.mkdir()
    shutil.move(str(image / "python"), resources / "python")
    shutil.copy2(image / "LICENSE.txt", resources / "LICENSE.txt")
    shutil.copy2(image / f"{APP}.icns", resources / f"{APP}.icns")
    launcher = contents / "MacOS" / APP
    launcher.write_text(MACOS_LAUNCHER, encoding="utf-8")
    launcher.chmod(0o755)
    with open(contents / "Info.plist", "wb") as f:
        plistlib.dump(info_plist(), f)
    return app


def build_macos(image: Path, work: Path, output: Path, arch: str) -> Path:
    for tool in ("hdiutil", "codesign"):
        if not shutil.which(tool):
            raise OSError(f"{tool} is needed: the installer for macOS is made on macOS (or use --stage-only)")
    app = make_app(image, work)
    # An ad hoc signature (no Apple certificate): it seals the app, as macOS asks on Apple Silicon
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(app)], check=True)
    (work / "dmg" / "Applications").symlink_to("/Applications")
    target = output / name("macos", arch)
    remove(target)
    subprocess.run(["hdiutil", "create", "-volname", f"{APP} {VERSION}", "-srcfolder", str(work / "dmg"),
                    "-fs", "HFS+", "-format", "UDZO", "-imagekey", "zlib-level=9", "-ov", str(target)],
                   check=True, stdout=subprocess.DEVNULL)
    return target


# ---------------------------------------------------------------------------


def build(system: str, arch: str, output: Path, stage_only: bool = False, iscc: str | None = None) -> Path:
    native = host() == (system, arch) or (system == "windows" and host()[0] == "windows")
    if not native and not stage_only:
        raise OSError(f"the installer for {system} ({arch}) is made on {system}; here, use --stage-only")
    output.mkdir(parents=True, exist_ok=True)
    if stage_only:
        stage = output / f"{APP}-{system}-{arch}-stage"
        remove(stage)
        stage.mkdir()
        image = make_image(stage, system, arch, native)
        remove(stage / "wheel")
        remove(stage / "icons")
        if system == "macos":
            make_app(image, stage)
            remove(image)
        return stage
    with tempfile.TemporaryDirectory(prefix="py-svg2tikz-installer-") as tmp:
        work = Path(tmp)
        image = make_image(work, system, arch, native)
        path = build_windows(image, output, arch, iscc) if system == "windows" else build_macos(
            image, work, output, arch)
    # Solo el de esta versión, por sistema y arquitectura
    for old in output.glob(name(system, arch).replace(VERSION, "*")):
        if old.name != path.name:
            old.unlink()
    return path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="tools/bundle-installer.py",
                                     description="Make the installer of py-svg2tikz for Windows or macOS.")
    parser.add_argument("--system", choices=("windows", "macos"), required=True)
    parser.add_argument("--arch", help="x64 (Windows), arm64 or x86_64 (macOS); default: this machine's")
    parser.add_argument("-o", "--output", type=Path, default=OUTPUT,
                        help="the folder to write it in (default: build/installers/)")
    parser.add_argument("--stage-only", action="store_true",
                        help="only lay out the folder of the installer (on any system)")
    parser.add_argument("--iscc", help="the ISCC.exe of Inno Setup (default: found)")
    args = parser.parse_args(argv)
    arch = args.arch or default_arch(args.system)
    if (args.system, arch) not in TRIPLES:
        sys.exit(f"bundle-installer.py: no installer for {args.system} {arch}")
    try:
        path = build(args.system, arch, args.output.resolve(), args.stage_only, args.iscc)
    except (OSError, subprocess.CalledProcessError, tarfile.TarError, StopIteration) as error:
        sys.exit(f"bundle-installer.py: {error}")
    size = sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) if path.is_dir() else path.stat().st_size
    print(f"Wrote {path} ({size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

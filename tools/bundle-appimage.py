#!/usr/bin/env python3
"""Hace una AppImage de py-svg2tikz, para Linux:

    uv run python tools/bundle-appimage.py [-o CARPETA] [--python APPIMAGE]
                                          [--python-version 3.14] [--appimagetool APPIMAGE]

La AppImage es build/release/py-svg2tikz-VERSIÓN-x86_64.AppImage (la versión de pyproject.toml; --output da otra
carpeta). Lleva un Python propio (un Python reubicable del proyecto python-appimage,
https://github.com/niess/python-appimage), con py-svg2tikz y sus extras gui (PySide6) y text (fontTools)
instalados en él, así que corre en cualquier Linux reciente (glibc 2.34 o posterior, como pide PySide6: Ubuntu
22.04, Debian 12, Fedora 35 y posteriores) sin instalar nada.

Sirve a la vez de ventana y de línea de comandos: sin argumentos, o con uno solo que termine en .svg o .svgz, abre
la ventana; con cualquier otra cosa, corre la línea de comandos con esos argumentos.

    py-svg2tikz.AppImage [dibujo.svg]                  la ventana
    py-svg2tikz.AppImage dibujo.svg -o dibujo.tex      la línea de comandos
    py-svg2tikz.AppImage --version

Lo que necesita se descarga la primera vez y se guarda en la carpeta de caché del usuario
(~/.cache/py-svg2tikz-build): el Python y appimagetool (https://github.com/AppImage/appimagetool). La rueda del
programa se hace con "uv build", y sus dependencias vienen de PyPI (por eso hace falta la red), en las versiones
de uv.lock: la AppImage lleva el PySide6 y el fontTools con los que corrieron las pruebas. El ícono de 256×256 se
dibuja del SVG del paquete con rsvg-convert, con Inkscape o, si no hay ninguno, con el QtSvg de la AppImage.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "build" / "release"  # (no dist/, que solo guarda el RPM, el .tar.gz y el .zip)
APP_ID = "py-svg2tikz"
ARCH = "x86_64"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
ICON = ROOT / "src" / "py_svg2tikz" / "icons" / f"{APP_ID}.svg"
CHECK = ROOT / "packaging" / "installer" / "check.py"
# Los extras que lleva: la ventana y el texto como trazos
EXTRAS = "gui,text"

# The Python put in the AppImage (python-appimage has one release per version,
# with an AppImage per manylinux; PySide6 needs glibc 2.34 anyway).
PYTHON = "3.14"
PYTHON_RELEASES = "https://api.github.com/repos/niess/python-appimage/releases/tags/python{version}"
MANYLINUX = ("manylinux_2_28", "manylinux2014")
APPIMAGETOOL = f"https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-{ARCH}.AppImage"

# Parts of PySide6/Qt the program doesn't use (QML/Quick, the designer and
# other tools, headers, type stubs), left out to make the AppImage smaller.
PRUNE = [
    "PySide6/Qt/qml", "PySide6/Qt/libexec", "PySide6/include", "PySide6/typesystems", "PySide6/glue",
    "PySide6/scripts", "PySide6/examples", "PySide6/doc",
    "PySide6/designer", "PySide6/assistant", "PySide6/linguist", "PySide6/lrelease", "PySide6/lupdate",
    "PySide6/qmlformat", "PySide6/qmllint", "PySide6/qmlls", "PySide6/qmlcachegen", "PySide6/qmlimportscanner",
    "PySide6/qmltyperegistrar", "PySide6/balsam", "PySide6/balsamui", "PySide6/svgtoqml", "PySide6/qsb",
    "PySide6/rcc", "PySide6/uic", "PySide6/Qt/plugins/designer", "PySide6/Qt/plugins/qmltooling",
    "PySide6/Qt/plugins/qmllint",
    # Lo que la ventana tampoco usa: las tablas de tipos de Qt (solo para compilar), las bases de datos, las
    # pruebas, los formularios leídos al correr, las animaciones Lottie, los módulos Labs, un compositor de
    # Wayland (la ventana es un cliente), EGLFS (Qt sin escritorio); y pip, que solo sirvió para instalar
    "PySide6/Qt/metatypes", "PySide6/Qt/plugins/sqldrivers", "PySide6/Qt/plugins/egldeviceintegrations",
    "PySide6/Qt/plugins/wayland-graphics-integration-server", "PySide6/Qt/plugins/platforms/libqeglfs.so",
    "PySide6/Qt/plugins/vectorimageformats/libqlottievectorimage.so",
    "pip", "build", "pyproject_hooks",
    # (y lo que pide bibliotecas que pyside6-essentials no trae: no podría cargarse de todos modos)
    "PySide6/Qt/plugins/imageformats/libqpdf.so",
    "PySide6/Qt/plugins/platforminputcontexts/libqtvirtualkeyboardplugin.so",
]
PRUNE_GLOBS = ["PySide6/*.pyi", "PySide6/Qt/lib/libQt6Designer*", "PySide6/Qt/lib/libQt6Qml*",
               "PySide6/Qt/lib/libQt6Quick*", "PySide6/Qt/lib/libQt6ShaderTools*", "PySide6/Qt/lib/libQt6Help*",
               "PySide6/QtQml*", "PySide6/QtQuick*", "PySide6/QtDesigner*", "PySide6/QtHelp*",
               "PySide6/Qt/translations/assistant_*", "PySide6/Qt/translations/designer_*",
               "PySide6/Qt/translations/linguist_*", "PySide6/Qt/translations/qtdeclarative_*",
               "PySide6/Qt/translations/qt_help_*",
               "PySide6/Qt/lib/libQt6Sql*", "PySide6/QtSql*", "PySide6/Qt/lib/libQt6Test*", "PySide6/QtTest*",
               "PySide6/Qt/lib/libQt6UiTools*", "PySide6/QtUiTools*", "PySide6/Qt/lib/libQt6Lottie*",
               "PySide6/Qt/lib/libQt6Labs*", "PySide6/QtLabs*", "PySide6/Qt/lib/libQt6WaylandCompositor*",
               "PySide6/Qt/lib/libQt6WaylandEglCompositor*", "PySide6/QtWaylandCompositor*",
               "PySide6/Qt/lib/libQt6EglFs*", "PySide6/libpyside6qml*", "pip-*.dist-info", "build-*.dist-info",
               "pyproject_hooks-*.dist-info"]
# Los textos de Qt, solo en las lenguas del programa
LANGUAGES = ("en", "es")
# Del Python mismo, lo que el programa no usa: Tk, IDLE, la tortuga, el
# instalador de pip, los temas de pydoc (relativo a la AppDir)
PRUNE_PYTHON = ["opt/python3*/lib/python3.*/tkinter", "opt/python3*/lib/python3.*/idlelib",
                "opt/python3*/lib/python3.*/turtledemo", "opt/python3*/lib/python3.*/ensurepip",
                "opt/python3*/lib/python3.*/pydoc_data", "opt/python3*/lib/python3.*/lib-dynload/_tkinter*",
                "usr/share/tcltk", "usr/lib/libtcl*", "usr/lib/libtk*"]

DESKTOP = (ROOT / "packaging" / f"{APP_ID}.desktop").read_text(encoding="utf-8")

# %(python)s: el intérprete, relativo a la AppDir
APPRUN = r"""#!/bin/bash
#  Starts py-svg2tikz in the AppImage (made by tools/bundle-appimage.py).
#  No arguments, or a single SVG: the window; anything else: the command line.
ROOT="$(dirname "$(readlink -f -- "$0")")"
export APPDIR="${APPDIR:-$ROOT}"
PYTHON="$APPDIR/%(python)s"
#  (the AppImage cannot be written to)
export PYTHONDONTWRITEBYTECODE=1
#  Only what is inside the AppImage: not the user's site-packages, nor
#  another Python's settings
export PYTHONNOUSERSITE=1
unset PYTHONPATH PYTHONHOME PYTHONSTARTUP VIRTUAL_ENV
window=0
if [ $# -eq 0 ]; then
    window=1
elif [ $# -eq 1 ]; then
    case "${1,,}" in
        -*) ;;
        *.svg | *.svgz) window=1 ;;
    esac
fi
if [ $window = 1 ]; then
    exec "$PYTHON" -s -c 'import sys; from py_svg2tikz.gui import main; sys.exit(main())' "$@"
fi
exec "$PYTHON" -s -m py_svg2tikz "$@"
"""


def say(text: str):
    print(text, file=sys.stderr, flush=True)


def name() -> str:
    return f"{APP_ID}-{VERSION}-{ARCH}.AppImage"


def real_home() -> Path:
    """The user's home folder, from the account (the test runner gives each test a $HOME of its own)."""
    try:
        import pwd

        return Path(pwd.getpwuid(os.getuid()).pw_dir)
    except (KeyError, ImportError):
        return Path.home()


def cache_dir() -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    path = base / "py-svg2tikz-build"
    path.mkdir(parents=True, exist_ok=True)
    return path


def download(url: str, path: Path) -> Path:
    """Download URL into PATH (unless it is there already)."""
    if not path.is_file():
        say(f"Downloading {url} ...")
        tmp = path.with_name(path.name + ".tmp")
        with urllib.request.urlopen(url, timeout=120) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f)
        os.replace(tmp, path)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def python_appimage(version: str) -> Path:
    """The Python AppImage of VERSION, for the newest manylinux there is one for."""
    url = PYTHON_RELEASES.format(version=version)
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=60) as r:
        assets = json.load(r)["assets"]
    tag = "cp" + version.replace(".", "")
    for manylinux in MANYLINUX:
        end = f"-{tag}-{tag}-{manylinux}_{ARCH}.AppImage"  # (no el de hilos libres, cp3XXt)
        found = [a["browser_download_url"] for a in assets if a["name"].endswith(end)]
        if found:
            return download(found[0], cache_dir() / found[0].rsplit("/", 1)[1])
    raise OSError(f"there is no Python {version} AppImage at {url}")


def wheel(folder: Path) -> Path:
    """The program's wheel, made with uv build."""
    if not shutil.which("uv"):
        raise OSError("uv is needed to make the wheel (https://docs.astral.sh/uv/)")
    subprocess.run(["uv", "build", "--wheel", "--out-dir", str(folder)], cwd=ROOT, check=True,
                   stdout=subprocess.DEVNULL)
    found = sorted(folder.glob(f"py_svg2tikz-{VERSION}-*.whl"))
    if not found:
        raise OSError("uv build made no wheel")
    return found[0]


def locked(folder: Path) -> Path:
    """The versions of uv.lock (with the extras), as a file of constraints for pip."""
    target = folder / "constraints.txt"
    subprocess.run(["uv", "export", "--frozen", "--no-dev", "--all-extras", "--no-hashes", "--no-emit-project",
                    "--no-header", "--no-annotate", "-o", str(target)], cwd=ROOT, check=True,
                   stdout=subprocess.DEVNULL)
    return target


# --------------------------------------------------------------------- el ícono

# Dibuja el SVG argv[1] en cada PNG de argv[2:], de tamaño "N:archivo"
QT_RENDER = r"""
import sys
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
app = QGuiApplication(sys.argv[:1])
renderer = QSvgRenderer(sys.argv[1])
assert renderer.isValid(), sys.argv[1]
for item in sys.argv[2:]:
    size, out = item.split(":", 1)
    image = QImage(int(size), int(size), QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.end()
    assert image.save(out, "PNG"), out
"""


def inkscape() -> str | None:
    # (la AppImage de Inkscape antes que un inkscape del PATH, que puede ser un guion)
    appimage = real_home() / "AppImages" / "inkscape.appimage"
    return str(appimage) if appimage.is_file() else shutil.which("inkscape")


def render_icons(svg: Path, sizes: dict[int, Path], python: Path | None = None) -> str:
    """Draw SVG as a PNG of each size (a square) at each path; returns what drew it: rsvg-convert, Inkscape, or
    the QtSvg of PYTHON (a Python with PySide6)."""
    if shutil.which("rsvg-convert"):
        for size, out in sizes.items():
            subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size), "-o", str(out), str(svg)], check=True)
        return "rsvg-convert"
    found = inkscape()
    if found:
        for size, out in sizes.items():
            subprocess.run([found, str(svg), "--export-type=png", f"--export-filename={out}", "-w", str(size),
                            "-h", str(size)], check=True, capture_output=True)
        return "Inkscape"
    if python is None:
        raise OSError("there is no rsvg-convert, Inkscape or Python with PySide6 to draw the icon")
    # El último recurso: el QtSvg del Python dado, sin pantalla
    subprocess.run([str(python), "-s", "-c", QT_RENDER, str(svg), *(f"{s}:{p}" for s, p in sizes.items())],
                   check=True, env=clean_env(QT_QPA_PLATFORM="offscreen"))
    return "QtSvg"


# --------------------------------------------------------------------- la AppDir


def bundled_python(appdir: Path) -> Path:
    pythons = [p for p in sorted(appdir.glob("opt/python3*/bin/python3.*")) if not p.name.endswith("-config")]
    if not pythons:
        raise OSError(f"there is no Python in {appdir}")
    return pythons[0]


def remove(path: Path):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()


def make_appdir(appdir: Path, whl: Path):
    """Turn the AppDir of the Python into that of py-svg2tikz."""
    python = bundled_python(appdir)
    say(f"Installing py-svg2tikz[{EXTRAS}] and its dependencies into {python.relative_to(appdir)} ...")
    # Todo debe ir dentro: pip no debe ver como ya instalados los paquetes del
    # site-packages del usuario (ni los de otro entorno).
    env = clean_env()
    subprocess.run([str(python), "-s", "-m", "pip", "install", "--isolated", "--no-cache-dir",
                    "--no-warn-script-location", "--disable-pip-version-check", "--quiet",
                    "-c", str(locked(whl.parent)), f"{whl}[{EXTRAS}]"],
                   check=True, env=env)
    site = next(appdir.glob("opt/python3*/lib/python3.*/site-packages"))
    for rel in PRUNE:
        remove(site / rel)
    for pattern in PRUNE_GLOBS:
        for path in site.glob(pattern):
            remove(path)
    for path in (site / "PySide6" / "Qt" / "translations").glob("*.qm"):
        if path.stem.rsplit("_", 1)[-1] not in LANGUAGES:
            path.unlink()
    for pattern in PRUNE_PYTHON:
        for path in appdir.glob(pattern):
            remove(path)
    missing_libraries(site / "PySide6")
    # Out with what makes it the Python's AppImage
    for pattern in ("AppRun", "*.desktop", "*.png", "*.svg", ".DirIcon", "usr/share/applications",
                    "usr/share/metainfo"):
        for path in appdir.glob(pattern):
            remove(path)
    apprun = appdir / "AppRun"
    apprun.write_text(APPRUN % {"python": python.relative_to(appdir)}, encoding="utf-8", newline="\n")
    apprun.chmod(0o755)
    (appdir / f"{APP_ID}.desktop").write_text(DESKTOP, encoding="utf-8", newline="\n")
    # El ícono: el PNG de 256×256 (el de la AppImage) y el SVG mismo, en hicolor
    hicolor = appdir / "usr" / "share" / "icons" / "hicolor"
    png = hicolor / "256x256" / "apps" / f"{APP_ID}.png"
    png.parent.mkdir(parents=True, exist_ok=True)
    drawn = render_icons(ICON, {256: png}, python)
    say(f"The icon drawn by {drawn}.")
    scalable = hicolor / "scalable" / "apps" / f"{APP_ID}.svg"
    scalable.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ICON, scalable)
    shutil.copy2(png, appdir / f"{APP_ID}.png")
    os.symlink(f"{APP_ID}.png", appdir / ".DirIcon")


def missing_libraries(pyside: Path):
    """Make sure that every library and plugin of Qt left finds the Qt
    libraries it needs (none of them was left out by mistake)."""
    if not shutil.which("readelf"):
        say("(readelf is not installed: the libraries of Qt were not checked)")
        return
    have = {p.name for p in (pyside / "Qt" / "lib").iterdir()}
    wrong = []
    for path in sorted(pyside.rglob("*.so*")):
        if not path.is_file() or path.is_symlink():
            continue
        r = subprocess.run(["readelf", "-d", str(path)], capture_output=True, text=True)
        for needed in re.findall(r"\(NEEDED\)\s+Shared library: \[(libQt6[^\]]+)\]", r.stdout):
            if needed not in have:
                wrong.append(f"{path.relative_to(pyside)} needs {needed}")
    if wrong:
        raise OSError("Qt libraries left out that others need:\n  " + "\n  ".join(wrong))


def clean_env(**extra) -> dict:
    """The environment without anything that would make a Python look outside its own folders."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("PYTHON", "PIP_", "VIRTUAL_ENV", "UV_", "CONDA"))}
    env.update(PYTHONNOUSERSITE="1", **extra)
    return env


def check_imports(appdir: Path):
    """Stop unless the bundled Python, on its own, converts an SVG and makes the window (packaging/installer/
    check.py, offscreen)."""
    python = bundled_python(appdir)
    r = subprocess.run([str(python), "-s", str(CHECK)], capture_output=True, text=True,
                       env=clean_env(QT_QPA_PLATFORM="offscreen", APPDIR=str(appdir)))
    if r.returncode != 0:
        raise OSError(f"the bundled Python cannot run the program:\n{(r.stdout + r.stderr).strip()}")
    say(r.stdout.strip())


def smoke_test(appimage: Path):
    """Run the AppImage as a user with nothing installed would: an empty home folder. --version, and a
    conversion to standard output (both by the command line)."""
    # (absoluta: se corre desde otra carpeta, y una ruta relativa como la de --output no se hallaba)
    appimage = appimage.resolve()
    with tempfile.TemporaryDirectory() as home:
        env = clean_env(HOME=home, XDG_CONFIG_HOME=f"{home}/.config", XDG_CACHE_HOME=f"{home}/.cache",
                        XDG_DATA_HOME=f"{home}/.local/share", APPIMAGE_EXTRACT_AND_RUN="1")
        r = subprocess.run([str(appimage), "--version"], capture_output=True, text=True, env=env, cwd=home)
        if r.returncode != 0 or VERSION not in r.stdout:
            raise OSError(f"the AppImage failed (--version):\n{(r.stderr or r.stdout).strip()}")
        svg = Path(home) / "check.svg"
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="40" height="20">'
                       '<circle cx="10" cy="10" r="5"/></svg>', encoding="utf-8")
        r = subprocess.run([str(appimage), str(svg), "-o", "-"], capture_output=True, text=True, env=env,
                           cwd=home)
        if r.returncode != 0 or "\\begin{tikzpicture}" not in r.stdout:
            raise OSError(f"the AppImage failed (a conversion):\n{(r.stderr or r.stdout).strip()}")
    say("The AppImage runs on its own (empty home folder): --version, and an SVG converted.")


def open_to_all(appdir: Path):
    """Let everyone read the AppDir: folders 0755, files 0644, or 0755 if they can be run."""
    for folder, dirs, names in os.walk(appdir):
        for d in dirs:
            p = Path(folder, d)
            if not p.is_symlink():
                p.chmod(0o755)
        for n in names:
            p = Path(folder, n)
            if not p.is_symlink():
                p.chmod(0o755 if p.stat().st_mode & stat.S_IXUSR else 0o644)
    appdir.chmod(0o755)


def bundle(output: Path, python: Path | None = None, appimagetool: Path | None = None,
           version: str = PYTHON) -> Path:
    python = python or python_appimage(version)
    appimagetool = appimagetool or download(APPIMAGETOOL, cache_dir() / Path(APPIMAGETOOL).name)
    path = output / name()
    with tempfile.TemporaryDirectory(prefix="py-svg2tikz-appimage-") as tmp:
        tmp = Path(tmp)
        subprocess.run([str(python.resolve()), "--appimage-extract"], cwd=tmp, check=True,
                       stdout=subprocess.DEVNULL, env=dict(os.environ, APPIMAGE_EXTRACT_AND_RUN="1"))
        appdir = tmp / "squashfs-root"
        make_appdir(appdir, wheel(tmp / "wheel"))
        check_imports(appdir)
        open_to_all(appdir)
        # (sin FUSE, como en un contenedor, la herramienta corre extraída)
        env = dict(os.environ, ARCH=ARCH, APPIMAGE_EXTRACT_AND_RUN="1")
        tmp_out = path.with_name(path.name + ".tmp")
        subprocess.run([str(appimagetool.resolve()), "--no-appstream", "--comp", "zstd", str(appdir),
                        str(tmp_out)], check=True, env=env, stdout=subprocess.DEVNULL)
    os.replace(tmp_out, path)
    smoke_test(path)
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tools/bundle-appimage.py",
                                     description=f"Make an AppImage of py-svg2tikz: {name()}, with a Python of "
                                                 "its own.")
    parser.add_argument("-o", "--output", type=Path, default=None,
                        help="the folder to write it in (default: build/release/)")
    parser.add_argument("--python", type=Path, metavar="APPIMAGE",
                        help="the Python AppImage to use (default: one of python-appimage, downloaded)")
    parser.add_argument("--python-version", default=PYTHON, metavar="VERSION",
                        help=f"the version of Python to download (default: {PYTHON})")
    parser.add_argument("--appimagetool", type=Path, metavar="APPIMAGE",
                        help="the appimagetool to use (default: downloaded)")
    args = parser.parse_args(argv)
    if not sys.platform.startswith("linux"):
        sys.exit("bundle-appimage.py: AppImages are made on Linux")
    # (absoluta: la prueba de humo corre la AppImage desde otra carpeta)
    output = (args.output or DIST).resolve()
    output.mkdir(parents=True, exist_ok=True)
    try:
        path = bundle(output, args.python, args.appimagetool, args.python_version)
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError, StopIteration) as e:
        sys.exit(f"bundle-appimage.py: {e}")
    print(f"Wrote {path} ({path.stat().st_size / 1e6:.1f} MB).")


if __name__ == "__main__":
    main()

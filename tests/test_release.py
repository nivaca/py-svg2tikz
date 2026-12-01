"""La versión es la misma en pyproject.toml, __init__.py y el spec; release.py guarda en dist/ solo lo que debe, hace
la AppImage y firma los instaladores de Windows y macOS, cuyos nombres son los que hacen tools/bundle-installer.py y
.github/workflows/installers.yml; los lanzadores eligen entre la ventana y la línea de órdenes."""

import argparse
import importlib.util
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import tomllib

import pytest

from conftest import ROOT

sys.path.insert(0, str(ROOT / "tools"))
import release  # noqa: E402

from py_svg2tikz import __version__  # noqa: E402


def test_versions_agree():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    spec = (ROOT / "packaging" / "py-svg2tikz.spec").read_text()
    assert __version__ == version
    assert re.search(r"^Version:\s+(\S+)", spec, re.M).group(1) == version
    # (la última entrada del changelog es de esta versión, con cualquier número de release)
    assert re.search(rf"- {re.escape(version)}-\d+$", spec.split("%changelog", 1)[1].splitlines()[1])


def test_signing_key_is_pinned():
    assert re.fullmatch(r"[0-9A-F]{40}", release.signing_key())


def test_keep_in_dist(tmp_path):
    (tmp_path / "build" / "release").mkdir(parents=True)
    for made, _ in release.KEPT:
        (tmp_path / made).write_text("new")
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist" / "py_svg2tikz-0.0.1.tar.gz").write_text("old")
    (tmp_path / "dist" / "py-svg2tikz-0.0.1.rpm").write_text("rpm")
    assert release.keep_in_dist(tmp_path) == 0
    names = sorted(p.name for p in (tmp_path / "dist").iterdir())
    assert names == sorted([p.rsplit("/", 1)[1] for p, _ in release.KEPT] + ["py-svg2tikz-0.0.1.rpm"])


def test_codeberg_upload_is_by_api():
    text = (ROOT / "tools" / "release.py").read_text()
    assert "codeberg.org/api/v1" in text and not re.search(r'\["tea"', text)


def test_manpage_up_to_date():
    import manpage

    assert manpage.main(["--check"]) == 0


def test_manual_examples_up_to_date():
    import manual_examples

    assert manual_examples.main(["--check"]) == 0


def test_manuals_carry_the_version():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    for lang in ("en", "es"):
        tex = (ROOT / "docs" / f"MANUAL_{lang}.tex").read_text(encoding="utf-8")
        assert tex.startswith(f"\\newcommand*{{\\version}}{{{version}}}")
        assert (ROOT / "docs" / f"MANUAL_{lang}.pdf").is_file()


def test_examples_gallery_up_to_date():
    import examples

    assert examples.main(["--check"]) == 0


def tool(name: str):
    """A tool of tools/ whose file name has a hyphen (bundle-appimage.py, bundle-installer.py)."""
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_release_builds_and_signs_the_appimage(tmp_path, monkeypatch):
    appimage = tool("bundle-appimage")
    assert release.APPIMAGE == f"{release.OUT}/{appimage.name()}"
    assert appimage.DIST == ROOT / release.OUT  # (en build/release/, nunca en dist/)
    assert all("AppImage" not in pattern for _, pattern in release.KEPT)
    # El plan de construcción (en una carpeta de la prueba): la AppImage, salvo con --no-appimage
    monkeypatch.setattr(release, "ROOT", tmp_path)
    monkeypatch.setattr(release, "signing_key", lambda: "KEY")
    for no_appimage in (False, True):
        args = argparse.Namespace(no_build=False, rpm=False, no_appimage=no_appimage)
        r = release.Release(args)
        r.files = [release.WHEEL, release.SDIST, release.ZIP] + ([] if no_appimage else [release.APPIMAGE])
        r.build()
        made = [c for _, c in r.planned if "tools/bundle-appimage.py" in c]
        assert made == ([] if no_appimage else [["uv", "run", "python", "tools/bundle-appimage.py", "--output",
                                                  release.OUT]])
        r.sign()
        if not no_appimage:
            assert f"{release.APPIMAGE}.asc" in r.files
    text = (ROOT / "tools" / "release.py").read_text()
    assert '"--no-appimage"' in text and '"--installers"' in text


@pytest.mark.skipif(not shutil.which("uv"), reason="uv not installed")
def test_the_bundles_take_the_locked_versions(tmp_path):
    """The AppImage and the installers get PySide6 and fontTools in the versions of uv.lock."""
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    locked = {p["name"]: p["version"] for p in lock["package"]}
    wanted = tool("bundle-appimage").locked(tmp_path).read_text().split()
    for package in ("pyside6-essentials", "fonttools"):
        assert f"{package}=={locked[package]}" in wanted


def run_launcher(script: str, where, python, args) -> str:
    """What a launcher passes to Python (a fake one, that prints its arguments)."""
    python.parent.mkdir(parents=True, exist_ok=True)
    python.write_text('#!/bin/sh\nprintf "%s|" "$@"\n')
    python.chmod(0o755)
    where.parent.mkdir(parents=True, exist_ok=True)
    where.write_text(script)
    where.chmod(0o755)
    return subprocess.run([str(where), *args], capture_output=True, text=True, check=True).stdout


@pytest.mark.skipif(not shutil.which("bash"), reason="bash not installed")
@pytest.mark.parametrize("system", ["appimage", "macos"])
def test_the_launchers_open_the_window_or_the_command_line(tmp_path, system):
    if system == "appimage":
        bundle = tool("bundle-appimage")
        script = bundle.APPRUN % {"python": "opt/python/bin/python3"}
        where, python = tmp_path / "AppRun", tmp_path / "opt" / "python" / "bin" / "python3"
    else:
        script = tool("bundle-installer").MACOS_LAUNCHER
        app = tmp_path / "py-svg2tikz.app" / "Contents"
        where, python = app / "MacOS" / "py-svg2tikz", app / "Resources" / "python" / "bin" / "python3"
    window = "from py_svg2tikz.gui import main"
    for args in ([], ["drawing.svg"], ["Drawing.SVGZ"]):
        out = run_launcher(script, where, python, args)
        assert window in out and out.endswith("|".join(["", *args]) + "|" if args else "|"), (args, out)
    for args in (["--version"], ["drawing.svg", "-o", "-"], ["a.svg", "b.svg"], ["notes.txt"]):
        out = run_launcher(script, where, python, args)
        assert out == "|".join(["-s", "-m", "py_svg2tikz", *args]) + "|", (args, out)


def test_installer_tool():
    bundle = tool("bundle-installer")
    assert set(bundle.TRIPLES.values()) == set(bundle.PBS_SHA256)
    assert all(re.fullmatch(r"[0-9a-f]{64}", h) for h in bundle.PBS_SHA256.values())
    assert bundle.PYTHON_MINOR == "3.14"
    assert bundle.OUTPUT == ROOT / release.CI_OUT  # (en build/, nunca en dist/)
    assert sorted(f"{release.CI_OUT}/{bundle.name(*key)}" for key in bundle.TRIPLES) == sorted(release.CI_INSTALLERS)
    plist = bundle.info_plist()
    assert plist["LSMinimumSystemVersion"] == "14.0" and plist["CFBundleExecutable"] == "py-svg2tikz"
    assert plist["CFBundleShortVersionString"] == release.VERSION
    plistlib.dumps(plist)  # (se escribe sin errores)
    assert "-m py_svg2tikz" in bundle.WINDOWS_COMMAND and "from py_svg2tikz.gui import main" in bundle.WINDOWS_GUI
    compile((ROOT / "packaging" / "installer" / "check.py").read_text(), "check.py", "exec")


def test_the_icons_hold_their_pngs():
    bundle = tool("bundle-installer")
    pngs = {size: b"\x89PNG\r\n\x1a\n" + bytes([size % 256]) * 10 for size in (16, 32, 256)}
    ico = bundle.ico(pngs)
    assert struct.unpack("<HHH", ico[:6]) == (0, 1, 3)
    width, height, *_, size, offset = struct.unpack("<BBBBHHII", ico[6 + 32:6 + 48])
    assert (width, height) == (0, 0) and ico[offset:offset + size] == pngs[256]  # (256 se escribe 0)
    icns = bundle.icns(pngs)
    assert icns[:4] == b"icns" and struct.unpack(">I", icns[4:8])[0] == len(icns)
    assert icns[8:12] == b"icp4" and pngs[256] in icns and b"ic08" in icns


def test_windows_installer_script():
    raw = (ROOT / "packaging" / "installer" / "py-svg2tikz.iss").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")  # (UTF-8 con BOM: ISCC lee así los acentos)
    iss = raw.decode("utf-8-sig")
    # (el AppId nunca cambia: así Windows reconoce cada versión como el mismo programa)
    assert "AppId={{67C390B0-22F2-4E3A-BE12-B21E643536B4}" in iss
    assert "PrivilegesRequired=lowest" in iss and "MinVersion=10.0" in iss and "ChangesEnvironment=yes" in iss
    assert '"compiler:Languages\\Spanish.isl"' in iss
    assert "py-svg2tikz-gui.pyw" in iss and "uninsdeletekey" in iss and "RemoveFromPath" in iss
    for task in ("desktopicon", "openwith", "addtopath"):
        assert f'Name: "{task}"' in iss
    tool_text = (ROOT / "tools" / "bundle-installer.py").read_text()
    for define in ("AppVersion", "FileVersion", "SourceDir", "OutputDir", "OutputName"):
        assert f"/D{define}=" in tool_text, define


def test_workflow_and_release_agree():
    """The workflow makes, tests and uploads the installers release.py --installers looks for."""
    workflow = (ROOT / ".github" / "workflows" / "installers.yml").read_text()
    # (solo a mano, no con cada etiqueta: release.py --installers lo arranca sobre ella)
    assert "workflow_dispatch:" in workflow and "push:" not in workflow and "tags:" not in workflow
    assert '"gh", "workflow", "run", "installers.yml", "--ref", TAG' in (ROOT / "tools" / "release.py").read_text()
    assert {p.rsplit(f"{release.VERSION}-", 1)[1] for p in release.CI_INSTALLERS} == {
        "windows-x64-setup.exe", "macos-arm64.dmg", "macos-x86_64.dmg"}
    assert "*-windows-x64-setup.exe" in workflow and "*-macos-${{ matrix.arch }}.dmg" in workflow
    assert "--system windows --output build/installers" in workflow
    assert "--system macos --arch ${{ matrix.arch }} --output build/installers" in workflow
    assert "arch: arm64" in workflow and "arch: x86_64" in workflow and "macos-15-intel" in workflow
    # Cada instalador se instala, se prueba y se quita
    assert "-s packaging\\installer\\check.py" in workflow and "-s packaging/installer/check.py" in workflow
    assert "--version" in workflow and "tests/data/showcase.svg" in workflow and "unins000.exe" in workflow
    # La versión se espera (la hace release.py), nunca se hace aquí
    assert "isDraft" in workflow and "gh release upload" in workflow and "gh release create" not in workflow
    assert "signpath" not in workflow.lower()


def test_appimage_output_is_absolute(monkeypatch, tmp_path):
    """The smoke test runs the AppImage from another folder, so a relative --output must become absolute."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("bundle_appimage", ROOT / "tools" / "bundle-appimage.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    seen = []
    monkeypatch.setattr(mod, "bundle", lambda output, *a, **k: seen.append(output) or (output / "x.AppImage"))
    monkeypatch.setattr(mod.sys, "platform", "linux")
    monkeypatch.chdir(tmp_path)
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "x.AppImage").write_bytes(b"x")
    mod.main(["--output", "out"])
    assert seen and seen[0].is_absolute() and seen[0] == tmp_path / "out"

"""Las bibliotecas de X11 que lleva la AppImage: cómo tools/bundle-appimage.py las saca de los paquetes de Debian
(fijados por su SHA-256), y cómo las carga packaging/appimage/x11_libs.py, al final del sitecustomize.py de su
Python. No se descarga nada: los paquetes son de mentira."""

import ctypes.util
import hashlib
import importlib.util
import io
import tarfile

import pytest

from conftest import ROOT

HOOK = ROOT / "packaging" / "appimage" / "x11_libs.py"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fake_deb(files: dict, links: dict) -> bytes:
    """A Debian package with FILES {path: bytes} and LINKS {path: target} in its data.tar.xz."""
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:xz") as t:
        for path, contents in files.items():
            info = tarfile.TarInfo("./" + path)
            info.size = len(contents)
            t.addfile(info, io.BytesIO(contents))
        for path, target in links.items():
            info = tarfile.TarInfo("./" + path)
            info.type = tarfile.SYMTYPE
            info.linkname = target
            t.addfile(info)
    out = b"!<arch>\n"
    for name, body in (("debian-binary", b"2.0\n"), ("data.tar.xz", data.getvalue())):
        out += f"{name:<16}{0:<12}{0:<6}{0:<6}{100644:<8}{len(body):<10}`\n".encode() + body
        if len(body) % 2:
            out += b"\n"
    return out


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    """bundle-appimage.py with a fake libxcb-cursor0 package in place of the download."""
    module = load(ROOT / "tools" / "bundle-appimage.py", "bundle_appimage_x11")
    lib = "usr/lib/x86_64-linux-gnu/"
    deb = fake_deb({lib + "libxcb-cursor.so.0.0.0": b"ELF cursor",
                    "usr/share/doc/libxcb-cursor0/copyright": b"MIT notice",
                    "usr/share/doc/libxcb-cursor0/README": b"text"},
                   {lib + "libxcb-cursor.so.0": "libxcb-cursor.so.0.0.0"})
    path = tmp_path / "libxcb-cursor0_0.1_amd64.deb"
    path.write_bytes(deb)
    monkeypatch.setattr(module, "download", lambda url, dest: path)
    module.fake = (deb, path)
    return module


def test_libraries_under_their_soname(bundle, tmp_path):
    deb, _ = bundle.fake
    bundle.X11_DEBS = (("pool/x/libxcb-cursor0_0.1_amd64.deb", hashlib.sha256(deb).hexdigest()),)
    out = tmp_path / "libs"
    bundle.x11_libs(out)
    # El enlace se sigue; del resto del paquete, solo su aviso de copyright
    assert sorted(p.name for p in out.iterdir()) == ["copyright", "libxcb-cursor.so.0"]
    assert (out / "libxcb-cursor.so.0").read_bytes() == b"ELF cursor"
    assert (out / "copyright" / "libxcb-cursor0").read_bytes() == b"MIT notice"


def test_a_wrong_sum_stops(bundle, tmp_path):
    _, path = bundle.fake
    bundle.X11_DEBS = (("pool/x/libxcb-cursor0_0.1_amd64.deb", "0" * 64),)
    with pytest.raises(OSError):
        bundle.x11_libs(tmp_path / "libs")
    assert not path.exists()  # (borrado, para bajarlo de nuevo)


def test_not_a_package(bundle):
    with pytest.raises(OSError):
        bundle.deb_files(b"not an archive")


def test_the_packages_are_pinned(bundle):
    assert len(bundle.X11_DEBS) == 10
    for path, sha256 in bundle.X11_DEBS:
        assert path.startswith("pool/main/"), path
        assert len(sha256) == 64 and int(sha256, 16) >= 0
    assert bundle.X11_HOOK.is_file()
    # AppRun points the hook to the folder
    assert "PY_SVG2TIKZ_X11_LIBS" in bundle.APPRUN


def test_the_hook_does_nothing_without_the_folder(monkeypatch):
    monkeypatch.delenv("PY_SVG2TIKZ_X11_LIBS", raising=False)
    hook = load(HOOK, "x11_hook")
    assert hook._py_svg2tikz_x11_libs() == []
    assert hook._py_svg2tikz_x11_libs("/no/such/folder") == []


@pytest.mark.skipif(not ctypes.util.find_library("xkbcommon-x11"), reason="this system lacks the X11 libraries")
def test_the_system_ones_first(tmp_path):
    hook = load(HOOK, "x11_hook_system")
    # Copias vacías: si se usaran en vez de las del sistema, ctypes fallaría
    for name in ("libxcb-cursor.so.0", "libxkbcommon.so.0", "libxkbcommon-x11.so.0"):
        (tmp_path / name).write_bytes(b"")
    assert hook._py_svg2tikz_x11_libs(str(tmp_path)) == []

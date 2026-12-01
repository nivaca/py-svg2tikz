"""La versión es la misma en pyproject.toml, __init__.py y el spec; release.py guarda en dist/ solo lo que debe."""

import re
import sys
import tomllib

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

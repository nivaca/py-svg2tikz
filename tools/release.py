#!/usr/bin/env python3
"""Publica una versión de py-svg2tikz en GitHub (con gh) y en Codeberg (por su API): la etiqueta vVERSIÓN (la
versión de pyproject.toml), firmada, con la rueda, el paquete fuente (.tar.gz), un ZIP del código, la AppImage y
el RPM firmado como adjuntos (el RPM, también en Copr), cada uno con su firma (ARCHIVO.asc), con SHA256SUMS y su
firma, y con la clave pública que los comprueba todos; con --pypi, además la rueda y el paquete fuente en PyPI; y,
al final, el depósito en Zenodo.

    uv run python tools/release.py [--notes TEXT | --notes-file FILE] [--no-rpm | --no-copr] [--pypi]
                                   [--no-build] [--no-appimage] [--no-tests] [--redo] [--only github|codeberg]
                                   [--no-zenodo | --zenodo-draft] [--dry-run] [--yes]
    uv run python tools/release.py --installers [--dry-run] [--yes]

Los instaladores de Windows y macOS ya no se hacen solos con cada versión: solo cuando se piden. Los hace
GitHub, en sus propias máquinas (.github/workflows/installers.yml, con tools/bundle-installer.py, que ya no arranca con la etiqueta), y los
añade a la versión; --installers arranca ese workflow sobre la etiqueta si la versión aún no los tiene, espera
a que termine, los descarga a build/installers/, los firma aquí (ARCHIVO.asc,
SHA256SUMS-installers y su firma), comprueba cada firma solo con la clave publicada, adjunta las firmas a la
versión de GitHub y los instaladores con sus firmas a la de Codeberg (por su API), y borra build/installers/.

Los pasos, en orden:

1. comprueba que el repositorio esté en main, sin cambios por confirmar, que las versiones coincidan
   (pyproject.toml, __init__.py y, salvo con --no-rpm, el spec), que estén las herramientas (gh, gpg; salvo con
   --no-rpm, rpmbuild, rpmsign y copr-cli), el token de Codeberg (el de la cuenta "codeberg" en
   ~/.config/tea/config.yml, o $CODEBERG_TOKEN) y la clave de firma en gpg;
2. corre las pruebas, todas a la vez (tools/test.py), salvo con --no-tests;
3. hace en build/release/ la rueda y el paquete fuente (uv build), el ZIP del código (git archive de HEAD) y,
   salvo con --no-appimage, la AppImage (tools/bundle-appimage.py), y en build/rpm/ el RPM firmado
   (packaging/build-rpm.sh, que comprueba su firma con rpmkeys en un --dbpath temporal); después firma cada
   archivo y SHA256SUMS, y comprueba cada firma solo con la clave pública que se publica, en un GNUPGHOME
   temporal (tools/sign_release.py);
4. marca HEAD con la etiqueta vVERSIÓN, firmada (git tag --sign), y la comprueba (git tag --verify); si la
   etiqueta ya está en otro commit, se detiene, salvo con --redo;
5. sube main y la etiqueta a origin (que empuja a GitHub y a Codeberg);
6. en cada forja crea la versión, o completa la que haya, con los archivos (los del mismo nombre se reemplazan);
   en Codeberg, por su API (https://codeberg.org/api/v1), nunca con tea;
7. salvo con --no-rpm o --no-copr, manda el RPM fuente firmado a Copr (proyecto nivaca/py-svg2tikz);
8. con --pypi, sube la rueda y el paquete fuente a PyPI (uv publish, token en $UV_PUBLISH_TOKEN);
9. reúne el depósito de Zenodo en build/zenodo/ y, salvo con --no-zenodo, lo sube y lo publica.

Al final en dist/ quedan solo el RPM, el paquete fuente (.tar.gz) y el ZIP, cada uno en lugar de los de versiones
anteriores; build/release/ (con la AppImage) y build/zenodo/ se borran, pues las forjas y Zenodo ya tienen lo que
guardaban. Antes de hacer nada muestra las órdenes y pregunta; con --yes no pregunta, con --dry-run solo las muestra.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "py-svg2tikz"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
TAG = f"v{VERSION}"
TITLE = f"{NAME} {VERSION}"
BRANCH = "main"
# Lo publicado se hace en build/release/; en dist/ quedan solo el RPM, el .tar.gz y el .zip
OUT = "build/release"
WHEEL = f"{OUT}/py_svg2tikz-{VERSION}-py3-none-any.whl"
SDIST = f"{OUT}/py_svg2tikz-{VERSION}.tar.gz"
ZIP = f"{OUT}/{NAME}-{VERSION}.zip"
KEPT = ((SDIST, "py_svg2tikz-*.tar.gz"), (ZIP, f"{NAME}-*.zip"))
APPIMAGE = f"{OUT}/{NAME}-{VERSION}-x86_64.AppImage"  # (tools/bundle-appimage.py; nunca en dist/)
# Windows and macOS: made by GitHub (.github/workflows/installers.yml), fetched and signed here by --installers
CI_OUT = "build/installers"
CI_INSTALLERS = [f"{CI_OUT}/{name}" for name in (
    f"{NAME}-{VERSION}-windows-x64-setup.exe",
    f"{NAME}-{VERSION}-macos-arm64.dmg",
    f"{NAME}-{VERSION}-macos-x86_64.dmg",
)]
CI_SUMS = f"{CI_OUT}/SHA256SUMS-installers"
# Wait for the run of installers.yml started by hand on the tag ($1) of the repository $2, and say how each job
# ended (a job of tests may fail while the installers are made: the download that follows is what counts)
WAIT_INSTALLERS = r"""
sleep 20
id=$(gh run list --repo "$2" --workflow installers.yml --branch "$1" --event workflow_dispatch --limit 1 \
     --json databaseId --jq '.[0].databaseId')
[ -n "$id" ] || { echo "no run of installers.yml for $1"; exit 1; }
gh run watch "$id" --repo "$2" --interval 60 > /dev/null
gh run view "$id" --repo "$2" --json jobs --jq '.jobs[] | "  \(.name): \(.conclusion)"'
"""
SPEC = f"packaging/{NAME}.spec"
PUBLIC_KEY = f"packaging/RPM-GPG-KEY-{NAME}"
SUMS = f"{OUT}/SHA256SUMS"
# Los manuales en PDF van también con cada versión, copiados a build/release/ con la versión en el nombre (así sus
# firmas no quedan en docs/)
MANUALS = [f"{OUT}/{NAME}-{VERSION}-manual-{lang}.pdf" for lang in ("en", "es")]
COPR_PROJECT = NAME
CODEBERG_API = "https://codeberg.org/api/v1"


def signing_key() -> str:
    """The project's signing key, as packaging/build-rpm.sh pins it."""
    m = re.search(r'SIGNING_KEY="\$\{SIGNING_KEY:-([0-9A-F]{40})\}"', (ROOT / "packaging/build-rpm.sh").read_text())
    return m.group(1) if m else ""


def init_version() -> str:
    m = re.search(r'^__version__ = "([^"]+)"', (ROOT / "src/py_svg2tikz/__init__.py").read_text(), re.M)
    return m.group(1) if m else ""


def rpm_nvr() -> str:
    """NAME-VERSION-RELEASE of the RPM that build-rpm.sh makes."""
    try:
        nvr = subprocess.run(["rpmspec", "-q", "--srpm", "--qf", "%{name}-%{version}-%{release}", SPEC], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        sys.exit("release.py: rpmspec cannot read the spec (sudo dnf install rpm-build)")
    if not nvr.startswith(f"{NAME}-{VERSION}-"):
        sys.exit(f"release.py: {SPEC} is not at version {VERSION} (rpmdev-bumpspec -n {VERSION} ...)")
    return nvr


def rpm() -> str:
    return f"build/rpm/RPMS/noarch/{rpm_nvr()}.noarch.rpm"


def srpm() -> str:
    return f"build/rpm/SRPMS/{rpm_nvr()}.src.rpm"


def outside_env() -> dict[str, str]:
    """The environment without uv's virtual environment: the RPM is built and tested with Fedora's Python."""
    venv = os.environ.get("VIRTUAL_ENV")
    env = {k: v for k, v in os.environ.items() if k not in ("VIRTUAL_ENV", "UV_RUN_RECURSION_DEPTH")}
    if venv:
        env["PATH"] = os.pathsep.join(p for p in env.get("PATH", "").split(os.pathsep) if not p.startswith(venv))
    return env


def zenodo_token() -> bool:
    done = subprocess.run([sys.executable, str(ROOT / "tools" / "zenodo.py"), "check-token"],
                          capture_output=True, check=False)
    return done.returncode == 0


# --------------------------------------------------------------------- Codeberg, por su API


def codeberg_token() -> str:
    """$CODEBERG_TOKEN, or the token of the login "codeberg" in ~/.config/tea/config.yml."""
    if os.environ.get("CODEBERG_TOKEN"):
        return os.environ["CODEBERG_TOKEN"]
    path = Path.home() / ".config" / "tea" / "config.yml"
    try:
        text = path.read_text()
    except OSError:
        return ""
    # Cada cuenta empieza con "- name: ..."; se busca el token dentro de la de codeberg
    for block in re.split(r"\n\s*-\s+name:\s*", "\n" + text)[1:]:
        if block.split()[0].strip("'\"") == "codeberg":
            m = re.search(r"^\s*token:\s*['\"]?([^'\"\s]+)", block, re.M)
            if m:
                return m.group(1)
    return ""


def codeberg_api(method: str, path: str, token: str, data: dict | None = None, upload: Path | None = None):
    """A request to Codeberg's API: the decoded JSON (or None for an empty answer)."""
    headers = {"Authorization": f"token {token}", "Accept": "application/json"}
    body = None
    if upload is not None:
        boundary = uuid.uuid4().hex
        kind = mimetypes.guess_type(upload.name)[0] or "application/octet-stream"
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"attachment\"; filename=\"{upload.name}\"\r\n"
                f"Content-Type: {kind}\r\n\r\n").encode() + upload.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    elif data is not None:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(CODEBERG_API + path, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=300) as answer:
        raw = answer.read()
    return json.loads(raw) if raw else None


def codeberg_publish(repo: str, files: list[str], notes: str) -> int:
    """Makes (or completes) the release of TAG on Codeberg and attaches FILES, replacing those of the same name."""
    token = codeberg_token()
    if not token:
        print("release.py: no Codeberg token ($CODEBERG_TOKEN or ~/.config/tea/config.yml)", file=sys.stderr)
        return 1
    try:
        try:
            release = codeberg_api("GET", f"/repos/{repo}/releases/tags/{TAG}", token)
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            release = codeberg_api("POST", f"/repos/{repo}/releases", token,
                                   {"tag_name": TAG, "name": TITLE, "body": notes, "draft": False,
                                    "prerelease": False})
            print(f"Codeberg: made the release {TAG}")
        there = {a["name"]: a["id"] for a in release.get("assets") or []}
        for f in files:
            path = ROOT / f
            if path.name in there:
                codeberg_api("DELETE", f"/repos/{repo}/releases/{release['id']}/assets/{there[path.name]}", token)
            codeberg_api("POST", f"/repos/{repo}/releases/{release['id']}/assets?name={path.name}", token,
                         upload=path)
            print(f"Codeberg: attached {path.name}")
    except (urllib.error.URLError, OSError) as e:
        print(f"release.py: Codeberg: {e}", file=sys.stderr)
        return 1
    return 0


# --------------------------------------------------------------------- la publicación


class Release:
    """The steps, run (or only shown) in order."""

    def __init__(self, args):
        self.args = args
        self.planned: list[tuple[str, list[str]]] = []

    def read(self, *command, check=True) -> str:
        out = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        if check and out.returncode != 0:
            sys.exit(f"release.py: {shlex.join(command)}: {(out.stderr or out.stdout).strip()}")
        return out.stdout.strip() if out.returncode == 0 else ""

    def plan(self, description: str, *command):
        self.planned.append((description, [str(c) for c in command]))

    def run_plan(self):
        print(f"Releasing {TAG}:")
        for description, command in self.planned:
            print(f"\n  # {description}\n  {shlex.join(command)}")
        print()
        if self.args.dry_run:
            return
        if not self.args.yes:
            answer = input("Run these commands? [y/N] ").strip().lower()
            if answer not in ("y", "yes", "s", "sí", "si"):
                sys.exit("Nothing done.")
        for description, command in self.planned:
            print(f"\n==> {description}", flush=True)
            env = outside_env() if command[0].startswith("packaging/") else None
            if subprocess.run(command, cwd=ROOT, env=env).returncode != 0:
                sys.exit(f"release.py: failed: {shlex.join(command)}\nThe steps before it were done; after fixing "
                         "the cause, run the script again (with --redo if the tag was already moved).")
        print(f"\nReleased {TAG}.")

    def check(self):
        tools = ["git", "uv", "gpg"] + (["gh"] if "github" in self.forges else [])
        if self.args.rpm:
            tools += ["rpmbuild", "rpmsign"] + ([] if self.args.no_copr else ["copr-cli"])
        for tool in tools:
            if not shutil.which(tool):
                sys.exit(f"release.py: {tool} is not installed")
        if "codeberg" in self.forges and not codeberg_token():
            sys.exit("release.py: no Codeberg token ($CODEBERG_TOKEN, or the login codeberg of "
                     "~/.config/tea/config.yml)")
        if self.args.pypi and not os.environ.get("UV_PUBLISH_TOKEN"):
            sys.exit("release.py: --pypi needs a PyPI API token in $UV_PUBLISH_TOKEN")
        # Todo se firma: sin la clave no hay versión
        key = signing_key()
        have = subprocess.run(["gpg", "--batch", "--list-secret-keys", key], capture_output=True).returncode
        if not key or have != 0:
            sys.exit(f"release.py: the signing key {key or '(none pinned)'} is not in this machine's gpg keyring")
        if not (ROOT / PUBLIC_KEY).is_file():
            sys.exit(f"release.py: there is no {PUBLIC_KEY}, the public key published with the release")
        if init_version() != VERSION:
            sys.exit(f"release.py: pyproject.toml says {VERSION}, __init__.py says {init_version()}")
        branch = self.read("git", "rev-parse", "--abbrev-ref", "HEAD")
        if branch != BRANCH:
            sys.exit(f"release.py: on branch {branch}, not {BRANCH}")
        if self.read("git", "status", "--porcelain"):
            if not self.args.dry_run:
                sys.exit("release.py: there are changes not committed (see git status)")
            print("release.py: (dry run) there are changes not committed", file=sys.stderr)

    def repos(self) -> dict[str, str]:
        """{forge: owner/name}, from the push addresses of origin."""
        urls = self.read("git", "remote", "get-url", "--push", "--all", "origin", check=False).split()
        found = {}
        for url in urls:
            m = re.search(r"(github\.com|codeberg\.org)[:/]+([^/]+/[^/]+?)(?:\.git)?/?$", url)
            if m:
                found["github" if "github" in m[1] else "codeberg"] = m[2]
        for forge in self.forges:
            if forge not in found:
                sys.exit(f"release.py: origin does not push to {forge} (git remote -v)")
        return found

    def tests(self):
        if not self.args.no_tests:
            self.plan("Run the tests (each file in a process of its own, all at once)", "uv", "run", "python",
                      "tools/test.py")

    def build(self):
        if self.args.no_build:
            for f in self.files:
                if not (ROOT / f).is_file():
                    sys.exit(f"release.py: there is no {f} (leave out --no-build to make it)")
            return
        (ROOT / OUT).mkdir(parents=True, exist_ok=True)
        self.plan("Make the wheel and the source package", "uv", "build", "--out-dir", OUT)
        self.plan("Make the ZIP of the source", "git", "archive", "--format=zip", f"--prefix={NAME}-{VERSION}/",
                  "--output", ZIP, "HEAD")
        for manual, lang in zip(MANUALS, ("en", "es")):
            self.plan(f"Copy the manual ({lang})", "cp", "-p", f"docs/MANUAL_{lang}.pdf", manual)
        if APPIMAGE in self.files:
            self.plan("Make the AppImage (with a Python of its own)", "uv", "run", "python",
                      "tools/bundle-appimage.py", "--output", OUT)
        if self.args.rpm:
            self.plan("Make the signed RPM", "packaging/build-rpm.sh", "--sign")

    def sign(self):
        signed = [f for f in self.files if f != PUBLIC_KEY]
        self.plan("Sign the files, and check each signature with the published key", sys.executable,
                  "tools/sign_release.py", "--key", signing_key(), "--public", PUBLIC_KEY, "--sums", SUMS, *signed)
        self.files = signed + [f"{f}.asc" for f in signed] + [SUMS, f"{SUMS}.asc", PUBLIC_KEY]

    def tag(self):
        head = self.read("git", "rev-parse", "HEAD")
        tagged = self.read("git", "rev-parse", "--verify", "--quiet", f"refs/tags/{TAG}^{{commit}}", check=False)
        if tagged and tagged != head and not self.args.redo:
            sys.exit(f"release.py: {TAG} is already the tag of {tagged[:7]}, not of HEAD ({head[:7]}); --redo "
                     "moves it")
        if tagged != head:
            self.plan("Tag HEAD, signed", "git", "tag", "--force", "--sign", "--local-user", signing_key(), TAG,
                      "--message", TITLE)
            self.plan("Check the signature of the tag", "git", "tag", "--verify", TAG)
        self.plan(f"Push {BRANCH} (to GitHub and Codeberg)", "git", "push", "origin", BRANCH)
        force = ["--force"] if self.args.redo else []
        self.plan("Push the tag", "git", "push", *force, "origin", f"refs/tags/{TAG}")

    def notes(self) -> str:
        if self.args.notes_file:
            return Path(self.args.notes_file).read_text(encoding="utf-8")
        return self.args.notes or ""

    def github(self, repo: str):
        exists = subprocess.run(["gh", "release", "view", TAG, "--repo", repo], cwd=ROOT,
                                capture_output=True).returncode == 0
        if exists:
            self.plan("GitHub: attach the files (replacing those there)", "gh", "release", "upload", TAG,
                      *self.files, "--clobber", "--repo", repo)
        else:
            notes = ["--notes", self.notes()] if self.notes() else ["--generate-notes"]
            self.plan("GitHub: make the release", "gh", "release", "create", TAG, *self.files, "--title", TITLE,
                      "--verify-tag", *notes, "--repo", repo)

    def codeberg(self, repo: str):
        self.plan("Codeberg: make the release (or complete it) and attach the files, by its API", sys.executable,
                  "tools/release.py", "--codeberg-publish", repo, "--notes", self.notes(), *self.files)

    def installers(self):
        """--installers: those of Windows and macOS, from the release on GitHub (made by installers.yml) to the
        one on Codeberg, each signed here, with the signatures attached to both."""
        self.forges = ["github", "codeberg"]
        for tool in ("gh", "gpg"):
            if not shutil.which(tool):
                sys.exit(f"release.py: {tool} is not installed")
        if not codeberg_token():
            sys.exit("release.py: no Codeberg token ($CODEBERG_TOKEN, or the login codeberg of "
                     "~/.config/tea/config.yml)")
        key = signing_key()
        if not key or subprocess.run(["gpg", "--batch", "--list-secret-keys", key],
                                     capture_output=True).returncode != 0:
            sys.exit(f"release.py: the signing key {key or '(none pinned)'} is not in this machine's gpg keyring")
        if not (ROOT / PUBLIC_KEY).is_file():
            sys.exit(f"release.py: there is no {PUBLIC_KEY}, the public key published with the release")
        repos = self.repos()
        # Deben estar ya en la versión de GitHub: installers.yml los sube al terminar
        names = [Path(f).name for f in CI_INSTALLERS]
        on_github = self.read("gh", "release", "view", TAG, "--repo", repos["github"], "--json", "assets",
                              "--jq", ".assets[].name", check=False).split("\n")
        missing = [n for n in names if n not in on_github]
        if missing:
            # (installers.yml ya no arranca con la etiqueta: se arranca aquí, sobre ella, y se espera; si algo
            # faltara después, la descarga de abajo falla y lo dice)
            self.plan(f"Start installers.yml on GitHub for {TAG} (the release lacks {', '.join(missing)})",
                      "gh", "workflow", "run", "installers.yml", "--ref", TAG, "--repo", repos["github"])
            self.plan("Wait for it to finish (half an hour or so; it attaches the installers to the release)",
                      "bash", "-c", WAIT_INSTALLERS, "wait", TAG, repos["github"])
        patterns = [a for n in names for a in ("--pattern", n)]
        self.plan("Download the installers from GitHub", "gh", "release", "download", TAG, *patterns, "--dir",
                  CI_OUT, "--clobber", "--repo", repos["github"])
        # Se firman aquí, como los demás archivos de la versión, con sus propias sumas
        self.plan("Sign the installers, and check each signature with the published key", sys.executable,
                  "tools/sign_release.py", "--key", key, "--public", PUBLIC_KEY, "--sums", CI_SUMS, *CI_INSTALLERS)
        signatures = [f"{f}.asc" for f in CI_INSTALLERS] + [CI_SUMS, f"{CI_SUMS}.asc"]
        self.plan("GitHub: attach their signatures to the release", "gh", "release", "upload", TAG, *signatures,
                  "--clobber", "--repo", repos["github"])
        self.files = CI_INSTALLERS + signatures
        self.codeberg(repos["codeberg"])
        # (both forges have them now, signed: no copy is kept here)
        self.plan("Delete the installers from build/ (the forges have them)", "rm", "-rf", CI_OUT)
        self.run_plan()

    def __call__(self):
        a = self.args
        if a.installers:
            return self.installers()
        self.forges = [a.only] if a.only else ["github", "codeberg"]
        a.rpm = not a.no_rpm
        self.files = ([WHEEL, SDIST, ZIP] + ([] if a.no_appimage else [APPIMAGE]) + ([rpm()] if a.rpm else [])
                      + MANUALS + [PUBLIC_KEY])
        self.check()
        repos = self.repos()
        self.tests()
        self.build()
        self.sign()
        self.tag()
        self.plan("Zenodo: collect the deposit in build/zenodo/", sys.executable, "tools/zenodo.py", "collect",
                  "--tag", TAG)
        for forge in self.forges:
            getattr(self, forge)(repos[forge])
        if a.rpm and not a.no_copr:
            self.plan(f"Copr: build the RPM (project {COPR_PROJECT})", "copr-cli", "build", COPR_PROJECT, srpm())
        if a.pypi:
            self.plan("PyPI: upload the wheel and the source package", "uv", "publish", "--check-url",
                      "https://pypi.org/simple/", WHEEL, SDIST)
        if not a.no_zenodo:
            if not zenodo_token() and not a.dry_run:
                sys.exit("release.py: the upload to Zenodo needs a token (tools/zenodo.py check-token); "
                         "--no-zenodo leaves it out")
            publish = [] if a.zenodo_draft else ["--publish"]
            self.plan("Zenodo: upload the deposit", sys.executable, "tools/zenodo.py", "upload", *publish)
        self.plan("Keep the source package and the ZIP in dist/, in place of older ones", sys.executable,
                  "tools/release.py", "--keep-in-dist")
        self.plan("Delete what was published from build/ (the RPM stays in build/rpm/)", "rm", "-rf", OUT,
                  "build/zenodo")
        self.run_plan()


def keep_in_dist(root: Path = ROOT) -> int:
    """Copies the source package and the ZIP of build/release/ to dist/, deleting their older versions there."""
    dist = root / "dist"
    dist.mkdir(exist_ok=True)
    for made, pattern in KEPT:
        source = root / made
        if not source.is_file():
            print(f"release.py: there is no {made}", file=sys.stderr)
            return 1
        for old in dist.glob(pattern):
            if old.name != source.name:
                old.unlink()
        shutil.copy2(source, dist / source.name)
        print(f"Kept {source.name} in dist/")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tools/release.py",
                                     description=f"Publish {TAG} on GitHub and Codeberg (wheel, source package, "
                                                 "ZIP, AppImage and RPM, all signed), on Copr, PyPI and Zenodo.")
    notes = parser.add_mutually_exclusive_group()
    notes.add_argument("--notes", metavar="TEXT", help="the notes of a new release")
    notes.add_argument("--notes-file", metavar="FILE", help="the notes of a new release, from FILE")
    parser.add_argument("--no-rpm", action="store_true", help="without the RPM (nor its Copr build)")
    parser.add_argument("--no-copr", action="store_true", help="don't send the RPM to Copr")
    parser.add_argument("--pypi", action="store_true", help="also upload to PyPI ($UV_PUBLISH_TOKEN)")
    parser.add_argument("--no-build", action="store_true", help="use the files already in build/")
    parser.add_argument("--no-appimage", action="store_true", help="without the AppImage")
    parser.add_argument("--installers", action="store_true",
                        help="only the installers for Windows and macOS: made on GitHub by installers.yml (started here "
                             "on the tag if the release lacks them), signed here, "
                             "attach their signatures there and copy all to the release on Codeberg")
    parser.add_argument("--no-tests", action="store_true", help="don't run the tests first")
    parser.add_argument("--redo", action="store_true", help=f"move {TAG} to HEAD and replace the files")
    parser.add_argument("--only", choices=("github", "codeberg"), help="publish on one forge only")
    parser.add_argument("--no-zenodo", action="store_true", help="don't upload the deposit to Zenodo")
    parser.add_argument("--zenodo-draft", action="store_true", help="leave it on Zenodo as a draft")
    parser.add_argument("--keep-in-dist", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--codeberg-publish", metavar="REPO", help=argparse.SUPPRESS)
    parser.add_argument("files", nargs="*", help=argparse.SUPPRESS)
    parser.add_argument("-n", "--dry-run", action="store_true", help="only show the commands")
    parser.add_argument("-y", "--yes", action="store_true", help="don't ask before running them")
    args = parser.parse_args(argv)
    if args.notes_file:
        args.notes_file = str(Path(args.notes_file).resolve())
    if args.keep_in_dist:
        sys.exit(keep_in_dist())
    if args.codeberg_publish:
        sys.exit(codeberg_publish(args.codeberg_publish, args.files, args.notes or ""))
    Release(args)()


if __name__ == "__main__":
    main()

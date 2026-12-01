# Releasing py-svg2tikz

1. Set the new version in `pyproject.toml` and `src/py_svg2tikz/__init__.py`,
   then in the spec, with a changelog entry, and remake the man page:

   ```bash
   rpmdev-bumpspec -n 0.2.0 -c "What changed" \
       -u "Nicolas Vaughan <nicolasvaughan@proton.me>" packaging/py-svg2tikz.spec
   uv run python tools/manpage.py
   ```

   Then the version at the top of `docs/MANUAL_en.tex` and
   `docs/MANUAL_es.tex`, and remake their examples and the PDFs (pdfLaTeX,
   with latexmk and makeindex; `--pictures` redraws the SVGs with Inkscape):

   ```bash
   uv run python tools/manual_examples.py --pictures --build
   ```

   and the gallery of `examples/` (its TikZ files carry the version in
   their first line; `--pictures` redraws the pictures):

   ```bash
   uv run python tools/examples.py --pictures
   ```

   `tests/test_release.py` fails while the versions differ, or the man page
   or the manuals' examples or the gallery are out of date.

2. Commit, then publish:

   ```bash
   uv run python tools/release.py --notes-file NOTES.md --pypi
   ```

   This runs the tests (each file in a process of its own, all at once);
   makes in `build/release/` the wheel, the source package and the ZIP of
   the source, and in `build/rpm/` the signed RPM; publishes the two
   manuals (`docs/MANUAL_en.pdf`, `docs/MANUAL_es.pdf`) with them; signs every file
   (`FILE.asc`), with `SHA256SUMS` and its signature, and checks each
   signature with only the published public key (`tools/sign_release.py`);
   tags `vVERSION`, signed, and checks the tag; pushes `main` and the tag
   to `origin`, which pushes to GitHub and Codeberg; makes the release on
   GitHub (gh) and on Codeberg (through its API,
   `https://codeberg.org/api/v1`, with the token of the login `codeberg`
   in `~/.config/tea/config.yml` or `$CODEBERG_TOKEN`; never with tea);
   sends the signed source RPM to Copr; with `--pypi`, uploads to PyPI
   (`$UV_PUBLISH_TOKEN`); and uploads the deposit to Zenodo. `--dry-run`
   only shows the commands. At the end `dist/` keeps only the RPM, the
   source package and the ZIP, the newest of each.

   The AppImage is made too (`tools/bundle-appimage.py`, into
   `build/release/`), signed and published with the rest; `--no-appimage`
   leaves it out. It carries a Python of its own (from python-appimage),
   with PySide6 and fontTools in the versions of `uv.lock`, and opens the
   window when it gets no arguments or a single `.svg`/`.svgz`; with
   anything else it is the command line.

3. The installers for Windows and macOS are no longer made for each
   release, only when wanted. They are made by GitHub
   (`.github/workflows/installers.yml`, with `tools/bundle-installer.py`,
   which the tag no longer starts): an Inno Setup installer for Windows
   x64 and a `.dmg` for macOS on Apple Silicon and on Intel (macOS 14 or
   later). Each is installed, tried and removed there, and then added to
   the release. The command below starts the workflow on the tag when the
   release lacks them, waits for it, then signs them and copies them to
   Codeberg:

   ```bash
   uv run python tools/release.py --installers
   ```

   This downloads them into `build/installers/`, signs each one and
   `SHA256SUMS-installers`, checks every signature with only the
   published key, attaches the signatures to the GitHub release, attaches
   the installers and their signatures to the Codeberg release (by its
   API) and deletes `build/installers/`. The release is not finished until
   this is done.

## The remote

`origin` fetches from GitHub and pushes to both forges:

```bash
git remote add origin git@github.com:nivaca/py-svg2tikz.git
git remote set-url --add --push origin git@github.com:nivaca/py-svg2tikz.git
git remote set-url --add --push origin git@codeberg.org:nivaca/py-svg2tikz.git
```

## What the RPM build needs

```bash
sudo dnf install rpm-build rpm-sign rpmdevtools python3-devel pyproject-rpm-macros \
    python3-uv-build python3-pytest
```

`%check` runs the whole test suite with `tools/test.py`, in parallel.

## The signing key

The same key as the author's other projects,
`81870643CA221AF90C30554EBE6832CD35994948`, pinned in
`packaging/build-rpm.sh`; its public key is
`packaging/RPM-GPG-KEY-py-svg2tikz`, published with every release. It signs
the RPM, each file, `SHA256SUMS` and the tag. gpg must have the passphrase
cached when the release runs unattended.

## Copr

The project is https://copr.fedorainfracloud.org/coprs/nivaca/py-svg2tikz/
(make it once, for fedora-44, fedora-45 and rawhide on x86_64:
`copr-cli create py-svg2tikz --chroot fedora-44-x86_64 --chroot
fedora-45-x86_64 --chroot fedora-rawhide-x86_64`). Each build needs a
higher version-release than the last.

## Zenodo

As in the author's other projects: `tools/zenodo.py collect` gathers the
signed tree of the tag in `build/zenodo/`, and `tools/zenodo.py upload
--publish` sends it with the metadata of `.zenodo.json` (the token in the
desktop keyring, `secret-tool store --label="Zenodo token" service
zenodo`, or `$ZENODO_TOKEN`).

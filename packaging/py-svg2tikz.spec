# py-svg2tikz, which converts SVG drawings into TikZ code.
# Copyright (C) 2026 Nicolas Vaughan <nicolasvaughan@proton.me>
#
# This program is free software: you can redistribute it and/or modify it
# under the terms of the GNU General Public License as published by the
# Free Software Foundation, either version 3 of the License, or (at your
# option) any later version. This program is distributed WITHOUT ANY
# WARRANTY; see the LICENSE file, or <https://www.gnu.org/licenses/>.
#
# Build with packaging/build-rpm.sh, which makes the source tarball.

Name:           py-svg2tikz
Version:        0.5.4
Release:        1%{?dist}
Summary:        Convert SVG drawings into clean TikZ code for LaTeX

License:        GPL-3.0-or-later
URL:            https://github.com/nivaca/py-svg2tikz
Source0:        %{name}-%{version}.tar.gz

BuildArch:      noarch

BuildRequires:  python3-devel
BuildRequires:  desktop-file-utils
# For %%check: the whole test suite, the window drawn offscreen
BuildRequires:  python3-pytest
BuildRequires:  python3-pyside6

# Text as outlines (--text path) needs fontTools and fontconfig's fc-match
Recommends:     python3-fonttools
Recommends:     fontconfig
# The window (py-svg2tikz-gui): Fedora's PySide6, with QtPdf for the preview
Recommends:     python3-pyside6
# TikZ to SVG (py-tikz2svg): LaTeX and dvisvgm
Suggests:       texlive-dvisvgm
Requires:       hicolor-icon-theme

%description
py-svg2tikz converts SVG drawings into TikZ code for LaTeX. It recognises
shapes (rectangles, rounded rectangles, circles, ellipses, elliptical arcs),
turns repeated options into named TikZ styles, gives colours xcolor names,
sets text as TikZ nodes (or as outlines), turns gradients into PGF shadings,
markers into arrows.meta tips, clip paths into \clip scopes and repeated
<use> elements into pics. Paths can be simplified at four levels. It can
compile its result with LaTeX to check it.

py-svg2tikz-gui is its window, in English or Spanish: the settings, the SVG
and its TikZ drawn side by side, and the code to copy or save.

py-tikz2svg goes the other way: TikZ code made into SVG, compiled by LaTeX
with PGF's dvisvgm driver and written by dvisvgm.

%prep
%autosetup -n %{name}-%{version}

%generate_buildrequires
%pyproject_buildrequires

%build
%pyproject_wheel

%install
%pyproject_install
%pyproject_save_files -l py_svg2tikz
install -Dpm 0644 packaging/py-svg2tikz.1 %{buildroot}%{_mandir}/man1/py-svg2tikz.1
desktop-file-install --dir=%{buildroot}%{_datadir}/applications packaging/py-svg2tikz.desktop
install -Dpm 0644 src/py_svg2tikz/icons/py-svg2tikz.svg \
    %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/py-svg2tikz.svg

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/py-svg2tikz.desktop
%pyproject_check_import -e 'py_svg2tikz.gui*'
# The whole test suite on the installed package, each test file in a pytest
# of its own, as many at once as there are processors (tools/test.py)
export HOME="$PWD/check-home" QT_QPA_PLATFORM=offscreen
%{py3_test_envvars} %{python3} tools/test.py
%{py3_test_envvars} %{buildroot}%{_bindir}/py-svg2tikz --version | grep -q '%{version}'

%files -f %{pyproject_files}
%doc README.md README_es.md CHANGELOG.md CHANGELOG_es.md docs/DESCRIPTION.md docs/DESCRIPCIÓN_es.md
%doc docs/MANUAL_en.pdf docs/MANUAL_es.pdf
%{_bindir}/py-svg2tikz
%{_bindir}/py-svg2tikz-gui
%{_bindir}/py-tikz2svg
%{_datadir}/applications/py-svg2tikz.desktop
%{_datadir}/icons/hicolor/scalable/apps/py-svg2tikz.svg
%{_mandir}/man1/py-svg2tikz.1*

%changelog
* Fri Jan 01 2027 Nicolas Vaughan <nicolasvaughan@proton.me> - 0.5.4-1
- Documentation revised in English and Spanish

* Thu Dec 17 2026 Nicolas Vaughan <nicolasvaughan@proton.me> - 0.5.3-1
- Version 0.5.3: the AppImage carries the X11 libraries that Qt needs and
  many systems lack; the visual test compares with Inkscape again

* Wed Dec 02 2026 Nicolas Vaughan <nicolasvaughan@proton.me> - 0.5.2-1
- Spanish: línea de comandos, not línea de órdenes

* Tue Dec 01 2026 Nicolas Vaughan <nicolasvaughan@proton.me> - 0.5.1-1
- Version 0.5.1: one window for both directions, SVG to TikZ and TikZ to SVG,
  chosen in the toolbar; the installers for Windows and macOS made only when
  wanted

* Tue Dec 01 2026 Nicolas Vaughan <nicolasvaughan@proton.me> - 0.5.0-1
- Version 0.5.0: TikZ to SVG (py-tikz2svg), through LaTeX and dvisvgm, with
  presets and a window of its own; markers drawn exactly where a tip would only
  resemble them; gray and CMYK define every colour; collapsible groups of
  settings; the window keeps its drawings when rebuilt

* Tue Dec 01 2026 Nicolas Vaughan <nicolasvaughan@proton.me> - 0.4.1-1
- Version 0.4.1: outside programs (LuaLaTeX, Inkscape...) are found where a
  terminal finds them, also when the window is opened from the desktop's menu;
  Settings > Programs shows where each one is and lets another be chosen

* Tue Dec 01 2026 Nicolas Vaughan <nicolasvaughan@proton.me> - 0.4.0-1
- Version 0.4.0: patterns, masks, markers along paths, text on paths, flowed
  text, shadows and blurs are converted; Inkscape layers as Beamer overlays;
  perspective, wave and bulge; the window zooms, picks an element with a click,
  edits the code and converts folders; visual checks in the tests; an AppImage
  and installers for Windows and macOS

* Tue Dec 01 2026 Nicolas Vaughan <nicolasvaughan@proton.me> - 0.3.0-1
- Version 0.3.0: --simplify rebuilt (curves fitted to smooth stretches, corners
  kept, commands merged, specks removed); a gallery of hard examples; holes by
  direction kept, even-odd for self-crossing paths, Greek letters as LaTeX
  commands

* Mon Nov 30 2026 Nicolas Vaughan <nicolasvaughan@proton.me> - 0.2.0-1
- Version 0.2.0: a window (py-svg2tikz-gui), with the settings, the SVG and its
  TikZ drawn side by side, and the code; colour models, filters, adjustments and
  replacements; mirror, rotation, skews, stretches and SVG transforms of the
  whole drawing; presets and --reset-defaults; the picture cropped to what is
  drawn by default (--keep-canvas keeps the SVG's canvas); gradients of varying
  opacity as PGF fadings

* Mon Nov 30 2026 Nicolas Vaughan <nicolasvaughan@proton.me> - 0.1.0-2
- The test of the signing skips itself where gpg can't make keys (as on Copr);
  the program is the same as 0.1.0-1

* Mon Nov 30 2026 Nicolas Vaughan <nicolasvaughan@proton.me> - 0.1.0-1
- First version: shapes recognised, styles factored, text as nodes or
  outlines, gradients, markers, clips and pics; four levels of simplification;
  user manuals in English and Spanish

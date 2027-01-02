How py-svg2tikz was made
========================

py-svg2tikz is a command-line program that converts SVG drawings into TikZ
code for LaTeX, trying to write the code a person would write: rectangles,
circles, arcs, nodes and named styles, not only curves. Nicolas Vaughan
made it in November 2026. There was already a converter, svg2tikz, which
works as an extension of Inkscape; I wanted one that stood on its own,
with nothing but Python, and that understood the drawing a little more.
Here I explain how it was made, in twenty-four stages.

It is free software, under the GNU General Public License, version 3 or
later. It runs with Python's standard library only; fontTools (MIT) is
optional, for text drawn as outlines.

Nicolas Vaughan is Associate Professor of Literature at the School of Arts
and Humanities of the Universidad de los Andes, Bogotá, Colombia.

1. The plan
-----------

The first decisions were about the name and the libraries. "svg2tikz" was
taken on PyPI by the converter of xyz2tex, so the program is py-svg2tikz,
like my other programs. As for libraries, there are good ones for reading
SVG (lxml, svgelements, Inkscape's own inkex), but each of them is one more
thing to package for Fedora and to keep up to date, and the parts of SVG a
converter needs are not so many: the XML, the path data, the transforms, the
colours and a little CSS. I chose to write those parts with the standard
library, and to leave fontTools as the only optional dependency, for the one
task where it really cannot be avoided, reading the shapes of letters.

The program has three layers. `document.py` walks the SVG tree, resolves
each element's style and transform, and fills an intermediate model
(`model.py`) whose objects are already in TikZ's space: centimetres, with
the y axis going up. `tikz.py` writes that model as TikZ. Between them,
`shapes.py` recognises figures. The key choice was to apply every
transform to the coordinates, instead of copying SVG's transforms into
TikZ scopes: a scope with `cm={...}` for each group is faithful but
unreadable, and once everything is in one space, a rectangle can be seen
to be a rectangle, whatever groups it came through.

2. Geometry, and the arcs
-------------------------

Paths keep only three kinds of segment: lines, cubic Béziers and
elliptical arcs. Quadratic curves become cubics exactly. Arcs were the
delicate part. SVG gives an arc by its end points, radii and two flags;
the conversion to its centre follows the notes of the SVG specification
(appendix F.6), with the radii scaled up when they are too small. I keep
an arc as a centre and a 2×2 matrix N, so that the point at angle t is the
centre plus N·(cos t, sin t). Any affine transform keeps an arc exact in
this form: the matrix is simply multiplied. To write it, the matrix is
taken apart into the two axes of the ellipse and its rotation; if the axes
are horizontal and vertical, TikZ's `arc[start angle, end angle, x radius,
y radius]` draws it, else it becomes Béziers, one per quarter turn. Two
details took some care: the flip of the y axis turns the direction of
every arc, and when the ellipse is turned by 90 degrees its radii must be
swapped and its angles shifted. The tests check each case by comparing
points of the arc before and after.

3. Recognising shapes
---------------------

Before writing, each path is cleaned: segments of no length go, Béziers
whose control points lie on the chord become lines, and lines that go on
in the same direction are joined. Then each closed part is tried as a
figure. Four lines along the axes are a `rectangle`. Four equal quarter
circles at the corners, with lines on the edges, are a rectangle with
`rounded corners`. A closed run of arcs with the same centre and matrix,
turning once, is an ellipse; a closed run of Béziers is an ellipse if all
its points lie on the ellipse of its bounding box and it turns once around
the centre, which is how Inkscape's circles become `circle` again. A
rotated ellipse gets `rotate around` when it is the whole path. The
tolerance depends on the size of the path and on the number of decimals
written, so a difference that the output could not show anyway is not
counted as a difference.

4. Styles, colours and text
---------------------------

Styles come from presentation attributes, the `style` attribute and
`<style>` sheets. I wrote a small CSS reader for what SVG files really use:
type, class and id selectors, descendant and child combinators, specificity
and `!important`; @-rules are skipped, and selectors it does not understand
are reported. Inheritance follows SVG's list of inherited properties.

The writer works in two passes. First each object becomes a command with
its options, and only the options that differ from TikZ's defaults are
kept. Then the whole drawing is looked at: the most frequent line width,
cap, join and font go once to the `tikzpicture`, and option lists used
three times or more become named styles, named after their CSS class when
they share one. At first the boxes of the test drawing did not become a
style, because their line widths differed; a second pass now factors the
colours and dashes alone, and leaves the rest in the command. Colours get
xcolor's names when they are its base colours; CSS colours keep their CSS
names, except those that xcolor already uses for another value (CSS
`green` is not xcolor's `green`), which get a prefix.

Text became nodes, placed on the baseline with the anchor of
`text-anchor`, rotated with its transform, and with the size and family
mapped to LaTeX. Each line of Inkscape's text, a `<tspan>` with its own
position, is a node of its own; changes of style inside a line are
written with `\bfseries`, `\itshape`, `\textcolor` and
`\textsuperscript`. LaTeX's special characters are escaped, but `$...$`
is kept as mathematics, since people who draw for LaTeX write it so.
With `--text path`, fontTools draws the letters as outlines, with the
font that fontconfig chooses.

5. Gradients, markers, clips and pics
-------------------------------------

Gradients become PGF shadings. PGF scales a shading so that its central
50bp square covers the bounding box of the path, then rotates it; so the
gradient's vector is taken into that normalised square, where its angle
and the place of each stop can be read exactly. For gradients given in
the units of the bounding box, which is the usual case, the result is
exact. Radial gradients are drawn centred on their shape.

Markers become arrows.meta tips. The kind of tip is guessed from the
shape (a triangle, a notched arrow, a chevron, a dot, a square, a bar), or
from the name of the marker when it is one of Inkscape's. The first
comparison with Inkscape showed two problems. A large tip on a curve
pointed the wrong way: TikZ shortens the path by the length of the tip,
and on a short curve that changes its direction; the `bending` library
fixed it. And in SVG a marker is placed on the end of the path and may
stand out of it, while a TikZ tip ends at the end of the path; the path is
now lengthened by what the marker stands out (`shorten >=-...`). The
same test, taken from svg2tikz, had markers that point inwards; the
direction of each marker is now read from its shape (the narrow end is
the point), and such tips get `reversed`.

Clip paths become scopes with `\clip`, and group opacity a `transparency
group`. Elements shown more than once by `<use>` become `pic`s: the
content is drawn once without its translation, and each use places it.

6. Simplifying
--------------

During the work I wanted an option to make the code shorter when exact
fidelity is not needed, so `--simplify` came, with four levels. Its
tolerance is a part of the drawing's diagonal. Within it, almost straight
curves become lines, polylines are reduced with Ramer–Douglas–Peucker, and
curves that go on smoothly are joined: the program fits one cubic, with
the same end points and end tangents, by least squares (Schneider's
method), and keeps it only if every point of the original curves is close
to it. It never joins curves across a corner. The higher levels also
write fewer decimals and drop specks smaller than the tolerance, and
shape recognition uses the same tolerance.

7. The earlier project
----------------------

Halfway through, I looked at svg2tikz, by Kjell Magne Fauske, Louis
Devillez and others (GPL 2 or later), to see what could be learnt from
it. Its code works through Inkscape's library, so it could not be reused
here, but its test drawings were very useful: they were copied into
`tests/data/svg2tikz/`, and every one of them is converted and compiled in
the tests. Some of its ideas were also taken: the text mode set by an
attribute of the element, the copy to the clipboard, superscripts as text
or as mathematics, output of the drawing commands only, and the names of
Inkscape's markers. `docs/THIRD-PARTY.md` says exactly what came from
there.

8. Precision, flexibility and speed
-----------------------------------

With the first version working, I went over the program again for three
things. To measure speed I took the largest SVGs on my machine (the
biggest, 700 KB with 12,600 paths), two thousand icons of the desktop's
themes, and a file made to be hard: 15,000 paths with a style sheet of
400 classes, as some drawing programs export. On that last one, 6.4 of 14
seconds of the profile went to CSS: every element was compared with every
rule. The rules are now filed by the last part of their selector (its id,
its first class or its tag), and each element tries only those that can
apply to it. The finding of repeated styles also became a single pass,
the path data without arcs is now read with one regular expression, and
the size of the canvas is read once. The hard file now takes 1.6 seconds
instead of 3.6, and the outputs of the other files were compared line by
line with those of before: they were the same.

Precision came next. The bounding boxes were measured on sampled points,
which always fall a little short of a curve's extremes; they are now exact
(where the derivative of a curve is zero, and the extreme angles of an arc).
That matters for the radii of recognised ellipses, for cropping and for
gradients. Gradients that the box of their shape cannot hold, a radial one
off the centre or one in user units at an angle on a wide box, were drawn
approximately, with a warning; now the shape clips a rectangle with the
gradient's own proportions, which is shaded instead, and the comparison with
Inkscape showed every case right. The number of decimals became automatic by
default, from the size of the drawing (the rounding within 1/2000 of it),
and the angles of arcs get as many decimals as their radius needs, so that
the end of an arc does not move.

The flexibility came from use. Converting the icons with `-d` gave only
782 files from 2,000: icons of the same name in folders of each size
overwrote each other. Those names now take the folders they come from.
Several files are now converted in parallel (`-j`), a configuration file
keeps the options used every time, `--picture-options` adds options to the
picture, and, for use from Python, `Options` checks its values and
`convert_file()` converts a file in one call.

9. The manuals
--------------

The user manuals, in English and in Spanish, follow the template of my other
manuals, for pdfLaTeX, with its preamble in `docs/mypreamble.tex`, shared by
both. Since a manual of this program is itself LaTeX, its examples could be
real: `tools/manual_examples.py` converts each SVG of `docs/manual/` and
writes its TikZ, which the manual prints as code and draws with `\input`,
beside the picture of the same SVG drawn by Inkscape. The table of the
levels of simplification is made the same way. A test checks that the
examples are those the program gives now, so the manual cannot fall behind
the program. Writing the examples found two small things: a CSS class named
`node` cannot name a TikZ style (it is one of TikZ's own keys), and
`draw=black` was written in `\filldraw` where black is already TikZ's
colour.

10. The drawing, not the canvas
-------------------------------

The first release went out on the day the program was finished, and two
things came back from using it. An SVG's canvas is often much larger than
its drawing, and a picture that kept the canvas came into the document
with margins of white space; so the picture is now cropped to what is
drawn, with (0,0) at its lower left corner, and `--keep-canvas` keeps the
canvas for those who want it, as Inkscape shows it. The other was a
warning: gradients whose stops differ in opacity were drawn opaque. PGF
has fadings, grey pictures that set the opacity of what is drawn, and it
fits them to a path just as it fits a shading; so the opacities of the
stops became a grey shading, with the same positions and angle as the
colours, made into a fading. Drawn over black lines, every case matched
Inkscape, the clipped ones too.

The release itself taught one more thing. Copr's builders have gpg but
cannot make keys, and the test of the release signing, which makes a key of
its own, stopped the build there; the test now skips itself where that
happens, and the package was built again as 0.1.0-2.

11. A window
------------

The last stage was a window, `py-svg2tikz-gui`, made with PySide6, which
stays optional: the command line still needs nothing but Python. I wanted it
simple, a place to try the settings on a drawing and see what they do. Its
settings are the options of the command line, and it does not interpret them
by itself: it writes the arguments that the values stand for and reads them
with the command line's own parser, so the window and the command cannot
understand an option in two ways. Its defaults are kept in the same
configuration file, with a `[gui]` table for what belongs only to the window
(the language, the LaTeX engine, the recent files), which the command line
now skips.

The window shows the SVG and its TikZ side by side, the second drawn by
LaTeX. The first picture of the window showed a problem with the other
side: Qt draws SVG Tiny, without clipping paths and with few markers, so
the SVG looked worse than its TikZ. The SVG is now drawn by rsvg-convert
or Inkscape, whichever is there, with Qt's drawing only as a quick first
look and the last resort, and the title says which drew it. Conversions
and compilations run in threads, each request numbered, and an answer that
comes after a newer request is dropped. The tests found the next problem:
a conversion could wait behind two compilations in the same pool of
threads, so conversions now have a thread of their own. The SVG is
watched, and read again when another program saves it, so a drawing can
be changed in Inkscape and its TikZ watched in the window.

The texts of the window are in English, and in Spanish through
`locale/es.xml`, with the module of py-redact that does the same there; a
test reads the code with Python's parser, collects every text given to
`tr()`, and fails if one is missing in the Spanish file or if the file has
one too many. As this version brought a window, it became 0.2.0 rather
than 0.1.1, which had not been released.

12. Colours and transformations
-------------------------------

Then I wanted more control over the result: its colours and its shape. Every
colour of the drawing (fills, strokes, gradient stops, text and arrow tips)
now passes through one transformation on its way out: colours replaced
first, then hue, saturation, brightness and contrast, then a filter
(greyscale, sepia, invert, monochrome). It had to come before the writer
decides anything from a colour: black is TikZ's default and is left out of a
`\draw`, but after `invert` black is white and must be written. The colours
can also be written in another model, `rgb`, `RGB`, `cmyk` or `gray` besides
`HTML`, for `\definecolor`, for the colours written inline (with xcolor's
colour expressions, which I compiled first to see that they give the colours
they should) and for the shadings, which PGF makes in CMYK and in grey too.

The transformations of the whole drawing (mirror, rotation, skews, stretches
and any SVG transform list) are one more matrix at the root, in the SVG's
pixels and around the centre of its canvas, so they reach every coordinate
before shapes are recognised: a turned circle is still a `circle`, and a
stretched one an `ellipse`. The first picture of a drawing mirrored and
turned showed its text upside down: its angle was taken from the mirrored
baseline, which runs backwards. TikZ cannot mirror letters, so mirrored text
is now set to read forward, along the turned baseline, with the ends of its
anchor swapped. The same picture showed a needless warning: a round radial
gradient was said to be turned, although a turned circle is the same circle.
Distortions that are not affine (perspective, waves) were left out on
purpose: they would turn every shape into Bézier curves, against what the
program is for.

13. Presets, and going back
---------------------------

With so many options, I wanted to keep sets of them under a name, and to go
back to the usual values at once. A preset is a file of the same kind as the
configuration file, in a folder beside it; it is read by the same code, with
the same checks, so a key that is not an option, or a value it cannot take,
is refused with its name. The one decision was how a preset meets the saved
defaults. Mixing them would make the result depend on what happened to be
saved, so a preset takes their place: options it does not name keep their
usual values, several presets go on top of each other in order, and the
command line goes above them all. The window behaves the same way, so a
preset gives the same result in both. `--save-preset` keeps what differs
from the usual values, but not where the output goes or how the program runs
(`--jobs`, `--check`), which belong to one use and not to a way of
converting. Five presets come with the program and cannot be deleted. Going
back has two meanings, and both are there: the window's **Back to the usual
values** resets its settings and leaves the file alone, and
`--reset-defaults` (or **Forget my saved defaults**) empties the file of its
options, keeping the window's own table.

14. A gallery of hard drawings
------------------------------

I wanted examples that show what the program can do, and that are hard
enough to find what it cannot. `tools/make_examples.py` makes fourteen of
them in `examples/`: arcs with every combination of flags, Bézier art with
packed path data, a flowchart and a chart styled by CSS, transparency and
clipping, symbols used many times, typography with mathematics and Greek,
nested transforms and nested `<svg>`, compound paths, generative drawings (a
spirograph of 2000 points, a fractal tree of a thousand lines, a Koch
snowflake), a traced drawing with noise and dust, an Inkscape document and a
drawing program's export. `tools/examples.py` writes the TikZ of each, draws
each beside its SVG, and makes a gallery page in English and Spanish; the
tests convert and compile them all.

Drawing them side by side found four faults. A ring whose hole comes from
the direction of its parts (the nonzero rule) lost the hole: recognised as
`circle`s, both parts ran the same way. A small LaTeX test settled which way
TikZ's primitives run (`circle` counter-clockwise, `rectangle` from lower
left to upper right clockwise), and where the direction matters a rectangle
is now written with its corners in the right order and a circle that runs
the other way stays as arcs. A star drawn in one stroke with the even-odd
rule was filled solid: the rule was written only for paths of several parts,
and now also for one that crosses itself. Greek letters vanished, since
LaTeX's usual fonts do not have them (and pdfLaTeX stops at them); they and
a few symbols are now written as LaTeX commands, and `--unicode keep` leaves
them. The fourth was an old one, found under the new simplification: the
cleaning before shape recognition joined collinear lines checking only the
last point it joined, so with a larger tolerance a gentle curve could become
a straight line, step by step. It now checks every point the joined line
replaces.

15. Simplifying again
---------------------

`--simplify` was useful, but its higher levels gave polylines: a noisy
curve came out as a jagged line, shorter but uglier. I rebuilt it around
curve fitting. The smooth stretches of a path, between its corners, are
fitted with Bézier curves by Schneider's method; the polylines that are
not smooth are reduced with Ramer–Douglas–Peucker; and for each stretch
the cheapest form within the tolerance is kept, unless its curves sum it
up, in which case it stays smooth.

The hard part was telling corners. Measured to the next point, noise looks
like corners; measured far away, the crest of a wave does. The rule that
worked is that a corner turns as much seen from near as from a little
farther, while noise turns only near, and a smooth curve turns more the
farther one looks. A first version also looked only along the next
segment, so with short noisy segments the noise decided after all; it now
looks across the following segments. Each step was checked by drawing the
result at each level beside the original, and by measuring how far each
shape moved, and these measures found the rest: straightening lines near
an axis, done before the reduction, added small moves up along an edge and
flattened the spikes of a star; Ramer–Douglas–Peucker, on a closed shape
whose ends meet, measured from a chord of no length and dropped whole
spikes; and a pass that removed vertices lying almost on a line checked
each removal only against its new neighbours, the same fault as the old
cleaning. Each now checks every original point it affects. Corners of
polygons are put where the lines that best fit their sides cross, so a
traced square is a `rectangle` again, and a fitted curve that is nearly
straight is a line.

Consecutive commands that draw alike are now merged into one (never with
transparency or arrows, and fills only if they do not touch), exact repeats
are dropped, and specks are removed, with `--despeckle` to choose their
size; `--simplify-tolerance`, `--corner-angle`, `--no-fit-curves` and
`--no-merge-paths` adjust the rest, and the program says what it did. The
first merging re-wrapped the growing path at each step, which took a heavy
file from three seconds to twenty-four; it now wraps once, and keeps each
merged command under twenty thousand characters, so that TeX's memory holds
it.

16. Checking by sight, by machine
--------------------------------

Every bug of the last two stages had been found by looking: a drawing
beside its TikZ, and something missing or solid that should not be. I
wanted the tests to look too. `tools/visual.py` draws each SVG with
Inkscape (or rsvg-convert) and its TikZ with LuaLaTeX, both at the same
size and framing, and measures how much the two pictures differ. Text is
taken out of both first, because LaTeX's letters are not the SVG's, and
that is not an error; both pictures are blurred a little, since each
program smooths edges its own way. The value of each drawing is kept in
`tests/data/visual-baseline.toml`, and a test fails when one grows by more
than two fifths plus a small constant. Before trusting the margin I
measured version 0.2.0 on the same drawings: each bug fixed in 0.3.0 gave
a value above it.

It failed at once in a way I had not foreseen. The test runner gives each
test a home folder of its own, and the `inkscape` on my path is a small
script that looks for the AppImage in the home folder; so the script now
finds the AppImage through the account's real home. Drawing with Inkscape
is the slow part, so its pictures are kept in a cache, keyed by the SVG.

17. What was left out
---------------------

The warnings of the gallery were a list of what the program could not
do, and I took them one by one.

Pattern fills became patterns of `patterns.meta`. The pattern's content is
read by the same reader as the rest of the drawing, so a tile can hold
anything a drawing holds; the tile is written in the scale of the output,
and the pattern's transform and its starting point go to the tile's
transformation. The colours had to be defined before the patterns, since
a pattern's code uses them; and when the picture is cropped, the start of
the tiles must move with it, or the tiles shift.

Masks became fadings: the mask's content drawn in grey, the grey of each
colour's luminance, on black. Two things went wrong before it worked. A
scope fading did nothing when given to the scope itself; it must be set by a
path inside the scope. And the fading picture, declared before the
`tikzpicture` as shadings are, broke every document made with `standalone`
and its option `tikz`, which makes a page of every `tikzpicture`, the hidden
one of the fading included. It is now declared inside the picture, where
`standalone` does not look, and kept out of the picture's bounding box.

Markers in the middle of paths, and markers on closed paths, are now drawn
as shapes: the marker's content placed at each vertex and turned halfway
between the direction in and the direction out, as SVG says, with
`context-stroke` taking the colour of the line. Tips at the ends of open
paths stay arrow tips, which are shorter code and scale with the line.

Text on a path uses `decorations.text`. My first test of it never ended:
that library sets the letters one by one, and a LaTeX command among them
(`\&`, `\%`, an accent) sends it into a loop. Each command in braces
works, so the text is escaped letter by letter and every command is put
in braces. Inkscape's old flowed text (`flowRoot`) became a node as wide
as its frame, where LaTeX breaks the lines; its newer flowed text already
places each line, and needed nothing.

For shadows and blurs I first tried the library `shadows.blur`, but its
shadow is always black, and SVG's are of any colour. So the program draws
them itself: each shape as layers of growing outline, from wide and faint
to narrow and dense, in a transparency group. With the same opacity for
every layer the edge showed steps; each layer now has the opacity that
makes the stack follow the tail of a Gaussian, and the steps are gone.
It is an approximation, and the manual says so.

Then Beamer: with `--overlays`, each Inkscape layer goes in `\only<k->`,
from the bottom layer up, or in the slides a layer's name gives between
angle brackets; the picture keeps the box of all its layers, so it does not
jump from slide to slide.

18. The window, and distortions
-------------------------------

The previews of the window became views that zoom and move. A click on the
SVG now converts only the element there: the reader remembers, for each
thing it draws, the innermost element with an id that drew it, and `pick.py`
finds the topmost shape under the pointer with the program's own geometry,
inside its fill or near its stroke. The element chosen is a setting like the
others, so the command line's `--id` does the work, but it is never saved
with the defaults. The code can be edited, with the preview following the
edits, and a whole folder can be converted at once. The first test of the
folder never ended either: the message at its end waited for a click on a
screen that the tests do not have.

Last came the distortions that are not affine: perspective, a wave and a
bulge. An affine transform takes Béziers to Béziers; these do not, so each
segment is cut into short pieces whose ends go through the distortion and
whose control points go through its derivative, which keeps the tangents.
Perspective is a homography and keeps lines straight, so lines stay lines.
My first bulge, a power of the distance to the centre, had an infinite
derivative at the centre, and the grid near it folded; the one used now
magnifies the centre by a finite amount, grows everywhere, and meets the
untouched outside with the same slope.

19. An AppImage and installers
------------------------------

Until now the program reached Fedora through Copr and everyone else through
Python. I took the AppImage maker of py-redact and the installers of
py-slowdown, and fitted them to this program. The AppImage carries a Python
of its own with the program, PySide6 and fontTools in the versions of
`uv.lock`, without the parts of Qt the window does not use; with no
arguments, or one SVG, it opens the window, and with others it is the
command line, so one file serves both. Before it is published, the release
script runs it with an empty home folder, as a user with nothing installed
would.

The installers for Windows (made with Inno Setup) and macOS (a disk image
with the application) can only be built on those systems, so GitHub built
them after each tag. Each was installed there, asked for its version, made
to convert a drawing, and removed; then `tools/release.py --installers`
downloaded them, signed them with my key, checked the signatures with only
the published key, and added them to both releases. They are not signed by
Microsoft or Apple, which needs certificates I do not have. This changed
twice afterwards (stage 22).

20. Finding LaTeX
-----------------

Opened from the desktop's menu, the window said that LuaLaTeX was not
installed, though it was. A program started that way gets the PATH of the
session, not the one a terminal has, which the shell's configuration
makes; and TeX Live, installed in `/opt/texlive`, is added to it there. I
had met the same problem in py-pdftools, and took its solution: at the
start the usual folders of TeX Live are added at once, with those found
the last time, and each shell installed (fish, zsh, bash) is asked for its
PATH in another thread, which is kept for the next start. A page of
settings shows where each outside program was found and lets another be
chosen; the paths go to a table of the configuration file, which the
command line reads too. The first test of that page failed one time in
five, with every test passed: the dialog was destroyed after the
application, when Python ended, and Qt fell; it is now deleted in the test.

21. The other way
-----------------

Trying the window, I found several things to mend. The arrow of the
showcase, an Inkscape dart, came out as a `Latex` tip, which it only
resembles; now a tip is used only where it has the marker's very shape, and
every other marker is drawn exactly. The grey colour model left blue and
purple behind, because xcolor's base colours were written by name and never
passed through the model. Narrowing the settings panel hid its buttons, a
new preset left the SVG's drawing empty, and the groups of settings now open
and close. Opening them left gaps, but only sometimes, and never in the
tests: they ran with PySide6 from PyPI, while the program I use runs with
Fedora's, on a real screen. With that, the gaps came at once. The rows that
moved their labels above their fields when the panel was narrow made each
group's height depend on its width, and the scroll area measured the panel
at another width than the one it had.

Then the converse: TikZ to SVG. A parser of TikZ would have understood a
part of it, since TikZ is a language, with macros and loops and computed
coordinates. So TeX itself runs the code, with PGF's driver for dvisvgm,
and dvisvgm writes the SVG; my part is the document around the code (the
libraries and packages it names, also in the comment py-svg2tikz writes),
the options, their presets, and a window where the code is edited beside
its SVG. A drawing converted to TikZ and back comes out as it was.

22. One window
--------------

TikZ to SVG first had a window of its own, which the main one opened. Two
windows for one program were one too many: now the direction is chosen at
the left end of the toolbar, and the same window changes its layout. The
TikZ side became a panel, kept in a stack with the other; when the window
is rebuilt (another language), the panel is made again with the code it
had. The installers for Windows and macOS, too, were no longer made with
every release, only when I wanted them.

The same day I went further: they are not published at all. The releases
have the wheel, the source, the ZIP, the RPM, the AppImage and the
manuals, and no installer for Windows or macOS. Whoever wants one builds
it on that system from the source, with `tools/bundle-installer.py`, as
the README explains; it needs Python 3.14, uv and, on Windows, Inno Setup,
and the installer made so carries no signature of mine. The option
`--installers` of the release script went away, and with it the job of the
workflow that added them to a release; the workflow stays, run by hand on
a branch, only to check that they still build.

23. “Línea de comandos”
-----------------------

In Spanish, the command line is now “línea de comandos” everywhere, in the
interface and in the documentation, never “línea de órdenes”.

24. The AppImage on a new Ubuntu
--------------------------------

In 0.5.3 the AppImage learnt to open its window on systems that lack some
small libraries of X11. Since 6.5, the plugin of Qt for X11 needs
`libxcb-cursor` and seven others, which many systems do not install; a new
Ubuntu 22.04 has none of them, and there the AppImage ended at once with "no
Qt platform plugin could be initialized". I found it when another of my
programs, py-words, failed the test of the catalogue of AppImages, and then
tried this one in the same container. The AppImage now carries those
libraries, from Debian 10 (built for glibc 2.28), each package pinned by its
SHA-256 sum and with its copyright notice, and a few lines at the end of the
`sitecustomize.py` of its Python load each one, before Qt starts, only when
the system lacks it. `libxkbcommon-x11` works only with the `libxkbcommon`
of its own version, so the two come together, or both from the system.

The visual test of stage 16 had begun to fail at the same time, with
three drawings much worse than their baseline. The code had not changed:
the drawing it compares with had. `tools/visual.py` took rsvg-convert
before Inkscape, and rsvg-convert was installed here only later; it
ignores the `width` and `height` of a `<symbol>`, so its circles in
`symbol_and_use.svg` came out five times too big. The baseline was
measured with Inkscape, and with Inkscape the three drawings give its very
numbers, so Inkscape is again the reference, and with only rsvg-convert
the comparison is skipped. The Zenodo deposit now holds the source as a
`.zip`, and the tag is signed with the primary address of the key.

Testing
-------

The program has 359 tests. They run with `uv run python tools/test.py`,
each test file in a process of its own, all at once, in about a
minute. They check the geometry (matrices, arcs and their angles after
transforms), the reading of path data, colours and CSS, each element and
option of the conversion by the TikZ it gives, the command line, the man
page, the examples of the manuals, the window (drawn offscreen: opening a
drawing, changing settings, saving, the defaults shared with the command
line, the language, the preview) with its Spanish texts, and the release
tools; the signing of a release is tested with a key
made for the test. Every SVG of `tests/data/` (the svg2tikz drawings and
drawings of my own) and of `examples/` is converted with three levels of
simplification, and, when LuaLaTeX is installed, compiled with five sets
of options. The simplification is also tested by how far each shape moves
from its original, and every drawing by how far its picture moves from
the SVG's (`tools/visual.py`, stage 16). Besides the tests,
`tools/compare.py` draws an SVG with Inkscape and its TikZ with LuaLaTeX
side by side; I went through every test drawing with it, and the problems
with markers described above were found that way. The program has 91
files of its own (besides the test drawings and the examples), around
21,000 lines with the documentation; of them, the Python code is around
14,700 lines, 8,400 of them in the program itself (the window included).

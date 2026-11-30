"""Pruebas de los colores (lectura y nombres para xcolor) y de las hojas de estilo CSS."""

from conftest import ROOT  # noqa: F401

from py_svg2tikz.colors import Color, ColorNames, parse_color
from py_svg2tikz.css import StyleSheet, parse_declarations


def test_parse_forms():
    assert parse_color("#f00")[0] == Color(1, 0, 0)
    assert parse_color("rgb(0, 128, 255)")[0].hex == "0080ff"
    assert parse_color("rgb(100%, 0%, 0%)")[0].hex == "ff0000"
    assert parse_color("hsl(120, 100%, 50%)")[0].hex == "00ff00"
    assert parse_color("rgba(0,0,0,0.5)")[1] == 0.5
    assert parse_color("#11223380")[1] == 128 / 255
    assert parse_color("SteelBlue")[0].hex == "4682b4"
    assert parse_color("url(#a)") is None


def test_names():
    names = ColorNames()
    assert names.name(Color(1, 0, 0)) == "red"
    assert names.name(parse_color("teal")[0]) == "teal"
    # CSS green no es el green de xcolor
    assert names.name(parse_color("green")[0]) == "svggreen"
    assert names.name(parse_color("steelblue")[0]) == "steelblue"
    assert names.name(parse_color("#123456")[0]) == "c123456"
    assert "\\definecolor{steelblue}{HTML}{4682B4}" in names.definitions()
    assert ColorNames("inline").name(Color(1, 0, 0)) == "{rgb,255:red,255;green,0;blue,0}"


def test_declarations():
    d = parse_declarations("fill: red; stroke:blue !important; /* x */ bad")
    assert d == {"fill": ("red", False), "stroke": ("blue", True)}


def test_selectors_and_specificity():
    sheet = StyleSheet()
    sheet.add("""
        @media print { rect { fill: black } }
        rect { fill: red }
        .a { fill: green }
        g > rect.a { fill: blue }
        #x { fill: white }
        svg rect { stroke: gray }
        a:hover { fill: pink }
    """)
    chain = [("svg", None, set()), ("g", None, set()), ("rect", None, {"a"})]
    rules = sheet.matching(chain)
    fills = [r.declarations["fill"][0] for r in rules if "fill" in r.declarations]
    assert fills == ["red", "green", "blue"]
    assert any("stroke" in r.declarations for r in rules)
    assert "a:hover" in sheet.ignored

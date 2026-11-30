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


def test_color_transforms():
    from py_svg2tikz.colors import ColorTransform, luma

    steel = parse_color("steelblue")[0]
    assert ColorTransform("invert")(steel).hex == "b97d4b"
    grey = ColorTransform("grayscale")(steel)
    assert grey.r == grey.g == grey.b and abs(grey.r - luma(steel)) < 1e-9
    assert ColorTransform("monochrome")(parse_color("yellow")[0]).hex == "ffffff"
    assert ColorTransform("monochrome")(parse_color("navy")[0]).hex == "000000"
    assert ColorTransform(hue=120)(Color(1, 0, 0)).hex == "00ff00"
    assert ColorTransform(saturation=0)(Color(1, 0, 0)).hex == "808080"
    assert ColorTransform(brightness=0.5)(Color(1, 1, 1)).hex == "808080"
    assert not ColorTransform().active and ColorTransform(contrast=2).active


def test_models_and_replacements():
    import pytest

    from py_svg2tikz.colors import inline, parse_replacements, spec

    steel = parse_color("steelblue")[0]
    assert spec(steel, "cmyk") == "0.6111,0.2778,0,0.2941"
    assert spec(steel, "RGB") == "70,130,180" and spec(steel, "gray") == "0.4739"
    assert inline(steel, "cmyk").startswith("{cmyk,1:cyan,0.6111;")
    assert ColorNames(model="rgb").definitions() == []
    names = ColorNames(model="cmyk")
    names.name(steel)
    assert names.definitions() == ["\\definecolor{steelblue}{cmyk}{0.6111,0.2778,0,0.2941}"]
    assert parse_replacements(["red=navy, #00ff00=black"]) == {"ff0000": parse_color("navy")[0],
                                                               "00ff00": parse_color("black")[0]}
    with pytest.raises(ValueError):
        parse_replacements(["red"])
    with pytest.raises(ValueError):
        parse_replacements(["red=notacolour"])

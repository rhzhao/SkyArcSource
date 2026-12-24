"""Static PH2 checks only. No shader compilation, output files or device access."""
import hashlib
import math
from pathlib import Path
import re
import patch

D = Path(__file__).resolve().parents[2]
BLOCK = re.compile(
    r"^(?P<pad> *)/\*PH2\*/if \(g\.origin\.w == 0\.0f\) \{\n"
    r"(?P<main>.*?)^(?P=pad)} else \{ /\*PH2_ORIGINAL\*/\n"
    r"(?P<mirror>.*?)^(?P=pad)} /\*PH2_END\*/\n", re.MULTILINE | re.DOTALL)
EXPR = re.compile(r"/\*PH2_RGB\*/\(g\.origin\.w == 0\.0f \? metal::float3\(0\.0f\) : "
                  r"(?P<mirror>.*?)\)/\*PH2_RGB_END\*/")
COUNTS = {"pane": (5, 0), "glass": (2, 2), "indirect": (1, 0), "fog": (1, 0)}


def projection(out, channel, key):
    # Fold just the emitted uniform predicates. Do not fold any existing branches.
    src, n = BLOCK.subn(lambda m: m[channel], out)
    src, k = EXPR.subn(lambda m: m["mirror"] if channel == "mirror" else "metal::float3(0.0f)", src)
    assert (n, k) == COUNTS[key] and "/*PH2" not in src
    return src


def fn(src, name):
    return src.split(" " + name + "(\n", 1)[1].split("\n) {\n", 1)[1].split("\n}", 1)[0]


def check(src, key):
    out = patch.apply(src, key)
    assert projection(out, "mirror", key) == src
    main = projection(out, "main", key)
    assert src != main
    for text in (out, main):
        for op, cl in ("()", "[]", "{}"):
            assert text.count(op) == text.count(cl)
        # All generated vertex/fragment entries, depth, alpha and discard retained.
        assert text[text.index("\nvertex "):] == src[src.index("\nvertex "):]
        assert fn(text, "tonemap") == fn(src, "tonemap")
        for name in ("terrain_irradiance", "scene_ray", "water_radiance",
                     "water_reflection_visibility", "city_reflection", "window_sky"):
            assert fn(text, name) == fn(src, name)
        for word in ("discard_fragment(", "[[depth", "[[color", "alpha",
                     "metal::fwidth(", "metal::dfdx(", "metal::dfdy("):
            assert text.count(word) == src.count(word), word
    if key == "pane":
        assert "kovik_pane(" not in fn(main, "kovik_surface")
        assert "facade_glass(" in fn(main, "kovik_surface")
        assert "land_radiance(" in fn(main, "district_paving")
        assert "window_sky(" not in fn(main, "district_paving")
        assert "mullion" not in fn(main, "facade_glass")
        assert "city_reflection(" in fn(main, "facade_glass")
        assert "paneColor" not in fn(main, "landscape")
        assert "parallax" not in fn(main, "landscape")
    elif key == "glass":
        assert main.count("city_reflection(") == main.count("window_sky(") == 1
        assert main.count("sky_from(") == src.count("sky_from(") - 1
        assert "paneColor" in fn(main, "landscape")
        assert "mask_" in fn(main, "district_paving")
        assert "mullion" in fn(main, "facade_glass")
        assert "occupied" in fn(main, "facade_glass")
        assert "gloss" not in fn(main, "facade_glass")
    elif key == "indirect":
        ground = fn(main, "ground_radiance")
        assert not any(t in ground for t in ("transfer", "bed(", "pigment"))
        assert all(t in ground for t in ("ambient", "diffuse", "penumbra", "contact"))
    elif key == "fog":
        assert re.fullmatch(r"return c(?:_\d+)?;", fn(main, "fog").strip())
    try:
        patch.apply(out, "fog")
    except ValueError:
        pass
    else:
        raise AssertionError("stacked probes accepted")
    return hashlib.sha256(out.encode()).hexdigest()


def negative(src, key):
    try:
        patch.apply(src, key)
    except ValueError:
        return
    raise AssertionError("bad input accepted: " + key)


if __name__ == "__main__":
    assert __debug__, "run without -O"
    frozen = D / "frozen/graphics/src/apple"
    frame = (frozen / "frame.rs").read_text()
    scene = (frozen / "scene.rs").read_text()
    assert "origin: s.p.extend(0.)" in frame and "rev.origin[3] = 1." in frame
    mirror = scene.split('"Planar reflection"', 1)[1].split('"Survey and flight"', 1)[0]
    assert all(t in mirror for t in ("self.bind(e, &rev, t);", "&pipes.facade,", "&pipes.town,", "&pipes.ridge,"))
    n = 0
    for arm in ("baseline", "proof/M03stable"):
        for name in ("clear_dusk", "hardware", "daylight"):
            src = (D / arm / (name + ".metal")).read_text()
            print(arm, name, "source", hashlib.sha256(src.encode()).hexdigest())
            for key in patch.KEYS:
                print(arm, name, key, check(src, key))
                n += 1
    negative(src, "unknown")
    negative(src.replace("paneColor", "noPane"), "pane")
    negative(src.replace("city_reflection(", "missing("), "glass")
    negative(src.replace("pigment", "missing"), "indirect")
    negative(src.replace("float3 fog(", "float3 missing("), "fog")
    negative(src + src, "fog")
    negative((D / "baseline/apple.metal").read_text(), "fog")
    print("PASS", n, "static projections, original mirror bytes, all entries fixed, 7 refusal checks + stacking")
    sky = .149 + (.157 - .149) * .24
    print("Scalar examples only, not frame samples")
    print("k2 far mask", 4 * .332 * .31, "k3 far mask", 4 * .211 * .246)
    print("dusk zero-direct near wall red fill before later factors", .234 * (sky * .66) * .29)
    print("clear sea-level 1000m transmittance", math.exp(-(.000032 + .000051)*1000))

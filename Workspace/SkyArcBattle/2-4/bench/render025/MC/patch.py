"""Build 211, diagnostic only. Pass one untouched A1 MSL source to each probe."""

from hashlib import sha256

BASELINE = {
    "hardware": "1cf32329f9cda9cad883d45da8cf4d395f7c929e8099f37ae606826f42719387",
    "clear_dusk": "69e78a256c5280455d1f309557a0332e5d3aa24627668ec4f3538728a6e23037",
    "daylight": "c2b4cb72448e607d9aa495769c74f1c705d56e8b4221978c3e6f0a35eb4a2a05",
    "nocturnal": "ab8ec61feba6c5f01d302c5ce4bcfa311906afedf168ddc336bab218842c0d16",
}


def _probe(src: str, signature: str, operation: str) -> str:
    # Reject repeats, mixed probes, other shader variants and changed caller code.
    if sha256(src.encode()).hexdigest() not in BASELINE.values():
        raise ValueError("MC expects one unmodified hardware A1 library from Materials211")
    head = "\n" + signature + "(\n"
    if src.count(head) != 1:
        raise ValueError(f"Expected one definition of {signature}")
    start = src.index(head) + len(head)
    end = src.index("\n}", start)
    body = src[start:end]
    if body.count("return ") != 1 or not body.endswith(";"):
        raise ValueError(f"Expected one terminal return in {signature}")
    pos = src.index("return ", start, end) + len("return ")
    return src[:pos] + "(" + src[pos:end - 1] + ") " + operation + src[end - 1:]


def p(src: str) -> str:
    """Add magenta to the night room result, including pixels with unlit rooms."""
    return _probe(src, "metal::float3 kovik_rooms", "+ metal::float3(1.0f, 0.0f, 1.0f)")


def q(src: str) -> str:
    """Tilt the swell slopes. Keep the height channel and both packet calls."""
    return _probe(src, "metal::float3 swell", "+ metal::float3(0.0f, 0.375f, -0.25f)")


def pane(src: str) -> str:
    """Shrink pane half-extents. Keep pitch, grid coordinates and noise inputs."""
    return _probe(src, "metal::float4 kovik_pane", "* metal::float4(1.0f, 1.0f, 0.25f, 0.25f)")

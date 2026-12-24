"""05/R1/C04 · adds graphics/src/apple/c04b219.rs to a D/work clone. Nothing else.

apply(root) writes exactly one new file and edits no shared source. V1 decides
whether and where to include it (see hooks.md). Order-independent with
I2 -> I1 -> V1 -> C03. Refuses to run twice with different content.
"""
import hashlib
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE / "src" / "c04b219.rs"
DEST = pathlib.Path("graphics/src/apple/c04b219.rs")
ANCHORS = {
    # c04b219.rs relies on these 218 facts; refuse if they drifted.
    "graphics/src/world.rs": ["pub struct Tile {", "pub far: Range<u32>,", "pub reach: f32,",
                              "pub struct Vertex {", "pub paint: [f32; 4],", "pub part: f32,"],
    "graphics/src/world/kovik.rs": ['assert_eq!(&city.next::<[u8; 8]>(), b"KOVIK005");',
                                    "m.indices.extend([i, i + 1, i + 2]);",
                                    "m.indices.extend([i, i + 2, i + 3]);"],
    "graphics/src/world/survey.rs": ["v.p[1] > 1.0"],
    "graphics/shaders/facade.wgsl": ["return place(unpack_survey(packed));"],
}


def apply(root: pathlib.Path) -> None:
    root = pathlib.Path(root)
    for rel, needles in ANCHORS.items():
        text = (root / rel).read_text()
        for n in needles:
            if text.count(n) < 1:
                raise RuntimeError(f"C04 anchor drift: {rel}: {n!r}")
    body = SRC.read_bytes()
    dest = root / DEST
    if dest.exists():
        if dest.read_bytes() != body:
            raise RuntimeError(f"C04: {DEST} exists with different content")
        return
    dest.write_bytes(body)


def fingerprint() -> str:
    return hashlib.sha256(SRC.read_bytes()).hexdigest()

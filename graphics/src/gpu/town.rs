//! City materials of Dev. The facade branch of `landscape` becomes a function
//! of its own and the common material groups are tested first. The text is
//! derived from the scene at start-up, so there is no second copy to maintain
//! and every other pipeline keeps its module. No formula, sample position, ray
//! or derivative changes. A1 does not read this file.

/// Vertex stages whose fragments come from the derived module.
pub(super) fn owns(vs: &str) -> bool {
    matches!(vs, "facade_vs" | "settlement_vs")
}

/// Fragment entries of a city page: the plain one and the one clipped at sea
/// level. `FacadeVertex::supports` admits a page only if every part is 3.5.
pub(super) fn entries(vs: &str) -> [&'static str; 2] {
    if vs == "facade_vs" {
        ["page_fs", "mirror_page_fs"]
    } else {
        ["land_fs", "mirror_land_fs"]
    }
}

const ENTRY: &str = "fn landscape(s:Surface)->vec4f{\n";
const FACADE: &str = " }else if s.part==3.5{\n";
const NEXT: &str = " }else if s.part<1.5&&n.y<.7{\n";
// Pieces of the facade branch, in source order.
const PIECES: [&str; 5] = [
    "    let material=round(s.paint.w);\n",
    "    if material>=54. && material<=60. {\n",
    "    if (s.paint.w>=38. && s.paint.w<=45.) || material==64. {\n",
    "    // Facade metals and shadow-box liners have no masonry joints.\n",
    "    c=district_paving(s.paint,p,footprint,n,light*vis);\n",
];
const CALL: &str = "    let painted=city_material(s,p,n,dist,footprint,light,vis,c);
    if painted.done {return painted.color;}
    c=painted.color.rgb;
";
const HEAD: &str = "
struct CityPaint{color:vec4f,done:bool}
fn city_material(s:Surface,p:vec3f,n:vec3f,dist:f32,footprint:f32,light:f32,vis:f32,albedo:vec3f)->CityPaint{
    var c=albedo;
";
const TAIL: &str = "    return CityPaint(vec4f(c,0.),false);
}
";
const PAGES: &str = "
@fragment fn page_fs(s:Surface)->@location(0) vec4f{var f=s;f.part=3.5;return landscape(f);}
@fragment fn mirror_page_fs(s:Surface)->@location(0) vec4f{
    if s.p.y+g.origin.y<0. {discard;}
    var f=s;f.part=3.5;return landscape(f);
}
";

fn only(text: &str, marker: &str) -> usize {
    let mut found = text.match_indices(marker);
    let (at, _) = found.next().unwrap_or_else(|| panic!("city material drift: {marker}"));
    assert!(found.next().is_none(), "city material repeats: {marker}");
    at
}

pub(super) fn source(scene: &str) -> String {
    let start = only(scene, ENTRY);
    let end = start + scene[start..].find("\n}\n").expect("end of landscape");
    let from = start + only(&scene[start..end], FACADE) + FACADE.len();
    let to = start + only(&scene[start..end], NEXT);
    let branch = &scene[from..to];
    let [round, kovik, wall, metal, paving] = PIECES.map(|p| only(branch, p));
    assert!(round < kovik && kovik < wall && wall < metal && metal < paving);
    assert_eq!(&branch[round..kovik], PIECES[0]);
    // Tags 47, 49, 51, 52 and 53 are exact. The next three pieces need a
    // rounded tag of 32 or more. All their tests exclude each other, so the
    // order cannot change which one runs.
    let ordered = [
        "    if s.paint.w>=47. && s.paint.w<=53. {\n",
        &branch[..round],
        "    }\n",
        PIECES[0],
        "    if material>=32. {\n",
        &branch[metal..paving],
        &branch[wall..metal],
        &branch[kovik..wall],
        "    }\n",
        &branch[paving..],
    ]
    .concat();
    let mut out = String::with_capacity(scene.len() + 2048);
    out.push_str(&scene[..from]);
    out.push_str(CALL);
    out.push_str(&scene[to..]);
    out.push_str(HEAD);
    let mut parts = ordered.split("return ");
    out.push_str(parts.next().unwrap());
    for part in parts {
        let (value, rest) = part.split_once(';').expect("city material return");
        out.push_str(&format!("return CityPaint({value},true);{rest}"));
    }
    out.push_str(TAIL);
    out.push_str(PAGES);
    out
}

#[test]
fn city_module_only_moves_the_facade_branch() {
    let scene = super::scene_source();
    let town = source(&scene);
    let branch = {
        let start = only(&scene, ENTRY);
        let from = start + only(&scene[start..], FACADE) + FACADE.len();
        &scene[from..start + only(&scene[start..], NEXT)]
    };
    // Undo the move: what is left must be the scene, byte for byte.
    let body = town.find(HEAD).unwrap();
    assert_eq!(town[..body].replacen(CALL, branch, 1), *scene);
    // Same statements in the moved branch, apart from the two group tests.
    let lines = |text: &str| {
        let mut all: Vec<_> = text.lines().map(|l| l.trim().to_owned()).filter(|l| !l.is_empty()).collect();
        all.sort();
        all
    };
    let end = body + only(&town[body..], TAIL);
    let mut moved = lines(&town[body + HEAD.len()..end].replace("return CityPaint(", "return ").replace(",true);", ";"));
    for extra in ["if s.paint.w>=47. && s.paint.w<=53. {", "if material>=32. {", "}", "}"] {
        moved.remove(moved.iter().position(|l| l == extra).unwrap());
    }
    assert_eq!(moved, lines(branch));
    assert_eq!(town[body..end].matches(",true);").count(), branch.matches("return ").count());
    for vs in ["facade_vs", "settlement_vs"] {
        assert!(owns(vs) && entries(vs).iter().all(|e| town.contains(&format!("@fragment fn {e}("))));
    }
    assert!(!owns("land_vs") && !owns("ridge_vs"));
}

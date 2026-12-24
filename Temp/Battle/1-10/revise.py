import re
p='crates/sky-world/src/battle/rubble.rs'; s=open(p).read()
def r(a,b,n=1):
    global s
    assert s.count(a)==n,(a,s.count(a)); s=s.replace(a,b)
i=s.index("/// Building.material: 1 brick"); j=s.index("    Fabric {\n        wall: Vec3::from")
rows=[("0 =>","[0.46, 0.42, 0.35]","[0.41, 0.375, 0.31]","screed","[0.31, 0.285, 0.245]","3.4","1."),
("1 =>","[0.24, 0.095, 0.053]","[0.21, 0.08, 0.046]","screed","[0.20, 0.13, 0.095]","3.6","1."),
("2 =>","[0.33, 0.31, 0.27]","[0.29, 0.27, 0.23]","screed","[0.25, 0.235, 0.205]","4.","1."),
("3 =>","[0.23, 0.12, 0.06]","[0.19, 0.10, 0.05]","[0.20, 0.11, 0.06]","[0.13, 0.085, 0.055]","2.9","0.6"),
("4 =>","[0.33, 0.36, 0.37]","[0.19, 0.20, 0.21]","[0.22, 0.23, 0.24]","[0.20, 0.19, 0.18]","6.","0.7"),
("_ =>","[0.055, 0.10, 0.125]","[0.17, 0.19, 0.20]","screed","[0.24, 0.24, 0.23]","4.","0.55")]
s=s[:i]+'''/// Building.material as the registry writes it: 0 concrete and render, 1 brick,
/// 2 stone, 3 timber, 4 steel and sheet, 5 curtain glass. Later codes are
/// guessed from the height.
fn fabric(material: u8, height: f32) -> Fabric {
    let kind = match material {
        0..=5 => material,
        _ if height > 42. => 5,
        _ => 1,
    };
    let screed = [0.30, 0.285, 0.26];
    let (wall, pier, slab, dust, storey, stub) = match kind {
'''+"".join(f"        {a[0]} ({', '.join(a[1:])}),\n" for a in rows)+"    };\n"+s[j:]
r("        slab,\n        dust: Vec3::from(dust)","        slab: Vec3::from(slab),\n        dust: Vec3::from(dust)")
s,n=re.subn(r"-1\.1, 5\)","-1.1, 4)",s); assert n==1
s,n=re.subn(r"2\.4, 3\)","2.4, 5)",s); assert n==1
s,n=re.subn(r"0\., 4\), // cabin","0., 3), // cabin",s); assert n==1
r("step_by(160)","step_by(40)")
# review 1
r("let side = if i % 4 == 0 { seed & 3 } else { i % 4 };",'''let side = if i % 4 == 0 {
            seed & 3
        } else {
            (i - i / 4 - 1) % 4 // the rest take the four sides in turn
        };''')
# review 2
r("fn pieces_move_smoothly_and_never_sink_into_the_ground()","fn pieces_move_smoothly_and_stay_above_the_modelled_plot()")
r("    /// Ground below a local point. The plot is level, the street may slope.\n",'''    /// Simplified ground below a local point: a level plot that blends into the
    /// real height over 4 m, within limits. Close to the wall of a building on a
    /// slope this differs from crate::ground.
''')
i=s.index("        let b = house(1, Vec3::new(9., 9., 7.), 0.6, 1);\n")
s=s[:i]+'''        // Debris leaves every side, whichever one was hit.
        for seed in 0..4 {
            let (_, pieces) = assemble(&samples()[0], seed);
            for side in 0..4 {
                let out = side_turn(side) * Vec3::Z;
                let edge = span_of(side, samples()[0].half).1 - 2. * WALL;
                let some = |p: &Piece| p.kind == Kind::Loose && p.from.dot(out) > edge;
                assert!(pieces.iter().any(some), "seed {seed}: nothing from side {side}");
            }
        }
'''+s[i:]
open(p,'w').write(s)

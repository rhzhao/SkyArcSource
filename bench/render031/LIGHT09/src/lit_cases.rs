/// LIGHT09 · lit revisions. A separate enum keeps `Case`, the DYN test and
/// the live switch unchanged. The same case always resolves to the same edit.
/// Real buildings are chosen only through a beacon they alone own; the
/// towers carry their own beacons and street lamps.
#[cfg_attr(not(test), allow(dead_code))]
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(in crate::apple) enum LitCase {
    Towers,
    TowersMoved,
    Remove,
    Move,
    Swap,
    BeaconsOnly,
    LampsOnly,
}
#[cfg_attr(not(test), allow(dead_code))]
impl LitCase {
    pub(in crate::apple) const ALL: [Self; 7] = [
        Self::Towers,
        Self::TowersMoved,
        Self::Remove,
        Self::Move,
        Self::Swap,
        Self::BeaconsOnly,
        Self::LampsOnly,
    ];
    pub(in crate::apple) fn parse(s: &str) -> Option<Self> {
        Self::ALL.into_iter().find(|c| c.name() == s)
    }
    pub(in crate::apple) fn name(self) -> &'static str {
        match self {
            Self::Towers => "lit-towers",
            Self::TowersMoved => "lit-towers-moved",
            Self::Remove => "lit-remove",
            Self::Move => "lit-move",
            Self::Swap => "lit-swap",
            Self::BeaconsOnly => "beacons-only",
            Self::LampsOnly => "lamps-only",
        }
    }
}

/// Beacon owner nearest to the camera aim, or to a manual `x,z` pick.
#[cfg_attr(not(test), allow(dead_code))]
fn lit_target(var: &str, near: Vec3) -> Target {
    let manual = std::env::var(var).ok().and_then(|s| {
        let (x, z) = s.split_once(',')?;
        Some(Vec3::new(x.trim().parse().ok()?, 0., z.trim().parse().ok()?))
    });
    match manual {
        Some(p) => Target::Beacon { near: p, radius: 60. },
        None => Target::Beacon { near, radius: 900. },
    }
}

#[cfg_attr(not(test), allow(dead_code))]
pub(in crate::apple) fn lit_revision(case: LitCase, id: u64) -> Revision {
    let (dome, dome_f, dome_r) = aim(DOME_T);
    let (east, east_f, east_r) = aim(EAST_T);
    let shift = if case == LitCase::TowersMoved { 140. } else { 0. };
    let dome_pick = || lit_target("SKYARC_LIGHT_PICK_DOME", dome);
    let east_pick = || lit_target("SKYARC_LIGHT_PICK_EAST", east);
    let ops = match case {
        // Same sites as the DYN towers, which were seen at dome and east.
        LitCase::Towers | LitCase::TowersMoved => vec![
            Op::LitTower {
                label: "LIGHT-T1 dome",
                near: dome - dome_r * 140. + dome_f * shift,
                along: dome_f,
                size: Vec3::new(36., 150., 36.),
            },
            Op::LitTower {
                label: "LIGHT-T2 east",
                near: east - east_r * 160. + east_f * shift,
                along: east_f,
                size: Vec3::new(34., 115., 34.),
            },
        ],
        LitCase::Remove => vec![Op::Remove { label: "LIGHT-R1 dome", target: dome_pick() }],
        LitCase::Move => vec![Op::Move { label: "LIGHT-M1 east", target: east_pick(), along: east_r }],
        LitCase::Swap => vec![Op::Swap { label: "LIGHT-S1 east", a: east_pick(), radius: 700. }],
        LitCase::BeaconsOnly => vec![Op::BeaconsOnly { label: "LIGHT-B1 dome", target: dome_pick() }],
        LitCase::LampsOnly => vec![Op::LampsOnly { label: "LIGHT-L1 dome", target: dome_pick() }],
    };
    Revision { id, ops }
}


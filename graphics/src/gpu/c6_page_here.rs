//! Written by apply.py of C6 r8 for this tree, from the modules it has. Run it
//! again after installing or updating A5, C1, C4, C5 or D2.
/// These stand back by themselves when SKY261_C6_PAGE is set.
pub(super) const YIELD: &[&str] = &["SKY261_C5", "SKY261_C=decode"];
/// Is C4 at work? Its own answer, None if it is not in this tree.
pub(super) const C4: Option<fn() -> Option<&'static str>> = Some(crate::world::kovik::c4options::mode);
/// Does one of them take SKY261_C6_PAGE=false for a mode? Those before round four do.
pub(super) const OLD: bool = false;

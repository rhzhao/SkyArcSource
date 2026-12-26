//! Written by tables.sh from the pinned hierarchies, do not edit.

/// Length and CRC of the hierarchy each page had when the tables below were
/// made. They name groups by number: morph.rs refuses every other file.
pub(super) const PINS: [(usize, u32); 23] = [
    (261002316, 0x062d2efb),
    (14803144, 0x7adbfd6f),
    (37721496, 0x67283b81),
    (1028504, 0xfeb12d69),
    (8805932, 0x4faf7fed),
    (37329932, 0x132c47e9),
    (37882020, 0x287a285d),
    (37603024, 0x168a0611),
    (37512612, 0xce3c87f7),
    (37369244, 0xb5f32765),
    (9357428, 0x88dbb4a9),
    (10895960, 0x249b1ccd),
    (37560476, 0x22128900),
    (37459140, 0xe6e2d835),
    (37453868, 0xb6ec7cc6),
    (37429492, 0xb85b9bc7),
    (37727628, 0x1d9c792f),
    (37712320, 0xcec7fc21),
    (34548668, 0x256605f1),
    (36535708, 0x47b79c40),
    (36189472, 0x36e99d26),
    (10046076, 0x52ac4a4d),
    (9598028, 0xa05eb935),
];
/// (page, slot, metres) Groups whose replacement lets go of a corner that is
/// still drawn by a group of the same level, by a cluster that is never
/// replaced or by another page, where the hole could be wider than the error
/// the group was given.
pub(super) const SEAMS: &[(u8, u16, f32)] = &[];
/// (page, slot) Groups with a triangle larger than the tolerance that turns
/// over half way and covers a face of another look. They switch at once.
pub(super) const FOLDS: &[(u8, u16)] = &[
    (0, 1262),
    (0, 1325),
    (4, 2),
    (12, 377),
    (13, 96),
    (16, 71),
    (16, 437),
    (20, 62),
];

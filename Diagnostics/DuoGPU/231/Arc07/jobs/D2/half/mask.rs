fn keep231(t: &Tile) -> bool { ((t.id ^ (t.id >> 3)) & 1) == 0 }

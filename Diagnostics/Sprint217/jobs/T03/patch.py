"""Pure transformation of SEA-enabled Apple scene.rs. No IO."""
from hashlib import sha256
HASH='c4703ff90959dd8469afd93d7410ef9bd3f1890c9f5b8607b534cfbab9a2dd52'
def apply(src: str)->str:
    anchor='pub(super) mod sea_proof {'
    assert src.count(anchor)==1
    before,mod=src.split(anchor)
    assert sha256(mod.encode()).hexdigest()==HASH, 'unexpected SEA module or already patched'
    key="pub(crate) fn new(heights: &'static [f32]) -> Self {"
    assert mod.count(key)==1
    mod=mod.replace(key,key+"""
            // T03. A missing triangle can break continuity anywhere BEFORE
            // the lower-bound witness. Reject the whole survey on bad input.
            let heights: &'static [f32] = if heights.len() == NODES * NODES
                && heights.iter().all(|h| h.is_finite()) {
                heights
            } else {
                &[]
            };""")
    return before+anchor+mod

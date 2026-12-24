// Standalone fixture only. Include inside geometry, independent of VO.
impl Geometry {
    pub(super) fn mirror_original(&self) -> (u32, &metal::BufferRef) {
        let width = match self.index_type {
            metal::MTLIndexType::UInt16 => 2,
            metal::MTLIndexType::UInt32 => 4,
        };
        (width, &self.i)
    }
}

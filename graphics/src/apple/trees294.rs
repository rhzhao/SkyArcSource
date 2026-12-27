//! Dev 294 D1 for the main grove pass. Only card topology is shared.
//! The caller still selects the current grove pipeline, tile LOD and
//! 44-byte instance stream. Shadow and reflection passes stay separate.
use metal::{Buffer, DeviceRef, MTLIndexType, MTLPrimitiveType, RenderCommandEncoderRef};
use std::ops::Range;

const _: () = assert!(std::mem::size_of::<crate::world::Vertex>() == 44);

// Keep the original vertex IDs within each card. grove_vs distinguishes
// side, overhead and the two boughs at 6, 12 and 18. Within a card the
// second triangle repeats corners 0 and 2, then uses the original ID 5.
const CORNERS: [u16; 24] = [
    0, 1, 2, 0, 2, 5, 6, 7, 8, 6, 8, 11, 12, 13, 14, 12, 14, 17, 18, 19, 20, 18, 20, 23,
];

pub(super) struct Trees {
    index: Buffer,
}

impl Trees {
    pub(super) fn new(d: &DeviceRef) -> Result<Self, String> {
        let index = super::render::buffer(d, bytemuck::cast_slice(&CORNERS))
            .ok_or_else(|| "Metal D1 grove index allocation failed".to_owned())?;
        Ok(Self { index })
    }

    pub(super) fn draw(&self, e: &RenderCommandEncoderRef, vertices: Range<u32>, instances: u64) {
        if instances == 0 || vertices.is_empty() {
            return;
        }
        let count = u64::from(vertices.end - vertices.start);
        if vertices.end <= CORNERS.len() as u32 && vertices.start % 6 == 0 && vertices.end % 6 == 0
        {
            // Each complete card starts on a 12-byte boundary. Index
            // values already include the card base, even for a subrange.
            e.draw_indexed_primitives_instanced(
                MTLPrimitiveType::Triangle,
                count,
                MTLIndexType::UInt16,
                &self.index,
                u64::from(vertices.start) * 2,
                instances,
            );
        } else {
            // A future layout outside the four known cards stays intact.
            e.draw_primitives_instanced(
                MTLPrimitiveType::Triangle,
                u64::from(vertices.start),
                count,
                instances,
            );
        }
    }
}

#[cfg(test)]
mod tests {
    use super::CORNERS;

    #[test]
    fn indexed_corners_preserve_grove_vertex_inputs_in_triangle_order() {
        let uv = [(-1, 0), (1, 0), (1, 1), (-1, 0), (1, 1), (-1, 1)];
        let inputs = |i: usize| ((6..12).contains(&i), i >= 12, i >= 18, uv[i % 6]);
        for (i, &index) in CORNERS.iter().enumerate() {
            assert_eq!(inputs(i), inputs(usize::from(index)));
        }
    }

    #[test]
    fn compiled_grove_sources_only_use_vertex_id_for_card_and_corner() {
        for source in [
            include_str!(concat!(env!("OUT_DIR"), "/apple.metal")),
            include_str!(concat!(env!("OUT_DIR"), "/hardware.metal")),
            include_str!(concat!(env!("OUT_DIR"), "/daylight.metal")),
            include_str!(concat!(env!("OUT_DIR"), "/clear_dusk.metal")),
            include_str!(concat!(env!("OUT_DIR"), "/nocturnal.metal")),
            include_str!(concat!(env!("OUT_DIR"), "/night.metal")),
        ] {
            let (_, rest) = source
                .split_once("vertex grove_vsOutput grove_vs(")
                .unwrap();
            let (vs, _) = rest.split_once("\n}").unwrap();
            assert_eq!(vs.matches("i_1").count(), 6);
            for clause in [
                "uint i_1 [[vertex_id]]",
                "(i_1 >= 6u) && (i_1 < 12u)",
                "close_1 = i_1 >= 12u;",
                "(i_1 >= 18u) ? 1.0 : -1.0;",
                "uv = corner_2.inner[i_1 % 6u];",
                concat!(
                    "corner_2 = type_17 {metal::float2(-1.0, 0.0), metal::float2(1.0, 0.0), ",
                    "metal::float2(1.0, 1.0), metal::float2(-1.0, 0.0), ",
                    "metal::float2(1.0, 1.0), metal::float2(-1.0, 1.0)};",
                ),
            ] {
                assert!(vs.contains(clause), "review D1 grove contract for {clause}");
            }
        }
    }
}

// The content view and allocation may be reused only on fresh approval.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PaintKey {
    pub generation: u64,
    pub storage: Storage,
    pub texture_view: Storage,
    pub content: [u8; 32],
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PaintPass {
    Main,
    Mirror,
    Shock,
}

// Sequence numbers are the encoder and draw positions in the original frame,
// including non-paint draws. They must never be derived from record() calls.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PaintDraw {
    pub pass: PaintPass,
    pub view: u64,
    pub encoder: u64,
    pub ordinal: u64,
    pub role: Draw,
    pub range: RangeKey, // includes the generation and the selected mesh
}

// One immutable list in render order covers all passes, including an
// interleaved main/shock encoder. The collector cannot be cloned or rewound.
pub struct PaintAudit<'a> {
    approved: Option<PaintKey>,
    expected: &'a [PaintDraw],
    next: usize,
    invalid: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PaintPlan<'a> {
    approved: Option<PaintKey>,
    expected: &'a [PaintDraw],
    complete: bool,
}

impl<'a> PaintAudit<'a> {
    pub fn new(approved: Option<PaintKey>, expected: &'a [PaintDraw]) -> Self {
        Self {
            approved: if expected.is_empty() { None } else { approved },
            expected, next: 0, invalid: false,
        }
    }

    // Capture actual directly at the final binding for this concrete draw.
    // A repeated ordinal is an error even if the source list also repeats it.
    pub fn record(&mut self, actual: PaintDraw, bound: Option<PaintKey>) {
        if self.invalid {return;}
        if self.expected.get(self.next) != Some(&actual)
            || bound.is_none()
            || bound != self.approved
            || self.expected[0].range.key != actual.range.key
            || self.next != 0 && {
                let last = self.expected[self.next-1];
                (last.encoder,last.ordinal) >= (actual.encoder,actual.ordinal)
            }
        {
            self.invalid=true;
            return;
        }
        self.next+=1;
    }

    pub fn seal(self) -> PaintPlan<'a> {
        PaintPlan {
            approved:self.approved, expected:self.expected,
            complete:!self.invalid && self.next==self.expected.len(),
        }
    }
}

impl PaintPlan<'_> {
    fn valid(&self, raster: Key) -> bool {
        self.complete && self.expected.first().is_none_or(|first|
            first.range.key == raster &&
            self.approved.is_some_and(|k| k.generation == raster.generation))
    }
}


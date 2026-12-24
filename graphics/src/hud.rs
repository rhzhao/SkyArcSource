use crate::{
    gpu::{self, Gpu, Settings},
    session::{Session, DEMOS},
};
use sky_sim::End;
use wgpu::{self as w, util::DeviceExt};
mod strokes;
pub mod tactical;
type Color = [f32; 4];
const WHITE: Color = [0.95, 0.98, 1., 1.];
const SEA: Color = [0.19, 1., 0.77, 1.];
const AMBER: Color = [1., 0.55, 0.12, 1.];
const PANEL: Color = [0.004, 0.02, 0.042, 0.63];
const GLYPHS: usize = 2048;
struct Draw {
    w: f32,
    h: f32,
    items: Vec<[f32; 9]>,
    ink: strokes::Ink,
}
impl Draw {
    fn glyph(&mut self, r: [f32; 4], c: Color, ch: f32) {
        self.items.push([
            r[0] / self.w,
            r[1] / self.h,
            r[2] / self.w,
            r[3] / self.h,
            c[0],
            c[1],
            c[2],
            c[3],
            ch,
        ]);
    }
    fn text(&mut self, x: f32, y: f32, sz: f32, c: Color, msg: &str) {
        for (i, k) in msg.bytes().enumerate() {
            if k > 32 {
                self.glyph(
                    [
                        x + sz * 0.61 * i as f32 - sz * 0.14,
                        y - sz * 0.3,
                        sz * 0.91,
                        sz * 1.37,
                    ],
                    c,
                    (k - 32) as f32,
                )
            }
        }
    }
    fn label(&mut self, x: f32, y: f32, c: Color, msg: &str) {
        self.text(x, y, 14., c, msg)
    }
    fn build(
        s: &Session,
        settings: Settings,
        dim: [u32; 2],
        fps: u32,
        notice: Option<&str>,
        order: Option<tactical::Order>,
    ) -> Self {
        let w = 1440.;
        let h = w * dim[1] as f32 / dim[0] as f32;
        let mut d = Self {
            w,
            h,
            items: Vec::with_capacity(400),
            ink: strokes::Ink::new(w, h),
        };
        if s.sortie_active() || s.sortie_done() {
            tactical::demo(&mut d, s, settings, fps);
            return d;
        }
        if let Some(battle) = &s.battle {
            tactical::build(&mut d, s, battle, settings, fps, notice, order);
            return d;
        }
        let f = s.cur();
        if s.is_quad() || settings.camera == 7 {
            d.glyph([w - 217., 22., 198., 27.], PANEL, -1.);
            d.text(w - 207., 30., 12., WHITE, crate::dev_build_label());
        }
        if s.is_quad() {
            let mode = if s.paused {
                "PAUSED"
            } else if settings.camera == 0 {
                "GIMBAL"
            } else {
                "FOLLOW"
            };
            d.glyph([22., 22., 650., 68.], PANEL, -1.);
            d.label(
                36.,
                35.,
                SEA,
                &format!(
                    "Q4  {mode}   {:.1} M/S   {:.1} M AGL   {fps} FPS",
                    f.extra[6], f.extra[7]
                ),
            );
            d.label(
                36.,
                62.,
                WHITE,
                "WASD MOVE   QE TURN   SHIFT CTRL LIFT   C CAMERA   F1 OR `  NEXT ARC 07",
            );
            return d;
        }
        let aircraft = if s.is_arc49() {
            "ARC 49    F1 OR `  NEXT Q4"
        } else if cfg!(any()) {
            "ARC 07    F1 OR `  NEXT ARC 49"
        } else {
            "ARC 07    F1 OR `  NEXT Q4"
        };
        let state = f.channels();
        let color = if s.live { SEA } else { AMBER };
        let weather = ["CLEAR", "SEA MIST", "GUSTS"][s.weather as usize];
        let effect = if s.rays { "GI" } else { "DIRECT" };
        let wind = s.wind();
        if s.visibility > 0 || s.weather > 0 || !s.rays || s.demo >= 14 {
            d.glyph([22., 94., 380., 28.], [0.01, 0.035, 0.055, 0.72], -1.);
            d.label(
                33.,
                102.,
                SEA,
                &format!(
                    "{}  {:.1} M/S   {}  {}",
                    weather,
                    wind[0].hypot(wind[2]),
                    effect,
                    ["AUTO", "16 KM", "8 KM", "3.5 KM"][s.visibility.min(3) as usize]
                ),
            );
        }
        if settings.camera == 7 {
            let status = if s.paused {
                "PAUSED"
            } else if s.finished() {
                "END   /   R"
            } else if !s.live && s.profile() == sky_sim::Profile::Arcade {
                "LESSON"
            } else if !s.live {
                "REPLAY"
            } else {
                match s.profile() {
                    sky_sim::Profile::Sim => "SIM",
                    sky_sim::Profile::Arcade => "ARCADE+",
                    sky_sim::Profile::Legacy => "LEGACY WEB",
                }
            };
            d.glyph([22., 21., 295., 56.], [0.01, 0.035, 0.055, 0.72], -1.);
            d.label(
                33.,
                31.,
                color,
                &format!("{status}  /  {}", DEMOS[s.demo].0),
            );
            d.label(33., 55., WHITE, aircraft);
            return d;
        }
        d.glyph([0., 0., w, 127.], PANEL, -2.);
        d.glyph([0., h - 130., w, 130.], PANEL, -3.);
        d.glyph([31., 29., 4., 39.], color, -1.);
        d.text(48., 29., 18., WHITE, &format!("SKYARC  /  {aircraft}"));
        d.label(
            49.,
            54.,
            color,
            &format!(
                "{}   {} {}",
                if !s.live && s.profile() == sky_sim::Profile::Arcade {
                    "LESSON"
                } else if !s.live {
                    "REPLAY"
                } else {
                    match s.profile() {
                        sky_sim::Profile::Sim => "SIM",
                        sky_sim::Profile::Arcade => "ARCADE+",
                        sky_sim::Profile::Legacy => "LEGACY WEB",
                    }
                },
                s.demo + 1,
                DEMOS[s.demo].0
            ),
        );
        if s.live || f.side_g.abs() > 0.01 || f.extra[2].abs() > 0.01 {
            d.label(
                49.,
                77.,
                WHITE,
                &format!(
                    "M MODE  SAS {}   ADD V {:+.1}  LAT {:+.1} G",
                    if f.extra[13] > 0.5 { "ON" } else { "OFF" },
                    f.extra[2],
                    f.side_g
                ),
            );
        }
        let hz = if fps == 0 {
            "120 HZ".to_owned()
        } else {
            format!("{:03} FPS", fps.min(999))
        };
        d.text(
            w - 207.,
            29.,
            16.,
            WHITE,
            &format!("{:05.2} S   {hz}", s.sample().time),
        );
        d.label(
            w - 207.,
            54.,
            WHITE,
            &format!(
                "CAM 0{}   {}",
                settings.camera + 1,
                if settings.time_of_day == crate::gpu::TimeOfDay::Night {
                    "NIGHT"
                } else if settings.time_of_day == crate::gpu::TimeOfDay::Sunset {
                    "TWILIGHT"
                } else if settings.time_of_day.daylight() {
                    "DAYLIGHT"
                } else {
                    "GOLDEN HOUR"
                }
            ),
        );
        d.text(w - 207., 77., 12., WHITE, crate::dev_build_label());
        let heading = state[86].to_degrees().rem_euclid(360.) as f32;
        for delta in -17..=17 {
            let v = heading.round() as i32 + delta;
            let x = w * 0.5 + (v as f32 - heading) * 10.;
            let long = v % 5 == 0;
            d.glyph([x, 31., 1., if long { 11. } else { 5. }], WHITE, -1.);
            if v % 10 == 0 {
                d.label(x - 13., 49., WHITE, &format!("{:03}", v.rem_euclid(360)));
            }
        }
        d.glyph([w * 0.5 - 1., 21., 2.4, 13.], SEA, -1.);
        let cy = h * 0.55;
        for (x, name, val) in [
            (32., "TAS  M/S", format!("{:5.1}", state[82])),
            (w - 165., "AGL    M", format!("{:5.1}", state[83])),
        ] {
            d.glyph([x, cy, 133., 73.], PANEL, -1.);
            d.label(x + 15., cy + 12., SEA, name);
            d.text(x + 14., cy + 38., 25., WHITE, &val);
        }
        d.text(
            34.,
            h - 71.,
            17.,
            WHITE,
            &format!(
                "THR {:03.0}%    M {:.2}    {:+.2} G    BANK {:+05.1}    GEAR {}    {}",
                state[76] * 100.,
                state[16],
                state[17],
                state[84].to_degrees(),
                if state[13] > 0.97 {
                    "DOWN"
                } else if state[13] < 0.03 {
                    "UP"
                } else {
                    "MOVE"
                },
                if state[63] > 0.5 {
                    "HOLD"
                } else if state[76] > 1. {
                    "BOOST"
                } else {
                    "MANUAL"
                }
            ),
        );
        d.glyph([34., h - 38., 254., 4.], [0.19, 0.24, 0.29, 1.], -1.);
        d.glyph(
            [34., h - 38., 254. * state[76] as f32 / 1.2, 4.],
            if state[76] > 1. { AMBER } else { SEA },
            -1.,
        );
        d.glyph([245., h - 41., 2., 10.], WHITE, -1.);
        d.label(
            315.,
            h - 41.,
            WHITE,
            &format!("FUEL {:.0} KG   /   ASL {:.0} M", state[54], state[1]),
        );
        // Only the Mac window opens battles and the demo from here.
        if cfg!(target_os = "macos") {
            let msg = if s.live && !s.is_arc49() {
                "OPT B  4V4 BATTLE     OPT D  3 MIN BATTLE DEMO"
            } else {
                "OPT D  3 MIN BATTLE DEMO"
            };
            d.label(w - 482., h - 97., SEA, msg);
        }
        d.label(
            w - 482.,
            h - 68.,
            WHITE,
            "W/S  PITCH     A/D  ROLL     Q/E  YAW     SHIFT/CTRL",
        );
        d.label(
            w - 482.,
            h - 39.,
            WHITE,
            "1-7  ROUTE     C  CAMERA     H  HUD     SPACE  PAUSE",
        );
        if f.end != End::Flying || s.paused {
            let txt = match f.end {
                End::Flying => "PAUSED   /   SPACE TO CONTINUE",
                End::Water => "WATER CONTACT   /   R TO RESET",
                End::Landed => "LANDED   /   R TO RESET",
                End::Outside => "OUT OF AREA   /   R TO RESET",
                _ => "GROUND CONTACT   /   R TO RESET",
            };
            d.glyph([w * 0.5 - 226., h * 0.26, 452., 59.], PANEL, -1.);
            d.text(
                w * 0.5 - txt.len() as f32 * 6.1,
                h * 0.26 + 22.,
                20.,
                AMBER,
                txt,
            );
        }
        d
    }
}
pub fn instrument_font(gpu: &Gpu) -> w::TextureView {
    let d = &gpu.device;
    let font = d.create_texture_with_data(
        &gpu.queue,
        &w::TextureDescriptor {
            label: Some("Instrument atlas"),
            size: w::Extent3d {
                width: 512,
                height: 288,
                depth_or_array_layers: 1,
            },
            mip_level_count: 1,
            sample_count: 1,
            dimension: w::TextureDimension::D2,
            format: w::TextureFormat::R8Unorm,
            usage: w::TextureUsages::TEXTURE_BINDING,
            view_formats: &[],
        },
        w::util::TextureDataOrder::LayerMajor,
        include_bytes!("../assets/flight.a8"),
    );
    font.create_view(&Default::default())
}
pub struct Hud {
    pipe: w::RenderPipeline,
    group: w::BindGroup,
    items: w::Buffer,
    strokes: strokes::Layer,
    /// Short message from the input layer, shown only in a battle.
    pub notice: std::cell::Cell<Option<&'static str>>,
    /// Blue 2's ground target, shown until the input layer clears it.
    pub order: std::cell::Cell<Option<tactical::Order>>,
}
impl Hud {
    pub fn new(gpu: &Gpu) -> Self {
        let d = &gpu.device;
        let view = instrument_font(gpu);
        let sampler = d.create_sampler(&w::SamplerDescriptor {
            min_filter: w::FilterMode::Linear,
            mag_filter: w::FilterMode::Linear,
            ..Default::default()
        });
        let shader = d.create_shader_module(w::ShaderModuleDescriptor {
            label: Some("flight HUD"),
            source: w::ShaderSource::Wgsl(include_str!("../shaders/hud.wgsl").into()),
        });
        let bg = gpu::group_layout(
            d,
            &[
                gpu::tex(w::TextureSampleType::Float { filterable: true }),
                w::BindingType::Sampler(w::SamplerBindingType::Filtering),
            ],
        );
        let group = gpu::bind(
            d,
            &bg,
            &[
                w::BindingResource::TextureView(&view),
                w::BindingResource::Sampler(&sampler),
            ],
        );
        let layout = d.create_pipeline_layout(&w::PipelineLayoutDescriptor {
            label: None,
            bind_group_layouts: &[&bg],
            push_constant_ranges: &[],
        });
        let pipe = d.create_render_pipeline(&w::RenderPipelineDescriptor {
            label: Some("HUD"),
            layout: Some(&layout),
            vertex: w::VertexState {
                module: &shader,
                entry_point: Some("label_vs"),
                buffers: &[w::VertexBufferLayout {
                    array_stride: 36,
                    step_mode: w::VertexStepMode::Instance,
                    attributes: &w::vertex_attr_array![0=>Float32x4,1=>Float32x4,2=>Float32],
                }],
                compilation_options: Default::default(),
            },
            fragment: Some(w::FragmentState {
                module: &shader,
                entry_point: Some("label_fs"),
                targets: &[Some(w::ColorTargetState {
                    format: gpu.format,
                    blend: Some(w::BlendState::ALPHA_BLENDING),
                    write_mask: w::ColorWrites::ALL,
                })],
                compilation_options: Default::default(),
            }),
            primitive: Default::default(),
            depth_stencil: None,
            multisample: Default::default(),
            multiview: None,
            cache: None,
        });
        let items = d.create_buffer(&w::BufferDescriptor {
            label: None,
            size: 36 * GLYPHS as u64,
            usage: w::BufferUsages::VERTEX | w::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        Self {
            pipe,
            group,
            items,
            strokes: strokes::Layer::new(gpu),
            notice: Default::default(),
            order: Default::default(),
        }
    }
    pub fn prepare(
        &self,
        gpu: &Gpu,
        s: &Session,
        settings: Settings,
        info: ([u32; 2], u32),
    ) -> (&Self, u32) {
        let draw = Draw::build(
            s,
            settings,
            info.0,
            info.1,
            self.notice.get(),
            self.order.get(),
        );
        let glyphs = &draw.items[..draw.items.len().min(GLYPHS)];
        gpu.queue
            .write_buffer(&self.items, 0, bytemuck::cast_slice(glyphs));
        self.strokes.upload(gpu, &draw.ink.items);
        (self, glyphs.len() as u32)
    }
    pub fn overlay(&self, p: &mut w::RenderPass, count: u32) {
        self.strokes.draw(p);
        p.set_pipeline(&self.pipe);
        p.set_bind_group(0, &self.group, &[]);
        p.set_vertex_buffer(0, self.items.slice(..));
        p.draw(0..6, 0..count);
    }
}

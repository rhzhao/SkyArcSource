//! Rasterize periodic instrument updates off the event thread. At most one
//! job outstanding, no queue of stale telemetry. Navigation, layout changes,
//! pauses and any controls affecting hit testing are still synchronous.
use super::{cover::Cover, ui, Hit, Ui};
use std::sync::mpsc::{sync_channel, Receiver, SyncSender, TryRecvError};

struct Request {
    state: Ui,
    size: [u32; 2],
    scale: f32,
}
pub struct Bitmap {
    pub size: [u32; 2],
    pub data: Vec<u8>,
    pub cover: Cover,
    pub hits: Vec<Hit>,
}
#[derive(Default)]
pub struct Painter {
    worker: Option<(SyncSender<Request>, Receiver<Bitmap>)>,
    busy: bool,
    stale: bool,
}
impl Painter {
    fn spawn(&mut self) {
        let (tx, tasks) = sync_channel::<Request>(1);
        let (reply, rx) = sync_channel(1);
        let builder = std::thread::Builder::new().name("skyarc-instruments".into());
        if builder
            .spawn(move || {
                while let Ok(req) = tasks.recv() {
                    let [w, h] = req.size;
                    // Each worker owns its CoreGraphics context and fonts.
                    let (data, hits, cover) = objc::rc::autoreleasepool(|| {
                        ui::paint_covered(&req.state, w as usize, h as usize, req.scale)
                    });
                    if reply
                        .send(Bitmap {
                            size: req.size,
                            data,
                            cover,
                            hits,
                        })
                        .is_err()
                    {
                        break;
                    }
                }
            })
            .is_ok()
        {
            self.worker = Some((tx, rx));
        }
    }
    pub fn invalidate(&mut self) {
        self.stale = true;
    }
    pub fn take(&mut self) -> Option<Bitmap> {
        if !self.busy {
            return None;
        }
        let (_, rx) = self.worker.as_ref()?;
        match rx.try_recv() {
            Ok(bitmap) => {
                self.busy = false;
                (!self.stale).then_some(bitmap)
            }
            Err(TryRecvError::Disconnected) => {
                self.busy = false;
                self.worker = None;
                None
            }
            Err(TryRecvError::Empty) => None,
        }
    }
    pub fn request(&mut self, state: &Ui, size: [u32; 2], scale: f32) -> bool {
        if self.busy {
            return true;
        }
        if self.worker.is_none() {
            self.spawn()
        }
        let Some((tx, _)) = &self.worker else {
            return false;
        };
        let req = Request {
            state: state.clone(),
            size,
            scale,
        };
        self.busy = tx.try_send(req).is_ok();
        self.stale = false;
        self.busy
    }
}

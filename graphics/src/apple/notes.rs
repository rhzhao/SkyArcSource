//! Map notes for the Apple builds: pins, lines and areas with optional text.
//!
//! Pure Rust port of `platform/Apple/FlightLab/MapNotes.swift`. The JSON is the
//! same `SkyArc.MapNotes/1` book, so an export opens in either build. Notes are
//! kept in `Application Support/org.skyarc.flightlab/Apple/MapNotes.json`, a
//! separate folder, so the Swift notes one level up are never read or written.
//!
//! Text entry uses UIAlertController (iOS, visionOS) or NSAlert (macOS) through
//! raw Objective-C runtime calls. Every method must be called on the main
//! thread. Alert results arrive through a queue that `poll` drains each frame.

use serde::{Deserialize, Serialize};
use std::collections::VecDeque;
use std::path::PathBuf;
use std::sync::Mutex;

const FORMAT: &str = "SkyArc.MapNotes/1";
const MAP: &str = "Kovik-fused-154";
const OLDER_MAPS: [&str; 5] = [
    "Kovik-fused-146",
    "Kovik-fused-147",
    "Kovik-fused-148",
    "Kovik-fused-150",
    "Kovik-fused-152",
];
const COORDINATES: &str = "SkyArc world metres, +X east, +Y elevation, +Z south. Camera angles in degrees, yaw clockwise from north. Area points form a closed ring. Line points are ordered and open. Missing camera lens defaults to 1x.";
/// Same strings as `periodsOfDay` in Atlas.swift: day, dusk, sunset, night.
const PERIODS: [&str; 4] = ["白天", "黄昏", "落日", "夜间"];
const EXPORT_NAME: &str = "SkyArc-地图标注-Build162.json";
const LIMIT: f32 = 24576.0;
const MAX_POINTS: usize = 512;

#[derive(Serialize, Deserialize, Clone, Copy, PartialEq, Eq)]
#[serde(rename_all = "lowercase")]
enum Kind {
    Pin,
    Line,
    Area,
}

impl Kind {
    fn from_tool(tool: u8) -> Option<Self> {
        match tool {
            1 => Some(Kind::Pin),
            2 => Some(Kind::Line),
            3 => Some(Kind::Area),
            _ => None,
        }
    }
    fn tool(self) -> u8 {
        match self {
            Kind::Pin => 1,
            Kind::Line => 2,
            Kind::Area => 3,
        }
    }
    fn minimum(self) -> usize {
        self.tool() as usize
    }
    fn label(self) -> &'static str {
        match self {
            Kind::Pin => "位置标记",
            Kind::Line => "线条标注",
            Kind::Area => "圈选区域",
        }
    }
}

#[derive(Serialize, Deserialize, Clone, Copy)]
struct Point {
    x: f64,
    y: f64,
    z: f64,
}

/// Points are held as f32 for the renderer and written as millimetre-rounded
/// `{x, y, z}` objects, as MapNotes.swift does.
mod points {
    use super::Point;
    use serde::{Deserialize, Deserializer, Serialize, Serializer};

    fn mm(v: f32) -> f64 {
        (v as f64 * 1000.0).round() / 1000.0
    }
    pub fn serialize<S: Serializer>(p: &[[f32; 3]], s: S) -> Result<S::Ok, S::Error> {
        let v: Vec<Point> = p
            .iter()
            .map(|q| Point {
                x: mm(q[0]),
                y: mm(q[1]),
                z: mm(q[2]),
            })
            .collect();
        v.serialize(s)
    }
    pub fn deserialize<'de, D: Deserializer<'de>>(d: D) -> Result<Vec<[f32; 3]>, D::Error> {
        let v = Vec::<Point>::deserialize(d)?;
        Ok(v.into_iter()
            .map(|p| [p.x as f32, p.y as f32, p.z as f32])
            .collect())
    }
}

#[derive(Serialize, Deserialize, Clone)]
struct Camera {
    x: f64,
    y: f64,
    z: f64,
    yaw: f64,
    pitch: f64,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    lens: Option<f64>,
}

#[derive(Serialize, Deserialize, Clone)]
struct Note {
    id: usize,
    kind: Kind,
    #[serde(with = "points")]
    points: Vec<[f32; 3]>,
    camera: Camera,
    #[serde(rename = "timeOfDay")]
    time_of_day: String,
    #[serde(default)]
    text: String,
}

#[derive(Serialize, Deserialize, Clone)]
struct Book {
    format: String,
    map: String,
    #[serde(rename = "coordinateSystem")]
    coordinate_system: String,
    #[serde(rename = "nextID")]
    next_id: usize,
    annotations: Vec<Note>,
}

impl Book {
    fn new() -> Self {
        Book {
            format: FORMAT.into(),
            map: MAP.into(),
            coordinate_system: COORDINATES.into(),
            next_id: 1,
            annotations: Vec::new(),
        }
    }
    fn valid(&self) -> bool {
        let mut ids: Vec<usize> = self.annotations.iter().map(|n| n.id).collect();
        ids.sort_unstable();
        ids.dedup();
        self.format == FORMAT
            && (self.map == MAP || OLDER_MAPS.contains(&self.map.as_str()))
            && ids.len() == self.annotations.len()
            && self
                .annotations
                .iter()
                .all(|n| n.id > 0 && n.id < self.next_id && n.points.len() >= n.kind.minimum())
    }
    fn find(&mut self, id: usize) -> Option<&mut Note> {
        self.annotations.iter_mut().find(|n| n.id == id)
    }
}

enum Op {
    Added(usize),
    Text(usize, String),
    Cleared(Vec<Note>),
}

/// Results posted by alert and export callbacks, drained by `Notes::poll`.
enum Event {
    /// Text for a note; `None` when the prompt was skipped or cancelled.
    Text(usize, Option<String>),
    /// `None` when the export was cancelled.
    Export(Option<Result<(), String>>),
}

static EVENTS: Mutex<Vec<Event>> = Mutex::new(Vec::new());

fn push(event: Event) {
    if let Ok(mut q) = EVENTS.lock() {
        q.push(event);
    }
}

pub(super) struct Notes {
    book: Book,
    file: Option<PathBuf>,
    /// Set when an existing file could not be read; the original is never
    /// overwritten and only export can save this session's changes.
    protected: bool,
    history: Vec<Op>,
    prompting: Option<usize>,
    waiting: VecDeque<usize>,
    messages: VecDeque<String>,
}

fn number(id: usize) -> String {
    format!("{id:02}")
}

fn support_folder() -> Option<PathBuf> {
    let home = std::env::var_os("HOME")?;
    Some(PathBuf::from(home).join("Library/Application Support/org.skyarc.flightlab/Apple"))
}

/// Keeps both endpoints when thinning a long stroke, as the Swift surface does.
fn thin(points: Vec<[f32; 3]>) -> Vec<[f32; 3]> {
    let n = points.len();
    if n <= MAX_POINTS {
        return points;
    }
    (0..MAX_POINTS)
        .map(|i| points[i * (n - 1) / (MAX_POINTS - 1)])
        .collect()
}

/// `camera[5]` is the lens magnification (1 = 60° vertical field of view). A
/// value above the 8x limit can only be a vertical field of view in degrees.
fn lens(value: f32) -> Option<f64> {
    let v = value as f64;
    if !v.is_finite() || v <= 0.0 {
        return None;
    }
    if v > 8.0 && v < 180.0 {
        return Some(30f64.to_radians().tan() / (v.to_radians() / 2.0).tan());
    }
    Some(v)
}

impl Notes {
    pub(super) fn new() -> Self {
        let mut notes = Notes {
            book: Book::new(),
            file: None,
            protected: false,
            history: Vec::new(),
            prompting: None,
            waiting: VecDeque::new(),
            messages: VecDeque::new(),
        };
        let Some(folder) = support_folder() else {
            notes.protected = true;
            notes.say("无法找到标注文件夹，请导出本次修改后再退出。");
            return notes;
        };
        let file = folder.join("MapNotes.json");
        let loaded = std::fs::create_dir_all(&folder)
            .map_err(|_| ())
            .and_then(|_| {
                if !file.exists() {
                    return Ok(None);
                }
                let data = std::fs::read(&file).map_err(|_| ())?;
                let book: Book = serde_json::from_slice(&data).map_err(|_| ())?;
                if book.valid() {
                    Ok(Some(book))
                } else {
                    Err(())
                }
            });
        match loaded {
            Ok(Some(mut book)) => {
                book.map = MAP.into();
                book.coordinate_system = COORDINATES.into();
                notes.book = book;
            }
            Ok(None) => {}
            Err(()) => {
                notes.protected = true;
                notes.say("无法读取原标注，已保护原文件。请导出本次修改后再退出。");
            }
        }
        notes.file = Some(file);
        notes
    }

    pub(super) fn count(&self) -> usize {
        self.book.annotations.len()
    }

    /// `(id, tool, points)` in creation order; tool is 1 pin, 2 line, 3 area.
    pub(super) fn entries(&self) -> Vec<(usize, u8, &[[f32; 3]])> {
        self.book
            .annotations
            .iter()
            .map(|n| (n.id, n.kind.tool(), n.points.as_slice()))
            .collect()
    }

    /// Saves a note, then asks for optional text. `camera` is x, y, z (metres),
    /// yaw, pitch (degrees), lens; `period` is 0 day, 1 dusk, 2 sunset, 3 night.
    pub(super) fn add(&mut self, tool: u8, points: Vec<[f32; 3]>, camera: [f32; 6], period: u8) {
        let Some(kind) = Kind::from_tool(tool) else {
            self.say("未知的标注工具");
            return;
        };
        if points.len() < kind.minimum() {
            self.say(match kind {
                Kind::Pin => "未能落针，请点在地面上",
                Kind::Line => "线条太短，请重新绘制",
                Kind::Area => "圈选至少需要三个点",
            });
            return;
        }
        let inside = points
            .iter()
            .all(|p| p.iter().all(|v| v.is_finite()) && p[0].abs() <= LIMIT && p[2].abs() <= LIMIT);
        if !inside || !camera[..5].iter().all(|v| v.is_finite()) {
            self.say("标注超出地图范围，未保存");
            return;
        }
        let id = self.book.next_id;
        self.book.annotations.push(Note {
            id,
            kind,
            points: thin(points),
            camera: Camera {
                x: camera[0] as f64,
                y: camera[1] as f64,
                z: camera[2] as f64,
                yaw: camera[3] as f64,
                pitch: camera[4] as f64,
                lens: lens(camera[5]),
            },
            time_of_day: PERIODS[(period as usize).min(PERIODS.len() - 1)].into(),
            text: String::new(),
        });
        self.book.next_id += 1;
        self.history.push(Op::Added(id));
        self.save();
        self.say(format!("已添加 #{} · {}", number(id), kind.label()));
        self.prompt(id);
    }

    /// Asks for new text for an existing note.
    pub(super) fn edit(&mut self, id: usize) {
        if self.book.find(id).is_none() {
            self.say(format!("找不到标注 #{}", number(id)));
            return;
        }
        self.prompt(id);
    }

    /// Reverts the latest add, text change or clear made in this session.
    pub(super) fn undo(&mut self) {
        let Some(op) = self.history.pop() else {
            self.say("没有可撤销的操作");
            return;
        };
        match op {
            Op::Added(id) => {
                self.book.annotations.retain(|n| n.id != id);
                self.waiting.retain(|&w| w != id);
                self.say(format!("已撤销 #{}", number(id)));
            }
            Op::Text(id, old) => {
                if let Some(n) = self.book.find(id) {
                    n.text = old;
                }
                self.say(format!("已撤销 #{} 的说明", number(id)));
            }
            Op::Cleared(old) => {
                let count = old.len();
                self.book.annotations.extend(old);
                self.book.annotations.sort_by_key(|n| n.id);
                self.say(format!("已恢复 {count} 条标注"));
            }
        }
        self.save();
    }

    /// Removes every note in one atomic write. IDs are never reused, so an
    /// earlier export stays unambiguous. Undo restores them.
    pub(super) fn clear(&mut self) {
        if self.book.annotations.is_empty() {
            self.say("没有可清空的标注");
            return;
        }
        if self.protected {
            self.say("原标注文件受保护，未清空。请先导出标注。");
            return;
        }
        let mut candidate = self.book.clone();
        let old = std::mem::take(&mut candidate.annotations);
        if !self.write(&candidate) {
            self.say("清空失败，原标注已保留。");
            return;
        }
        self.book = candidate;
        self.waiting.clear();
        self.say(format!("已清空 {} 条标注，可撤销", old.len()));
        self.history.push(Op::Cleared(old));
    }

    /// Offers the whole book as pretty, key-sorted JSON through the system
    /// share sheet (iOS) or save panel (macOS).
    pub(super) fn export(&mut self) {
        // serde_json's default map is ordered, so routing through Value sorts keys.
        let json = serde_json::to_value(&self.book).and_then(|v| serde_json::to_string_pretty(&v));
        let Ok(json) = json else {
            self.say("导出失败，请重试");
            return;
        };
        if ui::export(EXPORT_NAME, json.clone()) {
            return;
        }
        // No window to present from: leave a copy beside the app's documents.
        let path =
            std::env::var_os("HOME").map(|h| PathBuf::from(h).join("Documents").join(EXPORT_NAME));
        match path.map(|p| std::fs::write(&p, json.as_bytes()).map(|_| p)) {
            Some(Ok(p)) => self.say(format!("已导出到 {}", p.display())),
            _ => self.say("导出失败，请重试"),
        }
    }

    /// Call once per frame. Applies alert results and returns the next
    /// message for the user, if any.
    pub(super) fn poll(&mut self) -> Option<String> {
        let events = EVENTS
            .lock()
            .map(|mut q| std::mem::take(&mut *q))
            .unwrap_or_default();
        for event in events {
            match event {
                Event::Text(id, text) => {
                    if self.prompting == Some(id) {
                        self.prompting = None;
                    }
                    let Some(text) = text else { continue };
                    let Some(note) = self.book.find(id) else {
                        continue;
                    };
                    if note.text == text {
                        continue;
                    }
                    let old = std::mem::replace(&mut note.text, text);
                    self.history.push(Op::Text(id, old));
                    self.save();
                    self.say(format!("已更新 #{} 的说明", number(id)));
                }
                Event::Export(None) => self.say("未导出文件"),
                Event::Export(Some(Ok(()))) => self.say("已导出全部标注"),
                Event::Export(Some(Err(e))) => self.say(format!("导出失败 · {e}")),
            }
        }
        if self.prompting.is_none() {
            while let Some(id) = self.waiting.pop_front() {
                if self.present(id) {
                    break;
                }
            }
        }
        self.messages.pop_front()
    }

    fn say(&mut self, message: impl Into<String>) {
        self.messages.push_back(message.into());
    }

    fn prompt(&mut self, id: usize) {
        if self.prompting.is_some() {
            if !self.waiting.contains(&id) {
                self.waiting.push_back(id);
            }
            return;
        }
        self.present(id);
    }

    fn present(&mut self, id: usize) -> bool {
        let Some(note) = self.book.annotations.iter().find(|n| n.id == id) else {
            return false;
        };
        let fresh =
            matches!(self.history.last(), Some(Op::Added(a)) if *a == id) && note.text.is_empty();
        let title = format!("#{} · {}", number(id), note.kind.label());
        let (message, dismiss) = if fresh {
            ("添加说明（可选）", "跳过")
        } else {
            ("编辑说明", "取消")
        };
        let text = note.text.clone();
        if ui::ask(id, &title, message, &text, "说明", "保存", dismiss) {
            self.prompting = Some(id);
            true
        } else {
            self.say("无法显示输入框");
            false
        }
    }

    fn save(&mut self) {
        if self.protected {
            return;
        }
        let book = self.book.clone();
        if !self.write(&book) {
            self.say("自动保存失败，请先导出标注。");
        }
    }

    /// Atomic: write a sibling file, then rename over the original.
    fn write(&self, book: &Book) -> bool {
        let Some(file) = &self.file else { return false };
        let Ok(data) = serde_json::to_vec(book) else {
            return false;
        };
        let tmp = file.with_extension("json.tmp");
        std::fs::write(&tmp, data)
            .and_then(|_| std::fs::rename(&tmp, file))
            .is_ok()
    }
}

// ---------------------------------------------------------------------------
// Objective-C runtime, without the objc crate (it is a macOS-only dependency).

/// `send!(receiver, "selector:", arg => Type, ...; ReturnType)`
#[cfg(any(target_os = "macos", target_os = "ios", target_os = "visionos"))]
macro_rules! send {
    ($obj:expr, $sel:expr $(, $arg:expr => $ty:ty)* ; $ret:ty) => {{
        let f: unsafe extern "C" fn(Id, Sel $(, $ty)*) -> $ret =
            std::mem::transmute(objc_msgSend as unsafe extern "C" fn());
        f($obj, sel($sel) $(, $arg)*)
    }};
}

#[cfg(any(target_os = "macos", target_os = "ios", target_os = "visionos"))]
mod rt {
    use std::ffi::{c_char, c_void, CStr, CString};

    pub type Id = *mut c_void;
    pub type Sel = *const c_void;
    pub const NIL: Id = std::ptr::null_mut();

    #[link(name = "objc")]
    extern "C" {
        fn objc_getClass(name: *const c_char) -> Id;
        fn sel_registerName(name: *const c_char) -> Sel;
        pub fn objc_msgSend();
    }
    extern "C" {
        static _NSConcreteGlobalBlock: u8;
    }

    pub fn class(name: &str) -> Id {
        let c = CString::new(name).unwrap_or_default();
        unsafe { objc_getClass(c.as_ptr()) }
    }

    pub fn sel(name: &str) -> Sel {
        let c = CString::new(name).unwrap_or_default();
        unsafe { sel_registerName(c.as_ptr()) }
    }

    pub unsafe fn nsstring(s: &str) -> Id {
        unsafe {
            let c = CString::new(s.replace('\0', "")).unwrap_or_default();
            send!(class("NSString"), "stringWithUTF8String:", c.as_ptr() => *const c_char; Id)
        }
    }

    pub unsafe fn string(obj: Id) -> Option<String> {
        unsafe {
            if obj.is_null() {
                return None;
            }
            let p: *const c_char = send!(obj, "UTF8String"; *const c_char);
            (!p.is_null()).then(|| CStr::from_ptr(p).to_string_lossy().into_owned())
        }
    }

    #[repr(C)]
    struct Descriptor {
        reserved: usize,
        size: usize,
        signature: *const c_char,
    }
    unsafe impl Sync for Descriptor {}

    /// A heap block marked global: Block_copy returns it as is and
    /// Block_release ignores it. Each is leaked; a few dozen bytes per prompt.
    #[repr(C)]
    struct Block {
        isa: *const u8,
        flags: i32,
        reserved: i32,
        invoke: *const c_void,
        descriptor: *const Descriptor,
        call: Box<dyn Fn(usize)>,
    }

    const SIZE: usize = std::mem::size_of::<Block>();
    static OBJECT: Descriptor = Descriptor {
        reserved: 0,
        size: SIZE,
        signature: b"v16@?0@8\0".as_ptr() as *const c_char,
    };
    static INTEGER: Descriptor = Descriptor {
        reserved: 0,
        size: SIZE,
        signature: b"v16@?0q8\0".as_ptr() as *const c_char,
    };
    static ACTIVITY: Descriptor = Descriptor {
        reserved: 0,
        size: SIZE,
        signature: b"v40@?0@8B16@24@32\0".as_ptr() as *const c_char,
    };

    #[allow(dead_code)]
    pub enum Shape {
        /// `^(id)`
        Object,
        /// `^(NSInteger)`
        Integer,
        /// `^(NSString *, BOOL completed, NSArray *, NSError *)`, passes `completed`.
        Activity,
    }

    unsafe extern "C" fn object(b: *mut Block, a: Id) {
        unsafe { ((*b).call)(a as usize) }
    }
    unsafe extern "C" fn integer(b: *mut Block, a: isize) {
        unsafe { ((*b).call)(a as usize) }
    }
    unsafe extern "C" fn activity(b: *mut Block, _: Id, done: u8, _: Id, _: Id) {
        unsafe { ((*b).call)(done as usize) }
    }

    pub fn block(shape: Shape, call: impl Fn(usize) + 'static) -> Id {
        let (invoke, descriptor): (*const c_void, &'static Descriptor) = match shape {
            Shape::Object => (object as *const c_void, &OBJECT),
            Shape::Integer => (integer as *const c_void, &INTEGER),
            Shape::Activity => (activity as *const c_void, &ACTIVITY),
        };
        Box::into_raw(Box::new(Block {
            isa: std::ptr::addr_of!(_NSConcreteGlobalBlock),
            flags: (1 << 28) | (1 << 30), // BLOCK_IS_GLOBAL | BLOCK_HAS_SIGNATURE
            reserved: 0,
            invoke,
            descriptor,
            call: Box::new(call),
        })) as Id
    }
}

#[cfg(any(target_os = "ios", target_os = "visionos"))]
mod ui {
    use super::rt::*;
    use super::{push, Event};

    #[link(name = "UIKit", kind = "framework")]
    extern "C" {}

    #[repr(C)]
    #[derive(Clone, Copy)]
    struct Rect {
        x: f64,
        y: f64,
        w: f64,
        h: f64,
    }

    /// Top-most view controller of the key window, preferring a foreground
    /// active scene (the Duo can have one per display).
    unsafe fn presenter() -> Id {
        unsafe {
            let app: Id = send!(class("UIApplication"), "sharedApplication"; Id);
            if app.is_null() {
                return NIL;
            }
            let scenes: Id = send!(app, "connectedScenes"; Id);
            let all: Id = send!(scenes, "allObjects"; Id);
            let n: usize = send!(all, "count"; usize);
            let kind = class("UIWindowScene");
            let (mut best, mut best_active) = (NIL, false);
            for i in 0..n {
                let s: Id = send!(all, "objectAtIndex:", i => usize; Id);
                if kind.is_null() || send!(s, "isKindOfClass:", kind => Id; u8) == 0 {
                    continue;
                }
                let active = send!(s, "activationState"; isize) == 0;
                let mut w = NIL;
                if send!(s, "respondsToSelector:", sel("keyWindow") => Sel; u8) != 0 {
                    w = send!(s, "keyWindow"; Id);
                }
                if w.is_null() {
                    let ws: Id = send!(s, "windows"; Id);
                    w = send!(ws, "firstObject"; Id);
                }
                if !w.is_null() && (best.is_null() || (active && !best_active)) {
                    best = w;
                    best_active = active;
                }
            }
            if best.is_null() {
                return NIL;
            }
            let mut vc: Id = send!(best, "rootViewController"; Id);
            while !vc.is_null() {
                let next: Id = send!(vc, "presentedViewController"; Id);
                if next.is_null() || send!(next, "isBeingDismissed"; u8) != 0 {
                    break;
                }
                vc = next;
            }
            vc
        }
    }

    pub fn ask(
        id: usize,
        title: &str,
        message: &str,
        text: &str,
        placeholder: &str,
        confirm: &str,
        dismiss: &str,
    ) -> bool {
        unsafe {
            let vc = presenter();
            if vc.is_null() {
                return false;
            }
            let alert: Id = send!(class("UIAlertController"),
                "alertControllerWithTitle:message:preferredStyle:",
                nsstring(title) => Id, nsstring(message) => Id, 1isize => isize; Id);
            if alert.is_null() {
                return false;
            }
            send!(alert, "addTextFieldWithConfigurationHandler:", NIL => Id; ());
            let fields: Id = send!(alert, "textFields"; Id);
            let field: Id = send!(fields, "firstObject"; Id);
            if !field.is_null() {
                send!(field, "setText:", nsstring(text) => Id; ());
                send!(field, "setPlaceholder:", nsstring(placeholder) => Id; ());
                send!(field, "setClearButtonMode:", 1isize => isize; ());
            }
            // UIKit keeps the alert alive while its action handlers run.
            let a = alert as usize;
            let save = block(Shape::Object, move |_| {
                let fields: Id = send!(a as Id, "textFields"; Id);
                let field: Id = send!(fields, "firstObject"; Id);
                let text = if field.is_null() {
                    None
                } else {
                    string(send!(field, "text"; Id))
                };
                push(Event::Text(id, Some(text.unwrap_or_default())));
            });
            let skip = block(Shape::Object, move |_| push(Event::Text(id, None)));
            let action = class("UIAlertAction");
            let cancel: Id = send!(action, "actionWithTitle:style:handler:",
                nsstring(dismiss) => Id, 1isize => isize, skip => Id; Id);
            let ok: Id = send!(action, "actionWithTitle:style:handler:",
                nsstring(confirm) => Id, 0isize => isize, save => Id; Id);
            send!(alert, "addAction:", cancel => Id; ());
            send!(alert, "addAction:", ok => Id; ());
            send!(alert, "setPreferredAction:", ok => Id; ());
            send!(vc, "presentViewController:animated:completion:", alert => Id, true => bool, NIL => Id; ());
            true
        }
    }

    pub fn export(name: &str, json: String) -> bool {
        unsafe {
            let vc = presenter();
            if vc.is_null() {
                return false;
            }
            let path = std::env::temp_dir().join(name);
            if let Err(e) = std::fs::write(&path, json.as_bytes()) {
                push(Event::Export(Some(Err(e.to_string()))));
                return true;
            }
            let url: Id = send!(class("NSURL"), "fileURLWithPath:", nsstring(&path.to_string_lossy()) => Id; Id);
            let items: Id = send!(class("NSArray"), "arrayWithObject:", url => Id; Id);
            let sheet: Id = send!(class("UIActivityViewController"), "alloc"; Id);
            let sheet: Id = send!(sheet, "initWithActivityItems:applicationActivities:", items => Id, NIL => Id; Id);
            if sheet.is_null() {
                return false;
            }
            let done = block(Shape::Activity, |completed| {
                push(Event::Export((completed != 0).then_some(Ok(()))))
            });
            send!(sheet, "setCompletionWithItemsHandler:", done => Id; ());
            let pop: Id = send!(sheet, "popoverPresentationController"; Id);
            if !pop.is_null() {
                let view: Id = send!(vc, "view"; Id);
                send!(pop, "setSourceView:", view => Id; ());
                // Struct returns need objc_msgSend_stret on x86_64 simulators.
                #[cfg(target_arch = "aarch64")]
                {
                    let b: Rect = send!(view, "bounds"; Rect);
                    let centre = Rect {
                        x: b.x + b.w / 2.0,
                        y: b.y + b.h / 2.0,
                        w: 0.0,
                        h: 0.0,
                    };
                    send!(pop, "setSourceRect:", centre => Rect; ());
                    send!(pop, "setPermittedArrowDirections:", 0usize => usize; ());
                }
            }
            send!(vc, "presentViewController:animated:completion:", sheet => Id, true => bool, NIL => Id; ());
            send!(sheet, "release"; ());
            true
        }
    }
}

#[cfg(target_os = "macos")]
mod ui {
    use super::rt::*;
    use super::{push, Event};

    #[link(name = "AppKit", kind = "framework")]
    extern "C" {}

    #[repr(C)]
    #[derive(Clone, Copy)]
    struct Rect {
        x: f64,
        y: f64,
        w: f64,
        h: f64,
    }

    const ALERT_FIRST_BUTTON: isize = 1000;
    const MODAL_OK: isize = 1;

    /// A window to hang a sheet from; nil means run the panel app-modal.
    unsafe fn window() -> Id {
        unsafe {
            let app: Id = send!(class("NSApplication"), "sharedApplication"; Id);
            if app.is_null() {
                return NIL;
            }
            let mut w: Id = send!(app, "keyWindow"; Id);
            if w.is_null() {
                w = send!(app, "mainWindow"; Id);
            }
            if w.is_null() {
                let ws: Id = send!(app, "windows"; Id);
                w = send!(ws, "firstObject"; Id);
            }
            if !w.is_null() && !send!(w, "attachedSheet"; Id).is_null() {
                return NIL;
            }
            w
        }
    }

    pub fn ask(
        id: usize,
        title: &str,
        message: &str,
        text: &str,
        placeholder: &str,
        confirm: &str,
        dismiss: &str,
    ) -> bool {
        unsafe {
            let alert: Id = send!(class("NSAlert"), "alloc"; Id);
            let alert: Id = send!(alert, "init"; Id);
            if alert.is_null() {
                return false;
            }
            send!(alert, "setMessageText:", nsstring(title) => Id; ());
            send!(alert, "setInformativeText:", nsstring(message) => Id; ());
            send!(alert, "addButtonWithTitle:", nsstring(confirm) => Id; Id);
            send!(alert, "addButtonWithTitle:", nsstring(dismiss) => Id; Id);
            let field: Id = send!(class("NSTextField"), "alloc"; Id);
            let field: Id = send!(field, "initWithFrame:", Rect { x: 0.0, y: 0.0, w: 320.0, h: 24.0 } => Rect; Id);
            send!(field, "setStringValue:", nsstring(text) => Id; ());
            send!(field, "setPlaceholderString:", nsstring(placeholder) => Id; ());
            send!(alert, "setAccessoryView:", field => Id; ());
            send!(alert, "layout"; ());
            let panel: Id = send!(alert, "window"; Id);
            send!(panel, "setInitialFirstResponder:", field => Id; ());

            let (a, f) = (alert as usize, field as usize);
            let finish = move |response: usize| {
                let text = if response as isize == ALERT_FIRST_BUTTON {
                    Some(string(send!(f as Id, "stringValue"; Id)).unwrap_or_default())
                } else {
                    None
                };
                push(Event::Text(id, text));
                // Autorelease: AppKit may still touch the alert after this returns.
                send!(f as Id, "autorelease"; Id);
                send!(a as Id, "autorelease"; Id);
            };
            let w = window();
            if w.is_null() {
                let response: isize = send!(alert, "runModal"; isize);
                finish(response as usize);
            } else {
                let handler = block(Shape::Integer, finish);
                send!(alert, "beginSheetModalForWindow:completionHandler:", w => Id, handler => Id; ());
            }
            true
        }
    }

    pub fn export(name: &str, json: String) -> bool {
        unsafe {
            let panel: Id = send!(class("NSSavePanel"), "savePanel"; Id);
            if panel.is_null() {
                return false;
            }
            send!(panel, "retain"; Id);
            send!(panel, "setNameFieldStringValue:", nsstring(name) => Id; ());
            send!(panel, "setCanCreateDirectories:", true => bool; ());
            let p = panel as usize;
            let finish = move |response: usize| {
                let panel = p as Id;
                let result = if response as isize == MODAL_OK {
                    let url: Id = send!(panel, "URL"; Id);
                    let path = if url.is_null() {
                        None
                    } else {
                        string(send!(url, "path"; Id))
                    };
                    Some(match path {
                        Some(path) => {
                            std::fs::write(&path, json.as_bytes()).map_err(|e| e.to_string())
                        }
                        None => Err("无效的保存位置".into()),
                    })
                } else {
                    None
                };
                push(Event::Export(result));
                send!(panel, "autorelease"; Id);
            };
            let w = window();
            if w.is_null() {
                let response: isize = send!(panel, "runModal"; isize);
                finish(response as usize);
            } else {
                let handler = block(Shape::Integer, finish);
                send!(panel, "beginSheetModalForWindow:completionHandler:", w => Id, handler => Id; ());
            }
            true
        }
    }
}

#[cfg(not(any(target_os = "macos", target_os = "ios", target_os = "visionos")))]
mod ui {
    pub fn ask(_: usize, _: &str, _: &str, _: &str, _: &str, _: &str, _: &str) -> bool {
        false
    }
    pub fn export(_: &str, _: String) -> bool {
        false
    }
}

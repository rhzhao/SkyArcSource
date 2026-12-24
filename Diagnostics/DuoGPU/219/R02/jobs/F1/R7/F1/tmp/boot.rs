// Only a verified A build lives for the process. A companion failure or a
// temporary loader error is never installed as a process-wide Result::Err.
struct Ordinary {
    mode: Mode,
    available: [bool; 6],
    scene_seal: OnceLock<String>,
}
static ORDINARY: OnceLock<Ordinary> = OnceLock::new();
static START: Mutex<()> = Mutex::new(());

type Epoch = (u64, u64); // immutable world and table versions, never A's count digest
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Programs {
    available: [bool; 6],
    resource: Epoch,
    companion_seal: [Option<Binding>; 3],
}
impl Programs {
    fn plain(a: &Ordinary, resource: Epoch) -> Self {
        Self { available:a.available, resource, companion_seal:[None;3] }
    }
}

// One attempt per verified resource generation. A reservation exposes only A
// while the build runs. No callbacks or compilation under this state lock.
#[derive(Clone, Copy)]
struct Attempt {
    view: Programs,
    claimed: bool,
}
static ACTIVE: Mutex<Option<Attempt>> = Mutex::new(None);

fn healthy(a: &Ordinary) -> Result<(),String> {
    for (i,lib) in ALL.into_iter().enumerate() {
        if (a.available[i] && !frozen_a(lib))
            || (!a.available[i] && lab::actual_for(i as u8) != "-") {
            return Err("incompatible ordinary snapshot".into());
        }
    }
    if lab::actual() != "A" || !lab::partial().is_empty() {
        return Err("partial ordinary libraries".into());
    }
    if a.scene_seal.get().is_some_and(|s| s != &lab::seal()) {
        return Err("ordinary seal drift".into());
    }
    Ok(())
}

fn start(mode:Mode, build:&mut impl FnMut(Kind,Lib,&str)->Result<(),String>)
    -> Result<&'static Ordinary,String>
{
    if let Some(a)=ORDINARY.get() {
        healthy(a)?;
        return Ok(a);
    }
    let _start=START.try_lock().map_err(|_| "ordinary A not ready")?;
    if let Some(a)=ORDINARY.get() {
        healthy(a)?;
        return Ok(a);
    }
    for lib in ALL {
        ordinary(lib, A_INPUT[lib_id(lib) as usize].0)?;
    }
    let mut loaded = [false; 6];
    let mut load = |lib| {
        let id = lib_id(lib) as usize;
        let src = A_INPUT[id].0;
        let result = picked(lib, src, |s| build(Kind::Ordinary, lib, s));
        if result.is_ok() {
            if !frozen_a(lib) {
                return Err("invalid ordinary record".into());
            }
            loaded[id] = true;
        } else if !lab::lib_sha(id as u8).is_empty() {
            return Err("unexpected frozen winner".into());
        }
        result
    };
    load(Lib::Raster)?;
    load(Lib::Hardware)?;
    if load(Lib::Nocturnal).is_err() {
        let _ = load(Lib::Night);
    }
    if load(Lib::Daylight).is_ok() {
        let _ = load(Lib::ClearDusk);
    }
    let a=Ordinary {mode,available:loaded,scene_seal:OnceLock::new()};
    healthy(&a)?;
    ORDINARY.set(a).map_err(|_| "ordinary collision")?;
    Ok(ORDINARY.get().unwrap())
}

fn boot(mode:Mode, scene:Option<&Publication>,
        build:impl FnMut(Kind,Lib,&str)->Result<(),String>) -> Result<Programs,String> {
    prepare(mode,scene,pair,build)
}

fn prepare(mode:Mode,scene:Option<&Publication>,
    mut lookup:impl FnMut(Lib,Mode)->Option<&'static Pair>,
    mut build:impl FnMut(Kind,Lib,&str)->Result<(),String>) -> Result<Programs,String> {
    let a=start(mode,&mut build)?;
    let Some((scene,resource))=scene.and_then(|s|s.epoch().map(|e|(s,e))) else {
        return Ok(Programs::plain(a,(0,0)));
    };
    let plain=Programs::plain(a,resource);
    if lab::resources().is_empty() {return Ok(plain);}
    let sealed=a.scene_seal.get_or_init(lab::seal);
    healthy(a)?;
    {
        let Ok(mut current)=ACTIVE.lock() else {return Ok(plain);};
        if let Some(x)=*current {
            if resource < x.view.resource { return Ok(plain); }
            if resource == x.view.resource {
                if mode != a.mode { return Ok(plain); }
                if x.claimed { return Ok(x.view); }
            }
        }
        // Invalidate older bindings even if this caller asked for the wrong
        // mode. A mismatch never claims the attempt for the configured mode.
        *current=Some(Attempt{view:plain,claimed: mode == a.mode});
        if mode != a.mode || mode == Mode::Off { return Ok(plain); }
    }
    let mut next=plain;
    for lib in [Lib::Hardware,Lib::Daylight,Lib::ClearDusk] {
        let id=lib_id(lib) as usize;
        if !a.available[id] { continue; }
        // Treat unavailable rows, wrong source/label and build errors alike.
        // A partly assembled set is never advertised to the consumer.
        let Some(row)=lookup(lib,mode).filter(|r|Some(*r)==pair(lib,mode)) else {
            healthy(a)?;
            return Ok(plain);
        };
        let result=build(Kind::Companion,lib,row.companion);
        healthy(a)?;
        if result.is_err() || scene.epoch()!=Some(resource) {return Ok(plain);}
        next.companion_seal[id-1]=Some(Binding::from_row(row,resource));
    }
    healthy(a)?;
    if *sealed != lab::seal() {return Err("ordinary changed during companion build".into());}
    let Ok(mut current)=ACTIVE.lock() else {return Ok(plain);};
    let Some(x)=current.as_mut() else {return Ok(plain);};
    // A later generation may have finished during a callback. No late writes.
    if x.view != plain || !x.claimed || scene.epoch()!=Some(resource) {return Ok(plain);}
    x.view=next;
    Ok(next)
}



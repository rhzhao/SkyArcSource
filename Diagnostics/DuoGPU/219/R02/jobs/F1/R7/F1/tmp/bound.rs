pub(super) fn bound(b: Binding) -> bool {
    let Some(a)=ORDINARY.get() else {return false;};
    let Some(&lib)=ALL.get(b.library as usize) else {return false;};
    let Some(row)=pair(lib,a.mode) else {return false;};
    if healthy(a).is_err() || a.scene_seal.get().is_none() || !a.available[b.library as usize]
        || lab::lib_sha(b.library)!=b.ordinary_sha
        || Binding::from_row(row,b.resource)!=b {return false;}
    let Ok(current)=ACTIVE.lock() else { return false; };
    current.is_some_and(|c|c.claimed && c.view.resource==b.resource
              && c.view.companion_seal[b.library as usize-1]==Some(b))
}


from pathlib import Path
import os
p=Path(os.environ['E'])/'macProbe/graphics/src/apple/scene.rs'
src=p.read_text()
def edit(a,b):
    global src
    assert src.count(a)==1,a
    src=src.replace(a,b)
edit('        let mut sea =','''        let keep=|key:&str| std::env::var_os(key).is_none();
        if !keep("NO_REFLECT") { u.atmosphere[3]=0.; }
        let mut sea =''')
edit('        for i in sea {','        for i in sea.filter(|_| keep("NO_SEA")) {')
edit('        for (tile, m) in fine {','        for (tile, m) in fine.into_iter().filter(|_|keep("NO_GROVE")) {')
edit('        for m in &self.city {\n            e.set_render_pipeline_state(if m.facade', '''        for m in self.city.iter().filter(|m|keep("NO_CITY") && if m.facade {keep("NO_FACADE")} else {keep("NO_TOWN")}) {
            e.set_render_pipeline_state(if m.facade''')
edit('        for (_, m) in &fine {','        for (_, m) in fine.iter().filter(|_|keep("NO_LAND")) {')
edit('        let clip = planes(v.vp);','''        if std::env::var_os("REFRESH").is_some(){self.rects.clear();}
        let clip = planes(v.vp);''')
p.write_text(src)

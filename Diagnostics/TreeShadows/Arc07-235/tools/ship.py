from patchlib import change,Path
change('src/world.rs','mod reflection;','mod reflection;\npub(crate) mod vessels;')
change('src/world.rs','pub struct Mesh {','pub struct Mesh {\n    pub(crate) vessels: Vec<vessels::Vessel>,')
change('src/harbour.rs','if id == 1 { 9. } else { 4. },\n        );','if id == 1 { 9. } else { 4. },\n        );\n        if id >= 4 { crate::world::vessels::register(m, start); }')
change('src/harbour/marina.rs','            kit.add(target, boat);','            let start = target.indices.len();\n            kit.add(target, boat);\n            crate::world::vessels::register(target, start);')
change('src/world/reflection.rs','let mut end = CELLS;\n        for h in &mut data {','super::vessels::append(&mut data, &self.vessels, self.bake);\n        let mut end = data.len();\n        for h in &mut data[..CELLS] {')

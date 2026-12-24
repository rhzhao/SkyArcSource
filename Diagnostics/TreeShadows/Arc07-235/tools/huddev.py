from patchlib import change,Path
import sys,subprocess,os
D=Path(__file__).resolve().parents[1]
tag,src=sys.argv[1:]
subprocess.run([sys.executable,str(D/'tools/qa.py'),tag,'dev',src],check=True)
os.chdir(D/tag/'graphics/src')
change('gpu/tree_run.rs','renderer.draw(&self.gpu, &mut encoder, &self.view, session, settings, None);','''let hud=crate::hud::Hud::new(&self.gpu);
        let overlay=Some(hud.prepare(&self.gpu, session, settings, (self.size,0)));
        renderer.draw(&self.gpu, &mut encoder, &self.view, session, settings, overlay);''')
change('test235.rs','save(&root.join(f[1]),&data);','save(&root.join("166-ui.png"),&data);')

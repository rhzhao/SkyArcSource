from pathlib import Path
import difflib
out=Path('reports/dev165')
p=Path('/tmp/sky165')
oldfiles={'platform/Apple/install-duo.py':'initial-installer.py','platform/Apple/check-duo.py':'initial-check.py','Architecture/DevelopmentCycle.md':'initial-cycle.md'}
def patch(files,directory,output):
    with (out/output).open('w') as f:
        for path in files:
            before=p/oldfiles[path] if path in oldfiles else p/'pristine'/path
            after=directory/path
            x=before.read_text() if before.exists() else ''
            y=after.read_text()
            assert x!=y,path
            print('diff --git a/'+path+' b/'+path,file=f)
            if not before.exists():
                print('new file mode 100644',file=f)
            for line in difflib.unified_diff(x.splitlines(True),y.splitlines(True),'a/'+path if before.exists() else '/dev/null','b/'+path):
                f.write(line)
                if not line.endswith('\n'):
                    f.write('\n\\ No newline at end of file\n')
base=['graphics/src/gpu.rs','graphics/src/gpu/benchmark.rs']
files=base+['graphics/'+k for k in ['Cargo.toml','native_shaders.rs','shaders/facade.wgsl','src/apple/geometry.rs','src/apple/scene.rs','src/gpu/crowns.rs','src/main.rs','src/world/survey.rs','src/world/water.rs','src/world.rs']]
patch(sorted(files+list(oldfiles)+['Architecture/RenderOptimizations.md']),Path('.'),'changes.patch')
patch(base,p/'before','baseline-harness.patch')

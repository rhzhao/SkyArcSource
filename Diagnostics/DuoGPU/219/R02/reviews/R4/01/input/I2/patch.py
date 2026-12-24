"""I2 R4. Import from assembly only. Pure transformations are CPU-testable."""
import hashlib
import os
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
APPLE = 'graphics/src/apple/'
HOST = 'platform/Apple/'
TRIAL, ROUTE, RENDER = (APPLE + p for p in ('trial.rs','route/nora.rs','render.rs'))
FLIGHT, NORA, METER = (HOST + p for p in ('duo-flight.py','duo-nora.py','duo-meter-export.py'))
HOOK_MARKERS = {RENDER: ['// I2-219 submission','// I2-220 postcommit',
                         't.submitting(&self.submitted);','t.committed219();']}
SHA = {
    TRIAL: 'af9ab82f4daa3585acf1fe8f08956a309dd085bb429281e6676649ce7c15d8ab',
    ROUTE: '4d89f16a4a1a1ba93cc52c95e61ebf5ff981c0d90458a77728bbc0f2d0bb601e',
    RENDER: '0b7255fa869ecfae01d9d0e8aa4b10f0c3a34d09b927949d0a5c24beb9c27479',
    FLIGHT: '4e19dcc0bf64994a9c36830539ece6ef8fce3fea4be5f4b8c1441b610988dd6d',
    NORA: '36c6fc3fae7031379a85f8abdb170302b9d3073b5ff19b29870e65a9fb7aef5f',
}


def sub(src, old, new):
    if src.count(old) != 1:
        raise ValueError('I2 anchor drift: ' + repr(old[:90]))
    return src.replace(old, new)


def trial(src):
    src = sub(src, '    telemetry: Vec<String>,', '''    telemetry: Vec<String>,
    probe219: Option<Probe219>,
    expected_quality219: u8,''')
    start = src.index('            if args.iter().any(|a| matches!(a.as_str(), "--only-shot"')
    end = src.index('        } else {', start)
    src = sub(src, src[start:end], '''            let unique = |key: &str| {
                let n = args.iter().filter(|v| v.as_str() == key).count();
                n == 0 || (n == 1 && arg(key).is_some_and(|v| !v.starts_with("--")))
            };
            if !["--duo", "--quality", "--only-period", "--run", "--experiment219"].iter().all(|k| unique(k))
                || !matches!(arg("--quality").unwrap_or("1"), "1" | "2")
                || !matches!(arg("--only-period").unwrap_or("1"), "0" | "1")
                || args.iter().any(|a| matches!(a.as_str(),
                    "--only-shot" | "--photo-weather" | "--mist-test" | "--full-mirror" |
                    "--period" | "--rt-off" | "--verify" | "--verify-tour" | "--meter" |
                    "--arc49" | "--drone" | "--map" | "--experiment218" | "--cold"))
                || (mode == "nora" && arg("--experiment219") == Some("GP"))
            {
                eprintln!("Duo save error invalid Nora arguments");
                return None;
            }
            Some(arg("--only-period").unwrap_or("1").parse::<u8>().ok()?)
''')
    src = sub(src, '''        let path = PathBuf::from(std::env::var_os("HOME")?)''', '''        let auto;
        let label = if nora.is_some() && arg("--run").is_none() {
            auto = format!("nora-{}", std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH).ok()?.as_nanos());
            auto.as_str()
        } else {
            if nora.is_some() && arg("--run") != Some(label) {
                eprintln!("Duo save error invalid run label");
                return None;
            }
            label
        };
        let path = PathBuf::from(std::env::var_os("HOME")?)''')
    src = sub(src, '        if let Err(e) = fs::create_dir_all(&path) {', '''        // Never let a failed or late capture reuse another run's files.
        if nora.is_some() {
            if let Err(e) = fs::create_dir_all(path.parent()?).and_then(|_|fs::create_dir(&path)) {
                eprintln!("Duo save error Nora directory: {e}");
                return None;
            }
        } else if let Err(e) = fs::create_dir_all(&path) {''')
    src = sub(src, '            telemetry: vec![],', '''            telemetry: vec![],
            probe219: nora.map(|_| Probe219::new(args,label,mode)),
            expected_quality219: arg("--quality").and_then(|q| q.parse().ok()).unwrap_or(1),''')
    src = sub(src, '        self.period = period;\n        self.local = if self.frames.is_empty()', '''        if s.weather != 0 || s.visibility != 0 || s.is_arc49() || s.is_quad() {
            self.interrupted = true;
            return false;
        }
        self.period = period;
        self.local = if self.frames.is_empty()''')
    src = sub(src, 'if ready && self.checked.is_none_or(|prev| now.duration_since(prev).as_secs_f32() >= 0.5) {',
              'if ready && self.nora.is_none() && self.checked.is_none_or(|prev| now.duration_since(prev).as_secs_f32() >= 0.5) {')
    src = sub(src, '                self.thermal = (msg_send![info, thermalState], msg_send![info, isLowPowerModeEnabled]);',
              '''                let low:objc::runtime::BOOL=msg_send![info, isLowPowerModeEnabled];
                self.thermal = (msg_send![info, thermalState], (low!=objc::runtime::NO) as i8);''')
    src = sub(src, '    fn flush(&self) -> io::Result<()> {', """    fn flush(&self) -> io::Result<()> {
        // Snapshot each row once. No lock survives the collection.
        let stamps: Vec<Stamp> = self.frames.iter().map(|r| *r.stamp.lock().unwrap()).collect();""")
    src = sub(src, '                std::slice::from_ref(row),', """                std::slice::from_ref(row),
                &[*row.stamp.lock().unwrap()],""")
    src = sub(src, 'rows: &[Row]) -> io::Result<()>', 'rows: &[Row], stamps: &[Stamp]) -> io::Result<()>')
    src = sub(src, """        for r in rows {
            let s = *r.stamp.lock().unwrap();""", """        for (i,(r,s)) in rows.iter().zip(stamps).enumerate() {
            let adjusted;
            let prefix = if let Some(probe) = &self.probe219 {
                // Prefix contains the 218 survey fields. Nora samples come
                // from this row's post-commit observation.
                let sub = &probe.submissions[i];
                let mut fields: Vec<_> = r.prefix.split(',').collect();
                let heat = sub.thermal.to_string();
                let low = sub.low_power.to_string();
                fields[17] = &heat;
                fields[18] = &low;
                adjusted = fields.join(",");
                adjusted.as_str()
            } else { r.prefix.as_str() };""")
    src = sub(src, '                r.prefix,', '                prefix,')
    src = sub(src, '        if v.pose.arc49 != self.airframe {', '''        if let Some(period) = self.nora {
            let q=self.expected_quality219;
            let size=if q==1 {[1536,1081]} else {[2853,2007]};
            let lib=if q==1 {2+period} else {1};
            if v.quality!=q || v.period!=period || v.preview || v.map || !v.rays || fx!=(q==1)
                || self.sample218.library!=lib || input!=size || out!=[2853,2007]
                || [base.width() as u32,base.height() as u32]!=out
                || [drawable.texture().width() as u32,drawable.texture().height() as u32]!=out
            {
                eprintln!("Duo Nora mismatch q={} period={} rt={} fx={} lib={} {:?} -> {:?}",
                    v.quality,v.period,v.rays,fx,self.sample218.library,input,out);
                self.interrupted=true;
            }
        }
        if v.pose.arc49 != self.airframe {''')
    src = sub(src, '                eprintln!("Nora startup_ms={:.3}", now.duration_since(start).as_secs_f64() * 1000.);',
              '''                let startup=now.duration_since(start).as_secs_f64()*1000.;
                if let Some(probe)=&mut self.probe219 {
                    probe.meta["startup_ms"]=startup.into();
                    probe.meta["gpu"]=d.name().to_string().into();
                    probe.meta["period"]=v.period.into();
                    probe.meta["quality"]=v.quality.into();
                }
                eprintln!("Nora startup_ms={startup:.3}");''')
    src = sub(src, '        let dest = dir.join(format!("{:02}.png", self.id));',
              '''        let dest = if self.nora.is_some() {
            dir.join(format!("Nora-{:02}.png",self.id))
        } else {
            dir.join(format!("{:02}.png",self.id))
        };''')
    src = sub(src, '''            writeln!(out,"serial,id,t,uploads,charged_bytes,planar,cx,cy,cz,agl,gear,shot,aircraft,throttle")?;
            for line in &self.telemetry { writeln!(out,"{line}")?; }''', '''            let probe=self.probe219.as_ref().ok_or_else(||io::Error::other("missing Nora probe"))?;
            if probe.submissions.len()!=self.frames.len() {
                return Err(io::Error::other("Nora submission count mismatch"));
            }
            writeln!(out,"serial,id,t,uploads,charged_bytes,planar,cx,cy,cz,agl,gear,shot,aircraft,throttle,submit_s,in_flight,battery_state,footprint_bytes,process_peak_bytes,vm_age_ms,present_seen,displayed")?;
            for ((line,sub),stamp) in self.telemetry.iter().zip(&probe.submissions).zip(&stamps) {
                let seen=stamp.present.is_some();
                let displayed=stamp.present.is_some_and(|t| t>0.);
                writeln!(out,"{line},{:.8},{},{},{},{},{:.3},{},{}",sub.time,sub.in_flight,
                    sub.battery,sub.footprint,sub.peak,sub.age_ms,seen as u8,displayed as u8)?;
            }''')
    src = sub(src, 'candidate_tris")?;', 'candidate_tris,requested,actual,library_sha256,resources,library_origin")?;')
    src = sub(src, '        let arm=super::lab218::arm();', '''        let arm=super::lab218::arm();
        let requested=super::lab218::requested();
        let requested=if requested.bytes().all(|b|b.is_ascii_alphanumeric()) {requested} else {"INVALID"};
        let actual=super::lab218::actual();
        let resources=super::lab218::resources();''')
    src = sub(src, '''            writeln!(ext,"{},{arm:?},{},{n},{b},{},{},{},{},{},{}",i+1,s.library,m as u8,
                s.hidden_sea as u8,s.batches,s.rejected,s.selected,s.triangles)?;''', '''            let sha=super::lab218::lib_sha(s.library);
            let origin=super::lab218::lib_origin(s.library);
            writeln!(ext,"{},{arm:?},{},{n},{b},{},{},{},{},{},{},{requested},{actual},{sha},{resources},{origin}",i+1,s.library,m as u8,
                s.hidden_sea as u8,s.batches,s.rejected,s.selected,s.triangles)?;''')
    src = sub(src, '        self.write_rows(self.path.join("flight.csv"), &self.frames)', '''        self.write_rows(self.path.join("flight.csv"), &self.frames, &stamps)?;
        if let Some(probe)=&self.probe219 {
            probe.save(&self.path, self.interrupted)?;
        }
        Ok(())''')
    src = sub(src, '    pub fn finished(&mut self, now: Instant) -> bool {', """    pub fn finished(&mut self, now: Instant) -> bool {
        if self.end.is_none() {
            if let Some(probe) = &mut self.probe219 { probe.finish_power(); }
        }""")
    return src + '\n' + (HERE / 'probe.rs').read_text()


def route(src):
    src = sub(src, 'PHOTOS: [usize; 4] = [150, 264, 429, 504]', 'PHOTOS: [usize; 5] = [150, 264, 429, 504, 549]')
    src = sub(src, 'LABELS: [&str; 4]', 'LABELS: [&str; 5]')
    return sub(src, '    "Nora-04 东岸越顶",', '''    "Nora-04 东岸越顶",
    "Nora-05 高楼越顶",''')


def render(src):
    return sub(src, '''        cmd.present_drawable(drawable);
        cmd.commit();''', '''        cmd.present_drawable(drawable);
        // I2-219 submission
        if let Some(t) = trial.as_mut() {
            t.submitting(&self.submitted);
        }
        cmd.commit();
        // I2-220 postcommit
        if let Some(t) = trial.as_mut() {
            t.committed219();
        }''')


# Require the ordered block as well as its four independently counted markers.
HOOK_MARKERS[RENDER].append(render('        cmd.present_drawable(drawable);\n        cmd.commit();'))


def flight(src):
    src = sub(src, "            '--quality', '1', '--duo', opts.mode, '--run', run]", """            '--quality', str(getattr(opts,'quality',getattr(opts,'q',1))), '--duo', opts.mode, '--run', run]
    if opts.mode in ('nora-stages','nora-photos') and getattr(opts,'arm','') in ('VS','VO'):
        raise RuntimeError('Install I2 ledger_patch before fixed VS/VO capture')
    if hasattr(opts,'arm'):
        args += ['--experiment219', opts.arm]
    if getattr(opts,'motion219',None):
        if opts.mode!='nora-photos' or opts.arm=='GP':
            raise ValueError('Motion requires non-GP Nora photos')
        args += ['--motion219',opts.motion219]""")


    # Pull interrupted Nora evidence after flush, then reject on validation.
    anchor = "                if any(s.startswith(('Duo done', 'Duo save error', 'Duo photo error')) for s in lines):"
    return sub(src, anchor, """                if opts.mode.startswith("nora") and any(
                        re.fullmatch(r"Duo done rows=[0-9]+ interrupted=true", s) for s in lines):
                    break
                stop = ('Duo done', 'Duo save error') if opts.mode.startswith("nora") else (
                    'Duo done', 'Duo save error', 'Duo photo error')
                if any(s.startswith(stop) for s in lines):""")


def transform(name, old):
    if name == METER:
        return (HERE / 'duo-meter-export.py').read_text()
    if hashlib.sha256(old.encode()).hexdigest() != SHA[name]:
        raise ValueError('I2 requires unchanged 218 file: ' + name)
    if name == NORA:
        return (HERE / 'duo-nora.py').read_text()
    return {TRIAL:trial, ROUTE:route, FLIGHT:flight, RENDER:render}[name](old)


def assemble(root: Path, names, undo=False):
    root = Path(root).absolute()
    if root.resolve(strict=True) != root or '..' in root.parts:
        raise ValueError("I2 requires a real clone path")
    work = D / 'work'
    if work not in root.parents or work.resolve() != work or root.relative_to(work).parts[0].casefold() in ('app','mix-dry222a','dry222a'):
        raise ValueError('Expected clone below D/work')
    if RENDER in names and not undo:
        # Same private clone and trial implementation as the I2.apply step.
        installed = root / TRIAL
        if installed.resolve() != installed or installed.stat().st_nlink!=1:
            raise ValueError('Unsafe trial path')
        trial_src=installed.read_text()
        if trial_src.count((HERE/'probe.rs').read_text())!=1 or any(trial_src.count(a)!=1 for a in (
                'fn submitting(', 'fn committed219(', 'probe219: Option<Probe219>',
                'vm_age_ms,present_seen,displayed', 'probe.save(&self.path, self.interrupted)?;')):
            raise ValueError("I2.apply must precede apply_hooks")
    plan = []
    for name in names:
        dest = root / name
        if dest.resolve() != dest or dest.is_symlink() or (dest.exists() and dest.stat().st_nlink != 1):
            raise ValueError('Not a private clone file: '+name)
        old = None if name == METER else (D / 'baseline/src218' / name).read_bytes().decode()
        if name == RENDER:
            current=dest.read_text()
            plain='        cmd.present_drawable(drawable);\n        cmd.commit();'
            hooked=render(plain)
            if hooked in current:
                if any(current.count(x)!=1 for x in ('t.submitting(', 't.committed219(')):
                    raise ValueError('Duplicate I2 call')
                if current.count('// I2-219 submission')!=1 or current.count('// I2-220 postcommit')!=1:
                    raise ValueError('Duplicate I2 hook')
                if undo:
                    plan.append((dest,sub(current,hooked,plain)))
            elif any(x in current for x in ('// I2-', 't.submitting(', 't.committed219(')) or current.count(plain)!=1:
                raise ValueError('I2 render hook drift')
            elif not undo:
                plan.append((dest,render(current)))
            continue
        new = transform(name,old)
        want, replacement = (new,old) if undo else (old,new)
        if (dest.read_bytes().decode() if dest.exists() else None) != want:
            raise ValueError('I2 drift or already applied: '+name)
        if name.endswith('.py'):
            compile(new,name,'exec')
        plan.append((dest,replacement))
    done=[]
    try:
        for dest,value in plan:
            prior=(dest,dest.read_bytes().decode(),dest.stat().st_mode & 0o777) if dest.exists() else (dest,None,None)
            if value is None:
                dest.unlink()
            else:
                atomic_write(dest,value)
            done.append(prior)
    except BaseException:
        for dest,old,mode in reversed(done):
            if old is None:
                dest.unlink(missing_ok=True)
            else:
                atomic_write(dest,old)
                dest.chmod(mode)
        raise


def atomic_write(dest,value):
    mode=dest.stat().st_mode & 0o777 if dest.exists() else 0o644
    with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as f:
        tmp=Path(f.name)
        try:
            f.write(value.encode())
            f.close()
            tmp.chmod(mode)
            os.replace(tmp,dest)
        finally:
            tmp.unlink(missing_ok=True)


FILES = (TRIAL,ROUTE,FLIGHT,NORA,METER)


def apply(root: Path):
    assemble(root,FILES)


def apply_hooks(root: Path):
    assemble(root,(RENDER,))


def revert_hooks(root: Path):
    assemble(root,(RENDER,),True)


def revert(root: Path):
    assemble(root,FILES,True)

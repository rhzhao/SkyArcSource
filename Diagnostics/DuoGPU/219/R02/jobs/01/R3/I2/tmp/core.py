from pathlib import Path
p=Path('probe.rs')
s=p.read_text()
s=''.join(l for l in s.splitlines(True) if '    live: ' not in l)
s=s.replace('_pending: &','pending: &')
a=s.index('                let live = probe')
b=s.index('\n            }',a)
s=s[:a]+'''                // The renderer retires this queue in order before checking IN_FLIGHT.
                // Callback scheduling is independent of command retirement.
                probe.pending = Some((unsafe { CACurrentMediaTime() }, pending.len() + 1));'''+s[b:]
p.write_text(s)
p=Path('patch.py')
s=p.read_text().replace('I2 R2','I2 R3')
s=s[:s.index("    src = sub(src, '        let gpu = stamp")]+s[s.index("    src = sub(src, '    fn flush"):]
s=s.replace('vm_age_ms,present_seen"', 'vm_age_ms,present_seen,displayed"').replace('let seen=stamp.present.is_some();','let seen=stamp.present.is_some();\n                let displayed=stamp.present.is_some_and(|t| t>0.);').replace('{:.3},{}",sub.time','{:.3},{},{}",sub.time').replace('seen as u8)?;', 'seen as u8,displayed as u8)?;')
s=s.replace("        args += ['--experiment219', opts.arm]", """        args += ['--experiment219', opts.arm]
    if getattr(opts,'motion219',None):
        if opts.mode!='nora-photos' or opts.arm=='GP':
            raise ValueError('Motion requires non-GP Nora photos')
        args += ['--motion219',opts.motion219]""")
s=s.replace('''        if installed.resolve() != installed or installed.read_text()!=transform(
                TRIAL,(D/'baseline/src218'/TRIAL).read_text()):''','''        if installed.resolve() != installed or installed.stat().st_nlink!=1:
            raise ValueError('Unsafe trial path')
        trial_src=installed.read_text()
        if trial_src.count((HERE/'probe.rs').read_text())!=1 or any(trial_src.count(a)!=1 for a in (
                'fn submitting(', 'fn committed219(', 'probe219: Option<Probe219>',
                'vm_age_ms,present_seen,displayed', 'probe.save(&self.path, self.interrupted)?;')):''')
s=s.replace("            if hooked in current:", """            if hooked in current:
                if any(current.count(x)!=1 for x in ('t.submitting(', 't.committed219(')):
                    raise ValueError('Duplicate I2 call')""").replace("elif '// I2-' in current or current.count(plain)!=1:", "elif any(x in current for x in ('// I2-', 't.submitting(', 't.committed219(')) or current.count(plain)!=1:")
s=s.replace('''    for dest,value in plan:
        if value is None:
            dest.unlink()  # only explicit revert of an unchanged I2 addition
        else:
            atomic_write(dest,value)''','''    done=[]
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
        raise''')
p.write_text(s)
p=Path('motion_patch.py')
s=p.read_text().replace('I2 R2','I2 R3').replace('Expected R2 trial','Expected I2 trial')
s=s.replace("    ('        writer.finish()?;', '''        writer.finish()?;", """    ('''        let mut png = png::Encoder::new(
            io::BufWriter::new(fs::File::create(&dest)?),''', '''        let mut buffer219 = io::BufWriter::new(fs::File::create(&dest)?);
        let mut png = png::Encoder::new(
            &mut buffer219,'''),
    ('        writer.finish()?;', '''        writer.finish()?;
        buffer219.flush()?;""")
p.write_text(s)

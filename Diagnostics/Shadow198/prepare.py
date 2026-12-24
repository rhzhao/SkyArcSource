from pathlib import Path
p=Path('graphics/src/apple/scene.rs');s=p.read_text()
s=s.replace('    city_ready: bool,','''    // Held until the first image only. This queue built the immutable scene.
    first_city: Option<CommandQueue>,''').replace('            city_ready: false,','            first_city: Some(q.to_owned()),')
a=s.index("fn pass<'a>"); b=s.index('    let pass = RenderPassDescriptor::new();',a)
s=s[:b]+'''    begin_pass(cmd, name, color, depth, true)
}
'''+s[a:b].replace("fn pass<'a>", "fn begin_pass<'a>").replace('    depth: Option<&TextureRef>,','    depth: Option<&TextureRef>,\n    measured: bool,')+s[b:]
s=s.replace('''    #[cfg(all(test, target_os = "macos"))]
    super::review::observe(pass, name);
    super::stages::attach(pass, name);''','''    if measured {
        #[cfg(all(test, target_os = "macos"))]
        super::review::observe(pass, name);
        super::stages::attach(pass, name);
    }''')
a=s.index('    pub(super) fn prime_first(');b=s.index('    #[cfg(all(test, target_os = "macos"))]',a)
x=s[a:b].replace('pass(cmd,','begin_pass(cmd,').replace('Some(depth)).','Some(depth), false).').replace('Some(rgb), None).','Some(rgb), None, false).').replace('Some(layer), None).','Some(layer), None, false).').replace('let e = pass(', 'let e = begin_pass(').replace('            Some(&t.depth),','            Some(&t.depth),\n            false,').replace('Early city (unpublished test)','City initialization').replace('            x: 32,\n            y: 32,\n            width: 8,\n            height: 8,','''            x: 32.min(t.image.width().saturating_sub(8)),
            y: 32.min(t.image.height().saturating_sub(8)),
            width: 8.min(t.image.width()),
            height: 8.min(t.image.height()),''').replace('        let mut count = 0;\n','').replace('                count += 1;\n','').replace('        eprintln!("PRIME_DRAW {}", count);\n','')
s=s[:a]+'''    // Submit both city layouts with the real projection and viewport. Clearing
    // textures alone, or using a different viewport, leaves first-draw outliers.
    // Scissor the fragments only. The real passes clear these private targets.
'''+x+s[b:]
a=s.index('        if !self.city_ready {'); b=s.index('        let clip = planes',a)
s=s[:a]+s[b:]
a=s.index('        let hardware = self',s.index('    pub fn encode('))
s=s[:a]+'''        if let Some(queue) = self.first_city.take() {
            // Finish before encoding the visible passes, including on a non-RT
            // device. A second encoder in the same submission is insufficient.
            let started = Instant::now();
            let before = queue.new_command_buffer();
            before.set_label("Initialize city");
            let data = frame::make(v.vp, eye, &s, session, t.size, time, 0, v.camera);
            self.prime_first(before, t, v, &data);
            before.commit();
            before.wait_until_completed();
            self.invalidate_shadows();
            eprintln!("City initialization {:?} {:?}", before.status(), started.elapsed());
        }
'''+s[a:]
p.write_text(s)
p=Path('graphics/src/apple/trial.rs')
s=p.read_text().replace('    pub photos: bool,','    pub photos: bool,\n    photo_weather: u8,').replace('            photos,\n','''            photos,
            photo_weather: match arg("--photo-weather") {
                None => 0,
                Some(s) if photos => s.parse::<u8>().ok().filter(|&n| n <= 2)?,
                _ => return None,
            },
''').replace('                    *s = Session::new(10, true);','''                    *s = Session::new(10, true);
                    if self.photos {
                        s.set_weather(self.photo_weather);
                    }''').replace('interrupted,mist_test,full_mirror")','interrupted,mist_test,full_mirror,weather")').replace('{code},{},{},{}",','{code},{},{},{},{}",').replace('                self.full_mirror as u8\n','                self.full_mirror as u8,\n                self.photo_weather\n')
p.write_text(s)
p=Path('platform/Apple/duo-flight.py')
s=p.read_text().replace('mist=None, full_mirror=False):','mist=None, full_mirror=False, weather=0):').replace("        if int(r.get('mist_test'", """        if int(r.get('weather', 0)) != weather:
            raise ValueError('Wrong weather for capture')
        if int(r.get('mist_test'""").replace('    if opts.full_mirror:',"""    if opts.photo_weather:
        args += ['--photo-weather', str(opts.photo_weather)]
    if opts.full_mirror:""").replace("    ap.add_argument('--period'", """    ap.add_argument('--photo-weather', type=int, choices=range(3), default=0)
    ap.add_argument('--period'""").replace('    ids = expected(opts.mode',"""    if opts.photo_weather and opts.mode != 'photos':
        ap.error('Weather override requires photos')
    ids = expected(opts.mode""").replace('opts.mist_test, opts.full_mirror))','opts.mist_test, opts.full_mirror, opts.photo_weather))').replace('    if build < (171','    if build < (198 if opts.photo_weather else 171').replace('full_mirror=opts.full_mirror)))','full_mirror=opts.full_mirror, weather=opts.photo_weather)))')
p.write_text(s)

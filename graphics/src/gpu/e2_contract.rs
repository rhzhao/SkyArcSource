// Run only on renderer construction. Naga resolves all local shadowing and
// aliases. Reject every mention of the binding outside the tested fragment,
// including passing its handle into a helper or reading it at another LOD.
fn known_readers(scene: &str) -> Option<()> {
    use wgpu::naga::{self, Expression, SampleLevel, ShaderStage};
    let module = naga::front::wgsl::parse_str(scene).ok()?;
    let mut bound = module.global_variables.iter().filter(|(_, global)| {
        global
            .binding
            .as_ref()
            .is_some_and(|b| (b.group, b.binding) == (2, 0))
    });
    let (handle, global) = bound.next()?;
    if bound.next().is_some() || global.name.as_deref() != Some("reflected") {
        return None;
    }
    let refers = |e: &Expression| matches!(e,Expression::GlobalVariable(id) if *id == handle);
    if module.global_expressions.iter().any(|(_, e)| refers(e))
        || module
            .functions
            .iter()
            .any(|(_, f)| f.expressions.iter().any(|(_, e)| refers(e)))
    {
        return None;
    }
    let mut reads = 0;
    let mut uses = 0;
    for entry in &module.entry_points {
        let expr = &entry.function.expressions;
        for (_, e) in expr.iter() {
            if refers(e) {
                if entry.name != "sea_fs" || entry.stage != ShaderStage::Fragment {
                    return None;
                }
                uses += 1;
            }
            if let Expression::ImageSample {
                image,
                level: SampleLevel::Exact(_),
                ..
            } = e
            {
                reads += usize::from(refers(&expr[*image]));
            }
        }
    }
    (uses == 4 && reads == 4).then_some(())
}

// Compare complete active module declarations. Discard line and nested block
// comments as whitespace, retaining boundaries between code tokens. Do not
// admit an archived copy of the original formulas hidden inside a comment.
fn code(source: &str) -> Option<String> {
    let mut raw = String::with_capacity(source.len());
    let mut chars = source.chars().peekable();
    let mut depth = 0usize;
    while let Some(c) = chars.next() {
        match (c, chars.peek().copied()) {
            ('/', Some('/')) if depth == 0 => {
                chars.next();
                chars.find(|c| matches!(c, '\u{a}'..='\u{d}' | '\u{85}' | '\u{2028}' | '\u{2029}'));
                raw.push(' ');
            }
            ('/', Some('*')) => {
                chars.next();
                depth += 1;
                raw.push(' ');
            }
            ('*', Some('/')) if depth != 0 => {
                chars.next();
                depth -= 1;
            }
            _ if depth == 0 => raw.push(c),
            _ => {}
        }
    }
    if depth != 0 {
        return None;
    }
    Some(raw.split_ascii_whitespace().collect::<Vec<_>>().join(" "))
}

fn known_facts(scene: &str) -> Option<()> {
    let s = code(scene)?;
    let mut items = Vec::new();
    let (mut at, mut depth) = (0, 0usize);
    for (i, c) in s.bytes().enumerate() {
        match c {
            b'{' => depth += 1,
            b'}' => depth = depth.checked_sub(1)?,
            b';' => {}
            _ => continue,
        }
        if depth == 0 {
            items.push(s[at..=i].trim());
            at = i + 1;
        }
    }
    if depth != 0 || !s[at..].trim().is_empty() {
        return None;
    }
    for expected in include_str!("e2_facts.txt").split("\n====\n") {
        let expected = code(expected)?;
        if items.contains(&expected.as_str()) {
            continue;
        }
        // Reviewed A2 variants encode paint.w with an occlusion tag or
        // a FACET normal marker. The
        // position, clip, local coordinates and every other branch must
        // still be identical, including the part-3.5 test.
        if !expected.starts_with("fn place(") {
            return None;
        }
        let facet = expected.replace(
            "let payload=v.c;",
            "var payload=v.c; if v.part==3.5 && v.c.w< -8192. { let code= -8192.-v.c.w; let a2key=floor(code/64.); payload.w=code-64.*a2key; normal.z= -1.-a2key; }",
        );
        if items.contains(&facet.as_str()) {
            continue;
        }
        let known=[
            ("code*.125","8."),
            ("code/64.","64."),
        ].into_iter().any(|(profile,stride)|{
            let payload=format!("var payload=v.c; var a2key=0.; if v.part==3.5 && v.c.w< -8192. {{ let code= -8192.-v.c.w; a2key=floor({profile}); payload.w=code-{stride}*a2key; }}");
            let a2=expected.replace("let payload=v.c;",&payload)
                .replace("local,v.part,vec2f(ridge,0.)","local,v.part,vec2f(ridge+a2key,0.)");
            items.contains(&a2.as_str())
        });
        if !known {
            return None;
        }
    }
    Some(())
}
fn supports(scene: &str) -> bool {
    known_facts(scene)
        .and_then(|_| known_readers(scene))
        .is_some()
}

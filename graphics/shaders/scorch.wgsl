// The burn grid is world-anchored. Leave unburned ground (including roads
// and water) untouched. Fade inside only the open edges of a burned patch,
// keeping a continuous bed of charcoal between fully burned neighbours.
fn battle_scorch(p:vec3<f32>, base:vec3<f32>) -> vec3<f32> {
    let amount = clamp(battle_char(p), 0., 1.);
    if amount <= 0. { return base; }

    let flecks = noise(p.xz * 1.48);
    let soot = noise(p.xz * .29 + vec2f(17., 53.));
    let width = .65 + 1.12 * soot + .32 * flecks;
    let local = fract(p.xz / 8.) * 8. - vec2f(4.);
    let edge = vec2f(4.) - abs(local);
    var coverage = amount;
    if edge.x < width {
        let other = battle_char(p + vec3f(sign(local.x) * 8., 0., 0.));
        coverage = mix(clamp(other, 0., amount), amount, smoothstep(0., width, edge.x));
    }
    if edge.y < width {
        let other = battle_char(p + vec3f(0., 0., sign(local.y) * 8.));
        coverage = min(coverage, mix(clamp(other, 0., amount), amount, smoothstep(0., width, edge.y)));
    }

    // Work in linear reflectance. Keep the original rock and soil detail
    // under a desaturated carbon layer with a few pale ash deposits.
    let value = dot(base, vec3f(.2126, .7152, .0722));
    let ash = smoothstep(.61, .88, .66 * soot + .34 * flecks);
    let carbon = mix(vec3f(.116, .085, .065), vec3f(.38, .35, .31), ash);
    // A soft floor preserves texture on dark soil. Cap the result against
    // the input so even black surfaces stay black without illumination.
    let charcoal = max(value, .18 + .4 * value);
    let charred = min(vec3f(value * .80), charcoal * carbon * (.77 + .46 * flecks));
    return mix(base, charred, coverage);
}

// p is the world-space stem (Surface.local in tree_fs), shared by the top,
// side and bough cards. The silhouette, alpha test and sun caster stay intact.
fn battle_tree_scorch(p:vec3<f32>, base:vec3<f32>) -> vec3<f32> {
    let amount = clamp(battle_char(p), 0., 1.);
    if amount <= 0. { return base; }
    let value = dot(base, vec3f(.2126, .7152, .0722));
    let bark = value * vec3f(.59, .31, .135);
    let charcoal = max(value, .122 + .38 * value);
    let soot = min(vec3f(value * .5), charcoal * vec3f(.151, .127, .109)
        * (.76 + .46 * noise(p.xz * .43)));
    let dry = mix(base, bark, smoothstep(0., .47, amount));
    return mix(dry, soot, smoothstep(.22, .97, amount));
}

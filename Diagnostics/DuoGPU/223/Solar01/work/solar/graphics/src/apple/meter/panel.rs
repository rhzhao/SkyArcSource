// Included in apple::ui. Use the same point-space layout and hit testing as the home menu.
fn meter_page(c: &mut Canvas, p: &super::meter::Page, (l, t, r, b): (f32, f32, f32, f32)) {
    use super::meter::Button::*;
    let k = c.k;
    let width = (c.w - l - r).min(584. * k).max(1.);
    let height = (c.h - t - b).min(348. * k).max(1.);
    let left = l + (c.w - l - r - width) * 0.5;
    let top = t + (c.h - t - b - height) * 0.5;
    let cx = left + width * 0.5;
    let margin = if width < 365. { 12. } else { 20. * k };
    let x = left + margin;
    let right = left + width - margin;
    let w = right - x;
    let line = |c: &Canvas, s: &str, wt: Wt, size: f32, cy: f32, limit: f32, col: Rgba| {
        let text = s.replace(['\r', '\n'], " ");
        let mut title = text.chars().take(72).collect::<String>();
        let mut clipped = title.len() < text.len();
        while title.len() > 1 && c.measure(&title, wt, size) > limit - 14. * k {
            title.pop();
            clipped = true;
        }
        if clipped {
            title.push('…')
        }
        c.text(&title, wt, size, cx, cy, Al::C, col);
    };
    c.round(
        R::new(0., 0., c.w, c.h),
        0.,
        Some([0.01, 0.02, 0.04, 0.58]),
        None,
    );
    c.round(
        R::new(left, top, width, height),
        20. * k,
        Some([0.045, 0.064, 0.094, 0.98]),
        Some((LINE, 1.)),
    );
    let title = if p.developer {
        "开发者"
    } else {
        "GPU 标尺"
    };
    c.text(title, Wt::Bold, 19., x, top + 30. * k, Al::L, INK);
    c.button(
        R::new(right - 96. * k, top + 8. * k, 96. * k, 44. * k),
        "返回首页",
        13.,
        if p.busy {
            Style::Disabled
        } else {
            Style::Plain
        },
        Some(Action::Meter(Back)),
    );
    if p.developer {
        line(
            c,
            "独立测试 GPU，结果只保存在本机",
            Wt::Regular,
            14.,
            top + height * 0.42,
            w,
            DIM,
        );
        let bw = w.min(260. * k);
        c.button(
            R::new(cx - bw * 0.5, top + height * 0.56, bw, 46. * k),
            "GPU 标尺",
            16.,
            Style::Primary,
            Some(Action::Meter(Open)),
        );
        return;
    }
    let foot = top + height - 18. * k;
    let by = foot - 65. * k;
    let y = top + 57. * k;
    let area = (by - y).max(100.);
    line(c, &p.status, Wt::Bold, 16., y + area * 0.13, w, INK);
    line(c, &p.sub, Wt::Regular, 12., y + area * 0.33, w, DIM);
    let mw = if p.paging { w - 98. } else { w };
    line(c, &p.metric, Wt::Medium, 14., y + area * 0.60, mw, ACCENT);
    line(c, &p.detail, Wt::Regular, 12., y + area * 0.81, mw, DIM);
    if p.paging {
        for (xx, label, button) in [(x, "‹", Previous), (right - 44., "›", Next)] {
            c.button(
                R::new(xx, y + area * 0.70 - 22., 44., 44.),
                label,
                21.,
                Style::Plain,
                Some(Action::Meter(button)),
            )
        }
    }
    let gap = 8. * k;
    let bw = (w - gap * 3.) / 4.;
    for (i, (label, button, enabled)) in [
        ("快测", Quick, !p.busy),
        ("完整", Full, !p.busy),
        ("停止", Stop, p.busy),
        ("导出", Export, p.export),
    ]
    .into_iter()
    .enumerate()
    {
        let style = if !enabled {
            Style::Disabled
        } else if matches!(button, Quick | Stop) {
            Style::Primary
        } else {
            Style::Plain
        };
        c.button(
            R::new(x + i as f32 * (bw + gap), by, bw, 44. * k),
            label,
            14.,
            style,
            Some(Action::Meter(button)),
        );
    }
    line(c, &p.footer, Wt::Regular, 11., foot, w, FAINT);
}

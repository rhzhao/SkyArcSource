#[cfg(all(any(test, feature = "x"), target_os = "ios"))]
fn real() {
    let q = d.new_command_queue();
    helper::count(q);
}

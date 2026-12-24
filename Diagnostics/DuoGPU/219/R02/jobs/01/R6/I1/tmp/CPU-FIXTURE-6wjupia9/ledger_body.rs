#[derive(Default)]
struct Ledger {
    created: Cell<u64>,
    live: Cell<u64>,
    peak: Cell<u64>,
}
struct Owned<T> {
    value: Option<T>,
    ledger: Rc<Ledger>,
}
impl Ledger {
    fn keep<T>(self: &Rc<Self>, value: T) -> Owned<T> {
        self.created.set(self.created.get() + 1);
        self.live.set(self.live.get() + 1);
        self.peak.set(self.peak.get().max(self.live.get()));
        Owned {
            value: Some(value),
            ledger: self.clone(),
        }
    }
}
impl<T> Deref for Owned<T> {
    type Target = T;
    fn deref(&self) -> &T {
        self.value.as_ref().expect("owned while in scope")
    }
}
impl<T> Drop for Owned<T> {
    fn drop(&mut self) {
        drop(self.value.take());
        self.ledger.live.set(self.ledger.live.get() - 1);
    }
}


        OPEN.store(false, Release);
        let count = r.next.load(Acquire);
        for (i, slot) in r.slots[..index].iter().enumerate() {
            let Some((s, e)) = slot.get() else { return };
            let Ok(mut v) = serde_json::to_value(e) else {
                return;
            };
            match e {
                Event::Ready => {
                    v["lab"] =
                        serde_json::from_str::<Value>(&lab218::meta_json()).unwrap_or_default()
                }
                Event::Load => {
                    v["detail"] =
                        serde_json::from_str::<Value>(&lab218::load_json()).unwrap_or_default()
                }
                _ => {}
            }
            v["s"] = (*s).into();
            v["seq"] = i.into();
            v["run"] = r.run.as_str().into();
            eprintln!("DuoMap219 {v}");
        }
        let end =
            json!({"s":now(),"event":"end","run":r.run,"seq":index,"reserved":count,"stop":stop});
        eprintln!("DuoMap219 {end}");
    }

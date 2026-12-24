from patchlib import change
change('graphics/src/session.rs','        let p = point(a).lerp(point(b), t);','''        let mut p = point(a).lerp(point(b), t);
        if self.parked() {
            // A weighted sum of two equal map coordinates can still move
            // one float ULP as the frame fraction changes. Keep suspension
            // travel continuous, but take both fixed axes from the stop.
            let stop = point(b);
            p.x = stop.x;
            p.z = stop.z;
        }''')

{if let Some(notice) = meter_notice.filter(|_| self.scene.is_some() && session.is_none() && !v.map) {
            // Loading shells never arm or defer the first 3D receipt.
            if self.ui.pending.is_none() {
                notice.attach(drawable, out);
            } else {
                // A submitted drawable with a pending HUD is not a menu receipt.
                notice.unsubmitted();
            }
        }
        }
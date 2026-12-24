use sky_aero::{Aircraft, Launch, Profile};

fn aircraft(profile: Profile) -> Aircraft {
    let mut a = Aircraft::launch(Launch {
        xyz: [0., 1000., 0.],
        heading_deg: 0.,
        speed: 180.,
        ground_y: 0.,
        grounded: false,
        fuel_fraction: 0.5,
        temperature_delta: 0.,
    })
    .unwrap();
    a.handling(profile);
    a
}

#[test]
fn jsbsim_dry_air_matrix() {
    let mut model = aircraft(Profile::Sim);
    let mut old = aircraft(Profile::Legacy);
    let mut errors = [0f64; 5];
    let mut max_relative = [0f64; 5];
    let mut before = [0f64; 5];
    let mut count = 0;
    for line in include_str!("jsbsim.csv").lines().skip(1) {
        let row: Vec<f64> = line.split(',').map(|s| s.parse().unwrap()).collect();
        assert_eq!(row.len(), 8);
        let [alt, mach, delta] = [row[0] as f32, row[1] as f32, row[2] as f32];
        model.temperature(delta).unwrap();
        old.temperature(delta).unwrap();
        let measured = model.airdata(alt, mach).unwrap();
        let baseline = old.airdata(alt, mach).unwrap();
        for i in 0..5 {
            let e = (measured[i] as f64 - row[i + 3]).abs();
            assert!(e.is_finite());
            errors[i] = errors[i].max(e);
            max_relative[i] = max_relative[i].max(e / row[i + 3]);
            before[i] = before[i].max((baseline[i] as f64 - row[i + 3]).abs());
        }
        count += 1;
    }
    println!("JSBSim {count} samples max absolute (T,p,rho,a,CAS) before {before:?} now {errors:?}, max relative {max_relative:?}");
    assert_eq!(count, 39);
    for e in max_relative {
        assert!(e < 0.0001);
    }
}

#[test]
fn standard_geometric_altitudes() {
    // US Standard Atmosphere 1976, SI table 1 at pdas.com/bigtables.html.
    let samples = [
        [5000., 255.676, 54048., 0.73643, 320.55],
        [10000., 223.252, 26500., 0.41351, 299.53],
        [15000., 216.650, 12112., 0.19476, 295.07],
        [20000., 216.650, 5529.3, 0.088910, 295.07],
        [25000., 221.552, 2549.2, 0.040084, 298.39],
        [30000., 226.509, 1197., 0.018410, 301.71],
        [35000., 236.513, 574.59, 0.0084634, 308.30],
        [40000., 250.350, 287.14, 0.0039957, 317.19],
    ];
    let model = aircraft(Profile::Arcade);
    for [alt, t, p, rho, a] in samples {
        let values = model.airdata(alt, 0.).unwrap();
        for (m, want) in values.into_iter().zip([t, p, rho, a]) {
            assert!(
                (m / want - 1.).abs() < 0.0001,
                "at {alt} m got {m}, expected {want}"
            );
        }
        assert_eq!(values[4], 0.);
    }
}

#[test]
fn humid_air_and_validation() {
    let mut model = aircraft(Profile::Sim);
    let dry = model.airdata(0., 0.6).unwrap();
    model.environment([1., 0., 0.], 0.78).unwrap();
    let wet = model.airdata(0., 0.6).unwrap();
    assert!(wet[2] < dry[2] && wet[3] > dry[3]);
    assert!((wet[2] - 1.219).abs() < 0.0002);
    assert_eq!(wet[4], dry[4]);
    assert_eq!(model.density(0.), wet[2]);
    assert!(model.airdata(f32::NAN, 0.).is_err());
    assert!(model.airdata(0., -1.).is_err());
    assert!(model.environment([0., 0., f32::INFINITY], 0.4).is_err());
    assert!(model.environment([0.; 3], 1.1).is_err());
    assert_eq!(model.airdata(0., 0.6).unwrap(), wet);
}

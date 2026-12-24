    #[test]
    fn short_page_keeps_all_even_and_odd_ranges() {
        let short=(3,2,4,false);
        let long=(2,4,4,true);
        let after=(4,4,4,true);
        assert_eq!(protected_slots([long,short,short,after].into_iter()).unwrap(),[1,3]);
        assert_eq!(protected_slots([short].into_iter()).unwrap(),[0,1]);
        assert_eq!(protected_slots([long,after].into_iter()).unwrap(),[0,0]);
        assert!(protected_slots([short,after,short].into_iter()).is_err());
        for malformed in [(3,2,4,true),(3,4,4,false),(3,2,2,false),(2,2,4,false)] {
            assert!(protected_slots([malformed].into_iter()).is_err());
        }
        for first in [0,44313,48639] {
            let args=full(first,6);
            let exempt=[1,0,2,0];
            assert!(verify_short(3,false,exempt,[0.;4],args,args).is_ok());
            assert!(verify_short(3,true,exempt,[0.;4],args,args).is_err());
            assert!(verify_short(3,false,C,Z,args,args).is_err());
            assert!(verify_short(3,false,exempt,[0.;4],args,full(first,0)).is_err());
            assert!(verify_short(3,false,[1,0,4,0],[0.;4],args,args).is_err());
        }
    }

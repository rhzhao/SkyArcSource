// One declaration drives the normal and cached constructors. Ordinary
// uploads run unchanged. A cached page has no dummy CPU Mesh or empty
// scene to inspect. Only explicitly supported fields compile here.
macro_rules! c2_geometry {
    (struct $name:ident { $( $(#[$attr:meta])* $key:ident: $ty:ty, )* }) => {
        struct $name { $( $(#[$attr])* $key: $ty, )* }
        #[cfg(all(target_os="macos",not(feature="survey143")))]
        impl $name {
            #[allow(unused_doc_comments)]
            fn page_with_buffers(
                v:w::Buffer, i:w::Buffer, format:w::IndexFormat, len:u32,
                scenery:Vec<Tile>, dry:Box<[bool]>
            )->Self{
                debug_assert_eq!(scenery.len(),dry.len());
                macro_rules! field {
                    (v)=>{v}; (i)=>{i}; (index_format)=>{format};
                    (len)=>{len}; (facade)=>{true};
                    (casters)=>{0..len}; (cut)=>{0}; (glass_start)=>{0};
                    (tiles)=>{Vec::new()}; (scenery)=>{scenery};
                    (above_water)=>{MirrorFlags{tiles:Box::new([]),scenery:dry}};
                    (pure35)=>{Box::new([])}; (stems)=>{Default::default()};
                    // These are the explicitly disabled states of the
                    // corresponding optional consumers on this route.
                    (a1_detail)=>{None}; (e2_bounds)=>{Default::default()};
                    (partitions)=>{Box::new([])}; (c6_key)=>{false};
                }
                Self { $( $(#[$attr])* $key:field!($key), )* }
            }
        }
    };
}

# LOD-02. usage: LOD_HOME=<worker dir> . env.sh
: "${LOD_HOME:?set LOD_HOME to your own worker directory}"
export CARGO_HOME=$HOME/Library/Developer/SkyArc/Rust/cargo RUSTUP_HOME=$HOME/Library/Developer/SkyArc/Rust/rustup
export PATH=$CARGO_HOME/bin:$PATH CARGO_NET_OFFLINE=true TMPDIR=$LOD_HOME/tmp
export L=$LOD_HOME K=$LOD_HOME/kit G=$LOD_HOME/engine/graphics

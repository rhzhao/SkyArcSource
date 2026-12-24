rustc --edition 2021 -Ccodegen-units=1 --test src/lib.rs -o probe && ./probe --test-threads=1 --nocapture probe_ a_lit_window

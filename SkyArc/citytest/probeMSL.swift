import Metal
if let device = MTLCreateSystemDefaultDevice() {
    do {
        let source = try String(contentsOfFile: ".build/citytest/finish.metal")
        let _ = try device.makeLibrary(source: source, options: nil)
        print("Compiled cityFinish")
    } catch { print(error) }
} else { print("No device") }

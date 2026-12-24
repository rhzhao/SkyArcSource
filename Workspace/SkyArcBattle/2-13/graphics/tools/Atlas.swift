// Build a small grayscale coverage table for the in-game instrument lettering.
import CoreText
import CoreGraphics
import Foundation
let width = 512, height = 288
var pixels = [UInt8](repeating: 0, count: width * height)
let font = CTFontCreateWithName("Menlo-Bold" as CFString, 35, nil)
pixels.withUnsafeMutableBytes { buf in
    let ctx = CGContext(data: buf.baseAddress, width: width, height: height, bitsPerComponent: 8,
                        bytesPerRow: width, space: CGColorSpaceCreateDeviceGray(), bitmapInfo: 0)!
    ctx.setFillColor(gray: 1, alpha: 1)
    for i in 0..<95 {
        var glyph = CGGlyph(), ch = UniChar(i+32)
        CTFontGetGlyphsForCharacters(font, &ch, &glyph, 1)
        var p = CGPoint(x:(i%16)*32+5, y:height-(i/16)*48-36)
        CTFontDrawGlyphs(font, &glyph, &p, 1, ctx)
    }
}
try Data(pixels).write(to:URL(fileURLWithPath:"graphics/assets/flight.a8"))

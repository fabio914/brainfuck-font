// Shapes each stdin line with CoreText (the engine behind TextEdit) and prints glyph names.
// usage: ctshape font.ttf [--time] < programs
import CoreText
import Foundation
let url = URL(fileURLWithPath: CommandLine.arguments[1]) as CFURL
let desc = (CTFontManagerCreateFontDescriptorsFromURL(url) as! [CTFontDescriptor])[0]
let font = CTFontCreateWithFontDescriptor(desc, 12, nil)
let cg = CTFontCopyGraphicsFont(font, nil)
let timing = CommandLine.arguments.contains("--time")
while let text = readLine() {
    let t0 = Date()
    let s = NSAttributedString(string: text, attributes: [kCTFontAttributeName as NSAttributedString.Key: font])
    let line = CTLineCreateWithAttributedString(s)
    var out: [String] = []
    for run in CTLineGetGlyphRuns(line) as! [CTRun] {
        var g = [CGGlyph](repeating: 0, count: CTRunGetGlyphCount(run))
        CTRunGetGlyphs(run, CFRange(), &g)
        out += g.map { cg.name(for: $0) as String? ?? "?\($0)" }
    }
    print(out.joined(separator: "|"))
    if timing { FileHandle.standardError.write("\(Int(Date().timeIntervalSince(t0) * 1000)) ms\n".data(using: .utf8)!) }
}

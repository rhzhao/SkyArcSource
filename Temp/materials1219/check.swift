import PDFKit
let f=PDFDocument(url:URL(fileURLWithPath:"Materials.pdf"))!
print(f.pageCount)
for i in 0..<f.pageCount {
let p=f.page(at:i)!
print(p.string!.prefix(55),p.string!.suffix(40))
let im=p.thumbnail(of:NSSize(width:485,height:686),for:.mediaBox)
try! NSBitmapImageRep(data:im.tiffRepresentation!)!.representation(using:.png,properties:[:])!.write(to:URL(fileURLWithPath:ProcessInfo.processInfo.environment["TMPDIR"]!+"/0\(i+1).png"))
}

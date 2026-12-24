ObjC.import('PDFKit');ObjC.import('Foundation');
function run(a){var d=$.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath(a[0]));var s='';for(var i=0;i<d.pageCount;i++){s+='\n##PAGE '+(i+1)+'\n'+ObjC.unwrap(d.pageAtIndex(i).string);}return s;}

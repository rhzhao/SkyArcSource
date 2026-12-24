#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
int main(int argc,char**argv) { @autoreleasepool {
    id<MTLDevice> device=MTLCreateSystemDefaultDevice();
    if(!device||!device.supportsRaytracing||argc<2)return 1;
    printf("%s\n",device.name.UTF8String);
    for (int i=1;i<argc;i++) { @autoreleasepool {
        NSError *err=nil;
        NSString *s=[NSString stringWithContentsOfFile:@(argv[i]) encoding:NSUTF8StringEncoding error:&err];
        if(!s){NSLog(@"%@",err);return 2;}
        id<MTLLibrary> lib=[device newLibraryWithSource:s options:[MTLCompileOptions new] error:&err];
        if(!lib){NSLog(@"%@",err);return 3;}
        MTLVertexDescriptor *v=[MTLVertexDescriptor new];
        v.layouts[0].stride=24;v.layouts[0].stepFunction=MTLVertexStepFunctionPerVertex;
        MTLVertexFormat fmt[]={MTLVertexFormatFloat3,MTLVertexFormatChar4,MTLVertexFormatFloat,MTLVertexFormatShort2};
        NSUInteger offsets[]={0,12,16,20};
        for(int j=0;j<4;j++){
            v.attributes[j].bufferIndex=0;v.attributes[j].offset=offsets[j];v.attributes[j].format=fmt[j];
        }
        for (NSString *frag in @[@"facade_fs",@"facade_clip_fs"]) {
            MTLRenderPipelineDescriptor *p=[MTLRenderPipelineDescriptor new];
            p.vertexFunction=[lib newFunctionWithName:@"facade_vs"];p.fragmentFunction=[lib newFunctionWithName:frag];
            if(!p.vertexFunction||!p.fragmentFunction)return 4;
            p.vertexDescriptor=v;p.depthAttachmentPixelFormat=MTLPixelFormatDepth32Float;
            p.colorAttachments[0].pixelFormat=MTLPixelFormatBGRA8Unorm_sRGB;
            id<MTLRenderPipelineState> ps=[device newRenderPipelineStateWithDescriptor:p error:&err];
            if(!ps){NSLog(@"%@",err);return 5;}
            printf("%s %s OK\n",argv[i],frag.UTF8String);
        }
    }}
} return 0; }

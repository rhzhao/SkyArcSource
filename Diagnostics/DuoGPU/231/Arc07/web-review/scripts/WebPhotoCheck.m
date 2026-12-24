// Standalone qa harness for HTML documents. No links to the game or network access.
#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>
#include <stdio.h>
static WKWebView *view;
static NSString *doc;
static NSString *script;
static void done(int code, NSString *s) {
  fprintf(code ? stderr : stdout, "%s\n",s.UTF8String);
  fflush(stdout);fflush(stderr);exit(code);
}
@interface QA : NSObject <WKNavigationDelegate,WKScriptMessageHandler>
@end
@implementation QA
- (void)userContentController:(WKUserContentController*)controller didReceiveScriptMessage:(WKScriptMessage*)message {
  NSString *val=message.body;
  if([val hasPrefix:@"fail:"]) done(1,val);
  if([val hasPrefix:@"pass:"])done(0,val);
  printf("%s\n",val.UTF8String);fflush(stdout);
}
- (void)webView:(WKWebView *)wv didFinishNavigation:(WKNavigation *)navigation {
  [wv evaluateJavaScript:script completionHandler:^(id obj,NSError*err){
     if(err)done(3,err.localizedDescription);
  }];
}
- (void)webView:(WKWebView *)wv didFailNavigation:(WKNavigation *)navigation withError:(NSError *)error {done(4,error.description);}
- (void)webView:(WKWebView *)wv didFailProvisionalNavigation:(WKNavigation *)navigation withError:(NSError *)error {done(5,error.description);}
- (void)webViewWebContentProcessDidTerminate:(WKWebView *)wv {done(6,@"WebKit content process terminated");}
@end
int main(int argc,const char**argv){
 @autoreleasepool{
  if(argc!=4)return 2;
  [NSApplication sharedApplication];
  [NSApp setActivationPolicy:NSApplicationActivationPolicyProhibited];
  doc=[NSString stringWithUTF8String:argv[1]];
  script=[NSString stringWithContentsOfFile:[NSString stringWithUTF8String:argv[2]] encoding:NSUTF8StringEncoding error:NULL];
  if(!script)done(2,@"No script");
  QA*qa=[QA new];
  WKWebViewConfiguration *cfg=[WKWebViewConfiguration new];
  cfg.websiteDataStore=WKWebsiteDataStore.nonPersistentDataStore;
  if (@available(macOS 14.0,*)) { cfg.preferences.inactiveSchedulingPolicy=WKInactiveSchedulingPolicyNone; }
  [cfg.userContentController addScriptMessageHandler:qa name:@"results"];
  const int width=atoi(argv[3]);
  view=[[WKWebView alloc] initWithFrame:NSMakeRect(0,0,width,940) configuration:cfg];
  view.navigationDelegate=qa;
  NSURL *url=[NSURL fileURLWithPath:doc];
  [view loadFileURL:url allowingReadAccessToURL:[url URLByDeletingLastPathComponent]];
  dispatch_after(dispatch_time(DISPATCH_TIME_NOW,240*NSEC_PER_SEC),dispatch_get_main_queue(),^{done(7,@"Timed out after 240 s");});
  [[NSRunLoop mainRunLoop] run];
 }
 return 0;
}

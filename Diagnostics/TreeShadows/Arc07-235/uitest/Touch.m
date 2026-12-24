#import <XCTest/XCTest.h>
#import <UIKit/UIKit.h>
@interface FlightUITests:XCTestCase
@end
@implementation FlightUITests
-(void)testControls {
 self.continueAfterFailure=NO;
 XCUIApplication *game=[[XCUIApplication alloc] initWithBundleIdentifier:@"org.skyarc.flightlab.apple"];
 [game activate];
 XCTAssertTrue([game waitForState:XCUIApplicationStateRunningForeground timeout:35]);
 XCUIElement *w=game.windows.firstMatch;
 XCTAssertTrue([w waitForExistenceWithTimeout:20]);
 CGSize s=w.frame.size;
 NSLog(@"ARC07 bounds %@ %@", NSStringFromCGRect(w.frame), NSTemporaryDirectory());
 CGFloat width=s.width,height=s.height;
 XCTAssertGreaterThan(width,height);
 XCUICoordinate *zero=[w coordinateWithNormalizedOffset:CGVectorMake(0,0)];
 XCUICoordinate *(^at)(CGFloat,CGFloat)=^XCUICoordinate*(CGFloat x,CGFloat y){return [zero coordinateWithOffset:CGVectorMake(x,y)];};
 void (^snap)(NSString*)=^(NSString* label){
   [NSThread sleepForTimeInterval:1.2];
   XCUIScreenshot *image=[XCUIScreen mainScreen].screenshot;
   XCTAssertTrue([image.PNGRepresentation writeToFile:[NSTemporaryDirectory() stringByAppendingPathComponent:[label stringByAppendingString:@".png"]] atomically:YES]);
   NSLog(@"ARC07 capture %@",label);
 };
 snap(@"before");
 CGFloat side=width>750?124.2:90, cy=height-(width>750?160.2:155);
 [at(width-side,cy) pressForDuration:0.22 thenDragToCoordinate:at(width-side+29,cy-18)];
 [at(side,cy) pressForDuration:0.22 thenDragToCoordinate:at(side+42,cy)];
 [at(side,cy-98) pressForDuration:0.22 thenDragToCoordinate:at(side,cy-141)];
 snap(@"controls");
 [at(width-143,32) tap];
 snap(@"debug");
 XCTAssertTrue(game.state==XCUIApplicationStateRunningForeground);
}
@end

// Vector Texts: runs in the Mac user that's signed in to Messages as Vector. It hands new texts to Vector, and sends what Vector answers.
// It only ever talks to Vector, on this same Mac. Vector decides whose texts count, and everything else is left alone.
#import <Cocoa/Cocoa.h>
#import <ServiceManagement/ServiceManagement.h>
#import <sqlite3.h>
#import <sys/stat.h>
#pragma clang diagnostic ignored "-Wdeprecated-declarations"  // newer texts are stored in an old format, which only NSUnarchiver reads

static NSString *setting(const char *name, NSString *otherwise) { const char *v = getenv(name); return v ? @(v) : otherwise; }
static NSString *base(void) { return setting("VECTOR_TEXTS_TO", @"http://127.0.0.1:8740"); }
static NSString *history(void) { return setting("VECTOR_TEXTS_DB", [NSHomeDirectory() stringByAppendingPathComponent:@"Library/Messages/chat.db"]); }
static BOOL trying(void) { return getenv("VECTOR_TEXTS_OUT") != NULL; }  // for tests: what it would send goes into a file instead

// Whoever built it has Messages signed in as themselves, so it must never run there. It would ask them to sign in as Vector
static BOOL wrongUser(void) { struct stat s; return !trying() && stat(NSBundle.mainBundle.bundlePath.fileSystemRepresentation, &s) == 0 && s.st_uid == getuid(); }

@interface Helper : NSObject <NSApplicationDelegate>
@property NSUserDefaults *kept;
@property NSWindow *window;
@property NSArray<NSTextField *> *marks, *words;
@property NSTextField *code, *problem;
@property NSButton *read, *connect;
@property long long last, sent;
@property int misses;
@property BOOL canRead, signedIn, linked, told, busy;
@property id<NSObject> awake;
@end

@implementation Helper

// Vector
- (void)ask:(NSString *)path body:(NSDictionary *)body then:(void (^)(NSInteger, id))then {
  NSMutableURLRequest *r = [NSMutableURLRequest requestWithURL:[NSURL URLWithString:[base() stringByAppendingString:path]] cachePolicy:NSURLRequestReloadIgnoringLocalCacheData timeoutInterval:40];
  [r setValue:[@"Bearer " stringByAppendingString:[self.kept stringForKey:@"key"] ?: @""] forHTTPHeaderField:@"Authorization"];
  if (body) { r.HTTPMethod = @"POST"; r.HTTPBody = [NSJSONSerialization dataWithJSONObject:body options:0 error:nil]; [r setValue:@"application/json" forHTTPHeaderField:@"Content-Type"]; }
  [[NSURLSession.sharedSession dataTaskWithRequest:r completionHandler:^(NSData *d, NSURLResponse *got, NSError *e) {
    NSInteger how = e ? 0 : ((NSHTTPURLResponse *)got).statusCode; id said = d.length ? [NSJSONSerialization JSONObjectWithData:d options:0 error:nil] : nil;
    dispatch_async(dispatch_get_main_queue(), ^{ then(how, said); });
  }] resume];
}

- (void)pair:(id)sender {
  NSString *digits = [[self.code.stringValue componentsSeparatedByCharactersInSet:NSCharacterSet.decimalDigitCharacterSet.invertedSet] componentsJoinedByString:@""];
  if (digits.length != 6) { self.problem.stringValue = @"The code has six numbers. It's in Vector, under Controls, in Texting."; return; }
  [self ask:@"/pair" body:@{@"code": digits, @"name": @"Messages", @"as": @"texts"} then:^(NSInteger how, id said) {
    if (how == 200) { [self.kept setObject:said[@"key"] forKey:@"key"]; self.problem.stringValue = @""; self.code.stringValue = @""; [self listen]; }
    else self.problem.stringValue = how ? @"That code didn't work. Get a new one in Vector and try again." : @"I can't reach Vector. Is it open in your own user?";
    [self show];
  }];
}

// What Vector wants to send. The answer waits up to half a minute until there's something
- (void)listen {
  if (self.busy || ![self.kept stringForKey:@"key"]) return;
  self.busy = YES;
  [self ask:[NSString stringWithFormat:@"/texts?after=%lld&ready=%d", self.sent, self.canRead && self.signedIn] body:nil then:^(NSInteger how, id said) {
    self.busy = NO; self.linked = how == 200;
    if (how == 401) [self.kept removeObjectForKey:@"key"];  // removed in Vector, so it needs a new code
    if (how == 200) {
      if ([said[@"mine"] isKindOfClass:NSArray.class]) [self.kept setObject:said[@"mine"] forKey:@"mine"];
      for (NSDictionary *t in said[@"send"]) { [self send:t[@"text"] to:t[@"to"]]; self.sent = [t[@"id"] longLongValue]; }
    }
    [self show];
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (how == 200 ? .05 : 3) * NSEC_PER_SEC), dispatch_get_main_queue(), ^{ [self listen]; });
  }];
}

// Messages
- (NSString *)script:(NSString *)code error:(NSDictionary **)e { return [[[NSAppleScript alloc] initWithSource:code] executeAndReturnError:e].stringValue; }

- (BOOL)send:(NSString *)text to:(NSString *)who {
  if (trying()) { FILE *f = fopen(getenv("VECTOR_TEXTS_OUT"), "a"); fprintf(f, "%s\n", [[NSString alloc] initWithData:[NSJSONSerialization dataWithJSONObject:@[who, text] options:0 error:nil] encoding:NSUTF8StringEncoding].UTF8String); fclose(f); return YES; }
  NSString *(^quoted)(NSString *) = ^(NSString *s) { return [NSString stringWithFormat:@"\"%@\"", [[s stringByReplacingOccurrencesOfString:@"\\" withString:@"\\\\"] stringByReplacingOccurrencesOfString:@"\"" withString:@"\\\""]]; };
  NSDictionary *e = nil;
  [self script:[NSString stringWithFormat:@"tell application \"Messages\" to send %@ to participant %@ of (1st account whose service type = iMessage)", quoted(text), quoted(who)] error:&e];
  if (e) { NSLog(@"Couldn't send a text: %@", e[NSAppleScriptErrorNumber]); [self ask:@"/texted" body:@{@"failed": e[NSAppleScriptErrorMessage] ?: @""} then:^(NSInteger how, id said) {}]; }
  return !e;
}

- (void)checkMessages {  // also keeps Messages from dozing off, which stops new texts from coming in
  if (trying()) { self.signedIn = YES; return; }
  NSDictionary *e = nil; NSString *is = [self script:@"tell application \"Messages\" to get (enabled of (1st account whose service type = iMessage)) as text" error:&e];
  self.signedIn = !e && [is isEqualToString:@"true"];
}

- (NSString *)wordsIn:(sqlite3_stmt *)row {
  const char *plain = (const char *)sqlite3_column_text(row, 1); NSString *said = plain ? @(plain) : nil;
  if (!said.length && sqlite3_column_bytes(row, 2) > 0) {
    @try { id styled = [NSUnarchiver unarchiveObjectWithData:[NSData dataWithBytes:sqlite3_column_blob(row, 2) length:sqlite3_column_bytes(row, 2)]]; said = [styled respondsToSelector:@selector(string)] ? [styled string] : nil; }
    @catch (NSException *x) { said = nil; }
  }
  return [[said stringByReplacingOccurrencesOfString:@"\uFFFC" withString:@""] stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
}

// Photos get smaller on the way, and documents go as they are. Nil means it's still arriving, so look again in a moment
- (NSDictionary *)filesOf:(long long)message in:(sqlite3 *)db old:(double)old {
  NSMutableArray *files = [NSMutableArray array]; int other = 0; sqlite3_stmt *q = NULL;
  if (sqlite3_prepare_v2(db, "select a.filename, a.transfer_name from attachment a join message_attachment_join j on j.attachment_id = a.ROWID where j.message_id = ? limit 4", -1, &q, NULL) != SQLITE_OK) return @{};
  sqlite3_bind_int64(q, 1, message);
  while (sqlite3_step(q) == SQLITE_ROW) {
    const char *at = (const char *)sqlite3_column_text(q, 0), *called = (const char *)sqlite3_column_text(q, 1); NSString *path = at ? @(at).stringByExpandingTildeInPath : nil, *name = called ? @(called) : path.lastPathComponent ?: @"file", *kind = name.pathExtension.lowercaseString;
    if (!path || ![NSFileManager.defaultManager isReadableFileAtPath:path]) { if (old < 90) { sqlite3_finalize(q); return nil; } other++; continue; }
    NSData *data = nil;
    if ([@[@"heic", @"heif", @"jpg", @"jpeg", @"png", @"gif", @"webp", @"tiff"] containsObject:kind]) {
      NSImageRep *is = [NSImageRep imageRepWithContentsOfFile:path]; double w = is.pixelsWide, h = is.pixelsHigh, k = MIN(1, 1600 / MAX(MAX(w, h), 1));
      if (is && w > 0) {
        NSBitmapImageRep *small = [[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL pixelsWide:w * k pixelsHigh:h * k bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace bytesPerRow:0 bitsPerPixel:0];
        NSImage *whole = [[NSImage alloc] initWithContentsOfFile:path]; [NSGraphicsContext saveGraphicsState]; NSGraphicsContext.currentContext = [NSGraphicsContext graphicsContextWithBitmapImageRep:small]; NSRect all = NSMakeRect(0, 0, small.pixelsWide, small.pixelsHigh);
        [NSColor.whiteColor setFill]; NSRectFill(all); [whole drawInRect:all]; [NSGraphicsContext restoreGraphicsState]; data = [small representationUsingType:NSBitmapImageFileTypeJPEG properties:@{NSImageCompressionFactor: @.75}]; name = [name.stringByDeletingPathExtension stringByAppendingPathExtension:@"jpg"];
      }
    } else if ([@[@"pdf", @"docx", @"doc", @"txt", @"rtf", @"md", @"csv", @"pptx", @"xlsx", @"pages"] containsObject:kind]) { data = [NSData dataWithContentsOfFile:path]; if (data.length > 5000000) data = nil; }
    if (data) [files addObject:@{@"name": name, @"data": [data base64EncodedStringWithOptions:0]}]; else other++;
  }
  sqlite3_finalize(q); return @{@"files": files, @"other": @(other)};
}

- (void)look {  // new texts, once a second. Just between two people: never groups, reactions, or what Vector sent itself
  sqlite3 *db = NULL; NSMutableArray *new = [NSMutableArray array];
  if (sqlite3_open_v2(history().UTF8String, &db, SQLITE_OPEN_READONLY, NULL) != SQLITE_OK || sqlite3_exec(db, "select 1 from message limit 1", NULL, NULL, NULL) != SQLITE_OK) { sqlite3_close(db); if (self.canRead) { self.canRead = NO; [self show]; } return; }
  sqlite3_busy_timeout(db, 800); if (!self.canRead) { self.canRead = YES; [self show]; }
  sqlite3_stmt *q = NULL;
  if (self.last < 0 && sqlite3_prepare_v2(db, "select coalesce(max(ROWID), 0) from message", -1, &q, NULL) == SQLITE_OK) { if (sqlite3_step(q) == SQLITE_ROW) self.last = sqlite3_column_int64(q, 0); sqlite3_finalize(q); [self.kept setObject:@(self.last) forKey:@"last"]; }
  const char *want = "select m.ROWID, m.text, m.attributedBody, h.id, m.date from message m join handle h on h.ROWID = m.handle_id join chat_message_join j on j.message_id = m.ROWID join chat c on c.ROWID = j.chat_id "
                     "where m.ROWID > ? and m.is_from_me = 0 and m.item_type = 0 and coalesce(m.associated_message_type, 0) = 0 and c.style = 45 group by m.ROWID order by m.ROWID limit 20";
  if ([self.kept stringForKey:@"key"] && sqlite3_prepare_v2(db, want, -1, &q, NULL) == SQLITE_OK) {
    sqlite3_bind_int64(q, 1, self.last);
    while (sqlite3_step(q) == SQLITE_ROW) {
      double at = sqlite3_column_int64(q, 4) / 1e9 + 978307200, old = NSDate.date.timeIntervalSince1970 - at; NSString *said = [self wordsIn:q], *who = @((const char *)sqlite3_column_text(q, 3) ?: ""); long long n = sqlite3_column_int64(q, 0);
      NSDictionary *with = [self filesOf:n in:db old:old]; if (!with) break;
      if ((said.length || [with[@"files"] count] || [with[@"other"] intValue]) && who.length && old < 12 * 3600) { NSMutableDictionary *t = [with mutableCopy]; t[@"n"] = @(n); t[@"from"] = who; t[@"text"] = said ?: @""; [new addObject:t]; } else if (!new.count) self.last = sqlite3_column_int64(q, 0);
    }
    sqlite3_finalize(q);
  }
  sqlite3_close(db);
  if (new.count && !self.told) { self.told = YES; [self pass:new]; }
}

- (void)pass:(NSMutableArray *)texts {  // one at a time, in order. If Vector can't be reached, they wait here
  if (!texts.count) { self.told = NO; return; }
  NSDictionary *t = texts.firstObject;
  [self ask:@"/texted" body:t then:^(NSInteger how, id said) {
    if (how == 200) { self.misses = 0; self.last = [t[@"n"] longLongValue]; [self.kept setObject:@(self.last) forKey:@"last"]; [texts removeObjectAtIndex:0]; [self pass:texts]; }
    else {
      if (++self.misses == 5 && [[self.kept arrayForKey:@"mine"] containsObject:t[@"from"]]) [self send:@"I'm not running on your Mac right now. I'll answer when I'm back." to:t[@"from"]];
      dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (trying() ? .2 : MIN(30, 3 * self.misses)) * NSEC_PER_SEC), dispatch_get_main_queue(), ^{ self.told = NO; });
    }
  }];
}

// The window, which you only need once
- (void)openSettings:(id)sender { [NSWorkspace.sharedWorkspace openURL:[NSURL URLWithString:@"x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles"]]; }

- (void)show {
  BOOL done[] = {self.signedIn, self.canRead, self.linked};
  NSArray *say = @[self.signedIn ? @"Messages is signed in" : @"Open Messages and sign in with Vector's Apple account. If macOS asks, allow Vector Texts to control Messages.",
                   self.canRead ? @"Allowed to read Vector's texts" : @"In Settings, under Full Disk Access, turn on Vector Texts. It needs the password of whoever set up this Mac.",
                   self.linked ? @"Connected to Vector" : @"Type the code from Vector. It's under Controls, in Texting."];
  for (int i = 0; i < 3; i++) { self.marks[i].stringValue = done[i] ? @"✓" : @"○"; self.marks[i].textColor = done[i] ? NSColor.systemTealColor : NSColor.secondaryLabelColor; self.words[i].stringValue = say[i]; }
  self.read.hidden = self.canRead; self.code.hidden = self.connect.hidden = self.linked;
  if (done[0] && done[1] && done[2]) self.problem.stringValue = @"All set. Switch back to your own user, and leave this one signed in.";
}

- (void)turnBack {
  [SMAppService.mainAppService unregisterAndReturnError:nil];
  NSAlert *a = [NSAlert new]; a.messageText = @"This one isn't for you"; a.informativeText = @"Vector Texts only works in the Mac user you make for Vector. Nothing was changed. Were you looking for Vector itself?";
  [a addButtonWithTitle:@"Open Vector"]; [a addButtonWithTitle:@"Close"]; [NSApp activateIgnoringOtherApps:YES];
  if ([a runModal] == NSAlertFirstButtonReturn) [NSWorkspace.sharedWorkspace openURL:[NSURL fileURLWithPath:[@"~/Applications/Vector.app" stringByExpandingTildeInPath]]];
  [NSApp terminate:nil];
}

- (void)applicationDidFinishLaunching:(NSNotification *)note {
  if (wrongUser()) { [self turnBack]; return; }
  self.kept = getenv("VECTOR_TEXTS_KEPT") ? [[NSUserDefaults alloc] initWithSuiteName:@(getenv("VECTOR_TEXTS_KEPT"))] : NSUserDefaults.standardUserDefaults;
  self.last = [self.kept objectForKey:@"last"] ? [[self.kept objectForKey:@"last"] longLongValue] : -1;
  self.awake = [NSProcessInfo.processInfo beginActivityWithOptions:NSActivityUserInitiatedAllowingIdleSystemSleep reason:@"Passing on texts"];
  NSMutableArray *marks = [NSMutableArray array], *words = [NSMutableArray array], *rows = [NSMutableArray array];
  for (int i = 0; i < 3; i++) {
    NSTextField *m = [NSTextField labelWithString:@"○"], *w = [NSTextField wrappingLabelWithString:@""]; m.font = [NSFont systemFontOfSize:18]; w.font = [NSFont systemFontOfSize:14]; w.preferredMaxLayoutWidth = 370; [m.widthAnchor constraintEqualToConstant:22].active = YES;
    NSStackView *row = [NSStackView stackViewWithViews:@[m, w]]; row.alignment = NSLayoutAttributeFirstBaseline; [marks addObject:m]; [words addObject:w]; [rows addObject:row];
  }
  self.marks = marks; self.words = words; self.read = [NSButton buttonWithTitle:@"Open Settings" target:self action:@selector(openSettings:)];
  self.code = [NSTextField textFieldWithString:@""]; self.code.placeholderString = @"000000"; self.code.font = [NSFont monospacedDigitSystemFontOfSize:20 weight:NSFontWeightLight]; [self.code.widthAnchor constraintEqualToConstant:120].active = YES;
  self.connect = [NSButton buttonWithTitle:@"Connect" target:self action:@selector(pair:)]; self.connect.keyEquivalent = @"\r"; self.problem = [NSTextField wrappingLabelWithString:@""]; self.problem.preferredMaxLayoutWidth = 400; self.problem.textColor = NSColor.secondaryLabelColor;
  NSStackView *all = [NSStackView stackViewWithViews:@[rows[0], rows[1], self.read, rows[2], [NSStackView stackViewWithViews:@[self.code, self.connect]], self.problem]];
  all.orientation = NSUserInterfaceLayoutOrientationVertical; all.alignment = NSLayoutAttributeLeading; all.spacing = 14; all.edgeInsets = NSEdgeInsetsMake(24, 26, 26, 26);
  self.window = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 460, 330) styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable backing:NSBackingStoreBuffered defer:NO];
  self.window.title = @"Vector Texts"; self.window.releasedWhenClosed = NO; self.window.contentView = all;
  if (!trying()) {
    [self.window center]; if (![self.kept boolForKey:@"set"]) { [self.window makeKeyAndOrderFront:nil]; [NSApp activateIgnoringOtherApps:YES]; }
    [SMAppService.mainAppService registerAndReturnError:nil];  // so it's back by itself whenever this user signs in
  }
  [self checkMessages]; [self look]; [self show]; [self listen];
  [NSTimer scheduledTimerWithTimeInterval:1 repeats:YES block:^(NSTimer *t) { [self look]; }];
  [NSTimer scheduledTimerWithTimeInterval:10 repeats:YES block:^(NSTimer *t) { if (!self.signedIn) { [self checkMessages]; [self show]; } if (self.signedIn && self.canRead && self.linked) [self.kept setBool:YES forKey:@"set"]; }];
  [NSTimer scheduledTimerWithTimeInterval:300 repeats:YES block:^(NSTimer *t) { [self checkMessages]; }];
}

- (BOOL)applicationShouldHandleReopen:(NSApplication *)app hasVisibleWindows:(BOOL)any { [self.window makeKeyAndOrderFront:nil]; return YES; }
@end

int main(int count, const char **words) {
  @autoreleasepool {
    if (count > 1 && !strcmp(words[1], "--check")) { if (wrongUser()) [SMAppService.mainAppService unregisterAndReturnError:nil]; printf("%s, opens at sign-in: %s\n", wrongUser() ? "wrong user" : "right user", SMAppService.mainAppService.status == SMAppServiceStatusEnabled ? "yes" : "no"); return 0; }
    NSApplication *app = NSApplication.sharedApplication; Helper *helper = [Helper new]; app.delegate = helper; [app setActivationPolicy:trying() ? NSApplicationActivationPolicyProhibited : NSApplicationActivationPolicyRegular]; [app run];
  }
}

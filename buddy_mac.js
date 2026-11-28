// The little guy on the Mac: a see-through window that floats over everything, drawing web/buddy.html.
// buddy.py starts and stops him (osascript -l JavaScript buddy_mac.js PORT PARENT).
ObjC.import('Cocoa');
ObjC.import('WebKit');
ObjC.import('signal');
function run(argv) {
  const port = Number(argv[0]) || 8765, parent = Number(argv[1]) || 0;
  const app = $.NSApplication.sharedApplication;
  app.setActivationPolicy($.NSApplicationActivationPolicyAccessory); // no Dock icon
  const screen = $.NSScreen.mainScreen.visibleFrame;
  const w = 250, h = 250;
  const frame = $.NSMakeRect(screen.origin.x + screen.size.width - w - 12, screen.origin.y + 6, w, h);
  const panel = $.NSPanel.alloc.initWithContentRectStyleMaskBackingDefer(frame, 0 | 128, $.NSBackingStoreBuffered, false); // borderless, doesn't take focus
  panel.setLevel($.NSFloatingWindowLevel);
  panel.setOpaque(false);
  panel.setBackgroundColor($.NSColor.clearColor);
  panel.setHasShadow(false);
  panel.setHidesOnDeactivate(false);
  panel.setMovableByWindowBackground(true);
  panel.setCollectionBehavior(1 | 16 | 256); // on every desktop, and over full screen apps
  const view = $.WKWebView.alloc.initWithFrameConfiguration($.NSMakeRect(0, 0, w, h), $.WKWebViewConfiguration.alloc.init);
  view.setValueForKey(false, 'drawsBackground');
  view.loadRequest($.NSURLRequest.requestWithURL($.NSURL.URLWithString(`http://127.0.0.1:${port}/buddy.html`)));
  panel.setContentView(view);
  panel.orderFrontRegardless;
  // leave when JARVIS does
  const loop = $.NSRunLoop.currentRunLoop;
  while (!parent || $.kill(parent, 0) === 0) loop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(1));
}

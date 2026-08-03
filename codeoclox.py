"""Code o'clox — menu-bar weekly Codex (ChatGPT) usage panel.

Same visual language as Caude o'clock / Caude o'grok, scoped entirely to
Codex (OAuth from `codex login` / ~/.codex/auth.json). Built directly on PyObjC.

Run: ./.venv/bin/python codeoclox.py
"""
from __future__ import annotations

import sys
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

import objc
from AppKit import (
    NSApplication, NSApplicationActivationPolicyAccessory, NSStatusBar,
    NSViewController, NSPopover, NSPopoverBehaviorApplicationDefined, NSObject,
    NSWorkspace, NSURL, NSUserNotification, NSUserNotificationCenter,
    NSMakeRect, NSMinYEdge, NSView, NSWindow, NSScreen, NSColor,
    NSWindowStyleMaskBorderless, NSBackingStoreBuffered,
    NSWindowCollectionBehaviorCanJoinAllSpaces, NSWindowCollectionBehaviorStationary,
    NSWindowCollectionBehaviorIgnoresCycle, NSWindowCollectionBehaviorFullScreenAuxiliary,
    NSEvent, NSEventMaskLeftMouseDown, NSEventMaskRightMouseDown,
    NSEventMaskLeftMouseUp, NSEventMaskRightMouseUp,
    NSImage, NSMakeSize, NSImageLeft,
)
from Foundation import NSTimer

from codex_api import fetch_usage, CredentialsError
from formatting import format_updated_at
from card_view import build_card
from i18n import t as tr

POLL_SECONDS = 300.0
MIN_RETRY_SECONDS = 60.0
THRESHOLDS = (50, 75, 90)
RESET_TIME_JITTER_TOLERANCE = timedelta(minutes=1)
RESET_PERCENT_DROP = 20
CHATGPT_URL = "https://chatgpt.com/"
MENUBAR_ICON_PATH = Path(__file__).resolve().parent / "assets" / "menubar-glyph.png"


def notify(title: str, subtitle: str, message: str):
    n = NSUserNotification.alloc().init()
    n.setTitle_(title)
    n.setSubtitle_(subtitle)
    n.setInformativeText_(message)
    NSUserNotificationCenter.defaultUserNotificationCenter().deliverNotification_(n)


def log_error(context: str, exc: Exception):
    print(f"[{datetime.now().isoformat()}] {context}: {exc}", file=sys.stderr)
    traceback.print_exc(file=sys.stderr)


class ClickCatcherView(NSView):
    """Screen-covering click catcher behind the popover (see Caude o'clock notes)."""

    def initWithFrame_target_(self, frame, target):
        self = objc.super(ClickCatcherView, self).initWithFrame_(frame)
        if self is None:
            return None
        self._target = target
        return self

    def mouseDown_(self, event):
        self._target.dismissPopover_(event)

    def rightMouseDown_(self, event):
        self._target.dismissPopover_(event)

    def acceptsFirstMouse_(self, event):
        return True


class AppDelegate(NSObject):

    def init(self):
        self = objc.super(AppDelegate, self).init()
        if self is None:
            return None
        self._last_percent = None
        self._last_resets_at = None
        self._notified_thresholds = set()
        self._timer = None
        self._usage = None
        self._last_error = None
        self._last_error_title = None
        self._last_error_detail = None
        self._overlay_level = None
        return self

    def applicationDidFinishLaunching_(self, notification):
        self._menubar_icon = NSImage.alloc().initByReferencingFile_(str(MENUBAR_ICON_PATH))
        self._menubar_icon.setTemplate_(True)
        self._menubar_icon.setSize_(NSMakeSize(18, 18))

        self.status_item = NSStatusBar.systemStatusBar().statusItemWithLength_(-1)
        button = self.status_item.button()
        button.setImage_(self._menubar_icon)
        button.setImagePosition_(NSImageLeft)
        button.setTitle_(" …")
        button.setTarget_(self)
        button.setAction_(objc.selector(self.toggle_, signature=b"v@:@"))
        button.sendActionOn_(NSEventMaskLeftMouseDown | NSEventMaskRightMouseUp)

        self.popover = NSPopover.alloc().init()
        self.popover.setBehavior_(NSPopoverBehaviorApplicationDefined)
        self.popover.setAnimates_(False)
        self.view_controller = NSViewController.alloc().init()
        self.popover.setContentViewController_(self.view_controller)

        self.overlay = self.buildOverlay()
        self.overlay.setIgnoresMouseEvents_(True)
        self.overlay.orderFront_(None)

        self.dock_click_monitor = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
            NSEventMaskLeftMouseDown | NSEventMaskRightMouseDown, self.handleOutsideClick_
        )

        NSUserNotificationCenter.defaultUserNotificationCenter().setDelegate_(self)
        self.refresh_(None)

    def userNotificationCenter_didActivateNotification_(self, center, notification):
        if not self.popover.isShown():
            self.toggle_(None)

    def userNotificationCenter_shouldPresentNotification_(self, center, notification):
        return True

    def allScreensFrame(self):
        screens = NSScreen.screens()
        if not screens:
            return NSMakeRect(0, 0, 1920, 1080)
        x0 = min(s.frame().origin.x for s in screens)
        y0 = min(s.frame().origin.y for s in screens)
        x1 = max(s.frame().origin.x + s.frame().size.width for s in screens)
        y1 = max(s.frame().origin.y + s.frame().size.height for s in screens)
        return NSMakeRect(x0, y0, x1 - x0, y1 - y0)

    def buildOverlay(self):
        frame = self.allScreensFrame()
        win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            frame, NSWindowStyleMaskBorderless, NSBackingStoreBuffered, False
        )
        win.setOpaque_(False)
        win.setBackgroundColor_(NSColor.clearColor())
        win.setHasShadow_(False)
        win.setReleasedWhenClosed_(False)
        win.setCollectionBehavior_(
            NSWindowCollectionBehaviorCanJoinAllSpaces
            | NSWindowCollectionBehaviorStationary
            | NSWindowCollectionBehaviorIgnoresCycle
            | NSWindowCollectionBehaviorFullScreenAuxiliary
        )
        win.setContentView_(ClickCatcherView.alloc().initWithFrame_target_(frame, self))
        return win

    def showOverlay(self):
        if self._overlay_level is None:
            popover_window = self.popover.contentViewController().view().window()
            if popover_window is not None:
                self._overlay_level = popover_window.level() - 1
                self.overlay.setLevel_(self._overlay_level)
        self.overlay.setIgnoresMouseEvents_(False)

    def hideOverlay(self):
        self.overlay.setIgnoresMouseEvents_(True)

    def dismissPopover_(self, sender):
        if self.popover.isShown():
            self.popover.performClose_(None)
        self.hideOverlay()
        self.status_item.button().setHighlighted_(False)

    def handleOutsideClick_(self, event):
        if not self.popover.isShown():
            return
        button = self.status_item.button()
        button_window = button.window()
        if button_window is not None:
            bounds_in_window = button.convertRect_toView_(button.bounds(), None)
            frame = button_window.convertRectToScreen_(bounds_in_window)
            loc = NSEvent.mouseLocation()
            if (frame.origin.x <= loc.x <= frame.origin.x + frame.size.width
                    and frame.origin.y <= loc.y <= frame.origin.y + frame.size.height):
                return
        self.dismissPopover_(event)

    def toggle_(self, sender):
        if self.popover.isShown():
            self.dismissPopover_(sender)
            return
        if self._usage is None and self._last_error is None:
            self.refresh_(None)
        self.popover.showRelativeToRect_ofView_preferredEdge_(
            self.status_item.button().bounds(), self.status_item.button(), NSMinYEdge
        )
        self.showOverlay()
        NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            0.0, self, objc.selector(self.applyHighlight_, signature=b"v@:@"), None, False
        )

    def applyHighlight_(self, timer):
        if self.popover.isShown():
            self.status_item.button().setHighlighted_(True)

    def refresh_(self, sender):
        if self._timer is not None:
            self._timer.invalidate()
            self._timer = None

        next_delay = POLL_SECONDS
        try:
            self._usage = fetch_usage()
            self._last_error = None
            self._last_error_title = None
            self._last_error_detail = None
            self._maybe_notify(self._usage)
            self._last_percent = self._usage.percent
            self._last_resets_at = self._usage.resets_at
        except CredentialsError as e:
            log_error("fetch_usage failed", e)
            self._last_error = str(e)
            self._last_error_title = getattr(e, "title", None)
            self._last_error_detail = getattr(e, "detail", None)
            retry_after = getattr(e, "retry_after", None)
            next_delay = max(retry_after + 20, MIN_RETRY_SECONDS) if retry_after else MIN_RETRY_SECONDS
        except Exception as e:
            log_error("fetch_usage failed (unexpected)", e)
            self._last_error = tr("err_unexpected", err=e)
            self._last_error_title = None
            self._last_error_detail = None
            next_delay = MIN_RETRY_SECONDS

        self._render()
        self._timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            next_delay, self, objc.selector(self.refresh_, signature=b"v@:@"), None, False
        )

    def _render(self):
        if self._last_error is not None:
            button = self.status_item.button()
            button.setImage_(None)
            button.setTitle_("⚠️")
            self._render_error(self._last_error, self._last_error_title, self._last_error_detail)
            return

        usage = self._usage
        button = self.status_item.button()
        button.setImage_(self._menubar_icon)
        button.setTitle_(f" {usage.percent:.0f}%")
        card = build_card(
            usage,
            format_updated_at(datetime.now(timezone.utc)),
            usage.plan,
            self,
            objc.selector(self.openBrowser_, signature=b"v@:@"),
            objc.selector(self.quit_, signature=b"v@:@"),
        )
        self.view_controller.setView_(card)
        self.popover.setContentSize_(card.frame().size)

    def _render_error(self, message: str, title: str | None = None, detail: str | None = None):
        from card_view import _label, _link_button, _symbol_button, FlippedView, CARD_WIDTH, PAD_X
        from AppKit import NSMakeRect, NSColor, NSLineBreakByWordWrapping

        quit_btn = _symbol_button(
            "power", self, objc.selector(self.quit_, signature=b"v@:@"), tr("quit"),
        )
        quit_x = CARD_WIDTH - PAD_X - quit_btn.frame().size.width
        quit_btn.setFrameOrigin_((quit_x, 12))

        label_width = quit_x - PAD_X - 8
        label_y = 18
        title_label = None
        if title:
            title_label = _label(title, size=14, weight="semibold")
            title_label.setFrame_(NSMakeRect(PAD_X, label_y, label_width, title_label.frame().size.height))
            label_y += title_label.frame().size.height + 4

        label = _label(detail or message, size=12, color=NSColor.secondaryLabelColor())
        label_cell = label.cell()
        label_cell.setWraps_(True)
        label_cell.setUsesSingleLineMode_(False)
        label.setMaximumNumberOfLines_(0)
        label_cell.setLineBreakMode_(NSLineBreakByWordWrapping)
        label_height = label_cell.cellSizeForBounds_(
            NSMakeRect(0, 0, label_width, 1000),
        ).height
        label.setFrame_(NSMakeRect(PAD_X, label_y, label_width, label_height))

        btn_y = label_y + label_height + 2
        retry_btn = _link_button(
            "⟳", 28, self, objc.selector(self.refresh_, signature=b"v@:@"),
        )
        retry_btn.setToolTip_(tr("refresh"))
        retry_btn.setFrameOrigin_(((CARD_WIDTH - retry_btn.frame().size.width) / 2, btn_y))

        view = FlippedView.alloc().initWithFrame_(
            NSMakeRect(0, 0, CARD_WIDTH, btn_y + retry_btn.frame().size.height + 18)
        )
        if title_label is not None:
            view.addSubview_(title_label)
        view.addSubview_(label)
        view.addSubview_(retry_btn)
        view.addSubview_(quit_btn)

        self.view_controller.setView_(view)
        self.popover.setContentSize_(view.frame().size)

    def _maybe_notify(self, usage):
        if (
            self._last_percent is not None
            and usage.percent < self._last_percent - RESET_PERCENT_DROP
        ):
            self._notified_thresholds.clear()

        for threshold in THRESHOLDS:
            if usage.percent >= threshold and threshold not in self._notified_thresholds:
                self._notified_thresholds.add(threshold)
                notify(
                    tr("notif_title"),
                    tr("notif_threshold_subtitle", pct=round(usage.percent)),
                    tr("notif_threshold_message"),
                )

        if (
            self._last_resets_at is not None
            and usage.resets_at is not None
            and usage.resets_at > self._last_resets_at + RESET_TIME_JITTER_TOLERANCE
        ):
            self._notified_thresholds.clear()
            notify(tr("notif_title"), tr("notif_reset_subtitle"), tr("notif_reset_message"))

    def openBrowser_(self, sender):
        NSWorkspace.sharedWorkspace().openURL_(NSURL.URLWithString_(CHATGPT_URL))

    def quit_(self, sender):
        self.hideOverlay()
        if getattr(self, "dock_click_monitor", None) is not None:
            NSEvent.removeMonitor_(self.dock_click_monitor)
            self.dock_click_monitor = None
        NSApplication.sharedApplication().terminate_(self)


def main():
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    delegate = AppDelegate.alloc().init()
    app.setDelegate_(delegate)
    app.run()


if __name__ == "__main__":
    main()

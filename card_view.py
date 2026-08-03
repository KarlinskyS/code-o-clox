"""Hand-built AppKit views for the usage popover card — no nib/xib.
Layout is stacked top-to-bottom in a flipped view (y grows downward).
"""
from __future__ import annotations

import objc
from AppKit import (
    NSView, NSColor, NSBezierPath, NSTextField, NSFont, NSButton,
    NSMakeRect, NSAttributedString, NSForegroundColorAttributeName,
    NSFontAttributeName, NSImage, NSImageView,
    NSImageSymbolConfiguration, NSUnderlineStyleAttributeName,
    NSUnderlineStyleSingle,
)

from codex_api import Usage, RateWindow, window_label_key
from i18n import t

CARD_WIDTH = 300
PAD_X = 18
BAR_HEIGHT = 6

COLOR_GOOD = NSColor.colorWithCalibratedRed_green_blue_alpha_(0.29, 0.45, 0.94, 1.0)
COLOR_WARN = NSColor.colorWithCalibratedRed_green_blue_alpha_(0.92, 0.62, 0.13, 1.0)
COLOR_HOT = NSColor.colorWithCalibratedRed_green_blue_alpha_(0.86, 0.29, 0.29, 1.0)


def bar_color(percent: float) -> NSColor:
    if percent >= 90:
        return COLOR_HOT
    if percent >= 70:
        return COLOR_WARN
    return COLOR_GOOD


class FlippedView(NSView):
    def isFlipped(self):
        return True


class Divider(NSView):
    def drawRect_(self, rect):
        NSColor.separatorColor().setFill()
        NSBezierPath.fillRect_(self.bounds())


class ProgressBar(NSView):
    def initWithFrame_progress_color_(self, frame, progress, color):
        self = objc.super(ProgressBar, self).initWithFrame_(frame)
        if self is None:
            return None
        self._progress = max(0.0, min(1.0, progress))
        self._color = color
        return self

    def drawRect_(self, rect):
        bounds = self.bounds()
        radius = bounds.size.height / 2.0
        track = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(bounds, radius, radius)
        NSColor.quaternaryLabelColor().setFill()
        track.fill()
        if self._progress > 0:
            w = max(bounds.size.height, bounds.size.width * self._progress)
            fill_rect = NSMakeRect(0, 0, w, bounds.size.height)
            fill_path = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                fill_rect, radius, radius
            )
            self._color.setFill()
            fill_path.fill()


class PillBadge(NSButton):
    def initWithFrame_text_target_action_(self, frame, text, target, action):
        self = objc.super(PillBadge, self).initWithFrame_(frame)
        if self is None:
            return None
        self._text = text
        self.setBordered_(False)
        self.setTitle_("")
        self.setTarget_(target)
        self.setAction_(action)
        return self

    def drawRect_(self, rect):
        bounds = self.bounds()
        radius = bounds.size.height / 2.0
        path = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(bounds, radius, radius)
        NSColor.controlAccentColor().colorWithAlphaComponent_(0.16).setFill()
        path.fill()
        attrs = {
            NSFontAttributeName: NSFont.boldSystemFontOfSize_(10),
            NSForegroundColorAttributeName: NSColor.controlAccentColor(),
            NSUnderlineStyleAttributeName: NSUnderlineStyleSingle,
        }
        s = NSAttributedString.alloc().initWithString_attributes_(self._text.upper(), attrs)
        size = s.size()
        x = (bounds.size.width - size.width) / 2.0
        y = (bounds.size.height - size.height) / 2.0
        s.drawAtPoint_((x, y))


def _label(text, size=13, weight="regular", color=None) -> NSTextField:
    field = NSTextField.labelWithString_(text)
    if weight == "bold":
        field.setFont_(NSFont.boldSystemFontOfSize_(size))
    elif weight == "semibold":
        field.setFont_(NSFont.systemFontOfSize_weight_(size, 0.3))
    else:
        field.setFont_(NSFont.systemFontOfSize_(size))
    field.setTextColor_(color or NSColor.labelColor())
    field.sizeToFit()
    return field


def _link_button(text, size, target, action, underline=False) -> NSButton:
    btn = NSButton.alloc().initWithFrame_(NSMakeRect(0, 0, 10, 16))
    btn.setBordered_(False)
    btn.setButtonType_(1)
    attrs = {
        NSFontAttributeName: NSFont.systemFontOfSize_(size),
        NSForegroundColorAttributeName: NSColor.secondaryLabelColor(),
    }
    if underline:
        attrs[NSUnderlineStyleAttributeName] = NSUnderlineStyleSingle
    btn.setAttributedTitle_(NSAttributedString.alloc().initWithString_attributes_(text, attrs))
    btn.sizeToFit()
    btn.setTarget_(target)
    btn.setAction_(action)
    return btn


def _sf_symbol(name, point_size, color=None) -> NSImageView:
    image = NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, None)
    config = NSImageSymbolConfiguration.configurationWithPointSize_weight_(point_size, 0)
    image = image.imageWithSymbolConfiguration_(config)
    size = image.size()
    iv = NSImageView.alloc().initWithFrame_(NSMakeRect(0, 0, size.width, size.height))
    iv.setImage_(image)
    iv.setContentTintColor_(color or NSColor.labelColor())
    return iv


def _symbol_button(symbol, target, action, tooltip, point_size=13) -> NSButton:
    image = NSImage.imageWithSystemSymbolName_accessibilityDescription_(symbol, tooltip)
    config = NSImageSymbolConfiguration.configurationWithPointSize_weight_(point_size, 0)
    btn = NSButton.alloc().initWithFrame_(NSMakeRect(0, 0, 28, 28))
    btn.setBordered_(False)
    btn.setImage_(image.imageWithSymbolConfiguration_(config))
    btn.setToolTip_(tooltip)
    btn.setAccessibilityLabel_(tooltip)
    btn.setTarget_(target)
    btn.setAction_(action)
    return btn


def _reset_text(window: RateWindow) -> str:
    from formatting import format_relative_reset, format_weekday_reset

    if window.resets_at is not None:
        return format_weekday_reset(window.resets_at)
    return format_relative_reset(window.minutes_to_reset)


def _window_icon(window: RateWindow) -> str:
    key = window_label_key(window)
    if key == "five_hour":
        return "alarm"
    if key == "short_window":
        return "timer"
    return "calendar"


def build_card(usage: Usage, updated_text, plan_label, target, open_action, quit_action):
    """Builds and returns the full card NSView."""
    root = FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, CARD_WIDTH, 10))
    y = 18

    title = _label(t("app_name"), size=14, weight="bold")
    title.setFrameOrigin_((PAD_X, y))
    root.addSubview_(title)

    badge_w, badge_h = 88, 18
    quit_btn = _symbol_button("power", target, quit_action, t("quit"))
    quit_x = CARD_WIDTH - PAD_X - quit_btn.frame().size.width
    badge_x = quit_x - 6 - badge_w
    badge = PillBadge.alloc().initWithFrame_text_target_action_(
        NSMakeRect(badge_x, y - 2, badge_w, badge_h),
        f"{plan_label.upper()} ↗",
        target,
        open_action,
    )
    badge.setToolTip_(t("open_chatgpt"))
    badge.setAccessibilityLabel_(t("open_chatgpt"))
    root.addSubview_(badge)

    quit_btn.setFrameOrigin_((quit_x, y - 7))
    root.addSubview_(quit_btn)
    y += 28

    primary_label = t(window_label_key(usage.primary))
    y = _add_window_section(
        root, y, _window_icon(usage.primary), primary_label,
        usage.primary.percent, _reset_text(usage.primary),
    )

    if usage.secondary is not None:
        y = _add_divider(root, y)
        sec_key = window_label_key(usage.secondary)
        # Prefer generic "secondary" label when both windows share the same length class.
        sec_label = t("secondary") if sec_key == window_label_key(usage.primary) else t(sec_key)
        y = _add_window_section(
            root, y, _window_icon(usage.secondary), sec_label,
            usage.secondary.percent, _reset_text(usage.secondary),
        )

    meta_rows = _collect_meta_rows(usage)
    if meta_rows:
        y = _add_divider(root, y, before=4, after=6)
        header = _label(t("meta_header"), size=10, weight="bold", color=NSColor.tertiaryLabelColor())
        header.setFrameOrigin_((PAD_X, y))
        root.addSubview_(header)
        y += 20
        for label, value, hot in meta_rows:
            y = _add_kv_row(root, y, label, value, hot=hot)

    y = _add_divider(root, y, before=4, after=6)

    updated = _label(updated_text, size=11, color=NSColor.tertiaryLabelColor())
    updated.setFrameOrigin_(((CARD_WIDTH - updated.frame().size.width) / 2, y))
    root.addSubview_(updated)
    y += updated.frame().size.height + 10

    root.setFrame_(NSMakeRect(0, 0, CARD_WIDTH, y))
    return root


def _collect_meta_rows(usage: Usage) -> list[tuple[str, str, bool]]:
    rows: list[tuple[str, str, bool]] = []
    if usage.limit_reached or not usage.allowed:
        rows.append((t("limit_reached"), "!", True))
    if usage.spend_control_reached:
        rows.append((t("spend_control"), "!", True))
    if usage.credits is not None:
        c = usage.credits
        if c.unlimited:
            rows.append((t("credits"), t("credits_unlimited"), False))
        else:
            rows.append((t("credits"), c.balance, c.overage_limit_reached))
        if c.overage_limit_reached:
            rows.append((t("credits_overage"), "!", True))
    if usage.reset_credits_available > 0:
        rows.append((t("reset_credits"), str(usage.reset_credits_available), False))
    return rows


def _add_window_section(root, y, icon_symbol, label_text, percent, reset_text):
    icon = _sf_symbol(icon_symbol, point_size=13)
    icon_w = icon.frame().size.width
    icon.setFrameOrigin_((PAD_X, y + 2))
    root.addSubview_(icon)

    label = _label(label_text, size=13)
    label.setFrameOrigin_((PAD_X + icon_w + 6, y))
    root.addSubview_(label)

    pct = _label(f"{percent:.0f}%", size=15, weight="bold")
    pct.sizeToFit()
    pct.setFrameOrigin_((CARD_WIDTH - PAD_X - pct.frame().size.width, y - 1))
    root.addSubview_(pct)
    y += 24

    bar = ProgressBar.alloc().initWithFrame_progress_color_(
        NSMakeRect(PAD_X, y, CARD_WIDTH - 2 * PAD_X, BAR_HEIGHT),
        percent / 100.0, bar_color(percent),
    )
    root.addSubview_(bar)
    y += BAR_HEIGHT + 8

    sub = _label(reset_text, size=11, color=NSColor.secondaryLabelColor())
    sub.setFrameOrigin_((PAD_X, y))
    root.addSubview_(sub)
    y += 24
    return y


def _add_kv_row(root, y, key, value, hot=False):
    key_label = _label(key, size=12, color=NSColor.secondaryLabelColor())
    key_label.setFrameOrigin_((PAD_X, y))
    root.addSubview_(key_label)

    color = COLOR_HOT if hot else NSColor.labelColor()
    val_label = _label(value, size=12, weight="semibold", color=color)
    val_label.sizeToFit()
    val_label.setFrameOrigin_((CARD_WIDTH - PAD_X - val_label.frame().size.width, y))
    root.addSubview_(val_label)
    return y + 20


def _add_divider(root, y, before=8, after=13):
    y += before
    line = Divider.alloc().initWithFrame_(NSMakeRect(PAD_X, y, CARD_WIDTH - 2 * PAD_X, 1))
    root.addSubview_(line)
    y += after
    return y

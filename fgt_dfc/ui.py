"""GTK4 / libadwaita user interface for FortiGate Dynamic Firewall Control."""
from __future__ import annotations

import os
import threading
import time
import traceback

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from . import (__version__, APP_ID, APP_NAME, APP_TITLE, COMMENTS, COPYRIGHT,  # noqa: E402
               CREDITS_CLAUDE, LICENSE_TEXT, REPO_URL)
from .api import ApiError, FortiGateClient, Policy, PolicyNotFound  # noqa: E402
from .config import Config, Rule, CONFIG_PATH  # noqa: E402

CSS = b"""
.pill {
  border-radius: 99px;
  padding: 3px 10px;
  font-weight: bold;
  font-size: 0.85em;
}
.pill.enabled  { background-color: alpha(@success_color, 0.18); color: @success_color; }
.pill.disabled { background-color: alpha(@view_fg_color, 0.10); color: alpha(@view_fg_color, 0.80); }
.pill.busy     { background-color: alpha(@accent_color, 0.16);  color: @accent_color; }
.pill.error    { background-color: alpha(@error_color, 0.16);   color: @error_color; }
.pill.unknown  { background-color: alpha(@view_fg_color, 0.06); color: alpha(@view_fg_color, 0.65); }
.conn-icon {
  background-color: alpha(@accent_color, 0.14);
  color: @accent_color;
  border-radius: 8px;
  min-width: 36px; min-height: 36px;
}
.action-bar { padding: 10px 14px; }
.kbd {
  font-family: monospace;
  font-size: 0.9em;
  padding: 2px 8px;
  border-radius: 6px;
  border: 1px solid alpha(@view_fg_color, 0.25);
  background-color: alpha(@view_fg_color, 0.06);
}
"""

PILL_KINDS = ("enabled", "disabled", "busy", "error", "unknown")


def make_pill(text: str = "Unknown", kind: str = "unknown") -> Gtk.Label:
    lbl = Gtk.Label(label=text, valign=Gtk.Align.CENTER)
    lbl.add_css_class("pill")
    set_pill(lbl, text, kind)
    return lbl


def set_pill(lbl: Gtk.Label, text: str, kind: str) -> None:
    lbl.set_label(text)
    for k in PILL_KINDS:
        lbl.remove_css_class(k)
    lbl.add_css_class(kind)


DEBUG = bool(os.environ.get("FGT_DFC_DEBUG"))


def _deliver(cb, value):
    """Run a callback on the GTK main loop; never let an exception escape silently."""
    try:
        cb(value)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    return GLib.SOURCE_REMOVE


def run_async(fn, on_ok=None, on_err=None):
    """Run *fn* in a worker thread; deliver result/exception on the GTK main loop.

    The exception object is passed to idle_add explicitly: Python deletes the
    name bound by ``except ... as e`` when the block ends, so a lambda that
    refers to ``e`` would fail with NameError and the UI would never update.
    """
    def worker():
        try:
            res = fn()
        except Exception as exc:  # noqa: BLE001
            if DEBUG:
                traceback.print_exc()
            if on_err:
                GLib.idle_add(_deliver, on_err, exc)
            return
        if on_ok:
            GLib.idle_add(_deliver, on_ok, res)
    threading.Thread(target=worker, daemon=True).start()


def err_text(e: Exception) -> str:
    return str(e) if isinstance(e, ApiError) else f"{type(e).__name__}: {e}"


# =========================================================================
# Settings dialog
# =========================================================================
class SettingsDialog(Adw.Dialog):
    def __init__(self, cfg: Config, token: str, on_save):
        super().__init__(title="Connection", content_width=500, content_height=640)
        self.cfg = cfg
        self.on_save = on_save

        tv = Adw.ToolbarView()
        hb = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: self.close())
        self.save_btn = Gtk.Button(label="Save")
        self.save_btn.add_css_class("suggested-action")
        self.save_btn.connect("clicked", self._save)
        hb.pack_start(cancel)
        hb.pack_end(self.save_btn)
        tv.add_top_bar(hb)

        page = Adw.PreferencesPage()

        g1 = Adw.PreferencesGroup(title="FortiGate")
        self.host = Adw.EntryRow(title="IP or hostname", text=cfg.host)
        self.host.connect("changed", self._validate)
        self.port = Adw.SpinRow.new_with_range(1, 65535, 1)
        self.port.set_title("HTTPS port")
        self.port.set_value(cfg.port)
        g1.add(self.host)
        g1.add(self.port)
        page.add(g1)

        g2 = Adw.PreferencesGroup(
            title="Authentication",
            description="REST API admin token. Saved in the GNOME keyring, not in the config file.")
        self.token = Adw.PasswordEntryRow(title="API token", text=token)
        g2.add(self.token)
        page.add(g2)

        g3 = Adw.PreferencesGroup(title="Security")
        self.verify = Adw.SwitchRow(
            title="Verify TLS certificate",
            subtitle="Off accepts the FortiGate's self-signed certificate",
            active=cfg.verify_tls)
        self.timeout = Adw.SpinRow.new_with_range(1, 120, 1)
        self.timeout.set_title("Request timeout")
        self.timeout.set_subtitle("Seconds")
        self.timeout.set_value(cfg.timeout)
        g3.add(self.verify)
        g3.add(self.timeout)
        page.add(g3)

        g4 = Adw.PreferencesGroup()
        self.test_row = Adw.ActionRow(title="Test connection",
                                      subtitle="Check the address and token before saving")
        self.test_btn = Gtk.Button(label="Test", valign=Gtk.Align.CENTER)
        self.test_btn.connect("clicked", self._test)
        self.test_row.add_suffix(self.test_btn)
        g4.add(self.test_row)
        page.add(g4)

        tv.set_content(page)
        self.set_child(tv)
        self._validate()

    def _validate(self, *_):
        self.save_btn.set_sensitive(bool(self.host.get_text().strip()))

    def _client(self) -> FortiGateClient:
        return FortiGateClient(self.host.get_text(), self.token.get_text().strip(),
                               int(self.port.get_value()), self.verify.get_active(),
                               float(self.timeout.get_value()))

    def _test(self, *_):
        self.test_btn.set_sensitive(False)
        self.test_row.set_subtitle("Connecting…")

        def ok(pols):
            self.test_btn.set_sensitive(True)
            self.test_row.set_subtitle(f"✓ Connected · {len(pols)} policies found")

        def fail(e):
            self.test_btn.set_sensitive(True)
            self.test_row.set_subtitle(GLib.markup_escape_text(f"✗ {err_text(e)}"))

        try:
            client = self._client()
        except ApiError as e:
            fail(e)
            return
        run_async(client.list_policies, ok, fail)

    def _save(self, *_):
        self.cfg.host = self.host.get_text().strip()
        self.cfg.port = int(self.port.get_value())
        self.cfg.verify_tls = self.verify.get_active()
        self.cfg.timeout = int(self.timeout.get_value())
        self.on_save(self.token.get_text().strip())
        self.close()


# =========================================================================
# Add-rule dialog
# =========================================================================
class AddRuleDialog(Adw.Dialog):
    def __init__(self, client_factory, existing: set[str], on_add):
        super().__init__(title="Add Rule", content_width=500, content_height=660)
        self.existing = existing
        self.on_add = on_add

        tv = Adw.ToolbarView()
        hb = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: self.close())
        self.add_btn = Gtk.Button(label="Add", sensitive=False)
        self.add_btn.add_css_class("suggested-action")
        self.add_btn.connect("clicked", self._add)
        hb.pack_start(cancel)
        hb.pack_end(self.add_btn)
        tv.add_top_bar(hb)

        page = Adw.PreferencesPage()
        g1 = Adw.PreferencesGroup(
            title="Rule",
            description="The policy name must match the name on the FortiGate exactly.")
        self.policy = Adw.EntryRow(title="Policy name")
        self.policy.connect("changed", self._validate)
        self.policy.connect("entry-activated", self._add)
        self.label = Adw.EntryRow(title="Label (optional)")
        self.label.connect("entry-activated", self._add)
        g1.add(self.policy)
        g1.add(self.label)
        page.add(g1)

        g2 = Adw.PreferencesGroup(title="Or pick from the firewall")
        self.count_lbl = Gtk.Label(label="", valign=Gtk.Align.CENTER)
        self.count_lbl.add_css_class("dim-label")
        g2.set_header_suffix(self.count_lbl)

        self.search = Gtk.SearchEntry(placeholder_text="Search policies", margin_bottom=10)
        self.search.connect("search-changed", lambda *_: self.list.invalidate_filter())
        g2.add(self.search)

        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.list.add_css_class("boxed-list")
        self.list.set_filter_func(self._filter)
        self.list.connect("row-activated", self._picked)
        self.placeholder = Gtk.Label(label="Loading policies…", margin_top=18, margin_bottom=18)
        self.placeholder.add_css_class("dim-label")
        self.placeholder.set_wrap(True)
        self.list.set_placeholder(self.placeholder)
        g2.add(self.list)
        page.add(g2)

        tv.set_content(page)
        self.set_child(tv)

        try:
            client = client_factory()
        except ApiError as e:
            self.placeholder.set_label(f"Policy list unavailable: {err_text(e)}")
            return
        run_async(client.list_policies, self._fill, self._fail)

    def _fill(self, pols: list[Policy]):
        self.count_lbl.set_label(f"{len(pols)} policies")
        self.placeholder.set_label("No matching policies")
        for p in sorted(pols, key=lambda p: p.name.lower()):
            if not p.name:
                continue
            row = Adw.ActionRow(title=GLib.markup_escape_text(p.name),
                                subtitle=f"ID {p.policyid} · {'enabled' if p.enabled else 'disabled'}",
                                activatable=True)
            row.policy_name = p.name
            if p.name in self.existing:
                row.set_sensitive(False)
                row.set_subtitle(row.get_subtitle() + " · already added")
            self.list.append(row)

    def _fail(self, e):
        self.placeholder.set_label(f"Could not load policies: {err_text(e)}")

    def _filter(self, row) -> bool:
        q = self.search.get_text().strip().lower()
        return not q or q in getattr(row, "policy_name", "").lower()

    def _picked(self, _lb, row):
        self.policy.set_text(row.policy_name)
        self.label.grab_focus()

    def _validate(self, *_):
        name = self.policy.get_text().strip()
        self.add_btn.set_sensitive(bool(name) and name not in self.existing)

    def _add(self, *_):
        if not self.add_btn.get_sensitive():
            return
        self.on_add(Rule(self.policy.get_text().strip(), self.label.get_text().strip()))
        self.close()


# =========================================================================
# Rule row
# =========================================================================
class RuleRow(Adw.ActionRow):
    def __init__(self, rule: Rule, on_remove):
        super().__init__(title=GLib.markup_escape_text(rule.display), activatable=True)
        self.rule = rule
        self.policy: Policy | None = None
        self._set_sub(None)
        self.pill = make_pill("Unknown", "unknown")
        self.add_suffix(self.pill)
        rm = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER,
                        tooltip_text="Remove rule from list")
        rm.add_css_class("flat")
        rm.update_property([Gtk.AccessibleProperty.LABEL], [f"Remove rule {rule.display}"])
        rm.connect("clicked", lambda *_: on_remove(self))
        self.add_suffix(rm)

    def _set_sub(self, extra: str | None):
        sub = self.rule.policy if self.rule.label else ""
        parts = [p for p in (sub, extra) if p]
        self.set_subtitle(GLib.markup_escape_text(" · ".join(parts)))

    def show_policy(self, pol: Policy):
        self.policy = pol
        self._set_sub(f"ID {pol.policyid}")
        if pol.enabled:
            set_pill(self.pill, "Enabled", "enabled")
        else:
            set_pill(self.pill, "Disabled", "disabled")

    def show_busy(self, text="Checking…"):
        set_pill(self.pill, text, "busy")

    def show_missing(self):
        self.policy = None
        self._set_sub("not found on firewall")
        set_pill(self.pill, "Not found", "error")

    def show_error(self):
        set_pill(self.pill, "Error", "error")

    def show_unknown(self):
        set_pill(self.pill, "Unknown", "unknown")


# =========================================================================
# Main window
# =========================================================================
class MainWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title="FortiGate Dynamic Firewall Control",
                         default_width=760, default_height=620)
        self.set_size_request(360, 400)
        self.cfg = Config.load()
        self.token = self.cfg.get_token()
        self.rows: dict[str, RuleRow] = {}
        self.busy = 0

        # ---------- header bar
        hb = Adw.HeaderBar()
        self.title = Adw.WindowTitle(title="FortiGate Dynamic Firewall Control")
        hb.set_title_widget(self.title)

        self.refresh_btn = Gtk.Button(icon_name="view-refresh-symbolic",
                                      tooltip_text="Refresh all rules (Ctrl+R)",
                                      action_name="win.refresh")
        add_btn = Gtk.Button(icon_name="list-add-symbolic",
                             tooltip_text="Add rule (Ctrl+N)", action_name="win.add-rule")
        hb.pack_start(self.refresh_btn)
        hb.pack_start(add_btn)

        menu = Gio.Menu()
        menu.append("Connection Settings", "win.settings")
        menu.append("Refresh All", "win.refresh")
        sec = Gio.Menu()
        sec.append("Keyboard Shortcuts", "app.shortcuts")
        sec.append("About FortiGate Dynamic Firewall Control", "app.about")
        menu.append_section(None, sec)
        menu_btn = Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu,
                                  tooltip_text="Main menu", primary=True)
        hb.pack_end(menu_btn)

        # ---------- connection card
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=22,
                          margin_top=24, margin_bottom=24, margin_start=12, margin_end=12)

        conn_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        conn_list.add_css_class("boxed-list")
        self.conn_row = Adw.ActionRow(title="Not configured")
        icon = Gtk.Image(icon_name=APP_ID + "-symbolic", pixel_size=18, valign=Gtk.Align.CENTER)
        icon.add_css_class("conn-icon")
        self.conn_row.add_prefix(icon)
        self.conn_pill = make_pill("Setup needed", "unknown")
        self.conn_row.add_suffix(self.conn_pill)
        edit = Gtk.Button(label="Edit…", valign=Gtk.Align.CENTER, action_name="win.settings")
        self.conn_row.add_suffix(edit)
        conn_list.append(self.conn_row)
        content.append(conn_list)

        # ---------- rules list
        rules_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        hdr = Gtk.Box(spacing=12)
        h = Gtk.Label(label="Rules", xalign=0, hexpand=True)
        h.add_css_class("heading")
        hint = Gtk.Label(label="Select a rule, then use the actions below", xalign=1,
                         ellipsize=3)
        hint.add_css_class("dim-label")
        hint.add_css_class("caption")
        hdr.append(h)
        hdr.append(hint)
        rules_box.append(hdr)

        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.list.add_css_class("boxed-list")
        self.list.connect("row-selected", self._on_selected)
        ph = Adw.StatusPage(icon_name=APP_ID + "-symbolic", title="No Rules Yet",
                            description="Add a FortiGate firewall policy by its name to control it here.")
        ph.add_css_class("compact")
        ph_btn = Gtk.Button(label="Add Rule…", halign=Gtk.Align.CENTER, action_name="win.add-rule")
        ph_btn.add_css_class("pill")
        ph_btn.add_css_class("suggested-action")
        ph.set_child(ph_btn)
        self.list.set_placeholder(ph)
        rules_box.append(self.list)
        content.append(rules_box)

        clamp = Adw.Clamp(maximum_size=760, child=content)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True, child=clamp)

        self.toasts = Adw.ToastOverlay(child=scroller)

        # ---------- bottom action bar
        bar = Gtk.Box(spacing=10)
        bar.add_css_class("action-bar")
        self.sel_lbl = Gtk.Label(xalign=0, hexpand=True, ellipsize=3, use_markup=True)
        self.status_btn = Gtk.Button(tooltip_text="Query the current status of the selected rule")
        sb = Adw.ButtonContent(icon_name="dialog-information-symbolic", label="Status")
        self.status_btn.set_child(sb)
        self.status_btn.connect("clicked", lambda *_: self._query_selected())
        self.disable_btn = Gtk.Button(label="Disable")
        self.disable_btn.add_css_class("destructive-action")
        self.disable_btn.connect("clicked", lambda *_: self._set_selected(False))
        self.enable_btn = Gtk.Button(label="Enable")
        self.enable_btn.add_css_class("suggested-action")
        self.enable_btn.connect("clicked", lambda *_: self._set_selected(True))
        for w in (self.sel_lbl, self.status_btn, self.disable_btn, self.enable_btn):
            bar.append(w)

        tv = Adw.ToolbarView(content=self.toasts)
        tv.add_top_bar(hb)
        tv.add_bottom_bar(bar)
        tv.set_bottom_bar_style(Adw.ToolbarStyle.RAISED)
        self.set_content(tv)

        # ---------- actions
        for name, cb in (("refresh", lambda *_: self.refresh_all()),
                         ("add-rule", lambda *_: self.open_add_rule()),
                         ("settings", lambda *_: self.open_settings())):
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", cb)
            self.add_action(a)

        # ---------- populate
        for r in self.cfg.rules:
            self._append_row(r)
        self._update_selection_ui()
        self._update_title()

        if self._configured():
            GLib.idle_add(lambda: (self.refresh_all(), False)[1])
        else:
            self._show_conn_unconfigured()
            GLib.idle_add(lambda: (self.open_settings(), False)[1])

    # ------------------------------------------------------------- helpers
    def _configured(self) -> bool:
        return bool(self.cfg.host and self.token)

    def _client(self) -> FortiGateClient:
        return FortiGateClient(self.cfg.host, self.token, self.cfg.port,
                               self.cfg.verify_tls, float(self.cfg.timeout))

    def toast(self, text: str, timeout: int = 4):
        t = Adw.Toast(title=GLib.markup_escape_text(text), timeout=timeout)
        self.toasts.add_toast(t)

    def _update_title(self):
        n = len(self.rows)
        host = self.cfg.host or "not configured"
        self.title.set_subtitle(f"{host} · {n} rule{'s' if n != 1 else ''}")

    def _show_conn_unconfigured(self):
        self.conn_row.set_title("Not configured")
        self.conn_row.set_subtitle("Set the FortiGate address and API token")
        set_pill(self.conn_pill, "Setup needed", "unknown")

    def _selected(self) -> RuleRow | None:
        row = self.list.get_selected_row()
        return row if isinstance(row, RuleRow) else None

    def _on_selected(self, *_):
        self._update_selection_ui()

    def _update_selection_ui(self):
        row = self._selected()
        if row:
            self.sel_lbl.set_markup(f"Selected: <b>{GLib.markup_escape_text(row.rule.display)}</b>")
        else:
            self.sel_lbl.set_markup('<span alpha="70%">No rule selected</span>')
        ok = row is not None and self.busy == 0 and self._configured()
        for b in (self.status_btn, self.disable_btn, self.enable_btn):
            b.set_sensitive(ok)
        self.refresh_btn.set_sensitive(self.busy == 0)

    def _begin(self):
        self.busy += 1
        self._update_selection_ui()

    def _end(self):
        self.busy = max(0, self.busy - 1)
        self._update_selection_ui()

    # ------------------------------------------------------------- rules
    def _append_row(self, rule: Rule) -> RuleRow:
        row = RuleRow(rule, self._confirm_remove)
        self.rows[rule.policy] = row
        self.list.append(row)
        return row

    def _confirm_remove(self, row: RuleRow):
        d = Adw.AlertDialog(
            heading="Remove Rule?",
            body=f"“{row.rule.display}” will be removed from this list. "
                 "The policy on the FortiGate is not changed.")
        d.add_response("cancel", "Cancel")
        d.add_response("remove", "Remove")
        d.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)
        d.set_default_response("cancel")
        d.set_close_response("cancel")

        def resp(_d, r):
            if r != "remove":
                return
            self.list.remove(row)
            self.rows.pop(row.rule.policy, None)
            self.cfg.rules = [x for x in self.cfg.rules if x.policy != row.rule.policy]
            self._save_cfg()
            self._update_title()
            self._update_selection_ui()
            self.toast(f"Removed '{row.rule.display}'")
        d.connect("response", resp)
        d.present(self)

    def _save_cfg(self):
        try:
            self.cfg.save()
        except OSError as e:
            self.toast(f"Could not save config: {e}")

    # ------------------------------------------------------------- dialogs
    def open_settings(self):
        def saved(token: str):
            in_keyring = self.cfg.set_token(token)
            self.token = token
            self._save_cfg()
            self._update_title()
            if token and not in_keyring:
                self.toast(f"No keyring available – token stored in {CONFIG_PATH} (mode 600)", 6)
            if self._configured():
                self.refresh_all()
            else:
                self._show_conn_unconfigured()
                self._update_selection_ui()
        SettingsDialog(self.cfg, self.token, saved).present(self)

    def open_add_rule(self):
        def added(rule: Rule):
            self.cfg.rules.append(rule)
            self._save_cfg()
            row = self._append_row(rule)
            self.list.select_row(row)
            self._update_title()
            if self._configured():
                self._query_row(row, announce=False)
        AddRuleDialog(self._client, set(self.rows), added).present(self)

    # ------------------------------------------------------------- api ops
    def refresh_all(self):
        if not self._configured():
            self._show_conn_unconfigured()
            self.toast("Configure the FortiGate address and API token first")
            return
        if self.busy:
            return
        for row in self.rows.values():
            row.show_busy()
        self.conn_row.set_title(f"FortiGate {self.cfg.host}")
        self.conn_row.set_subtitle("Connecting…")
        set_pill(self.conn_pill, "Checking…", "busy")
        self._begin()
        try:
            client = self._client()
        except ApiError as e:
            self._refresh_failed(e)
            return

        def ok(pols: list[Policy]):
            self._end()
            by_name = {p.name: p for p in pols}
            for name, row in self.rows.items():
                if name in by_name:
                    row.show_policy(by_name[name])
                else:
                    row.show_missing()
            self.conn_row.set_subtitle(
                f"Connected · {len(pols)} policies · last checked {time.strftime('%H:%M:%S')}")
            set_pill(self.conn_pill, "Online", "enabled")

        run_async(client.list_policies, ok, self._refresh_failed)

    def _refresh_failed(self, e):
        self._end()
        for row in self.rows.values():
            row.show_unknown()
        self.conn_row.set_subtitle(GLib.markup_escape_text(err_text(e)))
        set_pill(self.conn_pill, "Offline", "error")
        self.toast(err_text(e), 6)

    def _query_row(self, row: RuleRow, announce=True):
        row.show_busy()
        self._begin()

        def ok(pol: Policy):
            self._end()
            row.show_policy(pol)
            if announce:
                state = "enabled" if pol.enabled else "disabled"
                self.toast(f"Policy '{pol.name}' (ID {pol.policyid}) is {state}")

        def fail(e):
            self._end()
            if isinstance(e, PolicyNotFound):
                row.show_missing()
            else:
                row.show_error()
            self.toast(err_text(e), 6)

        try:
            client = self._client()
        except ApiError as e:
            fail(e)
            return
        run_async(lambda: client.find_policy(row.rule.policy), ok, fail)

    def _query_selected(self):
        row = self._selected()
        if row and self.busy == 0:
            self._query_row(row)

    def _set_selected(self, enable: bool):
        row = self._selected()
        if not row or self.busy:
            return
        row.show_busy("Enabling…" if enable else "Disabling…")
        self._begin()

        def ok(pol: Policy):
            self._end()
            row.show_policy(pol)
            self.toast(f"Policy '{pol.name}' (ID {pol.policyid}) has been "
                       f"{'enabled' if enable else 'disabled'} successfully.")

        def fail(e):
            self._end()
            if isinstance(e, PolicyNotFound):
                row.show_missing()
            else:
                row.show_error()
            self.toast(err_text(e), 6)

        try:
            client = self._client()
        except ApiError as e:
            fail(e)
            return
        run_async(lambda: client.set_status(row.rule.policy, enable), ok, fail)


# =========================================================================
# Keyboard shortcuts – single source for the accelerators and the About tab
# =========================================================================
# (display key, action name, accelerators, description)
SHORTCUTS = [
    ("Ctrl+R / F5", "win.refresh", ["<Primary>r", "F5"], "Refresh the status of all rules"),
    ("Ctrl+N", "win.add-rule", ["<Primary>n"], "Add a rule"),
    ("Ctrl+E", "app.enable", ["<Primary>e"], "Enable the selected rule"),
    ("Ctrl+D", "app.disable", ["<Primary>d"], "Disable the selected rule"),
    ("Ctrl+I", "app.status", ["<Primary>i"], "Query the status of the selected rule"),
    ("Ctrl+,", "win.settings", ["<Primary>comma"], "Connection settings"),
    ("Ctrl+?", "app.shortcuts", ["<Primary>question"], "Show these shortcuts"),
    ("F1", "app.about", ["F1"], "About this program"),
    ("Ctrl+Q", "app.quit", ["<Primary>q"], "Quit"),
]


# =========================================================================
# About window: About / Shortcuts / License
# =========================================================================
class AboutDialog(Adw.Dialog):
    def __init__(self, page: str = "about"):
        super().__init__(title=f"About {APP_TITLE}", content_width=520, content_height=600)
        stack = Adw.ViewStack(vexpand=True)
        stack.add_titled_with_icon(self._about_page(), "about", "About", "help-about-symbolic")
        stack.add_titled_with_icon(self._shortcuts_page(), "shortcuts", "Shortcuts",
                                   "preferences-desktop-keyboard-shortcuts-symbolic")
        stack.add_titled_with_icon(self._license_page(), "license", "License",
                                   "text-x-generic-symbolic")
        stack.set_visible_child_name(page)

        hb = Adw.HeaderBar()
        hb.set_title_widget(Adw.ViewSwitcher(stack=stack, policy=Adw.ViewSwitcherPolicy.WIDE))
        tv = Adw.ToolbarView(content=stack)
        tv.add_top_bar(hb)
        self.set_child(tv)

    @staticmethod
    def _about_page():
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, valign=Gtk.Align.CENTER,
                      margin_top=18, margin_bottom=18, margin_start=24, margin_end=24)
        icon = Gtk.Image(icon_name=APP_ID, pixel_size=96, margin_bottom=6)
        name = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER)
        name.set_markup(f'<span size="x-large" weight="bold">{GLib.markup_escape_text(APP_TITLE)}</span>')
        version = Gtk.Label(label=f"Version {__version__}")
        version.add_css_class("dim-label")
        cli = Gtk.Label()
        cli.set_markup(f"Command-line name: <tt>{APP_NAME}</tt>")
        cli.add_css_class("dim-label")
        comments = Gtk.Label(label=COMMENTS, wrap=True, justify=Gtk.Justification.CENTER,
                             margin_top=8)
        link = Gtk.LinkButton.new_with_label(REPO_URL, REPO_URL.replace("https://", ""))
        link.set_halign(Gtk.Align.CENTER)
        copyright_label = Gtk.Label(label=COPYRIGHT, margin_top=6)
        claude = Gtk.Label(label=CREDITS_CLAUDE, wrap=True, justify=Gtk.Justification.CENTER,
                           margin_top=6)
        legal = Gtk.Label(label="Released under the MIT License.\n"
                                "This program comes with absolutely no warranty.",
                          justify=Gtk.Justification.CENTER, margin_top=6)
        legal.add_css_class("dim-label")
        for w in (icon, name, version, cli, comments, link, copyright_label, claude, legal):
            box.append(w)
        return Gtk.ScrolledWindow(child=box, hscrollbar_policy=Gtk.PolicyType.NEVER)

    @staticmethod
    def _shortcuts_page():
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, valign=Gtk.Align.CENTER,
                      halign=Gtk.Align.CENTER, margin_top=18, margin_bottom=18)
        heading = Gtk.Label()
        heading.set_markup('<span size="large" weight="bold">Keyboard shortcuts</span>')
        box.append(heading)
        grid = Gtk.Grid(row_spacing=10, column_spacing=18, halign=Gtk.Align.CENTER)
        for row, (key, _action, _accels, text) in enumerate(SHORTCUTS):
            key_label = Gtk.Label(label=key, halign=Gtk.Align.END)
            key_label.add_css_class("kbd")
            grid.attach(key_label, 0, row, 1, 1)
            grid.attach(Gtk.Label(label=text, xalign=0), 1, row, 1, 1)
        box.append(grid)
        tip = Gtk.Label(label="Enable, Disable and Status act on the rule selected in the list.",
                        justify=Gtk.Justification.CENTER, wrap=True)
        tip.add_css_class("dim-label")
        box.append(tip)
        return Gtk.ScrolledWindow(child=box, hscrollbar_policy=Gtk.PolicyType.NEVER)

    @staticmethod
    def _license_page():
        # Re-flow the hard-wrapped license text so it wraps to the window width
        text = "\n\n".join(" ".join(par.split("\n")) for par in LICENSE_TEXT.strip().split("\n\n"))
        label = Gtk.Label(label=text, wrap=True, selectable=True, xalign=0, yalign=0,
                          margin_top=12, margin_bottom=12, margin_start=18, margin_end=18)
        return Gtk.ScrolledWindow(child=label, vexpand=True)


# =========================================================================
# Application
# =========================================================================
class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        GLib.set_application_name(APP_TITLE)
        self.win: MainWindow | None = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        theme.add_search_path(os.path.join(os.path.dirname(__file__), "icons"))
        prov = Gtk.CssProvider()
        prov.load_from_data(CSS, -1)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        actions = {
            "quit": lambda: self.quit(),
            "about": lambda: self.show_about("about"),
            "shortcuts": lambda: self.show_about("shortcuts"),
            "enable": lambda: self.win and self.win._set_selected(True),
            "disable": lambda: self.win and self.win._set_selected(False),
            "status": lambda: self.win and self.win._query_selected(),
        }
        for name, fn in actions.items():
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", lambda _a, _p, fn=fn: fn())
            self.add_action(a)
        for _key, action, accels, _text in SHORTCUTS:
            self.set_accels_for_action(action, accels)

    def do_activate(self):
        if not self.win:
            self.win = MainWindow(self)
        self.win.present()

    def show_about(self, page: str = "about"):
        if self.win:
            AboutDialog(page).present(self.win)


def main() -> int:
    return App().run([])

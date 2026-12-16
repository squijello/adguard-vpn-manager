"""Desktop editor. Only explicit Save sends a mutation to the backend."""
import json
import os
from pathlib import Path
import time
import subprocess as sp

from gi.repository import Gtk, GLib, GObject
import vpn_profile as profile
import dialogs


def confirm(parent, title, text, action):
    return dialogs.run(dialogs.message(parent, title, text, action=action, warning=True,
                                       destructive=True)) == Gtk.ResponseType.OK


class Editor(Gtk.Dialog):
    def __init__(self, parent, before):
        super().__init__(title='DNS and website exclusions', transient_for=parent, modal=True)
        self.before = before
        self.lists = {key: set(before[key]) for key in profile.MODES}
        self.set_default_size(485, -1)
        self.add_button('Cancel', Gtk.ResponseType.CANCEL).set_tooltip_text('Discard unsaved DNS and website changes.')
        self.save = self.add_button('Save', Gtk.ResponseType.OK)
        self.save.get_style_context().add_class('suggested-action')
        self.set_default_response(Gtk.ResponseType.CANCEL)
        box = self.get_content_area()
        box.set_border_width(14)
        box.set_spacing(10)
        pages = Gtk.Notebook()
        box.add(pages)
        def page(title):
            child = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9, border_width=12)
            tab = Gtk.Label(label=title)
            tab.set_tooltip_text('Choose how to resolve domain names.' if title == 'DNS' else
                                 'Choose which sites use or bypass the VPN.')
            pages.append_page(child, tab)
            return child

        dns = page('DNS')
        provider_label = dialogs.label('DNS provider', heading=True)
        dns.add(provider_label)
        self.provider = Gtk.ComboBoxText()
        self.provider.append('system', 'System DNS')
        for key, name in profile.PRESETS.items():
            self.provider.append(key, name)
        self.provider.append('custom', 'Custom DNS')
        dns.add(self.provider)
        custom = before['dns'] not in profile.PRESETS
        self.address = Gtk.Entry(placeholder_text='DNS server address')
        if custom:
            self.address.set_text(before['dns'])
        self.custom = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.custom.set_no_show_all(True)
        self.custom.add(self.address)
        self.custom.add(dialogs.label('Enter an IP address, tls://hostname or https://hostname/dns-query.'))
        self.custom.add(dialogs.label('For private AdGuard DNS, paste the full HTTPS address including the device ID. Omit credentials.'))
        for child in self.custom.get_children():
            child.show()
        dns.add(self.custom)
        self.dns_hint = dialogs.label('')
        dns.add(Gtk.Separator())
        dns.add(dialogs.label('While connected', heading=True))
        dns.add(self.dns_hint)
        self.provider.connect('changed', self.provider_changed)
        self.provider.set_active_id('system' if before['system'] else 'custom' if custom else before['dns'])

        sites = page('Website exclusions')
        mode_label = dialogs.label('Website routing', heading=True)
        sites.add(mode_label)
        self.mode = Gtk.ComboBoxText()
        self.mode.append('general', 'General — listed sites bypass the VPN')
        self.mode.append('selective', 'Selective — only listed sites use the VPN')
        sites.add(self.mode)
        sites.add(dialogs.label('Each mode has its own list. Sites that bypass the VPN can see your real IP even with the kill switch on. DNS filtering still applies.'))
        self.entry = Gtk.Entry(placeholder_text='example.org or *.example.org')
        row = Gtk.Box(spacing=6)
        row.pack_start(self.entry, True, True, 0)
        add = Gtk.Button(label='Add')
        row.add(add)
        sites.add(row)
        self.search = Gtk.SearchEntry(placeholder_text='Search this list')
        sites.add(self.search)
        self.model = Gtk.ListStore(str)
        self.view = Gtk.TreeView(model=self.model, headers_visible=False)
        column = Gtk.TreeViewColumn('Domain', Gtk.CellRendererText(), text=0)
        column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        self.view.append_column(column)
        scroll = Gtk.ScrolledWindow(min_content_height=110)
        scroll.add(self.view)
        self.empty = dialogs.label('')
        self.empty.set_halign(Gtk.Align.CENTER)
        self.empty.set_valign(Gtk.Align.CENTER)
        self.empty.set_no_show_all(True)
        overlay = Gtk.Overlay()
        overlay.add(scroll)
        overlay.add_overlay(self.empty)
        sites.pack_start(overlay, True, True, 0)
        row = Gtk.Box(spacing=6)
        sites.add(row)
        for label, handler in [('Remove selected', self.remove), ('Clear entire list…', self.clear)]:
            button = Gtk.Button(label=label)
            button.connect('clicked', handler)
            row.add(button)
        self.remove_button, self.clear_button = row.get_children()
        self.view.get_selection().connect('changed', lambda selection:
            self.remove_button.set_sensitive(selection.count_selected_rows() > 0))
        self.ack = Gtk.CheckButton(label='Acknowledge these website exclusions')
        self.ack.set_no_show_all(True)
        sites.add(self.ack)
        self.ack_hint = dialogs.label('Green split arrow with the kill switch on. Bypassed sites still see your real IP.')
        self.ack_hint.set_no_show_all(True)
        sites.add(self.ack_hint)
        self.was_acknowledged = (parent.info.get('bypass_acknowledged') is True
                                 and bool(profile.bypass_fingerprint(before)))
        self.ack.set_active(self.was_acknowledged)
        self.ack_list = (before['mode'], tuple(before['general']))
        self.message = dialogs.label('')
        box.add(self.message)
        self.mode.connect('changed', self.refresh)
        self.mode.connect('changed', lambda *_: self.search.set_text(''))
        self.search.connect('changed', self.refresh)
        add.connect('clicked', self.add_site)
        self.entry.connect('activate', self.add_site)
        self.mode.set_active_id(before['mode'])
        self.online = parent.info.get('mode') == 'online'
        readonly = 'Wait for the VPN to finish connecting or disconnecting before editing.'
        dialogs.hint(self.provider, 'Choose the DNS service to use while connected.', readonly)
        self.provider.bind_property('tooltip-text', provider_label, 'tooltip-text', GObject.BindingFlags.SYNC_CREATE)
        dialogs.hint(self.address, 'Enter the DNS server IP or full TLS or HTTPS address.', readonly)
        self.mode.set_tooltip_text('General bypasses listed sites. Selective routes only listed sites through the VPN.')
        dialogs.hint(self.entry, 'Enter a domain or use *.example.org for subdomains. Press Enter to add it.', readonly)
        dialogs.hint(add, 'Add this domain to the current list. Save to apply it.', readonly)
        self.search.set_tooltip_text('Filter this list without changing its contents.')
        self.view.set_tooltip_text('Select a site to remove it from this list.')
        dialogs.hint(self.remove_button, 'Remove the selected site from this list.',
                     lambda w: 'Select a site to remove.' if w.get_parent().is_sensitive() else readonly)
        dialogs.hint(self.clear_button, 'Remove every site in this mode, including sites hidden by the search.',
                     lambda w: 'This list is empty.' if w.get_parent().is_sensitive() else readonly)
        dialogs.hint(self.ack, 'Show a green split arrow for this list. Acknowledging it does not change routing.',
                     lambda w: 'Clear the search to review the full list.' if self.save.get_sensitive() else readonly)
        dialogs.hint(self.save, 'Save these settings for the next connection.', readonly)
        if self.online:
            self.message.set_text('Saving will reconnect the VPN with the kill switch active.')
            self.save.set_label('Save and reconnect')
            self.save.set_tooltip_text('Save the changes and briefly reconnect with the kill switch active.')
        elif parent.info.get('mode') != 'offline' or parent.info.get('guard') is not False:
            self.message.set_text('View only. Wait for a stable connection or a verified disconnect.')
            pages.get_nth_page(0).set_sensitive(False)
            self.entry.set_sensitive(False)
            add.set_sensitive(False)
            row.set_sensitive(False)
            self.ack.set_sensitive(False)
            # Keep the list selector and search usable for inspection.
            self.mode.set_tooltip_text('Preview either list.')
            self.save.set_sensitive(False)
            for control in (self.provider, self.address, self.entry, add, self.ack,
                            self.remove_button, self.clear_button, self.view):
                control.set_tooltip_text(readonly)
        else:
            self.save.set_tooltip_text('Save these settings for the next connection.')
            self.message.set_text('Changes apply on your next connection.')

        self.ack.connect('toggled', self.update_save)
        self.mode.bind_property('tooltip-text', mode_label, 'tooltip-text', GObject.BindingFlags.SYNC_CREATE)
        self.provider.connect('changed', self.update_save)
        self.address.connect('changed', self.update_save)
        self.entry.connect('changed', self.update_save)
        self.mode.connect('changed', self.update_save)

    def update_save(self, *_):
        if not self.save.get_sensitive():
            return
        try:
            unchanged = self.result() == self.before
        except ValueError:
            unchanged = False
        only_ack = unchanged and self.ack.get_active() != self.was_acknowledged
        if only_ack:
            self.save.set_label('Save')
            self.save.set_tooltip_text('Change only the indicator without reconnecting.')
            self.message.set_text('Only the indicator changes for this computer. The VPN will not reconnect.')
        elif self.online:
            self.save.set_label('Save and reconnect')
            self.save.set_tooltip_text('Save the changes and briefly reconnect with the kill switch active.')
            self.message.set_text('Saving will reconnect the VPN with the kill switch active.')
        else:
            self.save.set_tooltip_text('Save these settings for the next connection.')
            self.message.set_text('Changes apply on your next connection.')

    def provider_changed(self, combo):
        choice = combo.get_active_id()
        self.custom.set_visible(choice == 'custom')
        self.address.set_sensitive(choice == 'custom')
        self.dns_hint.set_text(
            'Your current DNS settings stay in place. Your router may handle DNS requests outside the VPN.'
            if choice == 'system' else
            'AdGuard will change system DNS while the VPN is active. Check local and Tailscale names after connecting.')

    def current(self):
        return self.lists[self.mode.get_active_id()]

    def refresh(self, *_):
        key = (self.mode.get_active_id(), tuple(sorted(self.lists['general'])))
        if key != self.ack_list:
            self.ack_list = key
            self.ack.set_active(False)
        eligible = key[0] == 'general' and bool(key[1])
        self.ack.set_visible(eligible)
        self.ack_hint.set_visible(eligible)
        if eligible and self.save.get_sensitive():
            self.ack.set_sensitive(not self.search.get_text())
            self.ack_hint.set_text('Clear the search to review the entire list.' if self.search.get_text()
                                   else 'Show a green split arrow with the kill switch on. Changing the list resets this choice.')
        if hasattr(self, 'online'):
            self.update_save()
        self.model.clear()
        for item in sorted(self.current()):
            if self.search.get_text().lower() in item:
                self.model.append([item])

        self.remove_button.set_sensitive(False)
        self.clear_button.set_sensitive(bool(self.current()))
        self.empty.set_text('No matching sites' if self.search.get_text() else 'No websites in this list')
        self.empty.set_visible(len(self.model) == 0)

    def add_site(self, *_):
        try:
            item = profile.domain(self.entry.get_text().strip())
            if item in self.current():
                raise ValueError('Already listed.')
            if len(self.current()) >= 200:
                raise ValueError('This list is full.')
        except ValueError as error:
            self.message.set_text(str(error))
            return
        self.current().add(item)
        self.message.set_text('Website added. Save and reconnect to apply.' if self.online else 'Website added. Save to apply on your next connection.')
        self.entry.set_text('')
        self.search.set_text('')
        self.refresh()

    def remove(self, *_):
        model, index = self.view.get_selection().get_selected()
        if index is not None:
            self.current().remove(model[index][0])
            self.refresh()

    def clear(self, *_):
        if self.current() and confirm(self, 'Clear this website list?', 'This removes every domain in the current mode, including sites hidden by your search. Save to apply the change.', 'Clear list'):
            self.current().clear()
            self.refresh()

    def result(self):
        choice = self.provider.get_active_id()
        # Preserve a pre-existing dormant upstream during a sites-only edit.
        # Explicitly returning from VPN DNS restores the CLI default as well.
        system_dns = self.before['dns'] if self.before['system'] else 'default'
        dns = {'system': system_dns, 'custom': self.address.get_text().strip()}.get(choice, choice)
        if self.entry.get_text().strip():
            raise ValueError('Press Add or empty the domain field before saving.')
        data = profile.validate(dict(dns=dns, system=choice == 'system', mode=self.mode.get_active_id(),
                                     **{m: sorted(s) for m, s in self.lists.items()}))
        if data['mode'] == 'selective' and not data['selective']:
            raise ValueError('Add a website before using Selective mode.')
        return data


def enrolled():
    """Preflight without prompting. pkexec independently checks the actual viewer."""
    start = Path('/proc/self/stat').read_text().rsplit(')', 1)[1].split()[19]
    subject = f'{os.getpid()},{start},{os.getuid()}'
    return sp.run(['/usr/bin/pkcheck', '--action-id', 'io.github.squijello.avm.view',
                   '--process', subject, '--detail', 'program', '/usr/lib/avm/profile-view'],
                  capture_output=True, timeout=5).returncode == 0


class Controller:
    def __init__(self, parent, helper, worker):
        self.parent, self.helper, self.worker = parent, helper, worker
        self.default_label = parent.profile_button.get_label()
        self.generation = 0
        self.read_timer = None
        self.reset()

    def reset(self):
        self.generation += 1
        self.stop_read_feedback()
        self.cache = None
        self.authorized = False
        self.loading = self.waiting = False
        self.stamp = 0

    def show_read_feedback(self):
        self.read_timer = None
        self.parent.profile_button.set_sensitive(False)
        self.parent.profile_button.set_label('Reading settings…')
        return False

    def stop_read_feedback(self):
        if self.read_timer is not None:
            GLib.source_remove(self.read_timer)
            self.read_timer = None
        button = self.parent.profile_button
        if button.get_label() != self.default_label:
            button.set_label(self.default_label)
        button.set_sensitive(True)

    def preload(self):
        if not self.loading:
            self.loading = True
            self.worker(self.request, self.generation, 'preload')

    def open(self, *_):
        if self.parent.busy or self.waiting:
            return
        if self.cache is not None and time.monotonic() - self.stamp < 300:
            self.edit(self.cache)
            return
        self.waiting = True
        # Ignore duplicate clicks immediately, without repainting for fast reads.
        self.read_timer = GLib.timeout_add(400, self.show_read_feedback)
        if not self.loading:
            self.read_profile()

    def read_profile(self):
        self.loading = True
        self.worker(self.request, self.generation, 'profile-read')

    def request(self, generation, action, payload=None):
        error = data = None
        try:
            if action == 'preload' and not enrolled():
                GLib.idle_add(self.finish, generation, action, None, None)
                return
            command = self.helper('profile-read' if action == 'preload' else action)
            proc = sp.run(command, input=json.dumps(payload) if payload else '',
                          text=True, capture_output=True, timeout=1200 if payload else 150)
            if proc.returncode:
                error = profile.failure(proc.returncode, proc.stderr)
                raise RuntimeError()
            data = profile.validate(json.loads(proc.stdout))
            if payload and data != payload['after']:
                data = None
                raise RuntimeError()
        except sp.TimeoutExpired:
            error = 'The settings helper timed out. Check status before retrying.'
        except (OSError, ValueError, RuntimeError, IndexError):
            error = error or 'Invalid response from the settings helper.'
        only_ack = bool(payload and 'acknowledge' in payload and payload['before'] == payload['after'])
        GLib.idle_add(self.finish, generation, action, data, error, only_ack)

    def finish(self, generation, action, data, error, only_ack=False):
        if generation != self.generation:
            return
        parent = self.parent
        self.loading = False
        saving = action in ('profile-save', 'profile-apply')
        # An unenrolled preload skipped the helper. A failed real read has
        # already used its retry budget, so do not start another batch.
        if action == 'preload' and data is None and error is None and self.waiting:
            if parent.busy:
                self.waiting = False
            else:
                self.read_profile()
                return
        self.stop_read_feedback()
        if saving:
            parent.busy = False
            parent.panel.set_sensitive(True)
            parent.quit_item.set_sensitive(True)
            parent.last_command = time.monotonic_ns()
            parent.detail.set_text('Refreshing VPN status…')
        if action == 'preload' and data is not None:
            self.authorized = True
        if data is not None and self.authorized:
            self.cache = data
            self.stamp = time.monotonic()
        if not saving and not self.waiting:
            return
        self.waiting = False
        if data is not None and not saving:
            self.edit(data)
            return
        if data is None:
            self.reset()
        text = error or ('VPN reconnected. Settings and tunnel verified.' if action == 'profile-apply'
                         else 'Settings saved and verified. Connect to test them.')
        if only_ack and not error:
            text = 'Indicator preference saved. Website routing has not changed.'
        title = ('Settings saved' if not error else
                 'Authorization cancelled' if error == 'Authorization cancelled.' else
                 'Could not save settings' if saving else 'Could not load settings')
        if title == 'Authorization cancelled':
            return
        dialogs.run(dialogs.message(parent, title, text, error=bool(error)))

    def edit(self, data):
        parent = self.parent
        dialog = Editor(parent, data)
        if data is self.cache:
            dialog.message.set_text('Last verified settings. ' + dialog.message.get_text())
        dialog.show_all()
        while dialog.run() == Gtk.ResponseType.OK:
            try:
                after = dialog.result()
            except ValueError as error:
                dialog.message.set_text(str(error))
                continue
            only_ack = after == data
            acknowledged = dialog.ack.get_active()
            if only_ack and acknowledged == dialog.was_acknowledged:
                break
            if after['mode'] == 'selective' and not confirm(dialog, 'Use Selective mode?', 'Only listed sites will use the VPN. Almost all other traffic may expose your real IP even with the kill switch on.', 'Use Selective mode'):
                continue
            if parent.busy or parent.info.get('mode') != ('online' if dialog.online else 'offline'):
                dialog.message.set_text('Connection changed. Reopen settings.')
                continue
            action = 'profile-apply' if dialog.online and not only_ack else 'profile-save'
            payload = dict(before=data, after=after, guard=parent.info.get('guard'),
                           lan=parent.network[0], tailscale=parent.network[1])
            if acknowledged != dialog.was_acknowledged or (acknowledged and after['general'] != data['general']):
                payload['acknowledge'] = acknowledged
            if action == 'profile-apply':
                parent.title_label.set_text('Applying VPN settings…')
                parent.icon.set_from_icon_name(parent.get_icon_name()+'-alert',Gtk.IconSize.DIALOG)
                parent.tray.set_icon_full(parent.get_icon_name()+'-alert','Applying VPN settings…')
            parent.busy = True
            parent.panel.set_sensitive(False)
            parent.quit_item.set_sensitive(False)
            parent.profile_button.set_label('Saving settings…')
            parent.detail.set_text('Applying settings and reconnecting…' if action == 'profile-apply' else 'Saving settings…')
            self.worker(self.request, self.generation, action, payload)
            break
        dialog.destroy()

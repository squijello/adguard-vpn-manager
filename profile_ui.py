"""Desktop editor. Only explicit Save sends a mutation to the backend."""
import json
import os
from pathlib import Path
import time
import subprocess as sp

from gi.repository import Gtk, GLib
import vpn_profile as profile


def note(text):
    return Gtk.Label(label=text, wrap=True, max_width_chars=52, xalign=0)


def confirm(parent, text):
    dialog = Gtk.MessageDialog(transient_for=parent, modal=True, text=text,
                               message_type=Gtk.MessageType.WARNING, buttons=Gtk.ButtonsType.OK_CANCEL)
    dialog.set_default_response(Gtk.ResponseType.CANCEL)
    result = dialog.run()
    dialog.destroy()
    return result == Gtk.ResponseType.OK


class Editor(Gtk.Dialog):
    def __init__(self, parent, before):
        super().__init__(title='DNS and website exclusions', transient_for=parent, modal=True)
        self.before = before
        self.lists = {key: set(before[key]) for key in profile.MODES}
        self.add_button('Cancel', Gtk.ResponseType.CANCEL)
        self.save = self.add_button('Save', Gtk.ResponseType.OK)
        box = self.get_content_area()
        box.set_border_width(14)
        box.set_spacing(10)
        pages = Gtk.Notebook()
        box.add(pages)
        def page(title):
            child = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9, border_width=12)
            pages.append_page(child, Gtk.Label(label=title))
            return child

        dns = page('DNS')
        self.provider = Gtk.ComboBoxText()
        self.provider.append('system', 'System DNS (unchanged)')
        for key, name in profile.PRESETS.items():
            self.provider.append(key, name)
        self.provider.append('custom', 'Custom DNS')
        dns.add(self.provider)
        custom = before['dns'] not in profile.PRESETS
        self.address = Gtk.Entry(placeholder_text='DNS server address')
        if custom:
            self.address.set_text(before['dns'])
        dns.add(self.address)
        self.provider.connect('changed', lambda combo: self.address.set_sensitive(combo.get_active_id() == 'custom'))
        self.provider.set_active_id('system' if before['system'] else 'custom' if custom else before['dns'])
        dns.add(note('Enter an IP address, tls://hostname or https://hostname/dns-query. For private AdGuard DNS, paste the full DNS-over-HTTPS URL including the device ID. Do not include credentials.'))
        dns.add(note('System DNS may use your router outside the VPN. Other choices let AdGuard change system DNS while connected. Test local and Tailscale names after connecting.'))

        sites = page('Website exclusions')
        self.mode = Gtk.ComboBoxText()
        self.mode.append('general', 'General — listed sites bypass the VPN')
        self.mode.append('selective', 'Selective — only listed sites use the VPN')
        sites.add(self.mode)
        sites.add(note('Each mode has its own list. Bypassed sites may see your real IP even with the kill switch on. This does not allowlist DNS filters.'))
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
        sites.add(scroll)
        row = Gtk.Box(spacing=6)
        sites.add(row)
        for label, handler in [('Remove selected', self.remove), ('Clear entire list…', self.clear)]:
            button = Gtk.Button(label=label)
            button.connect('clicked', handler)
            row.add(button)
        self.message = note('')
        box.add(self.message)
        self.mode.connect('changed', self.refresh)
        self.mode.connect('changed', lambda *_: self.search.set_text(''))
        self.search.connect('changed', self.refresh)
        add.connect('clicked', self.add_site)
        self.entry.connect('activate', self.add_site)
        self.mode.set_active_id(before['mode'])
        self.online = parent.info.get('mode') == 'online'
        if self.online:
            self.message.set_text('Saving will reconnect the VPN with the kill switch active.')
            self.save.set_label('Save and reconnect')
        elif parent.info.get('mode') != 'offline' or parent.info.get('guard') is not False:
            self.message.set_text('View only. Wait for a stable connection or a verified disconnect.')
            pages.get_nth_page(0).set_sensitive(False)
            self.entry.set_sensitive(False)
            add.set_sensitive(False)
            row.set_sensitive(False)
            # Keep the list selector and search usable for inspection.
            self.mode.set_tooltip_text('Preview either list.')
            self.save.set_sensitive(False)
        else:
            self.message.set_text('Changes apply on your next connection.')

    def current(self):
        return self.lists[self.mode.get_active_id()]

    def refresh(self, *_):
        self.model.clear()
        for item in sorted(self.current()):
            if self.search.get_text().lower() in item:
                self.model.append([item])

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
        self.message.set_text('Added. Save to apply on your next connection.')
        self.entry.set_text('')
        self.search.set_text('')
        self.refresh()

    def remove(self, *_):
        model, index = self.view.get_selection().get_selected()
        if index is not None:
            self.current().remove(model[index][0])
            self.refresh()

    def clear(self, *_):
        if self.current() and confirm(self, 'Clear every domain in this mode, including hidden search results?'):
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
        self.generation = 0
        self.reset()

    def reset(self):
        self.generation += 1
        self.parent.profile_button.set_label('DNS and website exclusions…')
        self.parent.profile_button.set_sensitive(True)
        self.cache = None
        self.authorized = False
        self.loading = self.waiting = False
        self.stamp = 0

    def preload(self):
        if not self.loading:
            self.loading = True
            self.worker(self.request, self.generation, 'preload')

    def open(self, *_):
        if self.parent.busy:
            return
        if self.cache is not None and time.monotonic() - self.stamp < 300:
            self.edit(self.cache)
            return
        self.waiting = True
        self.parent.profile_button.set_sensitive(False)
        self.parent.profile_button.set_label('Reading settings…')
        if not self.loading:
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
        GLib.idle_add(self.finish, generation, action, data, error)

    def finish(self, generation, action, data, error):
        if generation != self.generation:
            return
        parent = self.parent
        self.loading = False
        saving = action in ('profile-save', 'profile-apply')
        if action == 'preload' and data is None and self.waiting:
            self.open()
            return
        if saving:
            parent.busy = False
            parent.panel.set_sensitive(True)
            parent.quit_item.set_sensitive(True)
            parent.last_command = time.monotonic_ns()
            parent.detail.set_text('Refreshing VPN status…')
        parent.profile_button.set_sensitive(True)
        parent.profile_button.set_label('DNS and website exclusions…')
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
        dialog = Gtk.MessageDialog(transient_for=parent, modal=True, text=text, buttons=Gtk.ButtonsType.OK)
        dialog.run()
        dialog.destroy()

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
            if after == data:
                break
            if after['mode'] == 'selective' and not confirm(dialog, 'Almost all traffic may leave outside the VPN, even with the kill switch on. Use Selective mode?'):
                continue
            if parent.busy or parent.info.get('mode') != ('online' if dialog.online else 'offline'):
                dialog.message.set_text('Connection changed. Reopen settings.')
                continue
            action = 'profile-apply' if dialog.online else 'profile-save'
            payload = dict(before=data, after=after, guard=parent.info.get('guard'),
                           lan=parent.network[0], tailscale=parent.network[1])
            if dialog.online:
                parent.title_label.set_text('Applying VPN settings…')
                parent.icon.set_from_icon_name(parent.get_icon_name()+'-alert',Gtk.IconSize.DIALOG)
                parent.tray.set_icon_full(parent.get_icon_name()+'-alert','Applying VPN settings…')
            parent.busy = True
            parent.panel.set_sensitive(False)
            parent.quit_item.set_sensitive(False)
            parent.profile_button.set_label('Saving settings…')
            parent.detail.set_text('Applying settings and reconnecting…' if dialog.online else 'Saving settings…')
            self.worker(self.request, self.generation, action, payload)
            break
        dialog.destroy()

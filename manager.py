#!/usr/bin/python3 -I
import json
from pathlib import Path
import subprocess as sp
import sys
import threading
import time

# avm runs with Python isolated mode. Only load the packaged desktop module.
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'lib/avm'))


def terminal_status(args):
    if args not in (['status'], ['status','--json']):
        sys.exit('Usage: avm status [--json]')
    result=sp.run(['/usr/bin/pkexec','/usr/lib/avm/control','status'],
                  stdout=sp.PIPE,text=True)
    if result.returncode:
        return result.returncode
    info=json.loads(result.stdout)
    mode=info['mode']
    if '--json' in args:
        print(json.dumps(info))
    else:
        print('AVM:',mode)
        if mode=='online':
            if info.get('city'):
                print('Connected city:',info['city'].title())
            else:
                print('Connected city: unconfirmed')
                if info.get('requested_location'):
                    print('Requested location:',info['requested_location'])
            if info.get('site_mode'):
                print('Website routing:', info['site_mode'])
            print('Observed IPv4:' if info.get('site_mode') else 'Tunnel IPv4:',info['ip'])
        if info.get('error'):
            print(info['error'])
        print('Kill switch:', 'unverified' if info.get('guard_unverified') else
              {True:'on',False:'off'}.get(info.get('guard'),'unknown'))
    return int(mode=='error')


if __name__=='__main__' and sys.argv[1:2]==['status']:
    sys.exit(terminal_status(sys.argv[1:]))

import gi
import locations
import updates
import upgrade
import os
import tempfile
import connection
import recovery
import onboarding
import cli_trust
gi.require_version('Gtk','3.0')
gi.require_version('Gdk','3.0')
from gi.repository import Gdk, GdkPixbuf, Pango, GObject
gi.require_version('AyatanaAppIndicator3','0.1')
from gi.repository import Gtk, GLib, Gio, AyatanaAppIndicator3 as Tray
import dialogs

def helper(action, *args):
    if action == 'account':
        return ['/usr/bin/pkexec','/usr/lib/avm/account-view']
    if action == 'profile-read':
        return ['/usr/bin/pkexec','/usr/lib/avm/profile-view']
    if action in ('allow','revoke'):
        return ['/usr/bin/pkexec','/usr/lib/avm/access',action]
    if action in ('watch','status','off','locations'):
        args=()
    program = 'control' if action in ('watch','status','locations','on','off','guard','autoconnect','network','switch') else 'backend'
    return ['/usr/bin/pkexec','/usr/lib/avm/'+program,action,*args]


APP_ID = 'io.github.squijello.VpnManager'
GLib.set_prgname(APP_ID)
GLib.set_application_name('AdGuard VPN Manager')
VERSION = (Path(updates.__file__).parent/'VERSION').read_text().strip()
CONFIG = Path(GLib.get_user_config_dir())
PREFS = CONFIG/'avm.json'
AUTO = CONFIG/'autostart/avm.desktop'


def display_location(info):
    return info.get('city','').title() or info.get('requested_location','')


def worker(fn,*args):
    threading.Thread(target=fn,args=args,daemon=True).start()


def primary_action(button):
    dialogs.accent(button)
    style=Gtk.CssProvider()
    style.load_from_data(b'button { border-radius: 24px; -gtk-outline-radius: 24px; font-weight: 600; }')
    button.get_style_context().add_provider(style,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


class Shield(Gtk.Overlay):
    """Decorate the native status icon without changing its meaning or tray asset."""
    def __init__(self,icon):
        super().__init__()
        self.icon=icon
        self.art=Gtk.Image()
        self.add(self.art)
        self.add_overlay(icon)
        self.paint=None
        self.height=156
        self.source=(Path(updates.__file__).parent/'orbit.svg').read_bytes()
        icon.connect('notify::icon-name',self.redraw)
        self.connect('style-updated',self.redraw)

    def redraw(self,*_):
        fg=self.get_style_context().get_color(Gtk.StateFlags.NORMAL)
        dark=fg.red+fg.green+fg.blue>1.5
        suffix=self.icon.get_icon_name()[0][len(APP_ID):]
        palettes={'-offline':('#526780','#adc3dd'),'-alert':('#a04c08','#ffbd60'),
                  '-bypass':('#205abc','#7ebaff')}
        colour=palettes.get(suffix,('#007680','#39e5eb'))[dark]
        if self.paint==(colour,self.height):
            return
        self.paint=colour,self.height
        loader=GdkPixbuf.PixbufLoader.new_with_type('svg')
        loader.set_size(round(292*self.height/156),self.height)
        loader.write(self.source.replace(b'#00848d',colour.encode()))
        loader.close()
        self.art.set_from_pixbuf(loader.get_pixbuf())


class NavigationRow(Gtk.Button):
    def __init__(self, text, icon):
        super().__init__(relief=Gtk.ReliefStyle.NONE)
        style=Gtk.CssProvider()
        style.load_from_data(b'button { min-height: 36px; padding: 0; border-width: 0; }')
        self.get_style_context().add_provider(style,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        row=Gtk.Box(spacing=10)
        row.add(Gtk.Image.new_from_icon_name(icon,Gtk.IconSize.MENU))
        self.caption=Gtk.Label(xalign=0)
        self.set_label(text)
        row.pack_start(self.caption,True,True,0)
        chevron=Gtk.Image.new_from_icon_name('go-next-symbolic',Gtk.IconSize.MENU)
        chevron.set_opacity(0.65)
        row.add(chevron)
        self.add(row)

    def set_label(self,text):
        self.caption.set_text(text)
        self.get_accessible().set_name(text)

    def get_label(self):
        return self.caption.get_text()


class Window(Gtk.ApplicationWindow):
    def __init__(self,app):
        super().__init__(application=app,title='AdGuard VPN Manager')
        # Let the visible stack page determine the window size.
        dialogs.accent(self)
        self.set_resizable(False)
        self.set_border_width(20)
        self.set_icon_name(APP_ID)
        self.connect('delete-event', lambda window, event: window.hide_on_delete())
        self.panel=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12)
        # Only onboarding has its own size. All desktop pages share one allocation.
        self.pages=Gtk.Stack(transition_type=Gtk.StackTransitionType.SLIDE_LEFT_RIGHT,
                             transition_duration=180)
        self.panel.add(self.pages)
        self.summary=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=16,valign=Gtk.Align.CENTER)
        self.pages.add_named(self.summary,'connection')
        self.settings=self.scroll_page('settings')
        header=Gtk.HeaderBar(show_close_button=True,has_subtitle=False)
        self.navigation=Gtk.Button()
        self.navigation.connect('clicked',self.navigate)
        self.navigation.get_style_context().add_class('flat')
        header.pack_start(self.navigation)
        self.set_titlebar(header)
        header.show_all()
        self.connect_after('key-press-event',self.back_key)
        self.panel.bind_property('sensitive',self.navigation,'sensitive',0)
        self.stack=Gtk.Stack()
        self.stack.set_homogeneous(False)
        self.stack.add_named(self.panel,'main')
        self.add(self.stack)
        self.stack.show()
        self.info={}
        self.alerts=recovery.Alerts()
        self.last_command=0
        self.busy=False
        self.auto='--login' in sys.argv
        smoke='--smoke' in sys.argv
        prefs={'city':'Toronto','guard':True} if smoke else onboarding.preferences(PREFS,AUTO)
        self.icon=Gtk.Image.new_from_icon_name(APP_ID+'-offline',Gtk.IconSize.DIALOG)
        self.icon.set_pixel_size(54)
        self.shield=Shield(self.icon)
        self.indicator=Gtk.Stack()
        self.indicator.add_named(self.shield,'shield')
        self.spinner=Gtk.Spinner(width_request=38,height_request=38,
                                 halign=Gtk.Align.CENTER,valign=Gtk.Align.CENTER)
        self.indicator.add_named(self.spinner,'progress')
        self.title_label=Gtk.Label()
        self.detail=Gtk.Label(label='Checking VPN…',wrap=True,max_width_chars=36)
        self.detail.set_justify(Gtk.Justification.CENTER)
        # Reserve the IP line across transitions, allowing longer errors to wrap.
        self.detail.set_size_request(-1,self.detail.create_pango_layout('Ag\nAg').get_pixel_size()[1])
        self.primary=Gtk.Button(label='Check status',height_request=44)
        self.primary.set_sensitive(False)
        primary_action(self.primary)
        self.primary.connect('clicked',self.primary_clicked)
        self.action='status'
        self.primary.set_tooltip_text('Waiting for the VPN status.')
        status=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=5)
        status.add(self.title_label)
        status.add(self.detail)
        for widget in [self.indicator,status,self.primary,dialogs.separator()]:
            self.summary.pack_start(widget,False,False,0)
        self.prefer_guard=prefs.get('guard',True)
        self.kill=Gtk.Switch(active=False,sensitive=False)
        self.start=Gtk.Switch(active=AUTO.exists())
        dialogs.hint(self.kill, 'Block direct internet traffic if the VPN drops. Review exceptions in Settings.',
                     'Wait for a stable connection or disconnect to change the kill switch.')
        dialogs.hint(self.start, 'Connect in the tray after you sign in to your desktop.')
        self.row(self.summary,'Kill switch',self.kill)
        self.row(self.summary,'Connect at login',self.start)
        self.guard_signal=self.kill.connect('notify::active',self.change_guard)
        self.start.connect('notify::active',self.autostart)
        box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.settings.add(box)
        self.catalog_file=Path(GLib.get_user_cache_dir())/'avm'/'locations.json'
        self.favourites=locations.favourites(prefs.get("favourites"))
        self.catalog=[]
        self.loading=False
        self.pickers=[]
        self.watch_input=None
        self.monitor_lost=False
        self.watch_failures=0
        self.startup_refresh=not self.auto and not smoke
        self.catalog_failed=False
        if not smoke:
            try:
                rows=json.loads(self.catalog_file.read_text())
                if isinstance(rows,list) and all(isinstance(r,list) and len(r)==4 and
                        all(isinstance(field,str) and len(field)<=80 for field in r)
                        and locations.valid(r[0]) for r in rows):
                    self.catalog=locations.ordered(rows)
            except (OSError,ValueError,RecursionError):
                pass
        self.city=Gtk.Entry(text=prefs.get('city',''),placeholder_text='VPN location')
        self.location_label=Gtk.Label(label='<b>VPN location</b>',use_markup=True,xalign=0)
        control_gap=12
        self.location_label.set_margin_bottom(8)
        box.add(self.location_label)
        box.add(self.picker(self.city))
        self.saved_city=self.city.get_text()
        self.city.connect('activate',self.apply_location)
        dialogs.hint(self.city, 'Choose a location or type a city and press Enter. Switching reconnects the VPN.',
                     'Wait for a stable VPN connection or disconnect before choosing a location.')
        self.city.bind_property('tooltip-text',self.location_label,'tooltip-text',GObject.BindingFlags.SYNC_CREATE)
        self.city.get_accessible().set_name('VPN location')
        self.city_signal=self.city.connect('changed',self.city_changed)
        self.quantum=Gtk.Switch(sensitive=False)
        self.quantum_value=None
        self.quantum_signal=self.quantum.connect('notify::active',self.change_quantum)
        self.quantum_label=self.row(box,'Post-quantum encryption',self.quantum)
        self.quantum.get_parent().set_margin_top(control_gap)
        self.quantum.set_tooltip_text('Waiting for the AdGuard encryption setting.')
        box.add(dialogs.separator(margin_top=14,margin_bottom=14))
        box.add(Gtk.Label(label='<b>Kill switch exceptions</b>',use_markup=True,xalign=0,margin_bottom=8))
        self.network=(prefs.get('lan','on'),prefs.get('tailscale','auto'))
        self.lan=Gtk.Switch(active=self.network[0]=='on')
        dialogs.hint(self.lan, 'Allow direct access to private networks, local DNS and device discovery. Turning this off can interrupt local DNS.',
                     'Wait for a stable VPN status before changing exceptions.')
        self.tail=Gtk.ComboBoxText()
        self.tail.append('auto','Auto')
        self.tail.append('off','Off')
        self.tail.set_active_id(self.network[1])
        dialogs.hint(self.tail, 'Auto allows the running Tailscale service and its network. Off removes those exceptions without stopping Tailscale.',
                     'Wait for a stable VPN status before changing exceptions.')
        self.row(box,'Allow local network',self.lan)
        self.lan.get_parent().set_margin_bottom(control_gap)
        self.row(box,'Tailscale',self.tail)
        self.lan_signal=self.lan.connect('notify::active',self.change_network)
        self.tail_signal=self.tail.connect('changed',self.change_network)
        box.add(dialogs.separator(margin_top=12,margin_bottom=6))
        import profile_ui
        self.profile_button=NavigationRow('DNS and website exclusions','network-workgroup-symbolic')
        dialogs.hint(self.profile_button, 'Choose a DNS provider and decide which websites use the VPN.',
                     'Wait while the manager reads your settings.')
        self.profiles=profile_ui.Controller(self,helper,worker)
        self.profile_button.connect('clicked',self.profiles.open)
        box.add(self.profile_button)
        access=NavigationRow('Passwordless controls','changes-prevent-symbolic')
        dialogs.hint(access, 'Allow or revoke passwordless VPN controls and access to account and website details.')
        access.connect('clicked',self.manage_access)
        box.add(access)
        self.details_button=NavigationRow('Connection details','dialog-information-symbolic')
        dialogs.hint(self.details_button,'View the current session or export a private status report.')
        self.details_button.connect('clicked',self.open_details)
        box.add(self.details_button)
        self.build_details()
        self.account_button=NavigationRow('Account details','avatar-default-symbolic')
        self.account_button.connect('clicked',self.open_account)
        self.account_button.set_sensitive(False)
        self.account_button.set_tooltip_text('Waiting for the VPN status.')
        # A sensitive wrapper receives hover events when the row is disabled.
        self.account_row=Gtk.EventBox(visible_window=False)
        self.account_row.add(self.account_button)
        box.add(self.account_row)
        self.build_account()
        # Closing hides the window. Minimizing leaves it visible to GTK.
        # The normal page change clears account data and cancels pending views.
        self.connect('hide', lambda window: window.show_page(False))
        self.show_page(False)
        box.add(dialogs.separator(margin_top=6,margin_bottom=16))
        footer=Gtk.Box(spacing=12)
        about=Gtk.Label(label=f'Unofficial client\n{VERSION}',xalign=0)
        about.set_opacity(0.85)
        footer.pack_start(about,True,True,0)
        self.check_button=Gtk.Button(label='Check for updates')
        self.check_button.set_tooltip_text('Waiting for the VPN status before checking for updates.')
        self.check_button.connect('clicked',self.manual_check)
        self.check_button.set_sensitive(False)
        self.checking_release=False
        self.reset_check_id=None
        footer.add(self.check_button)
        box.pack_end(footer,False,False,0)
        self.restore_controls=[]
        self.switch_controls=(self.primary,self.kill,self.start,self.city.get_parent(),
                              self.lan,self.tail,access,self.details_button,self.account_button,self.quantum,self.logout)
        self.update=Gtk.Button()
        dialogs.hint(self.update, 'Update the shared AdGuard VPN command-line client.',
                     'Disconnect and allow internet access before updating the VPN client.')
        self.update.connect('clicked',self.update_clicked)
        self.panel.add(self.update)
        self.update.set_no_show_all(True)
        self.schedule=None if smoke else updates.ReleaseSchedule()
        self.available=''
        self.offer=Gtk.Button()
        dialogs.hint(self.offer, 'Review the manager update before installing it.')
        self.offer.set_no_show_all(True)
        self.offer.connect('clicked',self.open_release)
        self.panel.add(self.offer)
        self.tray=Tray.Indicator.new(APP_ID,APP_ID+'-offline',Tray.IndicatorCategory.SYSTEM_SERVICES)
        menu=Gtk.Menu()
        for label,callback in [('Open AdGuard VPN Manager',self.present),('Quit Interface',app.quit)]:
            item=Gtk.MenuItem(label=label)
            dialogs.hint(item, 'Show the VPN window.' if label.startswith('Open') else
                         'Close the interface without disconnecting the VPN.')
            item.connect('activate',lambda _,fn=callback:fn())
            menu.append(item)
        self.quit_item=item
        self.tray_offer=Gtk.MenuItem()
        dialogs.hint(self.tray_offer, 'Review the manager update before installing it.')
        self.tray_offer.set_no_show_all(True)
        self.tray_offer.connect('activate',self.open_release)
        menu.insert(self.tray_offer,1)
        menu.show_all()
        self.tray.set_menu(menu)
        self.tray.set_status(Tray.IndicatorStatus.ACTIVE)
        # Realize the contents without mapping a window at graphical login.
        self.panel.show_all()
        # Measure once before mapping so opening Settings never grows the
        # window downwards. GTK reports content and work area in logical pixels.
        display=self.get_display()
        monitor=display.get_primary_monitor() or display.get_monitor(0)
        width=max(312,box.get_preferred_width()[1])
        natural=box.get_preferred_height_for_width(width)[1]
        available=monitor.get_workarea().height-144 if monitor else natural
        height=max(336,min(natural,available))
        if height<natural:
            # Leave a gap between the reserved scrollbar and the switches.
            box.set_margin_end(8)
            width+=8+self.settings.get_vscrollbar().get_preferred_width()[1]
        self.shield.height=max(86,min(156,height-282))
        self.icon.set_pixel_size(min(54,self.shield.height//3))
        self.shield.redraw()
        self.summary.set_spacing(max(10,min(19,(height-330)//6)))
        self.pages.set_size_request(width,height)
        if smoke:
            from gtk_smoke import smoke as run_smoke
            GLib.idle_add(run_smoke,self,app)
        elif prefs:
            worker(self.watch)
        else:
            self.auto=False
            self.setup_page()

    def scroll_page(self,name):
        page=Gtk.ScrolledWindow()
        page.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
        page.set_overlay_scrolling(False)
        self.pages.add_named(page,name)
        return page

    def build_details(self):
        self.details=self.scroll_page('details')
        box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12)
        self.details.add(box)
        self.stats_timer=None
        self.fields=[]
        for title in ('Status','Kill switch','Duration','Downloaded','Uploaded'):
            if title=='Duration':
                box.add(dialogs.separator())
            value=Gtk.Label(xalign=1,wrap=True,max_width_chars=18)
            self.row(box,title,value)
            self.fields.append(value)
        note=Gtk.Label(wrap=True,xalign=0,max_width_chars=32)
        note.set_text('Totals cover the current tunnel only. A new tunnel starts a new session.')
        note.get_style_context().add_class('dim-label')
        box.pack_start(note,True,True,0)
        self.export_button=Gtk.Button(label='Export diagnostics…')
        dialogs.hint(self.export_button,'Preview a private status report and save it locally. Nothing is sent.')
        self.export_button.connect('clicked',self.export_report)
        box.add(self.export_button)

    def open_subpage(self,page,title):
        self.profiles.cancel_view()
        self.set_title(title)
        self.navigation.set_tooltip_text('Back to Settings')
        self.navigation.get_accessible().set_name('Back to Settings')
        self.pages.set_visible_child(page)
        page.get_vadjustment().set_value(0)
        self.navigation.grab_focus()

    def open_details(self,*_):
        if self.busy or self.stats_timer is not None:
            return
        self.open_subpage(self.details,'Connection details')
        self.refresh_details()
        self.stats_timer=GLib.timeout_add_seconds(1,self.refresh_details)

    def refresh_details(self):
        values=(connection.STATES.get(self.info.get('mode'),'Unknown'),
                connection.protection(self.info),*connection.stats(self.info))
        for label,value in zip(self.fields,values):
            label.set_text(value)
        return True

    def export_report(self,*_):
        report=connection.report(self.info,VERSION)
        preview=dialogs.message(self,'Review diagnostics',report+'\nOnly the text above will be saved. Nothing is sent.',action='Save…')
        if dialogs.run(preview)!=Gtk.ResponseType.OK:
            return
        chooser=Gtk.FileChooserNative.new('Save diagnostics',self,Gtk.FileChooserAction.SAVE,'Save','Cancel')
        try:
            chooser.set_local_only(True)
            chooser.set_current_name('avm-diagnostics.txt')
            chooser.set_do_overwrite_confirmation(True)
            if chooser.run()!=Gtk.ResponseType.ACCEPT:
                return
            target=chooser.get_filename()
        finally:
            chooser.destroy()
        try:
            if not target:
                raise OSError
            connection.write_private(Path(target),report)
        except OSError:
            dialogs.run(dialogs.message(self,'Could not save diagnostics','Choose a writable folder and try again.',error=True))

    def build_account(self):
        self.account=self.scroll_page('account')
        box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=10)
        self.account.add(box)
        self.account_generation=0
        self.email=''
        self.reveal=Gtk.ToggleButton(label='Reveal',sensitive=False)
        self.reveal.set_tooltip_text('The email address is unavailable.')
        self.reveal.connect('toggled',self.display_email)
        self.email_label=self.row(box,'Email',self.reveal)
        self.email_label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.email_label.set_max_width_chars(18)
        box.add(dialogs.separator())
        self.account_fields={}
        for key,title in [('subscription','Subscription'),('status','Status'),('devices','Simultaneous devices'),('expires','Valid until')]:
            value=Gtk.Label(xalign=1,wrap=True,max_width_chars=19)
            self.row(box,title,value)
            self.account_fields[key]=value
        self.account_note=Gtk.Label(wrap=True,max_width_chars=32)
        box.pack_start(self.account_note,True,True,0)
        manage=Gtk.LinkButton.new_with_label('https://my.adguard.com/','Manage account ↗')
        manage.set_tooltip_text('Open your AdGuard account in your browser.')
        box.add(manage)
        self.logout=Gtk.Button(label='Sign out',sensitive=False)
        self.logout.set_tooltip_text('Disconnect before signing out.')
        self.logout.connect('clicked',self.sign_out)
        box.add(self.logout)

    def display_email(self,*_):
        visible=self.reveal.get_active()
        self.reveal.set_label('Hide' if visible else 'Reveal')
        self.reveal.set_tooltip_text(('Hide the account email.' if visible else 'Show the full account email.')
                                     if self.email else 'The email address is unavailable.')
        email=self.email if visible else '••••••@••••••' if self.email else 'Email unavailable'
        self.email_label.set_text(email)
        self.email_label.set_tooltip_text(self.email if visible else None)

    def clear_account(self):
        self.account_generation+=1
        self.email=''
        self.reveal.set_active(False)
        self.reveal.set_sensitive(False)
        self.display_email()
        for field in self.account_fields.values():
            field.set_text('—')
        self.account_note.set_text('')

    def can_view_account(self):
        return (not self.busy and self.info.get('mode')=='offline'
                and self.info.get('guard') is False)

    def open_account(self,*_):
        if not self.can_view_account():
            return
        self.clear_account()
        self.open_subpage(self.account,'Account details')
        for key in ('status','devices'):
            self.account_fields[key].get_parent().hide()
        self.email_label.set_text('Email')
        self.account_note.set_text('Reading account details…')
        worker(self.read_account,self.account_generation)

    def read_account(self,generation):
        data={}
        try:
            result=sp.run(helper('account'),input='',text=True,capture_output=True,timeout=150)
            if result.returncode==0:
                data=json.loads(result.stdout)
        except (OSError,ValueError,sp.TimeoutExpired):
            pass
        GLib.idle_add(self.account_ready,generation,data)

    def account_ready(self,generation,data):
        if generation!=self.account_generation:
            return
        if not isinstance(data,dict) or not all(isinstance(v,str) for v in data.values()):
            data={}
        self.email=data.get('email','')
        self.reveal.set_sensitive(bool(self.email))
        self.display_email()
        for key,field in self.account_fields.items():
            value=data.get(key,'—')
            if key=='expires':
                try:
                    value=time.strftime('%B %d, %Y',time.strptime(value,'%Y-%m-%d'))
                except ValueError:
                    pass
            field.set_text(value)
            if key in ('status','devices'):
                field.get_parent().set_visible(bool(data.get(key)))
        note=''
        if not data:
            note='Account details unavailable. Go back and reopen to retry.'
        elif self.email and not any(data.get(key) for key in self.account_fields):
            note='Signed in. Subscription details are unavailable.'
        self.account_note.set_text(note)

    def hide_account(self,*_):
        if self.pages.get_visible_child()==self.account:
            self.show_page(True)

    def sign_out(self,*_):
        if self.confirm('Sign out of AdGuard VPN?', 'This signs the shared manager profile out for everyone on this computer.', 'Sign out'):
            self.show_page(False)
            self.execute('logout')

    def request_quantum(self):
        self.show_quantum(None)
        stream=self.watch_input
        if stream:
            try:
                stream.write('Q')
                stream.flush()
            except (OSError,ValueError):
                pass

    def show_quantum(self,value):
        self.quantum_value=value
        with self.quantum.handler_block(self.quantum_signal):
            self.quantum.set_active(value=='on')
        self.update_quantum_control()

    def update_quantum_control(self):
        enabled=self.can_change_quantum()
        self.quantum.set_sensitive(enabled)
        if self.quantum_value is None:
            hint='Encryption setting unavailable. Reopen Settings to retry.'
        elif not enabled:
            hint='Wait for a stable connection or disconnect to change encryption.'
        else:
            hint='Use post-quantum protection when connecting. Changing this while connected requires a reconnect.'
        self.quantum.set_tooltip_text(hint)

    def can_change_quantum(self):
        return (not self.busy and self.quantum_value in ('on','off') and
                (self.info.get('mode')=='online' or
                 (self.info.get('mode')=='offline' and self.info.get('guard') is False)))

    def change_quantum(self,*_):
        target='on' if self.quantum.get_active() else 'off'
        self.show_quantum(self.quantum_value)
        if not self.can_change_quantum() or target==self.quantum_value:
            return
        request=dict(before=self.quantum_value,after=target,mode=self.info['mode'],
                     guard=self.info.get('guard'),lan=self.network[0],tailscale=self.network[1])
        if request['mode']=='online' and not self.confirm('Reconnect to apply this change?',
                'The VPN will briefly disconnect. The kill switch will stay on during the change.','Apply and reconnect'):
            return
        if (not self.can_change_quantum() or self.info['mode']!=request['mode']
                or self.info.get('guard')!=request['guard']):
            return
        self.busy=True
        self.panel.set_sensitive(False)
        self.quit_item.set_sensitive(False)
        self.quantum_label.set_text('Reconnecting…' if request['mode']=='online' else 'Saving setting…')
        self.tray.set_icon_full(APP_ID+'-alert','Applying encryption settings…')
        worker(self.save_quantum,request)

    def save_quantum(self,request):
        import vpn_profile
        error=None
        try:
            result=sp.run(helper('quantum'),input=json.dumps(request),text=True,capture_output=True,timeout=1200)
            if result.returncode:
                error=vpn_profile.failure(result.returncode,result.stderr)
            elif json.loads(result.stdout)!=request['after']:
                error='Could not verify the encryption setting.'
        except (OSError,ValueError,sp.TimeoutExpired):
            error='Check the VPN status and encryption setting before retrying.'
        GLib.idle_add(self.quantum_done,request,error)

    def quantum_done(self,request,error):
        self.busy=False
        self.last_command=time.monotonic_ns()
        self.panel.set_sensitive(True)
        self.quit_item.set_sensitive(True)
        self.quantum_label.set_text('Post-quantum encryption')
        if request['mode']=='online':
            self.show_state(dict(mode='checking',guard=None))
        else:
            self.show_state(self.info)
        self.request_quantum()
        if error:
            dialogs.run(dialogs.message(self,'Encryption change failed',error,error=True))

    def show_page(self,settings):
        label='Back to connection' if settings else 'Settings'
        icon='go-previous-symbolic' if settings else 'applications-system-symbolic'
        self.navigation.set_image(Gtk.Image.new_from_icon_name(icon,Gtk.IconSize.BUTTON))
        self.navigation.set_tooltip_text(label)
        self.navigation.get_accessible().set_name(label)
        self.set_title('Settings' if settings else 'AdGuard VPN Manager')
        previous=self.pages.get_visible_child_name()
        returning=previous in ('account','details')
        if self.stats_timer is not None:
            GLib.source_remove(self.stats_timer)
            self.stats_timer=None
        if previous=='account':
            self.clear_account()
        self.profiles.cancel_view()
        self.pages.set_visible_child_name('settings' if settings else 'connection')
        if settings and not returning:
            self.request_quantum()
            self.settings.get_vadjustment().set_value(0)

    def navigate(self,*_):
        self.show_page(self.pages.get_visible_child()!=self.settings)
        self.navigation.grab_focus()

    def back_key(self,_,event):
        if (event.keyval==Gdk.KEY_Escape and self.navigation.is_sensitive()
                and self.pages.get_visible_child()!=self.summary):
            self.navigate()
            return True
        return False

    def update_check_button(self):
        mode=self.info.get('mode')
        ready=mode=='online' or (mode=='offline' and self.info.get('guard') is False)
        self.check_button.set_sensitive(ready and not self.checking_release)
        self.check_button.set_tooltip_text('An update check is already running.' if self.checking_release else
            'Check GitHub for a new version of AdGuard VPN Manager.' if ready else
            'Wait for a verified VPN connection or disconnect and allow internet access.')

    def manual_check(self,*_):
        if self.busy or not self.check_button.get_sensitive():
            return
        self.start_check(updates.DAY,True)

    def start_check(self,interval,manual=False):
        self.checking_release=True
        self.update_check_button()
        if manual:
            if self.reset_check_id:
                GLib.source_remove(self.reset_check_id)
                self.reset_check_id=None
            self.check_button.set_label('Checking…')
        worker(self.check_release,interval,manual)

    def check_release(self,interval,manual):
        try:
            available=updates.check(self.catalog_file.with_name('release.json'),VERSION,interval,manual=manual)
        except Exception as exc:
            print(f'Manager release check failed: {exc}',file=sys.stderr)
            available=None
        GLib.idle_add(self.check_finished,available,manual)

    def reset_check_label(self):
        self.check_button.set_label('Check for updates')
        self.reset_check_id=None
        return False

    def check_finished(self,available,manual):
        self.checking_release=False
        if not manual:
            self.schedule.finished()
        if available is not None:
            self.release_result(available)
        if manual:
            label='Check failed · Try again' if available is None else (
                'Update available' if available else 'No newer release')
            self.check_button.set_label(label)
            self.reset_check_id=GLib.timeout_add_seconds(5,self.reset_check_label)
        self.update_check_button()

    def release_result(self,available):
        self.available=available
        for widget in (self.offer,self.tray_offer):
            widget.set_label(f'Update available · {available}')
            widget.set_visible(bool(available))

    def open_release(self,*_):
        if self.busy or self.checking_release or not self.available:
            return
        self.present()
        self.busy=True
        self.panel.set_sensitive(False)
        self.tray_offer.set_sensitive(False)
        self.quit_item.set_sensitive(False)
        self.offer.set_label('Loading release notes…')
        worker(self.load_notes,self.available)

    def load_notes(self,target):
        try:
            notes=updates.release_notes(target)
        except Exception:
            GLib.idle_add(self.end_upgrade,'Could not load the current release. Try again later.')
            return
        GLib.idle_add(self.review_upgrade,target,notes)

    def review_upgrade(self,target,notes):
        if not self.confirm('Update AdGuard VPN Manager',notes,'Update',target=target):
            self.end_upgrade()
            return
        self.offer.set_label('Downloading and verifying…')
        worker(self.install_upgrade,target)

    def install_upgrade(self,target):
        message='Download or signature verification failed. No update was installed.'
        try:
            parts=upgrade.download(target)
            with tempfile.TemporaryDirectory() as folder:
                upgrade.verify(Path(folder),target,parts)
            GLib.idle_add(self.offer.set_label,'Waiting for approval and installation…')
            message='Installation failed. Check the installed version before retrying.'
            payload=upgrade.encode(parts)
            result=sp.Popen(['/usr/bin/pkexec','--disable-internal-agent','/usr/lib/avm/upgrade.py',target],
                            stdin=sp.PIPE)
            try:
                result.communicate(input=payload,timeout=300)
            except sp.TimeoutExpired:
                # A privileged helper may already be running dpkg. Close the
                # transfer and reap asynchronously, never wait on the GTK path.
                result.stdin.close()
                worker(result.wait)
                raise
            if result.returncode in (126,127):
                GLib.idle_add(self.end_upgrade,'Administrator approval was cancelled or unavailable.')
            elif result.returncode:
                GLib.idle_add(self.end_upgrade,message)
            else:
                GLib.idle_add(self.restart_interface)
        except Exception as exc:
            print(f'Manager update failed: {exc}',file=sys.stderr)
            GLib.idle_add(self.end_upgrade,message)

    def restart_interface(self):
        try:
            os.execv('/usr/bin/avm',['/usr/bin/avm'])
        except OSError:
            self.end_upgrade('Update installed. Quit the interface and reopen VPN Manager.')

    def end_upgrade(self,error=None):
        self.busy=False
        self.panel.set_sensitive(True)
        self.tray_offer.set_sensitive(True)
        self.quit_item.set_sensitive(True)
        self.release_result(self.available)
        if error:
            dialogs.run(dialogs.message(self,'VPN Manager update',error))

    def picker(self,entry):
        row=Gtk.Box(spacing=6)
        entry.set_width_chars(14)
        entry.set_max_length(63)
        row.pack_start(entry,True,True,0)
        button=Gtk.MenuButton()
        button.set_image(Gtk.Image.new_from_icon_name('pan-down-symbolic',Gtk.IconSize.BUTTON))
        dialogs.hint(button, 'Browse or search available VPN locations.',
                     'Wait for a stable VPN connection or disconnect before choosing a location.')
        button.get_accessible().set_name('Choose a VPN location')
        row.add(button)
        pop=Gtk.Popover.new(button)
        button.set_popover(pop)
        box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=6)
        box.set_border_width(10)
        pop.add(box)
        search=Gtk.SearchEntry(placeholder_text='Search city, country or code')
        search.set_tooltip_text('Filter locations by city, country or country code.')
        box.add(search)
        view=Gtk.ScrolledWindow()
        view.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
        view.set_size_request(290,185)
        items=Gtk.ListBox()
        items.set_selection_mode(Gtk.SelectionMode.NONE)
        view.add(items)
        box.add(view)
        note=Gtk.Label(wrap=True,max_width_chars=35,xalign=0)
        box.add(note)
        refresh=Gtk.Button(label='Retry')
        refresh.set_tooltip_text('Try downloading the VPN location list again.')
        note.set_no_show_all(True)
        refresh.set_no_show_all(True)
        box.add(refresh)
        def update_star(button,identity,city):
            starred=identity in self.favourites
            icon='starred-symbolic' if starred else 'non-starred-symbolic'
            button.set_image(Gtk.Image.new_from_icon_name(icon,Gtk.IconSize.MENU))
            hint=f'Remove {city} from favourites' if starred else f'Add {city} to favourites'
            button.set_tooltip_text(hint)
            button.get_accessible().set_name(hint)

        def toggle_star(button,identity):
            self.favourites.symmetric_difference_update({identity})
            if entry is self.city:
                try:
                    self.save()
                except OSError:
                    self.favourites.symmetric_difference_update({identity})
                    dialogs.run(dialogs.message(self,'Could not save favourites','Check your configuration folder permissions.',error=True))
                    return
            render()

        def choose(_,item):
            if self.ambiguous_location(item.destination):
                return
            entry.set_text(item.destination)
            pop.popdown()
            if entry is self.city:
                self.apply_location()
        def render(*_):
            for item in items.get_children():
                items.remove(item)
            query=locations.search_key(search.get_text().strip())
            rows=[[locations.FASTEST,'','','']]+locations.ranked(self.catalog,self.favourites)
            current=entry.get_text().strip()
            if (locations.valid(current) and current!=locations.FASTEST and
                    not any(current.casefold()==r[0].casefold() for r in self.catalog)):
                rows.append([current,'Selected','',''])
            for city,country,code,ping in rows:
                if query not in locations.search_key(' '.join((city,country,code))):
                    continue
                item=Gtk.ListBoxRow()
                item.destination=city
                item.set_tooltip_text('Let AdGuard choose a location when connecting.' if city==locations.FASTEST
                                      else 'Switch to this location now.' if entry==self.city and self.info.get('mode')=='online'
                                      else 'Use this location on the next connection.')
                line=Gtk.Box(spacing=8)
                line.set_margin_top(6)
                line.set_margin_bottom(6)
                line.pack_start(Gtk.Label(label=' · '.join(filter(None,(city,country))),
                                          xalign=0,wrap=True,max_width_chars=24),True,True,0)
                if code:
                    identity=locations.favourite_id(city,code)
                    star=Gtk.Button(relief=Gtk.ReliefStyle.NONE)
                    star.get_style_context().add_class('image-button')
                    update_star(star,identity,city)
                    star.connect('clicked',toggle_star,identity)
                    line.pack_end(star,False,False,0)
                if ping:
                    line.pack_end(Gtk.Label(label=ping,xalign=1),False,False,0)
                item.add(line)
                items.add(item)
            if not items.get_children():
                empty=Gtk.ListBoxRow(activatable=False)
                empty.add(Gtk.Label(label='No matches'))
                items.add(empty)
            items.show_all()
            view.get_vadjustment().set_value(0)
        def opened(*_):
            search.set_text('')
            render()
            search.grab_focus()
            self.retry_visibility()
        items.connect('row-activated',choose)
        search.connect('search-changed',render)
        pop.connect('show',opened)
        refresh.connect('clicked',self.refresh_catalog)
        entry.location_menu=(search,items,render)
        self.pickers.append((render,note,refresh))
        box.show_all()
        return row

    def can_refresh(self):
        return (not self.busy and not self.loading and self.watch_input is not None
                and self.info.get('mode')=='offline' and self.info.get('guard') is False)

    def retry_visibility(self):
        visible=self.catalog_failed and not self.catalog and self.can_refresh()
        for _,note,button in self.pickers:
            note.set_text('Could not load locations.')
            note.set_visible(visible)
            button.set_visible(visible)

    def refresh_catalog(self,*_):
        stream=self.watch_input
        if stream is None or not self.can_refresh():
            return
        self.loading=True
        self.retry_visibility()
        try:
            stream.write('L')
            stream.flush()
        except (OSError,ValueError):
            self.catalog_done([])

    def catalog_done(self,rows):
        self.loading=False
        self.catalog_failed=not rows
        if rows:
            self.catalog=locations.ordered(rows)
            try:
                self.catalog_file.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                connection.write_private(self.catalog_file,json.dumps(self.catalog))
            except OSError:
                print('Could not save VPN locations.',file=sys.stderr)
            for render,_,_ in self.pickers:
                render()
        self.retry_visibility()

    def setup_page(self):
        page=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12)
        self.stack.add_named(page,'setup')
        def explain(text):
            page.add(Gtk.Label(label=text,xalign=0,wrap=True,max_width_chars=38))
        heading=Gtk.Label(xalign=0)
        heading.set_markup('<span size="x-large" weight="semibold">Set up your VPN</span>')
        page.add(heading)
        self.cli_note=Gtk.Label(xalign=0,wrap=True,max_width_chars=38)
        page.add(self.cli_note)
        old_profile=Path(GLib.get_user_data_dir())/'adguardvpn-cli'
        if old_profile.is_dir():
            explain('Your personal profile stays separate. Sign in again when prompted.')
        explain('Choose a location for this computer. The VPN account is shared and the kill switch starts on.')
        self.destination=Gtk.Entry(placeholder_text='Server city, for example Toronto')
        self.destination.set_max_length(63)
        self.destination.set_tooltip_text('Enter a city or choose a location for your first connection.')
        self.destination.set_text(onboarding.legacy_city(Path('/usr/local/bin/vpn-on')) or locations.FASTEST)
        page.add(self.picker(self.destination))
        explain('Local network access is on by default. Local DNS requests may travel outside the VPN. Turning access off can interrupt local DNS.')
        self.setup_lan=Gtk.CheckButton(label='Allow local network access')
        self.setup_lan.set_tooltip_text('Allow local devices and local DNS through the kill switch.')
        self.setup_lan.set_active(self.network[0]=='on')
        page.add(self.setup_lan)
        self.retire=Gtk.CheckButton(label='Disable previous VPN login service')
        self.retire.set_no_show_all(True)
        dialogs.hint(self.retire, 'Stop the previous login service from starting another VPN session.',
                     'Verify the existing AdGuard installation first.')
        page.add(self.retire)
        self.notice=Gtk.Label(xalign=0,wrap=True,max_width_chars=38)
        page.add(self.notice)
        self.next=Gtk.Button(label='Continue',height_request=42)
        self.next.set_tooltip_text('Save these preferences and continue to the connection screen.')
        primary_action(self.next)
        self.next.connect('clicked',self.finish_setup)
        page.add(self.next)
        page.show_all()
        self.navigation.hide()
        self.stack.set_visible_child_name('setup')
        self.detect_startup()
        self.check_setup_cli()

    def check_setup_cli(self):
        try:
            state=cli_trust.preflight()
        except (OSError,RuntimeError) as exc:
            self.cli_note.set_text(str(exc))
            self.next.set_tooltip_text('Resolve the installation issue shown above before continuing.')
            self.next.set_sensitive(False)
            return None
        self.cli_note.set_text({
            'ready':'AdGuard CLI is ready.',
            'missing':'Install AdGuard CLI after setup with administrator approval.',
            'review':'Verify your existing CLI before switching.'
        }[state])
        self.retire.set_sensitive(state!='review')
        self.next.set_label('Verify and secure CLI…' if state=='review' else 'Continue')
        self.next.set_tooltip_text('Verify the existing AdGuard installation before continuing.' if state=='review'
                                   else 'Save these preferences and continue to the connection screen.')
        return state

    def secure_setup(self):
        if self.confirm('Verify and secure AdGuard CLI?',
                'Check AdGuard’s signature and install a protected copy. The original folder stays backed up under /opt. Startup is unchanged.',
                'Verify'):
            self.next.set_sensitive(False)
            self.cli_note.set_text('Verifying the AdGuard signature…')
            self.next.set_tooltip_text('Wait for signature verification to finish.')
            worker(self.verify_setup)

    def verify_setup(self):
        error=None
        try:
            onboarding.verify_signature()
            GLib.idle_add(self.cli_note.set_text,'Authorize the protected copy…')
            result=sp.run(helper('secure-cli'),capture_output=True,text=True,timeout=120)
            if result.returncode:
                error='Authorization cancelled.' if result.returncode in (126,127) else (
                    result.stderr.strip() or 'Could not secure AdGuard CLI.')
        except sp.TimeoutExpired:
            error='Verification or authorization timed out. Check the installation and retry.'
        except (OSError,sp.SubprocessError,RuntimeError) as exc:
            error=str(exc)
        GLib.idle_add(self.setup_result,error)

    def setup_result(self,error):
        self.next.set_sensitive(True)
        state=self.check_setup_cli()
        if error:
            self.notice.set_text(error+' Startup was not changed.')
        elif state=='ready':
            self.detect_startup()
            self.cli_note.set_text('Verified and secured AdGuard CLI. Review the login service before continuing.')

    def detect_startup(self):
        try:
            enabled=onboarding.startup_enabled(CONFIG)
        except (OSError,sp.SubprocessError,RuntimeError) as exc:
            self.notice.set_text(str(exc))
            return None
        self.retire.set_visible(enabled)
        if enabled:
            self.notice.set_text('Restart after setup. Your current VPN stays active until then. After restarting, connect manually to restore protection.')
        else:
            self.notice.set_text('You can enable automatic connection and passwordless controls later.')
        return enabled

    def finish_setup(self,*_):
        state=self.check_setup_cli()
        if state=='review':
            self.secure_setup()
            return
        if state is None:
            return
        city=self.destination.get_text().strip()
        enabled=self.detect_startup()
        if enabled is None:
            return
        if enabled and not self.retire.get_active():
            self.notice.set_text('Select the checkbox to disable the old startup job, or quit from the tray to keep your setup.')
            return
        if self.ambiguous_location(city):
            return
        if not onboarding.valid_city(city):
            self.notice.set_text('Enter the server city in English, for example Toronto or New York.')
            return
        try:
            if enabled:
                onboarding.disable_startup(CONFIG)
            with self.city.handler_block(self.city_signal):
                self.city.set_text(city)
            self.saved_city=city
            self.network=('on' if self.setup_lan.get_active() else 'off',self.network[1])
            self.display_network(self.network)
            self.save()
        except (OSError,sp.SubprocessError,RuntimeError) as exc:
            self.notice.set_text(str(exc))
            return
        self.stack.set_visible_child_name('main')
        self.navigation.show()
        worker(self.watch)

    @staticmethod
    def row(parent,label,control):
        row=Gtk.Box()
        caption=Gtk.Label(label=label,xalign=0)
        if isinstance(control,(Gtk.Switch,Gtk.ComboBox)):
            control.bind_property('tooltip-text',caption,'tooltip-text',GObject.BindingFlags.SYNC_CREATE)
        row.pack_start(caption,True,True,0)
        row.add(control)
        if isinstance(control,Gtk.Switch):
            dialogs.accent(control)
        if isinstance(control,(Gtk.Switch,Gtk.ComboBox)):
            control.get_accessible().set_name(label)
        parent.add(row)
        return caption

    def city_changed(self,*_):
        valid=onboarding.valid_city(self.city.get_text())
        self.location_label.set_markup('<b>VPN location</b>' if valid else '<b>Enter a valid VPN location</b>')
        self.city.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY,None if valid else 'dialog-warning-symbolic')
        if valid and self.info.get('mode')=='offline':
            self.saved_city=self.city.get_text()
            self.save()

    def ambiguous_location(self,city):
        if not locations.ambiguous(city,self.catalog):
            return False
        dialogs.run(dialogs.message(self,'Choose another city',
            'This city is listed in multiple countries. AdGuard cannot distinguish these locations by city name.',error=True))
        return True

    def apply_location(self,*_):
        city=self.city.get_text()
        if self.busy or not onboarding.valid_city(city):
            return
        if self.info.get('mode')!='online':
            return
        if self.ambiguous_location(city):
            return
        current=self.info.get('city') or self.saved_city
        if city==locations.FASTEST and self.saved_city==city:
            return
        if city.casefold()==current.casefold()==self.saved_city.casefold():
            self.saved_city=city
            self.save()
            return
        self.execute('switch')

    def save(self,*_):
        PREFS.parent.mkdir(parents=True,exist_ok=True)
        prefs=dict(city=self.saved_city,guard=self.prefer_guard,lan=self.network[0],tailscale=self.network[1])
        if self.favourites:
            prefs['favourites']=sorted(self.favourites)
        connection.write_private(PREFS,json.dumps(prefs))

    def manage_access(self,*_):
        response=dialogs.run(dialogs.permissions(self))
        if response in (1,2):
            self.execute('allow' if response==2 else 'revoke')

    def autostart(self,*_):
        if self.start.get_active():
            AUTO.parent.mkdir(parents=True,exist_ok=True)
            AUTO.write_text('[Desktop Entry]\nType=Application\nName=AdGuard VPN Manager\nTryExec=/usr/bin/avm\nExec=/usr/bin/avm --login\n')
        else:
            AUTO.unlink(missing_ok=True)

    def confirm(self,title,detail,button,*,target=None):
        dialog=(dialogs.update(self,VERSION,target,detail) if target else
                dialogs.message(self,title,detail,action=button))
        return dialogs.run(dialog)==Gtk.ResponseType.OK

    def primary_clicked(self,*_):
        action=self.action
        if action in ('on','login') and not onboarding.valid_city(self.city.get_text()):
            self.show_page(True)
            self.city.grab_focus()
            self.city_changed()
            return
        if action=='install' and not self.confirm('Install AdGuard VPN CLI?',
                'Download and run AdGuard’s official installer as administrator. The CLI is shared across this computer.',
                'Install'):
            return
        if action=='on':
            self.saved_city=self.city.get_text()
            self.save()
        if self.action==action:
            self.execute(action)

    def update_clicked(self,*_):
        if self.info.get('mode')!='offline' or self.info.get('guard') is not False:
            return
        if self.confirm('Update AdGuard VPN CLI?',
                'The update uses your regular connection and affects every profile. Connect again when it finishes.',
                'Update'):
            self.execute('update')

    def network_choice(self):
        return 'on' if self.lan.get_active() else 'off',self.tail.get_active_id()

    def display_network(self,values):
        with self.lan.handler_block(self.lan_signal), self.tail.handler_block(self.tail_signal):
            self.lan.set_active(values[0]=='on')
            self.tail.set_active_id(values[1])

    def change_network(self,*_):
        if self.info.get('mode')=='online' and self.info.get('guard'):
            self.execute('network')
        else:
            self.network=self.network_choice()
            self.save()

    def change_guard(self,*_):
        if self.info.get('mode')=='online':
            self.execute('guard')
        else:
            self.prefer_guard=self.kill.get_active()
            self.save()

    def watch(self):
        received=False
        cancelled=False
        try:
            with sp.Popen(helper('watch'),stdin=sp.PIPE,stdout=sp.PIPE,text=True) as proc:
                self.watch_input=proc.stdin
                for line in proc.stdout:
                    event=json.loads(line)
                    if not isinstance(event,dict):
                        raise ValueError('Invalid monitor reply')
                    if 'quantum' in event:
                        GLib.idle_add(self.show_quantum,event['quantum'])
                    elif 'catalog' in event:
                        GLib.idle_add(self.catalog_done,event['catalog'])
                    elif event.get('mode') in ('online','offline','external','install','login','checking','error'):
                        received=True
                        GLib.idle_add(self.monitor_state,event)
                    else:
                        raise ValueError('Unknown monitor state')
                cancelled=proc.wait() in (126,127)
        except (OSError,ValueError,RecursionError):
            pass
        finally:
            self.watch_input=None
        GLib.idle_add(self.monitor_stopped,received,cancelled)

    def monitor_state(self,event):
        self.monitor_lost=False
        self.show_state(event)

    def monitor_stopped(self,received,cancelled):
        self.loading=False
        self.monitor_lost=True
        if received:
            self.notify_connection('VPN monitoring stopped','Connection and firewall status are unconfirmed.')
        # Never repeat a declined authorization or loop on a broken helper.
        if received or self.watch_failures:
            self.watch_failures+=1
        retry=not cancelled and 0<self.watch_failures<=3
        if retry:
            GLib.timeout_add_seconds((3,10,30)[self.watch_failures-1],self.retry_monitor)
        if self.busy:
            GLib.timeout_add(250,self.invalidate_monitor)
        else:
            self.invalidate_monitor()

    def retry_monitor(self):
        worker(self.watch)
        return False

    def invalidate_monitor(self):
        if self.monitor_lost and self.busy:
            return True
        if self.monitor_lost:
            self.show_state(dict(mode='error'))
        return False

    def notify_connection(self,title,body):
        notice=Gio.Notification.new(title)
        notice.set_body(body)
        self.get_application().send_notification('vpn-health',notice)

    def show_state(self,info):
        if self.busy or info.get('started',self.last_command)<self.last_command:
            return
        if self.monitor_lost:
            info=dict(mode='error',guard=None,error='Monitoring stopped. Reopen the app if monitoring does not resume.')
        if 'started' in info or info.get('mode') in ('online','offline'):
            notice=self.alerts.update(info)
            if notice and 'started' in info:
                self.notify_connection(*notice)
        if info['mode'] in ('login','install','external') and self.info.get('mode')!=info['mode']:
            self.profiles.reset()
        self.info=info.copy()
        self.info.pop("started",None)
        if self.stats_timer is not None:
            self.refresh_details()
        mode=info['mode']
        online=mode=='online'
        self.city.get_parent().set_sensitive(mode in ('online','offline'))
        guard=info.get('guard')
        title,action,label={
            'external':('Managed elsewhere','status','Monitoring automatically'),
            'install':('Setup','install','Install AdGuard CLI'),
            'login':('Sign in required','login','Sign in'),
            'checking':('Checking connection','off','Disconnect'),
            'online':('Connected','off','Disconnect'),
            'offline':('Disconnected','on','Connect'),
            'error':('Status unknown','status','Check status')}[mode]
        detail=info.get('error','')
        if mode=='login':
            detail='Sign in through your browser to use the manager profile.'
        elif mode=='install':
            detail='Install the AdGuard CLI to get started.'
        if mode=='checking' or online:
            protection='Kill switch '+connection.protection(info).lower()
        if mode=='checking':
            detail='Verifying VPN internet access…\n'+protection
        elif online:
            if info.get('site_mode'):
                title='Selective VPN' if info['site_mode']=='selective' else 'Site bypass active'
            city=display_location(info)
            detail=' · '.join(filter(None,(city,protection)))
            if info.get('ip'):
                detail+='\n'+info['ip']
        elif info.get('guard_unverified') and mode!='external':
            title,action,label='Kill switch unverified','off','Disconnect and allow internet'
            detail='Check the firewall before browsing.'
        elif guard and mode!='external':
            title,action,label='Firewall active','off','Disconnect and allow internet'
        elif mode=='offline':
            detail='Not protected'
        self.primary.set_sensitive(mode!='external')
        self.kill.set_sensitive(mode in ('online','offline','install','login') and (online or not guard))
        with self.kill.handler_block(self.guard_signal):
            use_preference=mode in ('offline','login','install') and guard is False and not info.get('guard_unverified')
            self.kill.set_active(self.prefer_guard if use_preference else guard is True)
        for widget in (self.lan,self.tail):
            widget.set_sensitive(mode in ('online','offline','login','install'))
        self.display_network((info['lan'],info['tailscale']) if online and guard and 'lan' in info else self.network)
        self.action=action
        self.primary.set_label(label)
        self.primary.set_tooltip_text({
            'on':'Connect to the location selected in Settings.',
            'off':'Disconnect the VPN and allow direct internet access.',
            'login':'Sign in to the shared VPN account through your browser.',
            'install':'Install the AdGuard VPN command-line client on this computer.',
            'status':'Resolve the other VPN or firewall conflict before using these controls.' if mode=='external' else 'Refresh the VPN and firewall status.'
        }[action])
        self.title_label.set_markup(f'<span size="x-large" weight="semibold">{title}</span>')
        self.detail.set_tooltip_text('Requested location. Waiting for AdGuard to confirm.'
            if online and not info.get('city') and info.get('requested_location') else None)
        self.detail.set_text('Connected · '+detail if online and info.get('site_mode') else detail)
        self.icon.get_accessible().set_name(title)
        if online and guard is True and info.get('site_mode')=='general':
            status_icon=APP_ID+('-acknowledged' if info.get('bypass_acknowledged') is True else '-bypass')
        elif online and guard and not info.get('site_mode'):
            status_icon=APP_ID
        elif online or guard or info.get('guard_unverified') or mode in ('error','external'):
            status_icon=APP_ID+'-alert'
        else:
            status_icon=APP_ID+'-offline'
        self.icon.set_from_icon_name(status_icon,Gtk.IconSize.DIALOG)
        self.tray.set_icon_full(status_icon,title+' · '+detail.split('\n')[0])
        self.update_quantum_control()
        available=self.can_view_account()
        self.account_button.set_sensitive(available)
        self.logout.set_sensitive(available)
        hint=('View subscription details or sign out of the shared VPN account.' if available else
              'Sign in to view account details.' if mode in ('install','login') else
              'Disconnect the VPN to view account details.')
        self.account_button.set_tooltip_text(hint)
        self.account_row.set_tooltip_text(hint)
        self.account_row.set_above_child(not available)
        self.account_button.get_accessible().set_description(hint or '')
        if not available:
            self.hide_account()
        self.logout.set_tooltip_text('Sign out of the shared VPN account for everyone on this computer.' if available else 'Disconnect before signing out.')
        self.update.set_visible(bool(info.get('update')) and mode=='offline')
        prefix='Update CLI to '
        self.update.set_label(prefix+info.get('update',''))
        self.update.set_sensitive(mode=='offline' and not guard)
        self.retry_visibility()
        if self.startup_refresh and mode in ('online','offline','external','checking','login','install'):
            self.startup_refresh=False
            self.refresh_catalog()
        if self.auto and mode!='checking':
            self.auto=False
            if action=='on':
                self.execute('autoconnect')
            elif not online or (self.prefer_guard and not guard):
                self.present()

        self.update_check_button()
        # Wait for a settled state, especially during automatic connection at login.
        if (not self.busy and (online or (mode=='offline' and guard is False))
                and self.schedule is not None and not self.checking_release):
            interval=self.schedule.due()
            if interval is not None:
                self.start_check(interval)

    def execute(self,action):
        if self.busy:
            return
        if action in ('on','autoconnect') and self.ambiguous_location(self.city.get_text()):
            return
        self.profiles.cancel_view()
        self.last_command=time.monotonic_ns()
        self.busy=True
        if action!='switch':
            self.panel.set_sensitive(False)
            self.primary.set_tooltip_text('Wait for the VPN operation to finish.')
        self.detail.set_tooltip_text(None)
        target=self.city.get_text()
        connecting='Connecting…' if target==locations.FASTEST else f'Connecting to {target}…'
        labels={'on':connecting,'autoconnect':connecting,'off':'Disconnecting…',
                'login':'Finish signing in through your browser…','update':'Updating AdGuard VPN CLI…',
                'install':'Installing AdGuard VPN CLI…','guard':'Applying kill switch…'}
        if action=='switch':
            self.restore_controls=[w for w in self.switch_controls if w.get_sensitive()]
            for widget in self.restore_controls:
                widget.set_sensitive(False)
            self.indicator.set_visible_child_name('progress')
            self.spinner.start()
            self.title_label.set_markup('<span size="x-large" weight="semibold">Switching location…</span>')
            self.tray.set_icon_full(APP_ID+'-switching','Switching location…')
            self.primary.set_label('Please wait…')
            self.primary.set_tooltip_text('Wait for the VPN to finish switching locations.')
            destination=self.city.get_text()
            origin=display_location(self.info)
            route=f'{origin} → {destination}' if origin else destination
            if self.detail.create_pango_layout(route).get_pixel_size()[0]>300:
                route=destination
            labels['switch']=route+('\nKill switch active' if self.info.get('guard') else '')
        labels['network']='Applying kill switch exceptions…'
        self.detail.set_text(labels.get(action,'Waiting for authorization or AdGuard…'))
        network=self.network_choice() if action in ('on','autoconnect','guard','network','switch') else ()
        worker(self.command,action,self.city.get_text(),'on' if self.kill.get_active() else 'off',*network)

    def command(self,action,*args):
        try:
            with sp.Popen(helper(action,*args),stdout=sp.PIPE,stderr=sp.STDOUT,text=True) as proc:
                lines=[]
                for line in proc.stdout:
                    if line.startswith('https://auth.adguard.io/device_code?'):
                        GLib.idle_add(self.open_browser,line.strip())
                    else:
                        lines.append(line)
                if proc.wait() or not lines:
                    raise RuntimeError(''.join(lines)[-450:] or 'Authorization cancelled')
                GLib.idle_add(self.done,action,json.loads(lines[-1]),None)
        except Exception as exc:
            GLib.idle_add(self.done,action,None,str(exc))

    def open_browser(self,url):
        Gio.AppInfo.launch_default_for_uri(url,None)
        return False

    def done(self,action,info,error):
        self.last_command=time.monotonic_ns()
        self.busy=False
        self.panel.set_sensitive(True)
        if action=='switch':
            self.spinner.stop()
            self.indicator.set_visible_child_name('shield')
            for widget in self.restore_controls:
                widget.set_sensitive(True)
            self.restore_controls.clear()
            if error:
                with self.city.handler_block(self.city_signal):
                    self.city.set_text(self.saved_city)
            else:
                self.saved_city=self.city.get_text()
                self.save()
        if action=='autoconnect' and (error or info['mode']!='online'
                or (self.kill.get_active() and not info.get('guard'))):
            self.present()
        if action in ('allow','revoke'):
            self.profiles.reset()
            self.detail.set_text(error or 'Permission saved. Restart the interface to apply it.')
            dialogs.run(dialogs.message(self,'Permission change failed' if error else 'Permission saved',
                error or 'Choose Quit Interface from the tray, then reopen AdGuard VPN Manager.',
                error=bool(error)))
            return
        if action=='network':
            if not error:
                self.network=info['lan'],info['tailscale']
                self.save()
                self.show_state(dict(self.info,**info))
                return
            self.display_network((self.info['lan'],self.info['tailscale']) if 'lan' in self.info else self.network)
        if action=='guard':
            if error:
                with self.kill.handler_block(self.guard_signal):
                    self.kill.set_active(self.info['guard'])
            else:
                self.prefer_guard=self.kill.get_active()
                self.save()
        if error:
            if error.endswith('No change was made.') and self.info:
                self.show_state(self.info)
            else:
                self.show_state(dict(mode='error',error='Check firewall status before browsing.'))
            dialogs.run(dialogs.message(self,'VPN operation failed',error,error=True))
        else:
            if action in ('off','guard','on','autoconnect'):
                self.alerts=recovery.Alerts()
            self.show_state(info)
            if action in ('off','login'):
                self.refresh_catalog()



app=Gtk.Application(application_id=APP_ID)
def activate(app):
    windows=app.get_windows()
    if windows:
        windows[0].present()
    else:
        window=Window(app)
        if not window.auto:
            window.present()
app.connect('activate',activate)
result=app.run(sys.argv[:1])
if '--smoke' in sys.argv and not getattr(app,'smoke_ok',False):
    sys.exit(1)
sys.exit(result)

#!/usr/bin/python3 -I
import json
from pathlib import Path
import subprocess as sp
import sys
import threading
import time
import gi
gi.require_version('Gtk','3.0')
gi.require_version('AyatanaAppIndicator3','0.1')
from gi.repository import Gtk, GLib, Gio, AyatanaAppIndicator3 as Tray

def helper(action, *args):
    if action in ('allow','revoke'):
        return ['/usr/bin/pkexec','/usr/lib/avm/access',action]
    if action in ('watch','status','off'):
        args=()
    program = 'control' if action in ('watch','status','on','off','guard','autoconnect') else 'backend'
    return ['/usr/bin/pkexec','/usr/lib/avm/'+program,action,*args]


CONFIG = Path(GLib.get_user_config_dir())
PREFS = CONFIG/'avm.json'
AUTO = CONFIG/'autostart/avm.desktop'


def worker(fn,*args):
    threading.Thread(target=fn,args=args,daemon=True).start()


class Window(Gtk.ApplicationWindow):
    def __init__(self,app):
        super().__init__(application=app,title='VPN Manager')
        self.set_default_size(360,440)
        self.set_border_width(22)
        self.set_icon_name('network-vpn')
        self.connect('delete-event', lambda window, event: window.hide_on_delete())
        self.panel=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=14)
        self.add(self.panel)
        self.info={}
        self.last_command=0
        self.busy=False
        self.auto='--login' in sys.argv
        prefs=json.loads(PREFS.read_text()) if PREFS.exists() else {}
        self.icon=Gtk.Image.new_from_icon_name('network-vpn-symbolic',Gtk.IconSize.DIALOG)
        self.icon.set_pixel_size(58)
        self.title_label=Gtk.Label()
        self.detail=Gtk.Label(label='Checking VPN…',wrap=True,max_width_chars=36)
        self.primary=Gtk.Button(label='Check status',height_request=44)
        self.primary.set_sensitive(False)
        self.primary.get_style_context().add_class('suggested-action')
        self.primary.connect('clicked',lambda *_: self.execute(self.action))
        self.action='status'
        for widget in [self.icon,self.title_label,self.detail,self.primary,Gtk.Separator()]:
            self.panel.pack_start(widget,False,False,0)
        self.kill=Gtk.Switch(active=prefs.get('guard',True))
        self.start=Gtk.Switch(active=AUTO.exists())
        self.row('Kill switch',self.kill)
        self.row('Connect at login',self.start)
        self.guard_signal=self.kill.connect('notify::active',self.change_guard)
        self.start.connect('notify::active',self.autostart)
        settings=Gtk.Expander(label='Settings')
        settings.set_resize_toplevel(True)
        self.panel.add(settings)
        box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8)
        settings.add(box)
        self.city=Gtk.Entry(text=prefs.get('city','Toronto'),placeholder_text='City for next connection')
        box.add(Gtk.Label(label='City for next connection',xalign=0))
        box.add(self.city)
        self.city.connect('changed',self.save)
        self.logout=Gtk.Button(label='Sign out')
        self.logout.connect('clicked',lambda *_: self.execute('logout'))
        access=Gtk.Button(label='Passwordless controls…')
        access.connect('clicked',self.manage_access)
        box.add(access)
        box.add(self.logout)
        self.update=Gtk.Button()
        self.update.connect('clicked',lambda *_: self.execute('update'))
        self.panel.add(self.update)
        self.update.set_no_show_all(True)
        self.tray=Tray.Indicator.new('avm','network-vpn',Tray.IndicatorCategory.SYSTEM_SERVICES)
        menu=Gtk.Menu()
        for label,callback in [('Open VPN Manager',self.present),('Quit interface',app.quit)]:
            item=Gtk.MenuItem(label=label)
            item.connect('activate',lambda _,fn=callback:fn())
            menu.append(item)
        menu.show_all()
        self.tray.set_menu(menu)
        self.tray.set_status(Tray.IndicatorStatus.ACTIVE)
        # Realize the contents without mapping a window at graphical login.
        self.panel.show_all()
        if '--smoke' in sys.argv:
            GLib.idle_add(self.smoke,app)
        else:
            worker(self.watch)

    def smoke(self,app):
        try:
            if self.auto:
                assert not self.get_visible()
                actions=[]
                self.execute=actions.append
                self.show_state(dict(mode='offline',guard=False))
                assert actions==['autoconnect'] and not self.get_visible()
                self.done('autoconnect',dict(mode='online',city='Toronto',guard=True),None)
                assert not self.get_visible()
                app.activate()
                assert self.get_visible() and len(app.get_windows())==1
                for state in ('login','install','error','external'):
                    self.hide()
                    self.auto=True
                    self.show_state(dict(mode=state,guard=False))
                    assert self.get_visible()
                print('Tray startup, manual activation and login attention checks passed')
            else:
                assert self.get_visible()
            for mode in ('online','offline','login','install','error','external'):
                self.show_state(dict(mode=mode,guard=False,city='Toronto'))
                assert ('Toronto' in self.detail.get_text()) == (mode=='online')
            self.last_command=2
            self.show_state(dict(mode='online',city='Toronto',guard=True,started=1))
            assert self.info['mode']=='external'
            assert not self.primary.get_sensitive() and not self.kill.get_sensitive()
            self.last_command=0
            self.show_state(dict(mode='online',city='',guard=True,metadata='timeout',ip='192.0.2.1'))
            assert 'Checking location' in self.detail.get_text() and self.action=='off'
            self.show_state(dict(mode='online',city='',guard=True,metadata='unconfirmed'))
            assert 'Location unconfirmed' in self.detail.get_text()
            self.smoke_actions=[]
            self.execute=self.smoke_actions.append
            self.show_state(dict(mode='online',city='Toronto',guard=True,ip='192.0.2.1'))
            self.close()
            GLib.timeout_add(200,self.check_reopen,app,2)
        except Exception:
            app.quit()
            raise
        return False

    def check_reopen(self,app,remaining):
        try:
            assert not self.get_visible()
            assert app.get_windows()==[self]
            assert self.tray.get_status()==Tray.IndicatorStatus.ACTIVE
            app.activate()
            assert self.get_visible() and app.get_windows()==[self]
            assert self.info['mode']=='online' and self.info['guard']
            assert not self.smoke_actions
            assert '192.0.2.1' in self.detail.get_text()
            if remaining>1:
                self.close()
                GLib.timeout_add(200,self.check_reopen,app,remaining-1)
                return False
            print('Two window close and reopen cycles preserved the tray and connection display')
            app.smoke_ok=True
        except Exception:
            app.quit()
            raise
        app.quit()
        return False

    def row(self,label,switch):
        row=Gtk.Box()
        row.pack_start(Gtk.Label(label=label,xalign=0),True,True,0)
        row.add(switch)
        self.panel.add(row)

    def save(self,*_):
        PREFS.parent.mkdir(parents=True,exist_ok=True)
        PREFS.write_text(json.dumps(dict(city=self.city.get_text(),guard=self.kill.get_active())))

    def manage_access(self,*_):
        dialog=Gtk.MessageDialog(transient_for=self,modal=True,text='Passwordless VPN controls')
        dialog.format_secondary_text(
            'Allow programs running as your active local account to monitor, connect, '
            'disconnect and change the kill switch for this computer. This includes '
            'turning protection off. Installation, updates and account actions still '
            'require administrator authorization. Restart VPN Manager after a change.')
        dialog.add_button('Cancel',Gtk.ResponseType.CANCEL)
        dialog.add_button('Revoke',1)
        dialog.add_button('Allow',2)
        response=dialog.run()
        dialog.destroy()
        if response in (1,2):
            self.execute('allow' if response==2 else 'revoke')

    def autostart(self,*_):
        if self.start.get_active():
            AUTO.parent.mkdir(parents=True,exist_ok=True)
            AUTO.write_text('[Desktop Entry]\nType=Application\nName=VPN Manager\nExec=/usr/bin/avm --login\n')
        else:
            AUTO.unlink(missing_ok=True)

    def change_guard(self,*_):
        if self.info.get('mode')=='online':
            self.execute('guard')
        else:
            self.save()

    def watch(self):
        with sp.Popen(helper('watch'),stdout=sp.PIPE,text=True) as proc:
            for line in proc.stdout:
                GLib.idle_add(self.show_state,json.loads(line))
        GLib.idle_add(self.show_state,dict(mode='error',error='Monitoring stopped. Reopen the app to retry.'))

    def show_state(self,info):
        if self.busy or info.get('started',self.last_command)<self.last_command:
            return
        self.info=info.copy()
        self.info.pop("started",None)
        mode=info['mode']
        online=mode=='online'
        guard=info.get('guard')
        title,action,label={
            'external':('Managed elsewhere','status','Monitoring automatically'),
            'install':('Setup','install','Install AdGuard CLI'),
            'login':('Sign in required','login','Sign in'),
            'online':('Connected','off','Disconnect'),
            'offline':('Disconnected','on','Connect'),
            'error':('Status unknown','status','Check status')}[mode]
        detail=info.get('error','')
        if online:
            pending=info.get('metadata') in ('timeout','pending')
            detail=info['city'].title() or ('Checking location…' if pending else 'Location unconfirmed')
            detail+=' · Kill switch active' if guard else ' · Kill switch off'
            if info.get('ip'):
                detail+='\n'+info['ip']
        elif guard and mode!='external':
            title,action,label='Firewall active','off','Disconnect and allow internet'
        elif mode=='offline':
            detail='Not protected'
        self.primary.set_sensitive(mode!='external')
        self.kill.set_sensitive(mode!='external')
        self.action=action
        self.primary.set_label(label)
        self.title_label.set_markup(f'<span size="x-large" weight="bold">{title}</span>')
        self.detail.set_text(detail)
        icon='network-vpn' if online else 'network-offline'
        self.icon.set_from_icon_name(icon+'-symbolic',Gtk.IconSize.DIALOG)
        self.tray.set_icon_full(icon,title)
        self.logout.set_sensitive(mode=='offline' and not guard)
        self.update.set_visible(bool(info.get('update')))
        prefix='Disconnect to update CLI to ' if online else 'Update CLI to '
        self.update.set_label(prefix+info.get('update',''))
        self.update.set_sensitive(mode=='offline' and not guard)
        if self.auto:
            self.auto=False
            if action=='on':
                self.execute('autoconnect')
            elif not online or (self.kill.get_active() and not guard):
                self.present()

    def execute(self,action):
        if self.busy:
            return
        self.last_command=time.monotonic_ns()
        self.busy=True
        self.panel.set_sensitive(False)
        self.detail.set_text('Waiting for authorization or AdGuard…')
        worker(self.command,action,self.city.get_text(),'on' if self.kill.get_active() else 'off')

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
        if action=='autoconnect' and (error or info['mode']!='online'
                or (self.kill.get_active() and not info.get('guard'))):
            self.present()
        if action in ('allow','revoke'):
            self.detail.set_text(error or 'Permission saved. Quit from the tray and reopen VPN Manager.')
            dialog=Gtk.MessageDialog(transient_for=self,modal=True,
                buttons=Gtk.ButtonsType.CLOSE,text='Permission change failed' if error else 'Permission saved')
            dialog.format_secondary_text(error or 'Quit from the tray and reopen VPN Manager to test the new setting.')
            dialog.run()
            dialog.destroy()
            return
        if action=='guard':
            if error:
                with self.kill.handler_block(self.guard_signal):
                    self.kill.set_active(self.info['guard'])
            else:
                self.save()
        if error:
            if error.endswith('No change was made.') and self.info:
                self.show_state(self.info)
            else:
                self.show_state(dict(mode='error',error='Check firewall status before browsing.'))
            dialog=Gtk.MessageDialog(transient_for=self,modal=True,message_type=Gtk.MessageType.ERROR,
                                     buttons=Gtk.ButtonsType.CLOSE,text='VPN operation failed')
            dialog.format_secondary_text(error)
            dialog.run()
            dialog.destroy()
        else:
            self.show_state(info)
            if action=='login' and info['mode']=='offline':
                self.execute('on')


app=Gtk.Application(application_id='io.github.squijello.VpnManager')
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

"""Installed GTK integration checks loaded only by avm --smoke."""
import __main__ as avm
from __main__ import APP_ID, AUTO, VERSION, Window, helper, Tray
import json
import os
from pathlib import Path
import subprocess as sp
import sys
from unittest.mock import patch

from gi.repository import Gdk, Gio, GLib, Gtk
import cli_trust
import dialogs
import locations
import onboarding
import updates
import upgrade


def smoke(self,app):
    try:
        from profile_ui import Editor

        def check_hints(widget):
            if isinstance(widget,(Gtk.Button,Gtk.Entry,Gtk.ComboBox,Gtk.Switch,Gtk.TreeView)):
                assert widget.get_tooltip_text(), (widget.get_name(),getattr(widget,'get_label',lambda:None)())
            elif isinstance(widget,Gtk.Container):
                for child in widget.get_children():
                    check_hints(child)

        check_hints(self.panel)
        for dialog in (dialogs.permissions(self),dialogs.update(self,VERSION,'2.0.1','Test'),
                       dialogs.message(self,'Sign out?','Test',action='Sign out')):
            check_hints(dialog.get_content_area())
            dialog.destroy()
        sample=dict(dns='default',system=True,mode='general',general=[],selective=[])
        editor=Editor(self,sample)
        editor.show_all()
        check_hints(editor.get_content_area())
        assert editor.result()==sample
        assert not editor.ack.get_visible()
        assert editor.provider.get_active_text()=="System DNS"
        editor.entry.set_text('*.Example.org')
        editor.add_site()
        editor.mode.set_active_id('selective')
        editor.entry.set_text('example.net')
        editor.add_site()
        editor.provider.set_active_id('9.9.9.9')
        assert editor.result()==dict(dns='9.9.9.9',system=False,mode='selective',
                                     general=['*.example.org'],selective=['example.net'])
        editor.search.set_text('missing')
        assert len(editor.model)==0
        editor.mode.set_active_id('general')
        assert len(editor.model)==1
        editor.view.get_selection().select_path(Gtk.TreePath.new_from_indices([0]))
        editor.remove()
        assert editor.result()['general']==[]
        editor.destroy()
        endpoint='https://d.adguard-dns.com/dns-query/TestA123'
        editor=Editor(self,sample)
        editor.provider.set_active_id('custom')
        editor.address.set_text(endpoint)
        saved=editor.result()
        assert saved==dict(sample,system=False,dns=endpoint)
        editor.destroy()
        editor=Editor(self,saved)
        assert editor.address.get_text()==endpoint and editor.result()==saved
        editor.destroy()
        editor=Editor(self,dict(sample,system=False,dns='1.1.1.1'))
        editor.provider.set_active_id('system')
        assert editor.result()==sample
        assert editor.provider.get_active_text()=="System DNS"
        editor.destroy()
        editor=Editor(self,dict(sample,dns='9.9.9.9'))
        assert editor.result()['dns']=='9.9.9.9'
        editor.destroy()
        assert helper('profile-read')==['/usr/bin/pkexec','/usr/lib/avm/profile-view']
        assert helper('profile-apply')[1]=='/usr/lib/avm/backend'
        old_info=self.info
        self.info=dict(mode='online',guard=True)
        editor=Editor(self,sample)
        assert editor.save.get_sensitive() and editor.save.get_label()=='Save and reconnect'
        assert editor.provider.get_sensitive()
        editor.destroy()
        sites=dict(sample,general=['example.org'])
        editor=Editor(self,sites)
        editor.show_all()
        assert editor.ack.get_visible() and not editor.ack.get_active()
        assert 'Select a site' in editor.remove_button.get_tooltip_text()
        editor.view.get_selection().select_path(Gtk.TreePath.new_from_indices([0]))
        assert 'Remove the selected' in editor.remove_button.get_tooltip_text()
        editor.ack.set_active(True)
        assert 'without reconnecting' in editor.save.get_tooltip_text()
        assert editor.save.get_label()=='Save' and editor.result()==sites
        editor.search.set_text('missing')
        assert editor.ack.get_active() and not editor.ack.get_sensitive()
        assert 'Clear the search' in editor.ack.get_tooltip_text()
        editor.search.set_text('')
        editor.entry.set_text('another.org')
        editor.add_site()
        assert not editor.ack.get_active() and editor.save.get_label()=='Save and reconnect'
        assert 'briefly reconnect' in editor.save.get_tooltip_text()
        editor.mode.set_active_id('selective')
        assert not editor.ack.get_visible()
        editor.destroy()
        self.info['bypass_acknowledged']=True
        editor=Editor(self,sites)
        assert editor.ack.get_active()
        editor.ack.set_active(False)
        assert editor.save.get_label()=='Save'
        editor.destroy()
        self.info=old_info
        button=self.profile_button
        label=button.get_label()
        with patch.object(self.profiles,'worker') as read, patch.object(self.profiles,'edit') as edit:
            button.clicked()
            button.clicked()
            read.assert_called_once()
            assert button.get_sensitive() and button.get_label()==label
            self.profiles.finish(self.profiles.generation,'profile-read',sample,None)
            edit.assert_called_once_with(sample,False)
            assert self.profiles.read_timer is None
            button.clicked()
            assert read.call_count==2 and self.profiles.read_timer is not None
            GLib.source_remove(self.profiles.read_timer)
            self.profiles.show_read_feedback()
            assert not button.get_sensitive() and button.get_label()=='Reading settings…'
            self.profiles.finish(self.profiles.generation,'profile-read',sample,None)
            assert button.get_sensitive() and button.get_label()==label
            button.clicked()
            generation=self.profiles.generation
            self.profiles.cancel_view()
            self.profiles.finish(generation,'profile-read',sample,None)
            assert edit.call_count==2 and self.profiles.read_timer is None and button.get_sensitive()
            button.clicked()
            self.profiles.finish(self.profiles.generation,'profile-read',sample,None,saved=True)
            edit.assert_called_with(sample,True)
        theme=Gtk.IconTheme.get_default()
        assert self.network_choice()==('on','auto')
        assert helper('network','Toronto','on','off','auto')[1]=='/usr/lib/avm/control'
        assert not self.offer.get_visible() and not self.tray_offer.get_visible()
        self.release_result('2.0.1')
        if not self.auto:
            with patch('__main__.worker') as launch, patch.object(self,'confirm',return_value=False):
                for trigger in (self.offer.clicked,self.tray_offer.activate):
                    trigger()
                    assert self.busy and not self.quit_item.get_sensitive()
                    launch.assert_called_once_with(self.load_notes,'2.0.1')
                    self.review_upgrade('2.0.1','Test release')
                    assert not self.busy and self.quit_item.get_sensitive()
                    launch.reset_mock()
            with patch.object(upgrade,'download',return_value=[b'a',b'b',b'c']), \
                 patch.object(upgrade,'verify'), patch.object(sp,'Popen') as proc, \
                 patch.object(GLib,'idle_add',side_effect=lambda fn,*args:fn(*args)), \
                 patch.object(Gtk,'MessageDialog') as dialog, patch('__main__.worker') as reap:
                proc.return_value.communicate.side_effect=sp.TimeoutExpired('pkexec',300)
                self.busy=True
                self.panel.set_sensitive(False)
                self.install_upgrade('2.0.1')
                assert proc.return_value.communicate.call_args.kwargs['timeout']==300
                proc.return_value.stdin.close.assert_called_once()
                reap.assert_called_once_with(proc.return_value.wait)
                assert not self.busy and self.panel.get_sensitive()
                dialog.return_value.format_secondary_text.assert_called_once_with(
                    'Installation failed. Check the installed version before retrying.')
                print('Update timeout restored the interface')
            with patch.object(os,'execv') as restart:
                self.restart_interface()
            restart.assert_called_once_with('/usr/bin/avm',['/usr/bin/avm'])
        assert self.offer.get_visible() and self.tray_offer.get_visible()
        assert self.offer.get_label()=='Update available · 2.0.1'
        self.release_result('')
        assert not self.offer.get_visible() and not self.tray_offer.get_visible()
        assert not self.detail.get_selectable() and not self.detail.get_can_focus()
        desktop=Gio.DesktopAppInfo.new(APP_ID+'.desktop')
        assert desktop and desktop.get_name()=='AdGuard VPN Manager'
        assert desktop.get_string('Icon')==self.get_icon_name()==APP_ID
        for suffix in ('','-offline','-alert','-switching','-bypass','-acknowledged'):
            assert theme.load_icon(APP_ID+suffix,22,0)
        print('Launcher, icon names, tray assets and non-selectable status verified')
        if not self.auto:
            self.setup_page()
            check_hints(self.stack.get_visible_child())
            assert self.stack.get_visible_child_name()=='setup' and not self.navigation.get_visible()
            with patch.object(cli_trust,"preflight",return_value="review"), patch.object(self,"confirm",return_value=False), patch.object(onboarding,"disable_startup") as disable:
                self.finish_setup()
                assert self.next.get_sensitive() and self.stack.get_visible_child_name()=="setup"
                disable.assert_not_called()
                self.setup_result("Authorization cancelled.")
                assert "Startup was not changed" in self.notice.get_text()
            from io import StringIO
            import tempfile
            self.watch_input=StringIO()
            self.startup_refresh=True
            offline=dict(mode='offline',guard=False)
            self.show_state(offline)
            self.show_state(offline)
            with patch('__main__.worker') as launch, patch.object(GLib,'timeout_add_seconds',return_value=None):
                self.check_button.clicked()
                self.manual_check()
                launch.assert_called_once_with(self.check_release,updates.DAY,True)
                assert not self.check_button.get_sensitive()
                self.check_finished('2.0.1',True)
                assert self.offer.get_visible() and self.tray_offer.get_visible()
                self.check_button.clicked()
                self.check_finished(None,True)
                assert 'failed' in self.check_button.get_label() and self.available=='2.0.1'
                self.check_button.clicked()
                self.check_finished('',True)
                assert self.check_button.get_label()=='No newer release'
                assert self.check_button.get_sensitive() and not self.offer.get_visible()
                self.reset_check_label()
                print('Manual check, retry and existing offer preservation verified')
            assert self.watch_input.getvalue()=='L'
            self.catalog_done([])
            assert self.pickers[0][2].get_visible()
            self.refresh_catalog()
            with tempfile.TemporaryDirectory() as folder:
                self.catalog_file=Path(folder)/'locations.json'
                self.catalog_done([['New York','United States','US','46 ms'],['Toronto','Canada','CA','18 ms']])
                assert json.loads(self.catalog_file.read_text())[0][0]=='Toronto'
            self.show_state(dict(mode='online',guard=True,city='Toronto'))
            self.refresh_catalog()
            assert self.watch_input.getvalue()=='LL'
            self.done('off',offline,None)
            assert self.watch_input.getvalue()=='LLL'
            self.catalog_done([])
            assert not self.pickers[0][2].get_visible()
            self.watch_input=None
            for entry in (self.destination,self.city):
                _,listing,draw=entry.location_menu
                draw()
                assert [r.destination for r in listing.get_children()][:3]==[locations.FASTEST,'Toronto','New York']
            with tempfile.TemporaryDirectory() as folder, patch('__main__.PREFS',Path(folder)/'prefs'), patch.object(self,'execute') as request:
                search,items,render=self.city.location_menu
                def star(index):
                    return next(w for w in items.get_children()[index].get_child().get_children() if isinstance(w,Gtk.Button))
                original=self.city.get_text()
                star(2).clicked()
                assert items.get_children()[1].destination=='New York'
                assert json.loads(avm.PREFS.read_text())['favourites']==['US:new york']
                assert 'Remove' in star(1).get_tooltip_text()
                star(1).clicked()
                assert items.get_children()[1].destination=='Toronto'
                assert 'favourites' not in json.loads(avm.PREFS.read_text())
                assert self.city.get_text()==original
                request.assert_not_called()
            print('Favourites persisted without changing the selected VPN')
            print('Automatic location refresh, retry, cache and latency ordering verified')
            search,items,render=self.destination.location_menu
            for term,target in [('can','Toronto'),('US','New York'),('fast','Fastest available')]:
                search.set_text(term)
                render()
                results=items.get_children()
                assert len(results)==1,term
                items.emit('row-activated',results[0])
                assert self.destination.get_text()==target
            print('Location picker search, country codes and fastest selection verified')
            with patch.object(self,'save'),patch.object(self,'execute') as request:
                search,items,render=self.city.location_menu
                search.set_text('New York')
                render()
                items.emit('row-activated',items.get_children()[0])
                assert self.saved_city=='New York'
                self.show_state(dict(mode='online',guard=True,city='NEW YORK'))
                self.city.emit('activate')
                self.city.set_text('Tor')
                request.assert_not_called()
                search.set_text('Toronto')
                render()
                items.emit('row-activated',items.get_children()[0])
                request.assert_called_once_with('switch')
                assert self.saved_city=='New York'
                self.done('switch',dict(mode='online',guard=True,city='TORONTO'),None)
                assert self.saved_city=='Toronto'
                self.city.set_text('Montreal')
                self.city.emit('activate')
                assert request.call_count==2
                self.city.set_text('Toronto')
                self.saved_city=locations.FASTEST
                self.city.emit('activate')
                assert request.call_count==3
                self.saved_city='Toronto'
            print('Offline selection, online switching and typed city confirmation verified')
            with patch.object(self,'notify_connection') as notice,patch.object(GLib,'timeout_add') as timer:
                self.busy=True
                self.monitor_stopped(True,True)
                self.busy=False
                timer.assert_called_once()
                self.invalidate_monitor()
                assert self.info['mode']=='error' and self.info['guard'] is None
                notice.assert_called_once()
                self.monitor_state(dict(mode='online',guard=True,city='Toronto'))
                assert self.info['mode']=='online'
                self.watch_failures=0
            self.destination.set_text('')
            self.finish_setup()
            assert self.stack.get_visible_child_name()=='setup' and not self.navigation.get_visible()
            assert self.setup_lan.get_active()
            self.destination.set_text('Toronto')
            with tempfile.TemporaryDirectory() as folder, \
                 patch('__main__.PREFS',Path(folder)/'avm.json'), \
                 patch.object(self,'check_setup_cli',return_value='ready'), \
                 patch.object(self,'detect_startup',return_value=False), \
                 patch('__main__.worker') as launch:
                self.setup_lan.set_active(False)
                assert not avm.PREFS.exists()
                self.finish_setup()
                assert self.stack.get_visible_child_name()=='main'
                launch.assert_called_once_with(self.watch)
                assert self.network_choice()==('off','auto')
                saved=onboarding.preferences(avm.PREFS,AUTO)
                assert saved['lan']=='off' and saved['tailscale']=='auto'
                self.execute('on')
                assert launch.call_args.args[-2:]==('off','auto')
                self.busy=False
                self.panel.set_sensitive(True)
                self.last_command=0
                self.network=('on','auto')
                self.display_network(self.network)
            print('First-run setup, LAN opt-out and empty city validation passed')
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
        with patch.object(self,'notify_connection') as notify:
            self.show_state(dict(mode='online',guard=True,started=self.last_command))
            notify.reset_mock()
            for _ in range(2):
                self.show_state(dict(mode='error',guard=True,started=self.last_command))
            assert notify.call_count==1
            self.show_state(dict(mode='online',guard=True,started=self.last_command))
            assert notify.call_count==2
            self.done('off',dict(mode='offline',guard=False),None)
            assert notify.call_count==2
        for state,expected in ((dict(guard=False),'off'),(dict(guard=None),'unverified'),
                               (dict(guard=False,guard_unverified=True),'unverified'),
                               (dict(guard=True),'active')):
            self.show_state(dict(mode='checking',**state))
            assert self.detail.get_text()=='Verifying VPN internet access…\nKill switch '+expected
            assert self.action=='off' and not self.kill.get_sensitive()
            assert self.kill.get_active()==(expected=='active')
        assert self.tray.get_icon()==APP_ID+'-alert'
        self.show_state(dict(mode='online',guard=False,guard_unverified=True,city='Toronto'))
        assert self.detail.get_text()=='Toronto · Kill switch unverified'
        assert not self.kill.get_active()
        self.show_state(dict(mode='error',guard=False,guard_unverified=True))
        assert self.action=='off' and not self.kill.get_active() and not self.kill.get_sensitive()
        for mode in ('online','offline','login','install','error','external'):
            self.show_state(dict(mode=mode,guard=False,city='Toronto'))
            assert ('Toronto' in self.detail.get_text()) == (mode=='online')
        self.last_command=2
        self.show_state(dict(mode='online',city='Toronto',guard=True,started=1))
        assert self.info['mode']=='external'
        assert not self.primary.get_sensitive() and not self.kill.get_sensitive()
        self.last_command=0
        self.show_state(dict(mode='offline',guard=False,update='1.8.3'))
        assert self.tray.get_icon()==self.icon.get_icon_name()[0]==APP_ID+'-offline'
        assert self.update.get_visible() and self.update.get_sensitive()
        assert self.primary.get_tooltip_text().startswith('Connect to')
        assert 'subscription' in self.account_button.get_tooltip_text()
        self.show_state(dict(mode='online',guard=False,city='Toronto',update='1.8.3'))
        assert not self.update.get_sensitive() and not self.kill.get_active()
        assert self.primary.get_tooltip_text().startswith('Disconnect')
        for control in (self.kill,self.start,self.quantum,self.lan,self.tail):
            caption=control.get_parent().get_children()[0]
            assert caption.get_tooltip_text()==control.get_tooltip_text() and caption.get_tooltip_text()
            assert control.get_accessible().get_name()==caption.get_text()
        assert self.city.get_accessible().get_name()=="VPN location"
        assert self.shield.art.get_pixbuf() is not None
        print('Control, label, connection and website editor tooltips verified')
        assert self.icon.get_icon_name()[0]==APP_ID+'-alert'
        for routing,protected,suffix in [('general',True,'-bypass'),('general',False,'-alert'),
                                          ('general',None,'-alert'),('selective',True,'-alert'),
                                          ('selective',False,'-alert')]:
            self.show_state(dict(mode='online',city='Toronto',guard=protected,site_mode=routing))
            assert self.tray.get_icon()==self.icon.get_icon_name()[0]==APP_ID+suffix
            assert self.title_label.get_text()==('Site bypass active' if routing=='general' else 'Selective VPN')
            assert self.icon.get_accessible().get_name()==self.title_label.get_text()
            assert self.detail.get_text().startswith('Connected · Toronto · Kill switch ')
        for routing,guard,ack,suffix in [('general',True,True,'-acknowledged'),
                ('general',False,True,'-alert'),('general',None,True,'-alert'),
                ('general',True,'true','-bypass'),('selective',True,True,'-alert')]:
            self.show_state(dict(mode='online',guard=guard,site_mode=routing,bypass_acknowledged=ack))
            assert self.tray.get_icon()==self.icon.get_icon_name()[0]==APP_ID+suffix
        print('Acknowledged bypass, General, Selective and kill switch indicators verified')
        self.show_state(dict(mode='online',city='',guard=True,metadata='timeout',ip='192.0.2.1'))
        assert self.detail.get_text()=='Kill switch active\n192.0.2.1' and self.action=='off'
        assert self.tray.get_icon()==APP_ID
        self.show_state(dict(mode='online',city='',guard=True,metadata='unconfirmed'))
        assert self.detail.get_text()=='Kill switch active'
        self.show_state(dict(mode='online',city='',guard=False,metadata='unconfirmed',ip='192.0.2.1'))
        assert self.detail.get_text()=='Kill switch off\n192.0.2.1'
        self.smoke_actions=[]
        self.execute=self.smoke_actions.append
        self.show_state(dict(mode='online',city='Toronto',guard=True,lan='off',tailscale='off'))
        assert self.network_choice()==('off','off') and not self.smoke_actions
        self.tail.set_active_id('auto')
        assert self.smoke_actions==['network']
        self.smoke_actions.clear()
        self.show_state(dict(mode='online',city='Toronto',guard=True,ip='192.0.2.1'))
        assert self.network_choice()==('on','auto')
        print('Network defaults, live settings and refresh signals verified')
        assert self.icon.get_icon_name()[0]==APP_ID and self.kill.get_active()
        GLib.timeout_add(300,check_layout,self,app,0)
    except Exception:
        app.quit()
        raise
    return False

def check_layout(self,app,step):
    # Wait for actual GTK allocations between changes, including tray restore.
    try:
        width,height=self.get_size()
        if step==0:
            assert self.panel.get_allocated_width()>=312, self.panel.get_allocated_width()
            self.compact_width=width
        elif self.get_visible():
            assert width==self.compact_width, (step,width,self.compact_width)
        if step==0:
            self.compact_height=height
            assert self.navigation.get_visible()
            assert Gtk.IconTheme.get_default().has_icon(self.navigation.get_image().get_icon_name()[0])
            assert self.summary.get_mapped()
            assert self.navigation.get_accessible().get_name()=='Settings'
            if '--expect-wayland' in sys.argv:
                assert self.get_display().__gtype__.name=='GdkWaylandDisplay'
            self.navigation.clicked()
        elif step==1:
            assert self.pages.get_visible_child()==self.settings
            assert self.get_title()=='Settings'
            assert self.settings.get_vadjustment().get_value()==0
            assert not self.summary.get_mapped()
            assert height==self.compact_height,(height,self.compact_height)
            assert self.city.get_mapped() and self.check_button.get_mapped()
            assert self.navigation.get_accessible().get_name()=='Back to connection'
            def gap(upper,lower):
                top=upper.translate_coordinates(self.settings,0,upper.get_allocated_height())[1]
                return lower.translate_coordinates(self.settings,0,0)[1]-top
            picker_button=self.city.get_parent().get_children()[-1]
            assert gap(picker_button,self.quantum)==gap(self.lan,self.tail)==12
            for page in (self.settings,self.account,self.details):
                assert not page.get_overlay_scrolling()
            adjustment=self.settings.get_vadjustment()
            overflow=adjustment.get_upper()-adjustment.get_page_size()
            bar=self.settings.get_vscrollbar()
            display=self.get_display()
            area=(display.get_primary_monitor() or display.get_monitor(0)).get_workarea()
            if area.height>=650:
                assert overflow<=0 and not bar.get_mapped(),(area.height,height,overflow)
                assert self.check_button.translate_coordinates(self.settings,0,
                       self.check_button.get_allocated_height())[1]<=self.settings.get_allocated_height()
            if overflow>0:
                assert bar.get_mapped()
                edge=bar.translate_coordinates(self.settings,0,0)[0]
                for control in (self.quantum,self.lan,self.tail,self.check_button):
                    right=control.translate_coordinates(self.settings,control.get_allocated_width(),0)[0]
                    assert right<edge,(right,edge)
            print('Settings work area, page, overflow',area.height,adjustment.get_page_size(),overflow)
            self.check_button.grab_focus()
            print('Settings kept the original window size',width,height)
            self.city.set_text('Montreal')
            with patch('__main__.worker'):
                Window.execute(self,'switch')
            assert self.tray.get_icon()==APP_ID+'-switching'
            assert self.spinner.props.active
            assert self.title_label.is_sensitive() and self.detail.is_sensitive()
            assert not self.primary.is_sensitive() and not self.city.is_sensitive()
            assert self.detail.get_text()=='Toronto → Montreal\nKill switch active'
        elif step==2:
            assert height==self.compact_height,(height,self.compact_height)
            with patch.object(self,'save'):
                self.done('switch',dict(mode='online',city='',requested_location='Montreal',metadata='unconfirmed',guard=True,ip='192.0.2.2'),None)
            assert self.detail.get_text()=='Montreal · Kill switch active\n192.0.2.2'
            assert self.detail.get_tooltip_text()
            self.show_state(dict(mode='online',city='TORONTO',guard=True,ip='192.0.2.2'))
            assert self.detail.get_text()=='Toronto · Kill switch active\n192.0.2.2'
            assert not self.detail.get_tooltip_text()
            assert not self.spinner.props.active and self.city.is_sensitive()
            assert self.primary.get_label()=='Disconnect' and self.primary.is_sensitive()
        elif step==3:
            assert height==self.compact_height
            print('Stable switch layout, readable progress and quiet city confirmation verified')
            self.navigation.clicked()
        elif step==4:
            assert self.summary.get_mapped()
            assert height==self.compact_height, (height,self.compact_height)
            self.show_state(dict(mode='error',guard=True,error='Checking the network. '*18))
        elif step==5:
            assert height>self.compact_height
            self.hide()
            self.show_state(dict(mode='online',city='',guard=True,metadata='pending',ip='192.0.2.1'))
        elif step==6:
            assert not self.get_visible()
            app.activate()
        elif step==7:
            self.show_state(dict(mode='online',city='Toronto',guard=True,ip='192.0.2.1'))
        elif step==8:
            assert height==self.compact_height and self.summary.get_mapped()
            # Invalid locations should take users directly to the editable field.
            self.show_state(dict(mode='offline',guard=False))
            self.city.set_text('')
            self.primary_clicked()
            assert self.pages.get_visible_child()==self.settings
            assert self.get_focus()==self.city
            assert 'valid VPN location' in self.location_label.get_text()
            self.show_state(dict(mode='online',city='Toronto',guard=True,ip='192.0.2.1'))
            self.city.set_text('Toronto')
            assert self.location_label.get_text()=='VPN location'
        elif step==9:
            assert height==self.compact_height
            assert self.settings.get_vadjustment().get_value()==0
            assert not self.summary.get_mapped() and self.check_button.get_mapped()
            self.show_quantum('off')
            with patch.object(self,'confirm',return_value=False), patch('__main__.worker') as launch:
                self.quantum.set_active(True)
                assert not self.quantum.get_active() and not launch.called
                assert not self.account_button.is_sensitive()
                assert 'Disconnect' in self.account_row.get_tooltip_text()
                self.account_button.clicked()
                for guard in (True,None):
                    self.show_state(dict(mode='offline',guard=guard))
                    self.account_button.clicked()
                launch.assert_not_called()
                self.show_state(dict(mode='offline',guard=False))
                assert self.account_button.is_sensitive() and 'subscription' in self.account_row.get_tooltip_text()
                self.account_button.clicked()
                launch.assert_called_once()
            assert helper('account')==['/usr/bin/pkexec','/usr/lib/avm/account-view']
            self.account_ready(self.account_generation,dict(email='name@example.org'))
            assert self.reveal.get_sensitive() and 'name@example.org' not in self.email_label.get_text()
            assert self.account_note.get_text().startswith('Signed in.')
            assert all(field.get_text()=='—' for field in self.account_fields.values())
            self.account_ready(self.account_generation,dict(email='verylongaddress@example.org',subscription='Premium',devices='10',expires='2030-06-30'))
            assert self.account_fields['devices'].get_text()=='10'
            assert not self.account_fields['status'].get_parent().get_visible()
            assert not self.account_note.get_text()
        elif step==10:
            assert self.account.get_mapped() and height==self.compact_height
            assert self.logout.get_sensitive() and '@example.org' not in self.email_label.get_text()
            assert 'Show the full' in self.reveal.get_tooltip_text()
            self.reveal.clicked()
            assert 'Hide' in self.reveal.get_tooltip_text()
            assert self.email_label.get_text()==self.email
            self.old_account_generation=self.account_generation
            event=Gdk.Event.new(Gdk.EventType.KEY_PRESS)
            event.keyval=Gdk.KEY_Escape
            assert self.back_key(self,event)
        elif step==11:
            assert self.settings.get_mapped() and not self.email
            self.account_ready(self.old_account_generation,dict(email='late@example.org'))
            assert not self.email and not self.reveal.get_active()
            self.show_state(dict(mode='offline',guard=False))
            with patch('__main__.worker'), patch.object(self,'confirm',return_value=False):
                self.account_button.clicked()
                assert self.logout.get_sensitive()
                self.logout.clicked()
                assert not self.smoke_actions
                pending=self.account_generation
            self.show_state(dict(mode='online',city='Toronto',guard=True,ip='192.0.2.1'))
            self.account_ready(pending,dict(email='late@example.org'))
            assert self.pages.get_visible_child()==self.settings and not self.email
            print('Account navigation, privacy, sign-out and reconnect cancellation verified')
            self.navigation.clicked()
        elif step==12:
            assert self.summary.get_mapped() and self.get_title()=='AdGuard VPN Manager'
            assert height==self.compact_height, (height,self.compact_height)
            assert not self.smoke_actions
            print('Stable width and compact height after Settings, background refresh and tray reopen',width,height)
            self.navigation.clicked()
        elif step==13:
            assert self.settings.get_mapped()
            self.details_button.clicked()
        elif step==14:
            assert self.details.get_mapped() and self.get_title()=='Connection details'
            assert height==self.compact_height and self.stats_timer is not None
            with patch.object(avm.connection,'stats',return_value=('01:23:45','12.0 MiB','45.0 KiB')):
                self.show_state(dict(mode='online',guard=True,ip='192.0.2.1',city='Toronto'))
                assert [w.get_text() for w in self.fields]==['Connected','Active','01:23:45','12.0 MiB','45.0 KiB']
            with patch.object(dialogs,'message'), patch.object(dialogs,'run',return_value=Gtk.ResponseType.CANCEL), patch.object(avm.connection,'write_private') as save:
                self.export_button.clicked()
                save.assert_not_called()
            import tempfile
            with tempfile.TemporaryDirectory() as folder, patch.object(dialogs,'message') as preview, patch.object(dialogs,'run',return_value=Gtk.ResponseType.OK), patch.object(Gtk,'FileChooserNative') as native:
                target=Path(folder)/'diagnostics.txt'
                chooser=native.new.return_value
                chooser.run.return_value=Gtk.ResponseType.ACCEPT
                chooser.get_filename.return_value=str(target)
                self.export_button.clicked()
                saved=target.read_text()
                assert preview.call_args.args[2].startswith(saved)
                assert '192.0.2.1' not in saved and 'Toronto' not in saved
                chooser.destroy.assert_called_once()
            self.show_state(dict(mode='offline',guard=False))
            assert [w.get_text() for w in self.fields][2:]==['—']*3
            self.navigation.clicked()
            assert self.stats_timer is None
            self.show_state(dict(mode='online',city='Toronto',guard=True,ip='192.0.2.1'))
            print('Connection details, diagnostic cancellation and session clearing verified')
        elif step==15:
            assert self.settings.get_mapped()
            self.iconify()
        elif step==16:
            self.deiconify()
            self.present()
        else:
            assert self.pages.get_visible_child()==self.settings and self.get_title()=='Settings'
            print('Minimize and restore preserved Settings')
            self.close()
            GLib.timeout_add(200,check_reopen,self,app,2)
            return False
        GLib.timeout_add(300,check_layout,self,app,step+1)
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
        assert self.pages.get_visible_child()==self.summary
        assert self.get_title()=='AdGuard VPN Manager'
        assert self.navigation.get_accessible().get_name()=='Settings'
        assert not self.smoke_actions
        if remaining>1:
            assert self.info['mode']=='online' and self.info['guard']
            assert '192.0.2.1' in self.detail.get_text()
            self.show_state(dict(mode='offline',guard=False))
            self.navigation.clicked()
            with patch('__main__.worker'):
                self.account_button.clicked()
            self.account_ready(self.account_generation,dict(email='name@example.org'))
            assert self.pages.get_visible_child()==self.account and self.email
            self.close()
            GLib.timeout_add(200,check_reopen,self,app,remaining-1)
            return False
        assert not self.email and self.info['mode']=='offline'
        print('Closing Settings and Account details reopened the connection page')
        app.smoke_ok=True
    except Exception:
        app.quit()
        raise
    app.quit()
    return False

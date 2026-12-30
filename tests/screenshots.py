"""Capture installed GTK views with fictional data in an isolated Xvfb session."""
import runpy
import sys
import traceback
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

out=Path('captures')/sys.argv[1]
out.mkdir(parents=True,exist_ok=True)
sys.argv=['/usr/bin/avm','--smoke']


def capture(window,app):
    import __main__ as avm
    from gi.repository import Gdk, GLib
    from profile_ui import Editor
    import dialogs

    def wait():
        loop=GLib.MainLoop()
        GLib.timeout_add(320,loop.quit)
        loop.run()

    def snap(name,widget=window):
        widget.set_focus_visible(False)
        wait()
        surface=widget.get_window()
        width,height=surface.get_width(),surface.get_height()
        pix=Gdk.pixbuf_get_from_window(surface,0,0,width,height)
        pix.savev(str(out/(name+'.png')),'png',[],[])
        print(name,width,height,flush=True)

    def dialog(name,d,page=None):
        d.show_all()
        if page is not None:
            d.get_content_area().get_children()[0].set_current_page(page)
        snap(name,d)
        d.destroy()

    try:
        with patch.object(avm,'worker'),patch.object(window,'save'),patch.object(window,'notify_connection'):
            online=dict(mode='online',city='Toronto',guard=True,ip='192.0.2.42')
            offline=dict(mode='offline',guard=False)
            for name,changes in [('connected',{}),('unguarded',dict(guard=False)),
                    ('bypass',dict(site_mode='general')),
                    ('acknowledged',dict(site_mode='general',bypass_acknowledged=True)),
                    ('selective-status',dict(site_mode='selective'))]:
                window.show_state(dict(online,**changes))
                snap(name)
            window.show_state(offline)
            snap('disconnected')
            window.show_page(True)
            window.show_quantum('on')
            window.navigation.grab_focus()
            window.city.select_region(0,0)
            snap('settings')
            window.catalog=[['Toronto','Canada','CA','12 ms'],['Montreal','Canada','CA','19 ms'],
                            ['New York','United States','US','26 ms'],['Vancouver','Canada','CA','42 ms']]
            picker=window.city.get_parent().get_children()[-1]
            picker.set_active(True)
            snap('locations')
            picker.set_active(False)
            wait()
            window.open_account()
            window.account_ready(window.account_generation,dict(email='demo@example.org',
                subscription='Premium',devices='10',expires='2030-06-30'))
            snap('account')
            window.show_page(True)
            wait()
            dialog('permissions',dialogs.permissions(window))
            dialog('update',dialogs.update(window,'1.7.4',avm.VERSION,
                avm.updates.format_notes(Path('RELEASE.md').read_text())))
            base=dict(dns='default',system=True,mode='general',general=[],selective=[])
            dialog('dns',Editor(window,dict(base,dns='https://dns.example.org/dns-query',system=False)),0)
            dialog('general',Editor(window,dict(base,general=['*.example.org','example.com'])),1)
            dialog('selective',Editor(window,dict(base,mode='selective',selective=['example.net'])),1)
            window.show_page(False)
            with patch.object(avm.cli_trust,'preflight',return_value='missing'),patch.object(window,'detect_startup'),patch.object(avm.onboarding,'legacy_city',return_value=''):
                window.setup_page()
                snap('setup')
            app.smoke_ok=True
    except Exception:
        traceback.print_exc()
    finally:
        app.quit()
    return False


# Use the normal installed smoke entry point. No VPN or account helpers run.
sys.modules['gtk_smoke']=ModuleType('gtk_smoke')
sys.modules['gtk_smoke'].smoke=capture
runpy.run_path('/usr/bin/avm',run_name='__main__')

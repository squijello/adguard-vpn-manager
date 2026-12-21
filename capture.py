from pathlib import Path
import runpy, sys
from unittest.mock import patch
import gi
gi.require_version('Gtk','3.0')
from gi.repository import Gtk, GLib, Gdk
import dialogs, updates
from profile_ui import Editor

out=Path('screens')/sys.argv[1]
out.mkdir(parents=True,exist_ok=True)
sys.argv=['avm','--smoke']
def wait():
    loop=GLib.MainLoop()
    GLib.timeout_add(400,loop.quit)
    loop.run()

def capture(w,name):
    w.set_focus(None)
    wait()
    win=w.get_window()
    pix=Gdk.pixbuf_get_from_window(win,0,0,win.get_width(),win.get_height())
    pix.savev(str(out/(name+'.png')),'png',[],[])
    print(name,pix.get_width(),pix.get_height(),flush=True)

def dialog(d,name,page=None):
    d.show_all()
    if page is not None:
        d.get_content_area().get_children()[0].set_current_page(page)
    capture(d,name)
    d.destroy()

def smoke(w,app):
    g=w.open_account.__func__.__globals__
    try:
        with patch.dict(g,worker=lambda *a:None):
            offline=dict(mode='offline',guard=False)
            online=dict(mode='online',guard=True,city='AMSTERDAM',ip='192.0.2.42')
            with w.city.handler_block(w.city_signal):
                w.city.set_text('Amsterdam')
            w.saved_city='Amsterdam'
            w.show_state(online)
            w.show_quantum('on')
            w.present()
            capture(w,'connected')
            w.show_state(offline)
            capture(w,'disconnected')
            w.show_page(True)
            w.show_quantum('on')
            capture(w,'settings')
            w.catalog=[['Amsterdam','Netherlands','NL','12 ms'],['Brussels','Belgium','BE','19 ms'],['London','United Kingdom','GB','26 ms'],['Paris','France','FR','32 ms']]
            btn=w.city.get_parent().get_children()[1]
            btn.set_active(True)
            wait()
            capture(w,'locations')
            btn.set_active(False)
            wait()
            w.open_account()
            w.account_ready(w.account_generation,dict(email='name@example.org',subscription='Premium',devices='10',expires='2030-06-30'))
            capture(w,'account')
            w.show_page(True)
            wait()
            dialog(dialogs.permissions(w),'permissions')
            notes=updates.format_notes(Path('RELEASE.md').read_text())
            dialog(dialogs.update(w,'1.4.5','1.4.6',notes),'update')
            data=dict(mode='general',system=False,dns='https://dns.example.org/dns-query',general=['*.example.org','example.com'],selective=['example.net'])
            dialog(Editor(w,data),'dns')
            dialog(Editor(w,data),'general',1)
            dialog(Editor(w,dict(data,mode='selective')),'selective',1)
            w.show_page(False)
            for name,extra in [('bypass',dict(site_mode='general')),('acknowledged',dict(site_mode='general',bypass_acknowledged=True)),('selective-status',dict(site_mode='selective')),('unguarded',dict(guard=False))]:
                w.show_state(dict(online,**extra))
                capture(w,name)
            w.setup_page()
            capture(w,'setup')
            app.smoke_ok=True
    finally:
        app.quit()
    return False

sys.modules['gtk_smoke']=sys.modules[__name__]
runpy.run_path('manager.py',run_name='avm_preview')

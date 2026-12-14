"""Exercise the installed GTK dialogs using fictional settings in Xvfb."""
import sys
from pathlib import Path
import gi
gi.require_version('Gtk','3.0')
from gi.repository import Gtk, Gdk, GLib
sys.path.insert(0,'/usr/lib/avm')
import dialogs
import updates
from profile_ui import Editor

out=Path('previews') / sys.argv[1]
out.mkdir(parents=True,exist_ok=True)
parent=Gtk.Window()
parent.info={'mode':'online','guard':True}
base=dict(dns='default',system=True,mode='general',general=[],selective=[])


def show(dialog, name, page=None):
    dialog.show_all()
    if page is not None:
        dialog.get_content_area().get_children()[0].set_current_page(page)
    loop=GLib.MainLoop()
    GLib.timeout_add(250,loop.quit)
    loop.run()
    w,h=dialog.get_size()
    print('Rendered',name,w,h,flush=True)
    assert w<=720 and h<=675
    pix=Gdk.pixbuf_get_from_window(dialog.get_window(),0,0,w,h)
    pix.savev(str(out/(name+'.png')),'png',[],[])
    dialog.destroy()


notes=updates.format_notes(Path('tests/release-1.1.0.md').read_text())
dialog=dialogs.update(parent,'1.0.6','1.1.0',notes)
assert dialog.get_default_widget()==dialog.get_widget_for_response(Gtk.ResponseType.CANCEL)
show(dialog,'update')
show(dialogs.update(parent,'1.1.0','1.1.1',updates.format_notes(Path('RELEASE.md').read_text())),'current')
show(dialogs.permissions(parent),'permissions')
show(dialogs.message(parent,'Clear this website list?', 'This removes every domain in the current mode, including sites hidden by your search. Save to apply the change.',action='Clear list',warning=True,destructive=True),'clear')
show(dialogs.message(parent,'VPN Manager update','Installation failed. Check the installed version before retrying.'),'error')
editor=Editor(parent,base)
assert not editor.custom.get_visible() and not editor.clear_button.get_sensitive()
show(editor,'dns')
editor=Editor(parent,dict(base,dns='https://dns.example.org/dns-query',system=False))
assert editor.custom.get_visible()
show(editor,'custom')
editor=Editor(parent,base)
assert editor.empty.get_visible()
show(editor,'empty',1)
editor=Editor(parent,dict(base,general=['*.example.net','example.com']))
assert not editor.empty.get_visible() and editor.clear_button.get_sensitive()
editor.search.set_text('missing')
assert editor.empty.get_visible() and editor.empty.get_text()=='No matching sites'
editor.search.set_text('')
show(editor,'websites',1)
dialog=dialogs.update(parent,'1.1.0','1.1.1','<b>plain & literal</b>')
content=dialog.get_content_area().get_children()[3].get_child().get_child()
assert content.get_children()[0].get_text()=='<b>plain & literal</b>'
dialog.destroy()

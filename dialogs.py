"""Shared GTK 3 dialogs. Remote content is always plain text."""
from gi.repository import Gtk, Pango
import updates


def label(text, *, heading=False, width=52):
    widget = Gtk.Label(label=text, xalign=0, wrap=True, max_width_chars=width)
    widget.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    if heading:
        attrs = Pango.AttrList()
        attrs.insert(Pango.attr_weight_new(Pango.Weight.BOLD))
        widget.set_attributes(attrs)
    return widget


def run(dialog):
    try:
        dialog.show_all()
        return dialog.run()
    finally:
        dialog.destroy()


def message(parent, title, detail, *, action=None, warning=False, error=False, destructive=False):
    kind = Gtk.MessageType.ERROR if error else Gtk.MessageType.WARNING if warning else Gtk.MessageType.INFO
    dialog = Gtk.MessageDialog(transient_for=parent, modal=True, destroy_with_parent=True,
                               text=title, message_type=kind)
    dialog.format_secondary_text(detail)
    for child in dialog.get_message_area().get_children():
        if isinstance(child, Gtk.Label):
            child.set_max_width_chars(50)
            child.set_line_wrap(True)
            child.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            child.set_xalign(0)
    if action:
        dialog.add_button('Cancel', Gtk.ResponseType.CANCEL)
        primary = dialog.add_button(action, Gtk.ResponseType.OK)
        primary.get_style_context().add_class('destructive-action' if destructive else 'suggested-action')
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
    else:
        dialog.add_button('Close', Gtk.ResponseType.CLOSE)
        dialog.set_default_response(Gtk.ResponseType.CLOSE)
    return dialog


def sheet(parent, title):
    dialog = Gtk.Dialog(title=title, transient_for=parent, modal=True, destroy_with_parent=True)
    dialog.set_default_size(470, -1)
    body = dialog.get_content_area()
    body.set_border_width(16)
    body.set_spacing(14)
    dialog.add_button('Cancel', Gtk.ResponseType.CANCEL)
    return dialog, body


def section(box, title, text):
    group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    group.add(label(title, heading=True))
    group.add(label(text))
    box.add(group)


def permissions(parent):
    dialog, body = sheet(parent, 'Passwordless controls')
    section(body, 'What you allow',
            'Any app in your active local account can check VPN status, connect or disconnect, '
            'and view DNS settings and website lists. It can also turn off the kill switch.')
    section(body, 'What still requires approval',
            'Saving DNS or website changes, managing your account, installing updates and changing permissions.')
    body.add(Gtk.Separator())
    body.add(label('After changing access, choose Quit Interface from the tray and reopen AdGuard VPN Manager.'))
    dialog.add_button('Revoke', 1)
    dialog.add_button('Allow', 2)
    dialog.set_default_response(Gtk.ResponseType.CANCEL)
    return dialog


def update(parent, installed, target, notes):
    dialog, body = sheet(parent, 'Update AdGuard VPN Manager')
    row = Gtk.Box(spacing=14)
    icon = Gtk.Image.new_from_icon_name('io.github.squijello.VpnManager', Gtk.IconSize.DIALOG)
    icon.set_pixel_size(44)
    row.add(icon)
    top = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, valign=Gtk.Align.CENTER)
    title = label('AdGuard VPN Manager ' + target, heading=True)
    attrs = title.get_attributes().copy()
    attrs.insert(Pango.attr_scale_new(1.25))
    title.set_attributes(attrs)
    top.add(title)
    top.add(label('Installed version  ' + installed))
    row.add(top)
    body.add(row)
    body.add(Gtk.Separator())
    body.add(label('What’s new', heading=True))
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.set_max_content_height(235)
    scroll.set_propagate_natural_height(True)
    content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_end=12)
    for line in (notes or 'See the full release notes for details.').split('\n\n'):
        if line.startswith('• '):
            item = Gtk.Box(spacing=10)
            item.add(Gtk.Label(label='•', valign=Gtk.Align.START))
            item.pack_start(label(line[2:]), True, True, 0)
            content.add(item)
        else:
            content.add(label(line))
    scroll.add(content)
    body.pack_start(scroll, True, True, 0)
    # Use only the validated version and our fixed project URL for this link.
    if updates.version(target):
        link = Gtk.LinkButton.new_with_label(updates.RELEASES + target, 'Full release notes on GitHub')
        link.set_halign(Gtk.Align.START)
        body.add(link)
    body.add(Gtk.Separator())
    body.add(label('AVM downloads the package and a temporary GitHub signature verifier. '
                   'Administrator approval is required. Only the interface restarts.'))
    dialog.add_button('Update', Gtk.ResponseType.OK).get_style_context().add_class('suggested-action')
    dialog.set_default_response(Gtk.ResponseType.CANCEL)
    return dialog

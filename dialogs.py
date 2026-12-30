"""Shared GTK 3 dialogs. Remote content is always plain text."""
import os
from gi.repository import Gtk, Pango
import updates


def accent(control):
    """Apply the Day/Night palette locally, leaving native chrome and high contrast alone."""
    context = control.get_style_context()
    if isinstance(control, Gtk.Button):
        context.add_class('suggested-action')
    provider = Gtk.CssProvider()
    context.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    current = None

    def refresh(widget):
        nonlocal current
        settings = widget.get_settings()
        theme = os.getenv('GTK_THEME') or settings.get_property('gtk-theme-name')
        found, background = context.lookup_color('theme_bg_color')
        dark = (background.red + background.green + background.blue < 1.5 if found
                else settings.get_property('gtk-application-prefer-dark-theme'))
        palette = ('#020607', '#10383f', '#42f3ff') if dark else ('#f1f6f8', '#b7f4f7', '#006875')
        if 'highcontrast' in theme.lower().replace('-', ''):
            palette = ()
        if palette == current:
            return
        current = palette
        if not palette:
            provider.load_from_data(b'')
            return
        if isinstance(widget, Gtk.Separator):
            provider.load_from_data(
                b'separator { background-image: none; background-color: #1b272d; }' if dark else b'')
            return
        surface, fill, ink = palette
        if isinstance(widget, (Gtk.Window, Gtk.Notebook)):
            provider.load_from_data(f"""
                window, dialog, messagedialog, notebook > stack {{
                    background-image: none;
                    background-color: {surface};
                }}
            """.encode())
            return
        selector = 'switch:checked' if isinstance(widget, Gtk.Switch) else 'button.suggested-action'
        provider.load_from_data(f"""
            {selector}:not(:disabled):not(:backdrop) {{
                background-image: none;
                background-color: {fill};
                border-color: {ink};
                color: {ink};
                text-shadow: none;
                outline-color: {ink};
            }}
            button.suggested-action:not(:disabled):not(:backdrop) {{
                border-color: transparent;
                background-clip: border-box;
                box-shadow: none;
            }}
            button.suggested-action:focus:not(:disabled) {{
                outline: 2px solid {ink};
                outline-offset: -4px;
            }}
            {selector}:hover:not(:disabled) {{ background-color: mix({fill}, {ink}, 0.05); }}
            {selector}:active:not(:disabled) {{ background-color: mix({fill}, {ink}, 0.10); }}
            switch:checked:not(:disabled):not(:backdrop) slider {{
                background-image: none;
                background-color: {ink};
                border-color: {ink};
            }}
        """.encode())

    control.connect('style-updated', refresh)
    control.connect('realize', refresh)


def separator(**kwargs):
    line = Gtk.Separator(**kwargs)
    accent(line)
    return line


def hint(widget, text, disabled='Wait for the current operation to finish.'):
    """Keep native GTK hover and keyboard help in sync with sensitivity."""
    def refresh(control, previous=None):
        if previous is not None and not ((previous ^ control.get_state_flags()) & Gtk.StateFlags.INSENSITIVE):
            return
        value = text if control.is_sensitive() else disabled
        control.set_tooltip_text(value(control) if callable(value) else value)

    widget.connect('state-flags-changed', refresh)
    refresh(widget)


def label(text, *, heading=False, width=52):
    widget = Gtk.Label(label=text, xalign=0, wrap=True, max_width_chars=width)
    widget.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    if heading:
        attrs = Pango.AttrList()
        attrs.insert(Pango.attr_weight_new(Pango.Weight.SEMIBOLD))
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
    accent(dialog)
    dialog.format_secondary_text(detail)
    for child in dialog.get_message_area().get_children():
        if isinstance(child, Gtk.Label):
            child.set_max_width_chars(50)
            child.set_line_wrap(True)
            child.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            child.set_xalign(0)
    if action:
        dialog.add_button('Cancel', Gtk.ResponseType.CANCEL).set_tooltip_text('Return without making changes.')
        primary = dialog.add_button(action, Gtk.ResponseType.OK)
        primary.set_tooltip_text({
            'Sign out': 'Sign out of the shared VPN account on this computer.',
            'Clear list': 'Remove every site in this mode, including hidden results. Save to apply.',
            'Use Selective mode': 'Route only listed sites through the VPN.',
            'Apply and reconnect': 'Restart the VPN with the new encryption setting.',
            'Install': 'Install the AdGuard VPN command-line client for this computer.',
            'Update': 'Update the shared AdGuard VPN command-line client.',
            'Verify': 'Check the AdGuard signature before securing the installation.',
        }.get(action, 'Confirm this action.'))
        if destructive or warning or error or action == 'Sign out':
            primary.get_style_context().add_class('destructive-action' if destructive else 'suggested-action')
        else:
            accent(primary)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
    else:
        dialog.add_button('Close', Gtk.ResponseType.CLOSE).set_tooltip_text('Dismiss this message.')
        dialog.set_default_response(Gtk.ResponseType.CLOSE)
    return dialog


def sheet(parent, title):
    dialog = Gtk.Dialog(title=title, transient_for=parent, modal=True, destroy_with_parent=True)
    accent(dialog)
    dialog.set_default_size(470, -1)
    body = dialog.get_content_area()
    body.set_border_width(20)
    body.set_spacing(16)
    dialog.add_button('Cancel', Gtk.ResponseType.CANCEL).set_tooltip_text('Return without making changes.')
    return dialog, body


def section(box, title, text):
    group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    group.add(label(title, heading=True))
    group.add(label(text))
    box.add(group)


def permissions(parent):
    dialog, body = sheet(parent, 'Passwordless controls')
    section(body, 'What you allow',
            'Any app in your active local session can control the VPN, turn off the kill switch, '
            'and read DNS settings, website lists, your full account email and subscription details.')
    section(body, 'What still requires approval',
            'Saving VPN settings, signing in or out, installing updates and changing permissions.')
    body.add(separator())
    body.add(label('After changing access, choose Quit Interface from the tray and reopen AdGuard VPN Manager.'))
    dialog.add_button('Revoke', 1).set_tooltip_text('Require approval again for VPN controls and viewing private settings.')
    dialog.add_button('Allow', 2).set_tooltip_text('Let apps in your active local session control the VPN and read account and website details.')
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
    body.add(separator())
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
        link.set_tooltip_text('Open the complete release notes in your browser.')
        body.add(link)
    body.add(separator())
    body.add(label('AVM downloads the package and a temporary GitHub signature verifier. '
                   'Administrator approval is required. Only the interface restarts.'))
    install = dialog.add_button('Update', Gtk.ResponseType.OK)
    install.set_tooltip_text('Verify and install the manager update, then restart the interface.')
    accent(install)
    dialog.set_default_response(Gtk.ResponseType.CANCEL)
    return dialog

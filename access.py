#!/usr/bin/python3 -I
"""Administrator-only enrollment. Never accept a user name from the GUI."""
import json
import os
from pathlib import Path
import pwd
import sys
import tempfile

RULES = Path('/etc/polkit-1/rules.d')


def policy(user):
    return '''polkit.addRule(function(action, subject) {
    if (((action.id === "io.github.squijello.avm.control" &&
          action.lookup("program") === "/usr/lib/avm/control") ||
         (action.id === "io.github.squijello.avm.view" &&
          action.lookup("program") === "/usr/lib/avm/profile-view") ||
         (action.id === "io.github.squijello.avm.account" &&
          action.lookup("program") === "/usr/lib/avm/account-view")) &&
        subject.local && subject.active && subject.user === %s) {
        return polkit.Result.YES;
    }
});
''' % json.dumps(user,ensure_ascii=True)


def change(operation, uid):
    if uid <= 0 or operation not in ('allow', 'revoke'):
        raise ValueError('Select allow or revoke from a non-root account.')
    target = RULES / f'49-avm-control-{uid}.rules'
    if operation == 'revoke':
        target.unlink(missing_ok=True)
        return
    data = policy(pwd.getpwuid(uid).pw_name)
    with tempfile.NamedTemporaryFile(mode='w',dir=RULES,delete=False) as temp:
        temp.write(data)
        os.fchmod(temp.fileno(),0o644)
    os.replace(temp.name,target)


if __name__ == '__main__':
    if os.geteuid() or len(sys.argv)!=2:
        sys.exit('Administrator authorization required')
    uid = int(os.environ.get('PKEXEC_UID',os.environ.get('SUDO_UID','0')))
    change(sys.argv[1],uid)
    print(json.dumps({'access':sys.argv[1]}))

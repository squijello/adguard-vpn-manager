#!/usr/bin/python3 -I
"""The only executable eligible for routine desktop authorization."""
import os
import sys


def validated(args):
    if args in (['watch'], ['status'], ['locations'], ['off']):
        return args
    if len(args)==5 and args[0] in ('on','autoconnect','guard','network','switch'):
        if args[2] in ('on','off') and args[3] in ('on','off') and args[4] in ('auto','off'):
            return args
    if len(args) == 3 and args[0] in ('on', 'autoconnect', 'guard') and args[2] in ('on', 'off'):
        # The backend validates city syntax before connecting. Guard ignores city.
        return args
    raise ValueError('Unsupported routine VPN operation')


if __name__ == '__main__':
    if os.geteuid() != 0:
        sys.exit('Administrator authorization required')
    try:
        args = validated(sys.argv[1:])
    except ValueError as error:
        sys.exit(str(error))
    backend = '/usr/lib/avm/backend'
    os.execve(backend, [backend, *args], {'PATH':'/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL':'C.UTF-8'})

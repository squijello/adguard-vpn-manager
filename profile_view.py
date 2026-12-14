#!/usr/bin/python3 -I
"""Only a fixed read operation can be authorized for this executable."""
import os
import sys


def view(args):
    if args:
        raise ValueError('This viewer does not accept arguments.')
    return ['/usr/lib/avm/backend', 'profile-read']


if __name__ == '__main__':
    if os.geteuid():
        sys.exit('Authorization required.')
    command = view(sys.argv[1:])
    os.execve(command[0], command, {'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8'})

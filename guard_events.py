"""Kernel table deletion notifications with an independent periodic check."""
import select
import socket
import struct
import sys
import time

# Linux uapi netfilter/nfnetlink.h and nf_tables.h.
NETLINK_NETFILTER=12
NFNLGRP_NFTABLES=7
DELTABLE=(10 << 8) | 2


def deleted(packet):
    offset=0
    while len(packet)-offset>=16:
        size,kind=struct.unpack_from('=IH',packet,offset)
        if size<16 or size>len(packet)-offset:
            return True  # Truncated notification. Recheck the live table.
        if kind==DELTABLE:
            return True
        offset+=(size+3)&~3
    return False


def subscribe():
    sock=socket.socket(socket.AF_NETLINK,socket.SOCK_RAW,NETLINK_NETFILTER)
    try:
        sock.bind((0,1 << (NFNLGRP_NFTABLES-1)))
        sock.setblocking(False)
        return sock
    except OSError:
        sock.close()
        raise


class Events:
    def __init__(self):
        self.sock=None
        self.retry=0

    def wait(self,timeout=1):
        deadline=time.monotonic()+timeout
        try:
            if self.sock is None and time.monotonic()>=self.retry:
                self.sock=subscribe()
            while self.sock is not None:
                left=deadline-time.monotonic()
                if left<=0 or not select.select([self.sock],[],[],left)[0]:
                    return False
                packet,sender=self.sock.recvfrom(65536)
                if sender[0]==0 and deleted(packet):
                    return True
        except OSError:
            if self.sock is not None:
                self.sock.close()
                self.sock=None
            self.retry=time.monotonic()+60
            print('Firewall notifications unavailable. Using periodic checks.',file=sys.stderr,flush=True)
            return False
        time.sleep(max(0,deadline-time.monotonic()))
        return False

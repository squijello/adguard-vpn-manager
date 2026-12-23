"""Protected-session retry timing and desktop alerts. No persistent history."""


class Retry:
    def __init__(self):
        self.network=None
        self.last=None
        self.check_path=False
        self.failed_since=None
        self.attempts=0
        self.next_try=0
        self.next_probe=None

    def sample(self,now,network):
        # CLOCK_BOOTTIME includes suspend. Give the CLI time to recover first.
        if self.last is not None and (now-self.last>20 or self.network!=network):
            self.check_path=True
            self.failed_since=None
        if self.next_probe is None:
            self.next_probe=now+120
        if now>=self.next_probe:
            self.check_path=True
        self.network=network
        self.last=now
        return bool(network) and now>=self.next_try

    def due(self,now,healthy):
        if healthy:
            if self.check_path:
                self.next_probe=now+120
            self.failed_since=None
            self.check_path=False
            self.attempts=0
        elif self.failed_since is None:
            self.failed_since=now
        return self.failed_since is not None and now-self.failed_since>=10

    def requested(self,now):
        # A failed lookup alone must not repeatedly restart a working tunnel.
        self.check_path=False
        self.next_probe=now+120
        self.next_try=now+(30,60,120,240,300)[min(self.attempts,4)]
        self.attempts+=1


class Alerts:
    def __init__(self):
        self.connected=False
        self.warning=None

    def update(self,info):
        mode=info['mode']
        if mode in ('offline','login','install'):
            self.connected=False
            self.warning=None
            return
        if mode=='online' and info.get('guard') is True:
            restored=self.warning
            self.connected=True
            self.warning=None
            if restored:
                return 'VPN connection verified','The kill switch is active.'
        elif info.get('guard_unverified') or (self.connected and info.get('guard') is not True):
            if self.warning!='guard':
                self.warning='guard'
                return 'Check VPN protection','Kill switch protection could not be confirmed.'
        elif mode=='error' and info.get('guard') is True and not self.warning:
            self.warning='tunnel'
            return 'VPN connection unconfirmed','The kill switch is active.'

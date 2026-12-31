"""Finding the local resources running on this computer: their records, and Bonjour while this computer is on the LAN.

Each resource writes a record in this user's folder of local resources (`records.py`): its id, name, kind and port.
Discovery reads the folder every few seconds, so a program that starts is listed at once, with no network. While a
Retis MAS Manager here shares with paired devices or keeps paired computers (`records.lan_on`), resources also
announce `_phemacast._tcp` by Bonjour with their id, name, kind and this computer's addresses, and discovery browses for
them; otherwise nothing opens a socket on the network, so Windows has nothing to ask about at the app's first launch
(Alvin, 2026-12-13: "No prompt until sharing").

A Terminal keeps an advert only when one of its addresses is its own computer's, and always connects to
`127.0.0.1:<port>`, whether the row came from a record or an advert: a resource listens on loopback only, so a record or
an advert (another computer's, or a fake one) can point nowhere but at a program on this computer, and the client
checks that the program there answers with the id it names.
"""
import asyncio
import ipaddress
import logging
import re
import time

from . import records

LOG = logging.getLogger(__name__)

SERVICE = '_phemacast._tcp.local.'
PROTOCOL = 'phemacast.local/2'
LOOPBACK = '127.0.0.1'
# How often discovery checks its Bonjour sockets and checks again that what it found answers.
MAINTAIN_SECONDS = 30
# How often it reads this user's records of local resources (records.py): a program that starts is listed within
# seconds, as Bonjour listed it.
RECORDS_SECONDS = 3
# The rows that came from a record are kept under this prefix; the others under their Bonjour service name.
RECORD = 'record:'
# A wait that took this much longer by the wall clock than asked: the computer slept (or the process was
# frozen) in between. Sockets opened before a sleep may no longer hear Bonjour, even on the same addresses.
SLEPT_SECONDS = 60


def own_addresses():
    from .service import host_addresses
    return host_addresses()


def browsed_addresses():
    """The addresses Bonjour browses on (IPv4 only), so a new temporary IPv6 address doesn't count as a new network."""
    return {address for address in own_addresses() if address.version == 4}


def decode_service(info, own=None):
    properties = {k.decode('utf-8', 'strict'): v.decode('utf-8', 'strict') for k, v in info.properties.items() if isinstance(k, bytes) and isinstance(v, bytes)}
    if properties.get('protocol') != PROTOCOL or not re.fullmatch(r'[a-zA-Z0-9_-]{8,80}', properties.get('id', '')):
        raise ValueError('Unknown local resource protocol or identity.')
    label = properties.get('name', '')
    if not 1 <= len(label) <= 80 or any(ord(c) < 32 for c in label):
        raise ValueError('Invalid local resource name.')
    if not 1024 <= int(info.port or 0) <= 65535:
        raise ValueError('Invalid local resource port.')
    own = own if own is not None else own_addresses()
    advertised = set()
    for address in info.parsed_addresses()[:16]:
        try:advertised.add(ipaddress.ip_address(address.split('%')[0]))
        except ValueError:pass
    if not advertised & set(own):
        raise ValueError('Resource runs on another computer.')
    return {'id': properties['id'], 'name': label, 'kind': properties.get('kind', '')[:48], 'protocol': PROTOCOL,
            'url': f'http://{LOOPBACK}:{int(info.port)}', **mas_manager_fields(properties)}


def decode_record(value):
    """A record a resource wrote (`records.py`) as a row, like an advert's; ValueError when it isn't one."""
    if not isinstance(value, dict) or value.get('protocol') != PROTOCOL or not isinstance(value.get('id'), str) \
            or not RESOURCE_ID.fullmatch(value['id']):
        raise ValueError('Unknown local resource protocol or identity.')
    label = value.get('name')
    if not isinstance(label, str) or not 1 <= len(label) <= 80 or any(ord(c) < 32 for c in label):
        raise ValueError('Invalid local resource name.')
    port = value.get('port')
    if not isinstance(port, int) or isinstance(port, bool) or not 1024 <= port <= 65535:
        raise ValueError('Invalid local resource port.')
    kind = value.get('kind') if isinstance(value.get('kind'), str) else ''
    properties = {key: value[key] for key in ('id', 'label', 'runby') if isinstance(value.get(key), str)}
    return {'id': value['id'], 'name': label, 'kind': kind[:48], 'protocol': PROTOCOL,
            'url': f'http://{LOOPBACK}:{port}', **mas_manager_fields(properties)}


# Several Retis MAS Managers on one computer (Alvin, 2026-12-13: "solve the problem to let multiple MAS mangers has
# their own components"): a MAS Manager may announce a name of its own (`label`), and a component announces the
# resource id of the MAS Manager that runs it (`runby`), so a Terminal tells each MAS Manager and its components
# apart. A resource with neither is listed as before.
LABEL_CHARS = 40
RESOURCE_ID = re.compile(r'[a-zA-Z0-9_-]{8,80}')


def label_text(value):
    """A MAS Manager's own name as it may be announced and shown, or '' when there is none or it isn't one."""
    value = value.strip() if isinstance(value, str) else ''
    return value if len(value) <= LABEL_CHARS and not any(ord(c) < 32 for c in value) else ''


def mas_manager_fields(properties):
    """The `label` and `runBy` an advert carries, each only when it is one."""
    fields = {}
    if label := label_text(properties.get('label')):
        fields['label'] = label
    runner = properties.get('runby', '')
    if isinstance(runner, str) and RESOURCE_ID.fullmatch(runner) and runner != properties.get('id'):
        fields['runBy'] = runner
    return fields


async def answers(row, timeout=2.0):
    """The program at the row's address is the advertised resource (it answers its descriptor with the same id): True;
    False when nothing listens there, another program answers or the answer is not one; None when it did not answer
    in time (busy for a moment, or stopped without closing its port)."""
    import httpx
    try:
        # tls: loopback (the row's address is http://127.0.0.1, checked above)
        async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=timeout) as client:
            response = await client.get(row['url'] + '/local/v2/resource')
            return response.status_code == 200 and response.json().get('id') == row['id']
    except httpx.TimeoutException:
        return None
    except (httpx.HTTPError, ValueError):
        return False


class Discovery:
    def __init__(self, *, interfaces=None):
        self.interfaces = interfaces
        self.rows, self.tasks = {}, set()
        # Every service Bonjour still lists. A row leaves `rows` while its resource
        # is unreachable, and Bonjour reports no change when an identical advert
        # returns, so rescans keep resolving these names to bring it back.
        self.names = set()
        # Listed services whose program was slow to answer at the last look. One slow answer keeps a program listed
        # until the next round, so a panel calling it doesn't say it stopped and reload while it was only busy for a
        # moment (Local Chat's frame, walk round 8, 2026-12-09); slow twice in a row, it leaves the list.
        self.slow = set()
        self.status = 'stopped'
        self.zc = self.browser = self.maintenance = self.reading = None
        self.addresses = set()  # this computer's addresses when browsing began

    async def start(self):
        # This user's records first: a program here is listed at once, with or without a network.
        await self.read_records()
        self.status = 'discovering'
        try:
            await self.follow_lan()
        except ImportError:
            pass  # no Bonjour library here: the records still list this computer's programs
        except OSError:
            # No network to browse on yet (the Terminal started offline): the maintenance below tries again.
            await self.stop_browsing()
        async def read():
            while True:
                await asyncio.sleep(RECORDS_SECONDS)
                try:
                    await self.read_records()
                except Exception as exc:  # one failed look never ends discovery
                    LOG.warning('Reading the local resources\' records failed; trying again: %s', exc)
        self.reading = asyncio.create_task(read())
        async def maintain():
            while True:
                began = time.time()
                await asyncio.sleep(MAINTAIN_SECONDS)
                slept = time.time() - began > MAINTAIN_SECONDS + SLEPT_SECONDS
                try:
                    await self.refresh(reopen=slept)
                    self.status = 'discovering'
                except Exception as exc:  # one failed round never ends discovery: tried again in 30 s
                    LOG.warning('Bonjour discovery failed; trying again: %s', exc)
        self.maintenance = asyncio.create_task(maintain())

    async def browse(self):
        from zeroconf import ServiceStateChange
        from zeroconf.asyncio import AsyncZeroconf, AsyncServiceBrowser
        self.addresses = browsed_addresses()
        self.zc = AsyncZeroconf(**({'interfaces': self.interfaces} if self.interfaces else {}))
        def change(zeroconf, service_type, name, state_change):
            if state_change == ServiceStateChange.Removed:
                self.names.discard(name); self.rows.pop(name, None); self.slow.discard(name)
            elif len(self.tasks) < 32:
                if len(self.names) < 256:self.names.add(name)
                task = asyncio.create_task(self.resolve(name))
                self.tasks.add(task); task.add_done_callback(self.tasks.discard)
        self.browser = AsyncServiceBrowser(self.zc.zeroconf, SERVICE, handlers=[change])

    async def refresh(self, reopen=False):
        """Every 30 s: Bonjour follows the LAN (`follow_lan`), then everything listed is checked again (`rescan`)."""
        await self.follow_lan(reopen)
        return await self.rescan()

    async def follow_lan(self, reopen=False):
        """Browse by Bonjour only while this computer is on the LAN (`records.lan_on`); otherwise close its sockets and
        forget what it listed (the records still list every program here).

        After a network change this computer's addresses differ: Bonjour opened its sockets on the interfaces of the
        time, so it browses again on today's, and hears the adverts resources make on their new addresses. After the
        computer slept (`reopen`) it browses again too, since sockets opened before the sleep may hear nothing even on
        the same addresses. Rows found earlier stay until the rescan finds they no longer answer."""
        if not await asyncio.to_thread(records.lan_on):
            if self.zc is not None or self.names:
                await self.stop_browsing()
                self.forget_browsed()
            return
        if reopen or self.zc is None or browsed_addresses() != self.addresses:
            await self.stop_browsing()
            try:
                await self.browse()
            except BaseException:
                await self.stop_browsing()  # half-open sockets: the next round opens them again
                raise

    def forget_browsed(self):
        for name in [name for name in self.rows if not name.startswith(RECORD)]:
            self.rows.pop(name, None)
        self.names.clear()
        self.slow = {name for name in self.slow if name.startswith(RECORD)}

    async def stop_browsing(self):
        browser, zc, self.browser, self.zc = self.browser, self.zc, None, None
        for task in list(self.tasks):task.cancel()  # lookups on the old sockets: the rescan looks again
        await asyncio.gather(*self.tasks, return_exceptions=True)
        try:
            if browser:await browser.async_cancel()
            if zc:await zc.async_close()
        except OSError:pass  # sockets of an interface that went away

    async def resolve(self, name):
        if self.zc is None:return  # browsing again after a network change
        try:
            info = await self.zc.async_get_service_info(SERVICE, name, timeout=2000)
            if info:
                await self.admit(name, decode_service(info))
        except (ValueError, UnicodeError, OSError):
            self.rows.pop(name, None); self.slow.discard(name)

    async def admit(self, name, row):
        """List a row (from an advert or a record) when the program at its address answers with its id."""
        answered = (len(self.rows) < 256 or name in self.rows) and await answers(row)
        if answered:
            self.rows[name] = (time.monotonic() + 120, row)
            self.slow.discard(name)
        elif answered is None and name in self.rows and self.rows[name][1] == row and name not in self.slow:
            # Listed, at the same address, and slow this once: it stays listed until the next round.
            self.slow.add(name)
        else:
            self.rows.pop(name, None); self.slow.discard(name)

    async def read_records(self, verify=False):
        """This user's records of local resources (`records.py`): a new or changed one is checked at once, the others
        at each rescan (`verify`); a program whose record is gone leaves the list."""
        found = {}
        for value in await asyncio.to_thread(records.read):
            try:
                row = decode_record(value)
            except ValueError:
                continue
            found[RECORD + row['id']] = row
        for name in [name for name in self.rows if name.startswith(RECORD) and name not in found]:
            self.rows.pop(name, None); self.slow.discard(name)
        due = [name for name, row in found.items() if verify or name not in self.rows or self.rows[name][1] != row]
        await asyncio.gather(*(self.admit(name, found[name]) for name in due[:32]))

    def resources(self):
        now = time.monotonic()
        self.rows = {k: v for k, v in self.rows.items() if v[0] > now}
        found = {}
        for _, row in self.rows.values():
            found.setdefault(row['id'], row)
        return list(found.values())

    async def rescan(self):
        # Browsing stays active. Check every record and resolve known services again to refresh TTLs; a resource that
        # no longer answers leaves the list, and one that returns is found again.
        names = list(dict.fromkeys([*(name for name in self.rows if not name.startswith(RECORD)), *self.names]))[:32] \
            if self.zc is not None else []
        await asyncio.gather(self.read_records(verify=True), *(self.resolve(name) for name in names))
        return self.resources()

    async def close(self):
        for task in (self.maintenance, self.reading):
            if task:
                task.cancel(); await asyncio.gather(task, return_exceptions=True)
        self.maintenance = self.reading = None
        if self.browser:await self.browser.async_cancel()
        for task in list(self.tasks):task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        if self.zc:await self.zc.async_close()
        self.browser = self.zc = None
        self.status = 'stopped'


def advertised_addresses():
    """This computer's addresses to announce: its private LAN addresses, or loopback when no network is up."""
    import socket
    import psutil
    found = []
    for values in psutil.net_if_addrs().values():
        for value in values:
            if value.family == socket.AF_INET:
                address = ipaddress.ip_address(value.address)
                if address.is_private and not address.is_loopback and not address.is_link_local:
                    found.append(value.address)
    return found or [LOOPBACK]


# How long a check waits to hear a resource's own advert answered on this computer (`Advertisement.heard`).
HEARD_SECONDS = 3.0


class Advertisement:
    def __init__(self, config):
        self.config = config
        self.zc = self.info = self.announcing = None
        self.addresses = []
        self.label = ''

    async def start(self):
        from zeroconf.asyncio import AsyncZeroconf, AsyncServiceInfo
        config = self.config
        self.addresses = addresses = advertised_addresses()
        self.zc = AsyncZeroconf(interfaces=addresses)
        # A MAS Manager's own name and the MAS Manager that runs a component, when there is one (`mas_manager_fields`).
        self.label = label_text(config.get('label'))
        runner = config.get('runBy') if isinstance(config.get('runBy'), str) and RESOURCE_ID.fullmatch(config['runBy']) else ''
        self.info = AsyncServiceInfo(SERVICE, config['resourceId'] + '.' + SERVICE,
            parsed_addresses=addresses, port=int(config['port']), server=config['resourceId'] + '.local.',
            properties={'id': config['resourceId'], 'name': config['name'], 'kind': config['kind'],
                        'protocol': PROTOCOL, 'scope': 'host',
                        **({'label': self.label} if self.label else {}), **({'runby': runner} if runner else {})})
        try:
            # The first announcements go out in the background over the next half second.
            self.announcing = await self.zc.async_register_service(self.info)
        except BaseException:
            await self.zc.async_close()
            self.zc = None
            raise

    def moved(self):
        """This computer's addresses changed since the advert began (another network): it names addresses a Terminal
        no longer counts as its own computer's."""
        return bool(self.zc) and sorted(advertised_addresses()) != sorted(self.addresses)

    async def heard(self, timeout=HEARD_SECONDS):
        """Whether this computer hears the advert now: True, False, or None when it can't tell.

        A separate Bonjour socket asks for the advert by multicast, as a Terminal does, and must hear the answer. It
        listens on `*:5353` only, never on an address of its own, so it takes no unicast answer meant for another program
        on this computer (the newest socket bound to an address:5353 receives every unicast datagram sent there). On
        2026-11-26 three running resources went unheard for hours while their programs kept running; this fails then."""
        if not self.zc or not self.info:
            return False
        if all(ipaddress.ip_address(address).is_loopback for address in self.addresses):
            return None  # no network: the check's socket has no interface to ask on
        from zeroconf import DNSQuestionType, InterfaceChoice
        from zeroconf.asyncio import AsyncZeroconf
        try:
            probe = AsyncZeroconf(interfaces=InterfaceChoice.Default)
        except OSError:
            return None
        try:
            info = await probe.async_get_service_info(SERVICE, self.info.name, timeout=int(timeout * 1000),
                                                      question_type=DNSQuestionType.QM)
        except (OSError, ValueError):
            return None
        finally:
            try:await probe.async_close()
            except OSError:pass
        return bool(info) and info.port == int(self.config['port']) and \
            (info.properties or {}).get(b'id') == self.config['resourceId'].encode()

    async def close(self, goodbye=True):
        """Stop announcing. With `goodbye`, Terminals drop the resource at once; without it (the advert is replaced right
        away on the same addresses) they keep it until the new advert refreshes it."""
        if self.zc:
            zc, self.zc = self.zc, None
            if isinstance(self.announcing, asyncio.Future) and not self.announcing.done():
                self.announcing.cancel()  # an announcement still to come would follow the goodbye
            try:
                registry = getattr(getattr(zc, 'zeroconf', None), 'registry', None)
                if not goodbye and self.info and registry is not None:
                    registry.async_remove(self.info)
                # Closing sends the goodbye for what is still registered and waits for it. Unregistering first, as before
                # 2026-11-26, only scheduled the goodbye, and closing then dropped it unsent.
                await zc.async_close()
            except OSError:pass  # an address that went away can't send the goodbye

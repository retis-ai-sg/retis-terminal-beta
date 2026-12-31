"""Local Virtual Venue: a virtual venue on the person's own computer (release 0.3, T8; Alvin, 2026-12-04: "Venue matches,
OP routes"; D23: a Retis MAS Manager component).

It keeps the orders an Order Processor sends it resting until they fill, are cancelled or end, against books it builds
from a quote stream on this computer (feed.py), with Taiwan's trading hours, ticks, price limits, lots, fees and tax
(virtual.py). Each fill is a ticket it signs with its own key, marked virtual, naming its source and saying whether that
source's data was live or delayed. A book whose source keeps what is made from its data on this computer fills only
this computer's own orders, and only they see it and its tickets (AGENTS.md, Components on one computer share data).
It answers the same order and ticket messages as the Venue Connector (published_contracts.py), so an Order Processor
and T7's Local Broker use one interface. It never registers with Plaza, calls no agent and holds no data-provider key. It keeps its orders,
books, tickets and key in its own state folder.

Who sends orders: this computer's own callers, and the devices and accounts its owner links here
(`venue_processor_link_set`, this computer or its owner's own account only). The hosted Order Processor reaches it
through the relay once T1 builds that route.
"""
from pathlib import Path

from fastapi import HTTPException
from phemacast.agents.pulser import Pulser
from prompits.core import link_removal

from .. import order_entry, virtual

NAME = 'Local Virtual Venue'
OWNER = 'local'                  # one set of links, books and orders on this computer
THIS_COMPUTER = 'this-computer'  # the processor id of a caller on this computer
PULSES = (*order_entry.NAMES, link_removal.NAME)
ADMIN = ('venue_processor_link_set',)
REMOVAL_CHECK = ('Say whether a link to this computer\'s virtual venue may be removed: its tickets stay here, and an '
                 'Order Processor unlinked from it may still cancel and read the orders resting here, so always yes.')


def definitions():
    return [*order_entry.definitions(('attas', 'trading', 'local')), link_removal.definition(REMOVAL_CHECK)]


def policy_from(values):
    """The venue's settings from the component's (Retis MAS Manager → Local Virtual Venue → Settings)."""
    chosen = {key: values[key] for key in ('quote_max_age_seconds', 'market_rules', 'fee_rate', 'fee_discount',
                                           'fee_minimum', 'tax_rate', 'same_day_tax_rate', 'same_day_tax_until',
                                           'etf_tax_rate', 'bond_etf_tax_rate', 'bond_etf_tax_until',
                                           'active_bond_etf_tax_from', 'book_size_unit', 'holidays', 'quote_source',
                                           'orderbook_source')
              if values.get(key) not in (None, '')}
    if 'quote_max_age_seconds' in chosen:
        chosen['quote_max_age_seconds'] = int(chosen['quote_max_age_seconds'])
    if 'holidays' in chosen:  # a list of days in the Manager's form; anything else is no day
        days = chosen['holidays'] if isinstance(chosen['holidays'], (list, tuple)) else []
        chosen['holidays'] = sorted({day for day in days if virtual.date_text(day)})[:64]
    return virtual.settings({**chosen, 'name': values.get('name') or NAME, 'enabled': True})


def processor_of(caller):
    """Who sends: this computer, or the device or account the Manager says asked."""
    caller = caller or {}
    if caller.get('authentication') == 'manager' and caller.get('id'):
        return str(caller['id'])[:128]
    return THIS_COMPUTER


class LocalVirtualVenue(Pulser):
    LOCAL_PERMISSION_GROUPS = [
        {'name': 'Send orders', 'level': 'write',
         'description': 'Send orders to the virtual venue on this computer, cancel them and read their fills.',
         'operations': ['venue_identity', 'venue_order_submit', 'venue_order_cancel', 'venue_order_events',
                        'venue_order_books', 'venue_order_quote', 'venue_order_tickets', 'venue_listing_rules',
                        link_removal.NAME]},
        {'name': 'See the venue', 'level': 'read', 'description': 'Read the resting orders, tickets and links here.',
         'operations': ['venue_identity', 'venue_processor_links', 'venue_resting_orders', 'venue_order_tickets']},
        # What Compliance reads to count the market's trading days (Alvin, 2026-12-24: "Compliance asks the venue").
        {'name': 'Read market days', 'level': 'read',
         'description': "Read the market holidays typed in this venue's settings.",
         'operations': ['venue_market_days']},
    ]
    LOCAL_ADMIN_OPERATIONS = list(ADMIN)
    PIT_TYPE = 'Connector'

    def __init__(self, config, *, entry, **kwargs):
        self.entry = entry
        config = {**dict(config), 'supported_pulses': definitions(), 'role': 'venue', 'pit_type': self.PIT_TYPE}
        kwargs.setdefault('auto_register', False)
        super().__init__(config=config, **kwargs)

    def get_pulse_data(self, input_data=None, pulse_name=None, pulse_address=None, output_schema=None):
        return self.local_pulse_data({k: v for k, v in (input_data or {}).items() if k != '_caller'},
                                     pulse_name or (pulse_address or '').split(':', 1)[-1], {})

    def local_pulse_data(self, data, name, caller):
        if not isinstance(data, dict) or name not in PULSES:
            raise HTTPException(422, 'Choose a Local Virtual Venue operation with object input.')
        try:
            if name == link_removal.NAME:
                link_removal.question(data)
                return link_removal.agree()
            if name in ('venue_processor_links', 'venue_processor_link_set', 'venue_resting_orders'):
                # Linking is an admin operation: Retis MAS Manager lets only this computer and its owner's own account
                # reach it (LOCAL_ADMIN_OPERATIONS).
                return self.entry.owner_perform(name, OWNER, data)
            return self.entry.perform(name, OWNER, processor_of(caller), data)
        except PermissionError as error:
            raise HTTPException(403, str(error)[:300]) from None
        except KeyError:
            raise HTTPException(404, 'That order is not at this venue.') from None
        except ValueError as error:
            raise HTTPException(422, str(error)[:300]) from error


def build(network, state, *, clients=None, settings=None):
    """The pulser for this computer, its local resource and the feed that keeps its books. `settings()` reads the
    component's settings (each call, so a change in the Manager applies at the next order)."""
    from phemacast.network.client import LocalClients
    from phemacast.network.pulser import install_pulser_local
    from .feed import BookFeed
    state = Path(state)
    read = settings or (lambda: {})
    entry = order_entry.OrderEntry(state / 'venue.sqlite', policy=lambda owner: policy_from(read()), delayed=None,
                                   venue_name=network.get('name') or NAME, single_owner=OWNER, here=THIS_COMPUTER)
    if THIS_COMPUTER not in entry.links(OWNER)['processors']:
        current = entry.links(OWNER)
        entry.set_link(OWNER, {'processor_id': THIS_COMPUTER, 'active': True, 'revision': current['revision']})
    clients = clients or LocalClients()
    feed = BookFeed(clients, entry, OWNER, lambda: policy_from(read()))
    entry.keeps_here = feed.keeps_here
    pulser = LocalVirtualVenue({'name': network.get('name') or NAME, 'host': '127.0.0.1', 'port': network['port'],
                                'plaza_url': '', 'description': 'A virtual venue on this computer: orders rest here and fill '
                                'against quotes from a source here, with Taiwan\'s trading rules, fees and tax. '
                                'Every fill is a signed virtual ticket.', 'local_network': network}, entry=entry)
    pulser.feed, pulser.clients = feed, clients
    return pulser, install_pulser_local(pulser)

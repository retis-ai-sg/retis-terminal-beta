"""Trader View's Orders tab (release 0.3 T14, D43): each order a Trader sent, an algo order with its progress and children.

Nothing here keeps anything or calls an agent itself. Each operation answers with data requests the viewer's Terminal
fills as the viewer (phemacast.core.data_requests):

- `traders_algo_orders`: `describe_algo_orders` from each Order Processor the Trader's strategies send to, and for a
  Trader on this computer from the others its owner can use, where orders of a strategy removed since are
  (list_view_book.order_processors); narrowed to this Trader (`local_trader_id` for a Trader on this computer). Each parent shows its filled share and average
  price against its arrival price and against the market's VWAP since it started, as the Order Processor works them
  out from the linked Venue's fills and books, and its children. Its other orders (one order, or an entry with its
  exits) come from the same Order Processors' `order_list`, which that pulse leaves out: a Trader whose strategies send
  no algo read "no orders" while its orders filled (T1 walk, 2026-12-22).
- `traders_algo_command`: the person's Pause, Resume, Change or Cancel of one parent, each a click in the view, never an
  AI action (an AI app only reads, through the view's `describe_algo_orders`). The view's own key for the click
  (`request_key`) makes the Order Processor run it once.
"""
from phemacast.core.data_requests import MODEL_DATA

from . import list_view_org as org
from .list_view_book import order_processors, readable, unanswered
from .list_view_channel import answer, payload, request, rows, text
from .list_view_strategies import WORKING, decimal, filled, held_reason, parent_of, plain

DESCRIBE, LISTED = 'describe_algo_orders', 'order_list'
PLAIN = ('single', 'bracket')  # the orders `LISTED` adds: the rest of its answer are the algo orders `DESCRIBE` gives
COMMANDS = {'pause': 'algo_pause', 'resume': 'algo_resume', 'change': 'algo_change', 'cancel': 'order_cancel'}
MOST_SHOWN = 50
MOST_READ = 100    # an Order Processor's latest orders, algo orders among them
MOST_CHILDREN = 200
CONTROL_KEYS = ('slices', 'interval_seconds', 'display_quantity', 'start_at', 'end_at', 'duration_seconds', 'urgency',
                'min_quantity', 'participation', 'peg', 'peg_offset_ticks', 'scale_start_price', 'scale_step',
                'scale_levels', 'auction_share', 'close_minutes')
PROGRESS_KEYS = ('filled_quantity', 'filled_share', 'average_price', 'arrival_price', 'vs_arrival_bps', 'market_vwap',
                 'vs_vwap_bps')
CHILD_KEYS = ('child_id', 'role', 'status', 'quantity', 'filled_quantity', 'average_price', 'order_type',
              'time_in_force', 'limit_price', 'min_quantity', 'reason')


def value_of(item, limit=80):
    """A control's value as the tab shows it: numbers and words, never a structure (a VWAP curve shows its length)."""
    if isinstance(item, bool) or item is None:
        return None
    if isinstance(item, (int, float)):
        return item
    if isinstance(item, list):
        return len(item)
    return text(str(item), limit) if isinstance(item, str) else None


def shown(order, processor):
    """One parent as the tab draws it, each field cut to its length."""
    controls = order.get('controls') if isinstance(order.get('controls'), dict) else {}
    progress = order.get('progress') if isinstance(order.get('progress'), dict) else {}
    children = []
    for child in rows(order.get('children'))[-MOST_CHILDREN:]:
        children.append({key: text(str(child[key]), 200 if key == 'reason' else 80)
                         for key in CHILD_KEYS if child.get(key) is not None and not isinstance(child.get(key), (dict, list))})
        if isinstance(child.get('release_at'), (int, float)):
            children[-1]['release_at'] = child['release_at']
    return {'order_id': text(order.get('order_id'), 100), 'processor': processor, 'algo': text(order.get('algo'), 40),
            'name': text(order.get('name'), 40), 'symbol': text(order.get('symbol'), 80),
            'currency': text(order.get('currency'), 8), 'side': text(order.get('side'), 4),
            'quantity': text(str(order.get('quantity') or ''), 40), 'order_type': text(order.get('order_type'), 20),
            **({'limit_price': text(str(order['limit_price']), 40)} if order.get('limit_price') else {}),
            'urgency': text(order.get('urgency'), 10), 'status': text(order.get('status'), 40),
            'state': text(order.get('state'), 20), 'paused_by': text(order.get('paused_by'), 20),
            'reason': text(order.get('reason'), 300), 'ended': text(order.get('ended'), 40),
            'created_at': text(str(order.get('created_at') or ''), 40), 'updated_at': text(str(order.get('updated_at') or ''), 40),
            'strategy': text(order.get('strategy_id'), 100),
            'controls': {key: value_of(controls[key]) for key in CONTROL_KEYS
                         if key in controls and value_of(controls[key]) is not None},
            'curve_points': len(controls['volume_curve']) if isinstance(controls.get('volume_curve'), list) else 0,
            'progress': {key: text(str(progress[key]), 40) for key in PROGRESS_KEYS if progress.get(key) is not None},
            'children': children}


def child_shown(child):
    """One order a bracket placed, as an algo order's children read."""
    spec = child.get('spec') if isinstance(child.get('spec'), dict) else {}
    price = spec.get('limit_price') or spec.get('stop_price')
    return {key: text(str(value), 200 if key == 'reason' else 80) for key, value in {
        'child_id': child.get('child_id'), 'role': child.get('role'), 'status': child.get('status'),
        'quantity': spec.get('quantity'), 'filled_quantity': child.get('filled_quantity'),
        'average_price': child.get('average_price'), 'order_type': spec.get('order_type'),
        'time_in_force': spec.get('time_in_force'), 'limit_price': price,
        'reason': child.get('reason') or held_reason(child) or None}.items() if value is not None}


def plain_shown(order, processor):
    """One order without an algo, in the same fields as an algo order: what it filled, at what price, and why it waits or
    ended."""
    spec = order.get('spec') if isinstance(order.get('spec'), dict) else {}
    if spec.get('kind') not in PLAIN or not isinstance(order.get('order_id'), str):
        return None
    sent, children = parent_of(spec), rows(order.get('children'))
    quantity, average, _ = filled(order)
    asked = decimal(sent.get('quantity'))
    works = order.get('status') in WORKING
    why = next((child['reason'] for child in children if isinstance(child.get('reason'), str)
                and child['reason'] != 'caller_cancelled' and child.get('role') in ('single', 'entry')), '')
    why = why or next(filter(None, map(held_reason, children)), '')
    return {'order_id': text(order.get('order_id'), 100), 'processor': processor, 'algo': '', 'kind': spec['kind'], 'name': '',
            'symbol': text(sent.get('symbol'), 80), 'currency': text(sent.get('currency'), 8), 'side': text(sent.get('side'), 4),
            'quantity': text(str(sent.get('quantity') or ''), 40), 'order_type': text(sent.get('order_type'), 20),
            **({'limit_price': text(str(sent['limit_price']), 40)} if sent.get('limit_price') else {}),
            'urgency': '', 'status': text(order.get('status'), 40), 'state': 'running' if works else 'ended', 'paused_by': '',
            'reason': text(why, 300), 'ended': '' if works else text(order.get('status'), 40),
            'created_at': text(str(order.get('created_at') or ''), 40), 'updated_at': text(str(order.get('updated_at') or ''), 40),
            'strategy': text(order.get('strategy_id'), 100), 'controls': {}, 'curve_points': 0,
            'progress': {'filled_quantity': plain(quantity),
                         **({'filled_share': str(round(quantity / asked, 6))} if asked else {}),
                         **({'average_price': plain(average)} if average is not None else {})},
            'children': [child_shown(child) for child in children[-MOST_CHILDREN:]] if spec['kind'] == 'bracket' else []}


def changed_at(row):
    """When an order last changed, for the newest first; the two pulses give it as seconds."""
    try:
        return float(row['updated_at'] or 0)
    except ValueError:
        return 0.0


def orders(params, supplied):
    """The Trader's orders at each of its Order Processors, newest change first."""
    status = params.get('status', 'all')
    processors, others, asks, why = order_processors(params, supplied)
    found = []
    for processor in processors:
        key = 'algos.' + org.digest(processor, status)
        if key not in supplied:
            local = {'local_trader_id': params['local']} if params.get('local') else {}
            asks += [{'id': key, 'kind': MODEL_DATA, 'agentId': processor, 'pulse': DESCRIBE,
                      'parameters': {'status': status, 'limit': MOST_SHOWN, **local}},
                     {'id': 'plain.' + org.digest(processor, status), 'kind': MODEL_DATA, 'agentId': processor, 'pulse': LISTED,
                      'parameters': {'limit': MOST_READ, **local}}]
            continue
        try:
            found += [shown(order, processor) for order in rows(payload(answer(supplied, key)).get('orders'))[:MOST_SHOWN]
                      if isinstance(order.get('order_id'), str)]
        except LookupError as error:
            why += unanswered(error, processor, others)
        try:
            listed = payload(answer(supplied, 'plain.' + org.digest(processor, status))).get('orders')
        except LookupError as error:
            why += unanswered(error, processor, others)
            continue
        plains = [row for row in (plain_shown(order, processor) for order in rows(listed)) if row]
        found += [row for row in plains if status == 'all' or (row['state'] == 'ended') == (status == 'ended')][:MOST_SHOWN]
    if asks:
        return request(asks)
    found.sort(key=changed_at, reverse=True)
    return {'orders': found[:MOST_SHOWN], 'ordersWhy': list(dict.fromkeys(why))[:2], 'processors': processors}


def command(params, supplied):
    """The person's Pause, Resume, Change or Cancel of one algo order (a click in the view, never an AI action)."""
    action = params['action']
    if action == 'change' and not params.get('changes'):
        raise ValueError('Change the quantity, the limit price, the end time or the urgency.')
    item = {'id': 'algo.' + org.digest(params['request_key'])[:16], 'kind': MODEL_DATA, 'agentId': params['processor'],
            'pulse': COMMANDS[action],
            'parameters': {'request_key': params['request_key'], 'order_id': params['order_id'],
                           **({'changes': params['changes']} if action == 'change' else {}),
                           **({'local_trader_id': params['local']} if params.get('local') else {})}}
    if item['id'] not in supplied:
        return request([item])
    value = payload(answer(supplied, item['id']))
    if isinstance(value.get('error'), str) or isinstance(value.get('detail'), str):
        raise LookupError(text(value.get('error') or value.get('detail'), 300))
    return {'order_id': text(value.get('order_id'), 100) or params['order_id'], 'status': text(value.get('status'), 40),
            'state': text(((value.get('algo') or {}) if isinstance(value.get('algo'), dict) else {}).get('state')
                          or value.get('state'), 20)}


__all__ = ['COMMANDS', 'DESCRIBE', 'command', 'orders', 'shown']

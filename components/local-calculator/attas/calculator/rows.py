"""Row-set calculations over rows a caller pushes: filter, pivot, totals, nearest window, bar resampling, derived
columns, ranking and group statistics.

Generic table arithmetic for pages that lay out rows the viewer's Terminal read.
Every field is named by the caller, parameters are plain values (no expressions
or code), and the Calculator never fetches rows: they arrive in the call's
`data`, found at `mapping.rows`. Output order is deterministic: input order
unless a sort is named, stable ties, nulls (and objects or lists) last.

Value rules shared by all four:
- A field is null when it is missing, null or a non-finite number.
- Numbers compare with numbers (1 equals 1.0) and text with text, exactly;
  booleans only equal booleans. Comparisons never match a null field.
- Sums add numbers only: integers stay integers, otherwise floats; nulls are
  ignored and a group with no numbers sums to null. Any other value fails.

rows_resample (chart catch-up plan P3, custom bar sizes) merges price bars into
longer bars a source does not offer: 2, 3, 10 or 90 minutes, 2 or 4 hours, days,
weeks, months, quarters. It takes up to RESAMPLE_MAX_ROWS rows, the most a chart
dataset holds.

rows_studies (chart catch-up plan P1b, agreed with the chart kit 2026-12-03) runs
every indicator one chart dataset draws in one call: each study is a `calculate`
variant over named row fields, computed with the same engine over the whole history
(so warm-up is exact), and `from` keeps only the rows the chart draws.

rows_derive, rows_rank and rows_stats (LSEG Workspace gaps 1 and 4, 2026-12-08) serve the screener and the peers
page: a derived column such as market cap (shares × close), a percentile score over several fields, and an industry's
medians with where one listing stands among them. Each is a fixed operation on named fields, never an expression.

rows_volume_curve (release 0.3 T14, D44) works out a market's usual intraday volume curve from intraday bars, as a VWAP
order follows it: the Strategy Producer has it made from the 5-minute bars of the last 20 trading days the person's
Terminal supplied (Alvin, 2026-12-12: "Strategy Producer", "20 days"), and the curve goes with the order, since the
Order Processor fetches no data.

rows_pair_stats (ADS plan A5c, 2026-12-12) gives every pair of a set its correlation, covariance and hedge statistics
over pushed daily returns, folded on the days both instruments have (pair_stats.py).
"""
import bisect
import copy
import math
import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from jsonschema import Draft202012Validator
from .catalog import CALCULATIONS, resolve_parameters as study_parameters
from .pair_stats import DEFAULT_WINDOWS as PAIR_WINDOWS, MAX_CALENDAR, MAX_PAIRS, rows_pair_stats

PULSE = 'calculate_rows'
MAX_ROWS = 5000
RESAMPLE_MAX_ROWS = 20000  # a chart dataset's history (Alvin, 2026-12-03: "~20k, on pan-back")
MAX_STUDIES = 16
MAX_STUDY_COLUMNS = 64
MAX_STUDY_CELLS = 400_000  # rows returned × columns, so one answer stays a few megabytes
MAX_ROW_FIELDS = 200
MAX_COLUMNS = 256
MAX_FIELDS = 32
MAX_CONDITIONS = 16
MAX_SORT = 8
MAX_GROUP_FIELDS = 8
MAX_LIST = 100
MAX_CATEGORIES = 16
MAX_TEXT = 256
OPERATORS = ['eq', 'ne', 'in', 'lt', 'le', 'gt', 'ge', 'is_null', 'not_null']
ORDERING = {'lt': lambda a, b: a < b, 'le': lambda a, b: a <= b, 'gt': lambda a, b: a > b, 'ge': lambda a, b: a >= b}
COLUMN = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9_-]{0,127}$')


def record(properties, required=()):
    return {'type': 'object', 'additionalProperties': False, 'properties': properties, 'required': list(required)}


ID = {'type': 'string', 'minLength': 1, 'maxLength': 128, 'pattern': '^[A-Za-z0-9_.:-]+$'}
PATH = {'type': 'string', 'maxLength': 256, 'pattern': r'^$|^[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)*$'}
FIELD = {'type': 'string', 'pattern': r'^[A-Za-z_][A-Za-z0-9_-]{0,63}$'}


def fields(limit=MAX_FIELDS, minimum=1):
    return {'type': 'array', 'minItems': minimum, 'maxItems': limit, 'uniqueItems': True, 'items': FIELD}


SCALAR = {'type': ['string', 'number', 'boolean'], 'maxLength': MAX_TEXT}
ORDERED = {'type': ['string', 'number'], 'maxLength': MAX_TEXT}
DIRECTION = {'enum': ['asc', 'desc'], 'default': 'asc'}
LIMIT = {'type': 'integer', 'minimum': 1, 'maximum': MAX_ROWS}
SORT = {'type': 'array', 'maxItems': MAX_SORT, 'default': [],
        'items': record({'field': FIELD, 'direction': DIRECTION}, ['field'])}
CONDITION = {**record({'field': FIELD, 'op': {'enum': OPERATORS},
                       'value': {'type': ['string', 'number', 'boolean', 'array'], 'maxLength': MAX_TEXT,
                                 'minItems': 1, 'maxItems': MAX_LIST, 'items': SCALAR}}, ['field', 'op']),
             'allOf': [
                 {'if': {'properties': {'op': {'enum': ['is_null', 'not_null']}}}, 'then': {'not': {'required': ['value']}}},
                 {'if': {'properties': {'op': {'const': 'in'}}}, 'then': {'required': ['value'], 'properties': {'value': {'type': 'array'}}}},
                 {'if': {'properties': {'op': {'enum': ['eq', 'ne']}}}, 'then': {'required': ['value'], 'properties': {'value': SCALAR}}},
                 {'if': {'properties': {'op': {'enum': list(ORDERING)}}}, 'then': {'required': ['value'], 'properties': {'value': ORDERED}}}]}
CATEGORY = {'type': ['string', 'integer'], 'minLength': 1, 'maxLength': 64}


def calculation(name, title, parameters, required, output, description, rows=MAX_ROWS):
    return {'name': name, 'title': title, 'kind': 'rows', 'result_type': 'rows', 'inputs': [],
            'parameters': parameters, 'required': list(required), 'columns': [], 'output': output,
            'description': description, 'warmup': 'none', 'units': 'input',
            'limits': {'rows': rows, 'columns': MAX_COLUMNS}}


UNITS = {'minute': 1440, 'hour': 24, 'day': 1, 'week': 52, 'month': 12}
MONTH_SIZES = (1, 2, 3, 4, 6, 12)
CLOCK = r'^([01][0-9]|2[0-3]):[0-5][0-9]$'
# A volume curve's buckets divide the day evenly; its days are at most a quarter's trading days.
CURVE_BUCKETS = [1, 2, 3, 4, 5, 6, 10, 12, 15, 20, 30, 60]
CURVE_MOST_DAYS = 60


# Every calculate variant over row fields: the sentiment ones need event metadata a row study does not carry.
STUDY_CALCULATIONS = [name for name in CALCULATIONS if name not in ('sentiment_window', 'sentiment_consensus', 'sentiment_age')]
STUDY = record({'id': {'type': 'string', 'pattern': '^[a-z][a-z0-9_]{0,23}$'},
                'calculation': {'enum': STUDY_CALCULATIONS},
                'parameters': {'type': 'object', 'default': {}},
                'inputs': {'type': 'object', 'minProperties': 1, 'maxProperties': 32,
                           'propertyNames': {'pattern': '^[a-z][a-z0-9_]{0,63}$'}, 'additionalProperties': FIELD}},
               ['id', 'calculation', 'inputs'])
ROWS_TIME = {'type': ['string', 'number'], 'maxLength': 64}


MAX_DERIVED = 16
MAX_RANK_FIELDS = 8
DERIVE_OPS = ['add', 'subtract', 'multiply', 'divide', 'change_percent', 'ratio_percent']
STATS = ['count', 'min', 'max', 'mean', 'median', 'p25', 'p75']
DERIVED = {**record({'name': FIELD, 'op': {'enum': DERIVE_OPS}, 'left': FIELD, 'right': FIELD, 'value': {'type': 'number'}},
                    ['name', 'op', 'left']),
           'oneOf': [{'required': ['right'], 'not': {'required': ['value']}}, {'required': ['value'], 'not': {'required': ['right']}}]}
RANKED = record({'field': FIELD, 'prefer': {'enum': ['high', 'low'], 'default': 'high'},
                 'weight': {'type': 'number', 'exclusiveMinimum': 0, 'maximum': 100, 'default': 1}}, ['field'])


ROW_CALCULATIONS = {c['name']: c for c in [
    calculation('rows_filter', 'Filter rows', {
        'conditions': {'type': 'array', 'maxItems': MAX_CONDITIONS, 'items': CONDITION, 'default': []},
        'sort': SORT, 'limit': LIMIT, 'fields': fields()}, [],
        'The kept rows: all their fields, or the chosen fields in that order.',
        'Keep the rows that meet every condition (eq, ne, in, lt, le, gt, ge, is_null, not_null) on a named field. '
        'Comparisons never match a null field; numbers compare with numbers and text with text (ISO dates order as text). '
        'Optional sort by up to 8 fields (stable, nulls last), limit after sorting, and output fields. Input order otherwise.'),
    calculation('rows_pivot', 'Pivot rows', {
        'key': FIELD, 'category': FIELD, 'values': fields(),
        'categories': {'type': 'array', 'minItems': 1, 'maxItems': MAX_CATEGORIES, 'uniqueItems': True, 'items': CATEGORY},
        'duplicates': {'enum': ['error', 'first', 'last', 'sum'], 'default': 'error'},
        'key_position': {'enum': ['first', 'middle', 'last'], 'default': 'first'},
        'direction': DIRECTION}, ['key', 'category', 'values'],
        'The key, then <category>_<field> columns for each category in order; key_position middle puts the key after the first half of the categories.',
        'One row per key value (a number or text; rows without one are skipped), sorted by key. Each category\'s value fields '
        'become columns named <category>_<field>; a missing cell is null. categories fixes which categories are kept and their '
        'column order (default: every category found, sorted, at most 16). A key/category pair seen twice fails unless '
        'duplicates is first, last or sum (sum adds numbers and ignores nulls).'),
    calculation('rows_totals', 'Row totals', {
        'group_by': {**fields(MAX_GROUP_FIELDS, 0), 'default': []}, 'sum': {**fields(MAX_FIELDS, 0), 'default': []},
        'count_field': {**FIELD, 'default': 'count'}, 'sort': SORT, 'limit': LIMIT}, [],
        'The group_by fields, then each sum field, then count_field.',
        'Group rows by the group_by fields (none: one group of every row) and add each sum field per group; nulls are ignored, '
        'a group with no numbers sums to null and any other value fails. count_field holds each group\'s row count. '
        'Groups keep first-seen order unless sorted (by output columns); limit applies after sorting. No rows give no groups.'),
    calculation('rows_window', 'Nearest window', {
        'field': FIELD, 'center': {'type': 'number'},
        'count': {'type': 'integer', 'minimum': 1, 'maximum': MAX_ROWS, 'default': 20},
        'direction': DIRECTION, 'fields': fields()}, ['field', 'center'],
        'The window\'s rows in field order: all their fields, or the chosen fields. details.below counts rows under center.',
        'Sort the rows whose field is a number and keep the count rows nearest center: one contiguous window, equal distances '
        'taking the lower value first, fewer rows when fewer qualify. Rows without a number in field are skipped. center is '
        'an input a page binds, for example from another result.'),
    calculation('rows_resample', 'Resample bars', {
        'unit': {'enum': list(UNITS)},
        'size': {'type': 'integer', 'minimum': 1, 'maximum': 1440, 'default': 1},
        'timezone': {'type': 'string', 'minLength': 1, 'maxLength': 64, 'default': 'UTC'},
        'session_start': {'type': 'string', 'pattern': CLOCK, 'default': '00:00'},
        'timestamp': {**FIELD, 'default': 'timestamp'}, 'open': {**FIELD, 'default': 'open'},
        'high': {**FIELD, 'default': 'high'}, 'low': {**FIELD, 'default': 'low'}, 'close': {**FIELD, 'default': 'close'},
        'volume': {**FIELD, 'default': 'volume'}, 'instrument': FIELD,
        'count_field': {**FIELD, 'default': 'count'}}, ['unit'],
        'One row per bar with the same field names: instrument (when named), timestamp (the bar\'s start), open, high, '
        'low, close, volume, then count_field (how many rows it merged). Minute and hour bars keep the first row\'s UTC '
        'offset; day, week and month bars are dates.',
        'Merge price bars into size × unit bars, counted in timezone from session_start: minute (size up to 1440) and '
        'hour (up to 24) bars restart at each day\'s session_start, so a bar never spans two sessions (Taipei 60 minutes '
        'from 09:00: 09:00 … 13:00, the last one short); day is one local trading day (size 1); week bars start on Monday '
        '(size up to 52); month bars (size 1, 2, 3, 4, 6 or 12; 3 is a quarter) start in January. Open is the first open, '
        'high the highest, low the lowest, close the last close and volume the sum; nulls are skipped. Timestamps are '
        'ISO 8601 with an offset, a date (day, week and month bars only) or epoch seconds; rows without one are skipped. '
        'Rows are taken in time order, each instrument apart when instrument names its field.', RESAMPLE_MAX_ROWS),
    calculation('rows_studies', 'Indicator studies', {
        'time': {**FIELD, 'default': 'timestamp'}, 'instrument': FIELD,
        'studies': {'type': 'array', 'minItems': 1, 'maxItems': MAX_STUDIES, 'items': STUDY},
        'from': ROWS_TIME}, ['studies'],
        'One row per input row with a time, in time order: instrument (when named), time, then <id>_<column> for every '
        'column of every study in order, null during warm-up and after a missing value. details: input_count, rows '
        '(returned), skipped (rows without a time), instruments and warmup_rows (per study id, the most rows before its '
        'first value in any instrument).',
        'Run up to 16 indicator studies (at most 64 columns) over one dataset\'s rows in one call. Each study names an id '
        '([a-z][a-z0-9_]{0,23}), a calculate variant (not the sentiment ones), its parameters (checked by that variant\'s '
        'schema) and inputs mapping each of its roles to a row field. Every study reads every row, so warm-up is exact; '
        'from (a time) keeps only the rows at or after it. Times are ISO 8601 with a UTC offset, epoch seconds or a date '
        '(that day\'s UTC midnight); rows without one are skipped and a repeated time fails. Each instrument is computed '
        'apart when instrument names its field. Values match calculate exactly: the same engine.', RESAMPLE_MAX_ROWS),
    calculation('rows_volume_curve', 'Volume curve', {
        'timestamp': {**FIELD, 'default': 'timestamp'}, 'volume': {**FIELD, 'default': 'volume'}, 'instrument': FIELD,
        'timezone': {'type': 'string', 'minLength': 1, 'maxLength': 64, 'default': 'UTC'},
        'session_start': {'type': 'string', 'pattern': CLOCK, 'default': '00:00'},
        'bucket_minutes': {'enum': CURVE_BUCKETS, 'default': 5},
        'days': {'type': 'integer', 'minimum': 1, 'maximum': CURVE_MOST_DAYS, 'default': 20},
        'until': ROWS_TIME}, [],
        'One row per bucket that traded, in clock order from session_start: instrument (when named), time (the bucket\'s '
        'start, HH:MM in timezone) and weight (its share of a day\'s volume, the mean over the days used, to 8 places; '
        'each instrument\'s weights add up to 1). details: input_count, skipped (rows without a time or a volume), later '
        '(rows of days that had not ended by until) and curves, one per instrument: days used, first_day and last_day.',
        'The day\'s usual volume curve, as a VWAP order follows it. Intraday bars, each with its own volume (not the '
        'session\'s running total), fall in bucket_minutes buckets counted in timezone from session_start; a trading day '
        'runs from one session_start to the next. The newest days trading days that traded at all are used, and with '
        'until (a time) only those that had ended by then, so a session still trading is left out. Each day\'s buckets '
        'become shares of that day\'s volume, and a bucket\'s weight is the mean of its shares over those days, so a busy '
        'day counts as much as a quiet one. A bucket with no volume on any of them is left out. Times are ISO 8601 with a '
        'UTC offset or epoch seconds; a date has no time of day and fails. Each instrument is worked out apart when '
        'instrument names its field.', RESAMPLE_MAX_ROWS),
    calculation('rows_derive', 'Derive columns', {
        'columns': {'type': 'array', 'minItems': 1, 'maxItems': MAX_DERIVED, 'items': DERIVED},
        'fields': fields(MAX_FIELDS + MAX_DERIVED)}, ['columns'],
        'Every input row with each derived column added (or replaced) in order: all fields, or the chosen fields in that order.',
        'Add up to 16 columns, each one fixed operation on a row\'s numbers: add, subtract, multiply, divide (left op right), '
        'change_percent ((left - right) / right × 100) and ratio_percent (left / right × 100). right names another field, or '
        'value gives a constant. A column is null when an operand is null or not a number, or a divisor is 0. Columns are '
        'made in order, so a later one may use an earlier one. Input order is kept.'),
    calculation('rows_rank', 'Rank rows', {
        'by': {'type': 'array', 'minItems': 1, 'maxItems': MAX_RANK_FIELDS, 'items': RANKED},
        'score_field': {**FIELD, 'default': 'score'}, 'rank_field': {**FIELD, 'default': 'rank'},
        'limit': LIMIT, 'fields': fields(MAX_FIELDS + MAX_RANK_FIELDS + 2)}, ['by'],
        'The rows best first, each with <field>_percentile for every ranked field, score_field and rank_field; or the '
        'chosen fields in that order.',
        'Rank rows on up to 8 numeric fields at once. Each field gives every row that has a number a percentile from 0 to '
        '100 among those rows (ties share the average; one row alone is 100), turned round when prefer is low. score_field '
        'is the weighted mean of the percentiles a row has (a row with none scores null); rank_field counts from 1 for the '
        'best score, equal scores sharing a rank. Sorted by score, nulls last, input order between equals; limit after.'),
    calculation('rows_stats', 'Group statistics', {
        'group_by': {**fields(MAX_GROUP_FIELDS, 0), 'default': []}, 'fields': fields(),
        'stats': {'type': 'array', 'minItems': 1, 'maxItems': len(STATS), 'uniqueItems': True, 'items': {'enum': STATS},
                  'default': ['count', 'median']},
        'focus': record({'field': FIELD, 'value': SCALAR}, ['field', 'value']),
        'sort': SORT, 'limit': LIMIT}, ['fields'],
        'The group_by fields, then <field>_<stat> for each field and stat. With focus, also <field>_focus, '
        '<field>_vs_median_percent and <field>_focus_percentile.',
        'Group rows by the group_by fields (none: one group of every row) and describe each numeric field per group: count, '
        'min, max, mean, median, p25 and p75 (linear between the nearest values); nulls are ignored and a group with no '
        'numbers gives null. focus names one row (the first whose field equals value): only its group is returned, with '
        'its own value, how far it is from the group median in percent of the median, and its percentile in the group '
        '(the share of the group\'s numbers at or below it). Groups keep first-seen order unless sorted; limit after.'),
    calculation('rows_pair_stats', 'Pair statistics', {
        'instrument': {**FIELD, 'default': 'instrument'}, 'time': {**FIELD, 'default': 'time'},
        'value': {**FIELD, 'default': 'value'}, 'since': FIELD,
        'returns': {'enum': ['simple', 'log'], 'default': 'simple'},
        'windows': {'type': 'array', 'minItems': 1, 'maxItems': 8, 'uniqueItems': True,
                    'items': {'type': 'integer', 'minimum': 3, 'maximum': 1000}, 'default': list(PAIR_WINDOWS)},
        'pairs': {'type': 'array', 'minItems': 1, 'maxItems': MAX_PAIRS,
                  'items': {'type': 'array', 'minItems': 2, 'maxItems': 2, 'items': {'type': 'string', 'minLength': 1, 'maxLength': 64}}},
        'calendar': {'type': 'array', 'minItems': 1, 'maxItems': MAX_CALENDAR,
                     'items': {'type': 'string', 'pattern': r'^[0-9]{4}-[0-9]{2}-[0-9]{2}'}},
        'hedge_min_days': {'type': 'integer', 'minimum': 20, 'maximum': 1000, 'default': 60}}, [],
        'One row per pair, the instruments in alphabetical order: instrument_a, instrument_b, as_of (the calendar\'s last '
        'day), status (ready, skipped when every window is short, no_returns), then correlation_<N>, covariance_<N> and '
        'days_<N> for each window, then hedge_days, beta, alpha, spread_z, half_life, adf_pvalue and r_squared. details: '
        'input_count, instruments, pairs, as_of, calendar_days, the count of each status and each window\'s days needed.',
        'Correlation and covariance (sample) of two instruments\' daily returns over each window (default 20, 60, 90 and '
        '252 days), for every pair of the instruments in the rows or the pairs named (at most 5,000; 120 instruments). '
        'Each row is one instrument\'s return (value, simple or log) to a day (time), optionally from a day (since). A day '
        'one instrument has no return for is folded into the next day both have, each side compounded; a return whose since '
        'is not its instrument\'s previous row breaks its chain, and no observation spans a break. A window is the last N '
        'days of calendar (default every day in the rows) and needs two thirds of its days as observations, else it is '
        'null. The hedge is fitted by least squares on log prices built from the folded returns, the first instrument on '
        'the second, over the longest window that counts and has at least hedge_min_days days (default 60): beta, alpha, '
        'the spread\'s last value over its deviation (spread_z), its half-life in days, the ADF p-value and r².',
        RESAMPLE_MAX_ROWS),
]}
LONG_ROW_CALCULATIONS = ('rows_resample', 'rows_studies', 'rows_volume_curve', 'rows_pair_stats')
ROW_CALCULATION_NAMES = list(ROW_CALCULATIONS)


def parameter_schema(name):
    spec = ROW_CALCULATIONS[name]
    return {'type': 'object', 'additionalProperties': False, 'properties': copy.deepcopy(spec['parameters']),
            'required': list(spec['required'])}


def describe(name):
    return {**copy.deepcopy(ROW_CALCULATIONS[name]), 'parameters': parameter_schema(name)}


ENVELOPE = record({
    'calculation_name': {'enum': ROW_CALCULATION_NAMES},
    'mapping': record({'rows': PATH}, ['rows']),
    'parameters': {'type': 'object'},
    # Required, but checked in code: hosts bound pushed data apart from the request around it.
    'data': {'type': ['object', 'array']},
    'data_source': record({'agent_id': ID, 'pulse_name': ID, 'parameters': {'type': 'object', 'maxProperties': 100}},
                          ['agent_id', 'pulse_name']),
}, ['calculation_name', 'mapping', 'parameters'])
REQUEST = {**copy.deepcopy(ENVELOPE), 'oneOf': [{
    'title': spec['title'], 'description': spec['description'],
    'properties': {'calculation_name': {'const': name}, 'parameters': parameter_schema(name)},
    'x-attas-calculation': describe(name)} for name, spec in ROW_CALCULATIONS.items()]}
RESPONSE = record({
    'calculation_name': {'enum': ROW_CALCULATION_NAMES}, 'parameters': {'type': 'object'},
    'result_type': {'const': 'rows'},
    'result': {'type': 'array', 'maxItems': RESAMPLE_MAX_ROWS, 'items': {'type': 'object', 'maxProperties': MAX_COLUMNS}},
    'columns': {'type': 'array', 'maxItems': MAX_COLUMNS, 'items': {'type': 'string'}},
    'shape': {'type': 'array', 'minItems': 2, 'maxItems': 2, 'items': {'type': 'integer', 'minimum': 0}},
    'status': {'enum': ['ready', 'no_data']},
    'details': {'type': 'object'},
    'lineage': record({'agent_id': ID, 'pulse_name': ID, 'delivery': {'const': 'push'}, 'supplied_by': {'type': 'string'},
                       'input_count': {'type': 'integer', 'minimum': 0, 'maximum': RESAMPLE_MAX_ROWS}},
                      ['delivery', 'supplied_by', 'input_count']),
}, ['calculation_name', 'parameters', 'result_type', 'result', 'columns', 'shape', 'status', 'details', 'lineage'])


def kind(value):
    """'n' number, 's' text, 'b' boolean; None for null, non-finite numbers, objects and lists."""
    if isinstance(value, bool):
        return 'b'
    if isinstance(value, (int, float)):
        return 'n' if math.isfinite(value) else None
    if isinstance(value, str):
        return 's'
    return None


def blank(value):
    return value is None or (isinstance(value, float) and not math.isfinite(value))


def same(value, target):
    return kind(value) is not None and kind(value) == kind(target) and value == target


def text(value):
    return repr(value) if isinstance(value, str) else str(value)


SIZES = {'maxLength': 'is longer than {} characters', 'maxItems': 'has more than {} items',
         'minItems': 'needs at least {} items', 'maxProperties': 'has more than {} fields'}


def problem(error):
    """A schema error by its location; size errors without echoing the oversized value."""
    where = '.'.join(map(str, error.absolute_path))
    message = SIZES[error.validator].format(error.validator_value) if error.validator in SIZES else error.message[:240]
    return (where + ': ' if where else '') + message


def check_conditions(conditions):
    """Clear messages for the condition shapes a schema error would describe poorly."""
    if not isinstance(conditions, list):
        return
    for index, condition in enumerate(conditions):
        if not isinstance(condition, dict) or condition.get('op') not in OPERATORS:
            continue
        op, value, where = condition['op'], condition.get('value'), 'condition ' + str(index) + ': '
        if op in ('is_null', 'not_null'):
            if 'value' in condition:
                raise ValueError(where + op + ' takes no value.')
        elif 'value' not in condition:
            raise ValueError(where + op + ' needs a value.')
        elif op == 'in':
            if not isinstance(value, list) or not 1 <= len(value) <= MAX_LIST:
                raise ValueError(where + 'in needs a list of 1 to ' + str(MAX_LIST) + ' values.')
            if any(kind(item) is None for item in value):
                raise ValueError(where + 'in lists plain finite numbers, text or booleans.')
        elif isinstance(value, list):
            raise ValueError(where + op + ' compares with one value; use in for a list.')
        elif op in ORDERING and kind(value) not in ('n', 's'):
            raise ValueError(where + op + ' compares with a finite number or text.')
        elif kind(value) is None:
            raise ValueError(where + op + ' compares with a finite number, text or boolean.')


def resolve_parameters(name, parameters):
    if name not in ROW_CALCULATIONS:
        raise ValueError('Unknown row calculation: ' + text(name))
    if not isinstance(parameters, dict):
        raise ValueError('Invalid ' + name + ' parameters: send an object.')
    try:
        if name == 'rows_filter':
            check_conditions(parameters.get('conditions'))
    except ValueError as exc:
        raise ValueError('Invalid ' + name + ' parameters: ' + str(exc)) from None
    schema = parameter_schema(name)
    error = next(Draft202012Validator(schema).iter_errors(parameters), None)
    if error:
        raise ValueError('Invalid ' + name + ' parameters: ' + problem(error))
    result = copy.deepcopy(parameters)
    for key, spec in schema['properties'].items():
        if 'default' in spec:
            result.setdefault(key, copy.deepcopy(spec['default']))
    for rule in result.get('sort', []):
        rule.setdefault('direction', 'asc')
    for rule in result.get('by', []):
        rule.setdefault('prefer', 'high')
        rule.setdefault('weight', 1)
    if name == 'rows_window' and kind(result['center']) != 'n':
        raise ValueError('Invalid rows_window parameters: center must be a finite number.')
    if name == 'rows_resample':
        unit, size = result['unit'], result['size']
        if size > UNITS[unit] or (unit == 'month' and size not in MONTH_SIZES):
            allowed = ', '.join(map(str, MONTH_SIZES)) if unit == 'month' else 'up to ' + str(UNITS[unit])
            raise ValueError('Invalid rows_resample parameters: ' + unit + ' bars take size ' + allowed + '.')
        try:
            ZoneInfo(result['timezone'])
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError('Invalid rows_resample parameters: timezone must be an IANA timezone.') from None
        named = [result[f] for f in ('timestamp', 'open', 'high', 'low', 'close', 'volume', 'count_field')] + \
            ([result['instrument']] if 'instrument' in result else [])
        if len(set(named)) != len(named):
            raise ValueError('Invalid rows_resample parameters: each field needs a name of its own.')
    if name == 'rows_studies':
        result['studies'] = checked_studies(result)
    if name == 'rows_volume_curve':
        try:
            ZoneInfo(result['timezone'])
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError('Invalid rows_volume_curve parameters: timezone must be an IANA timezone.') from None
        named = [result['timestamp'], result['volume']] + ([result['instrument']] if 'instrument' in result else [])
        if len(set(named)) != len(named) or set(named[2:]) & {'time', 'weight'}:
            raise ValueError('Invalid rows_volume_curve parameters: each field needs a name of its own, and the '
                             'instrument field is not time or weight.')
        if 'until' in result:
            from .pushed import row_time
            try:
                row_time(result['until'])
            except (ValueError, TypeError, OverflowError):
                raise ValueError('Invalid rows_volume_curve parameters: until is ' + text(result['until']) + '; send '
                                 'ISO 8601 with a UTC offset, a date or epoch seconds.') from None
    return result


def checked_studies(p):
    """Each study with its parameters resolved by its own calculate variant; ValueError names what is wrong."""
    def fail(message):
        raise ValueError('Invalid rows_studies parameters: ' + message)
    if 'from' in p:
        from .pushed import row_time
        try:
            row_time(p['from'])
        except (ValueError, TypeError, OverflowError):
            fail('from is ' + text(p['from']) + '; send ISO 8601 with a UTC offset, a date or epoch seconds.')
    if p.get('instrument') == p['time']:
        fail('time and instrument need fields of their own.')
    studies, ids, columns = [], set(), 0
    for study in p['studies']:
        if study['id'] in ids:
            fail('study id ' + study['id'] + ' is used twice.')
        ids.add(study['id'])
        # rows_studies returns every output column of each study, so a component (one column of several) is left out:
        # the engine would keep only that column. A study saved with one still calculates.
        given = {key: value for key, value in (study.get('parameters') or {}).items() if key != 'component'}
        try:
            parameters = study_parameters(study['calculation'], given)
        except ValueError as exc:
            fail('study ' + study['id'] + ': ' + str(exc))
        if study['calculation'] == 'vwap' and parameters.get('mode') == 'session':
            fail('study ' + study['id'] + ': session VWAP needs session labels, which rows_studies does not take; '
                 'use mode rolling.')
        columns += len(CALCULATIONS[study['calculation']]['columns'])
        studies.append({**study, 'parameters': parameters})
    if columns > MAX_STUDY_COLUMNS:
        fail('the studies give ' + str(columns) + ' columns; at most ' + str(MAX_STUDY_COLUMNS) + '.')
    return studies


def checked_rows(rows, limit=MAX_ROWS):
    if not isinstance(rows, list):
        raise ValueError('Map an array of row objects with mapping.rows ("" for a root array).')
    if len(rows) > limit:
        raise ValueError('Push at most ' + str(limit) + ' rows; filter or narrow the data first.')
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError('Row ' + str(index) + ' is not an object.')
        if len(row) > MAX_ROW_FIELDS:
            raise ValueError('Row ' + str(index) + ' has more than ' + str(MAX_ROW_FIELDS) + ' fields.')
    return rows


RANK = {'n': 0, 's': 1, 'b': 2}


def ordered(rows, sort):
    """Stable sort by each rule, most significant first; nulls, objects and lists stay last either way."""
    rows = list(rows)
    for rule in reversed(sort):
        field, descending = rule['field'], rule.get('direction') == 'desc'
        present = [row for row in rows if kind(row.get(field)) is not None]
        absent = [row for row in rows if kind(row.get(field)) is None]
        present.sort(key=lambda row: (RANK[kind(row[field])], row[field]), reverse=descending)
        rows = present + absent
    return rows


def columns_of(rows):
    seen = {}
    for row in rows:
        for key in row:
            seen.setdefault(key, None)
        if len(seen) > MAX_COLUMNS:
            raise ValueError('The rows carry more than ' + str(MAX_COLUMNS) + ' distinct fields; choose output fields.')
    return list(seen)


def project(rows, chosen):
    if chosen is None:
        return [dict(row) for row in rows], columns_of(rows)
    return [{field: row.get(field) for field in chosen} for row in rows], list(chosen)


def added(numbers, field):
    if not numbers:
        return None
    if all(isinstance(number, int) for number in numbers):
        return sum(numbers)
    try:
        total = math.fsum(numbers)
    except OverflowError:
        total = math.inf
    if not math.isfinite(total):
        raise ValueError('The sum of ' + field + ' is out of the numeric range.')
    return total


def number_of(row, field, index, purpose):
    value = row.get(field)
    if blank(value):
        return None
    if kind(value) != 'n':
        raise ValueError('Row ' + str(index) + ': ' + field + ' is ' + text(value) + ', not a number; ' + purpose + ' add numbers only.')
    return value


def matches(row, condition):
    op, value = condition['op'], row.get(condition['field'])
    if op == 'is_null':
        return blank(value)
    if op == 'not_null':
        return not blank(value)
    target = condition['value']
    if op == 'eq':
        return same(value, target)
    if op == 'ne':
        return kind(value) is not None and not same(value, target)
    if op == 'in':
        return any(same(value, item) for item in target)
    return kind(value) in ('n', 's') and kind(value) == kind(target) and ORDERING[op](value, target)


def rows_filter(rows, p):
    kept = [row for row in rows if all(matches(row, condition) for condition in p['conditions'])]
    matched = len(kept)
    kept = ordered(kept, p['sort'])[:p.get('limit', MAX_ROWS)]
    result, columns = project(kept, p.get('fields'))
    return result, columns, {'input_count': len(rows), 'matched': matched}


def prefix_of(value):
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value)


def rows_pivot(rows, p):
    key, category, values, duplicates = p['key'], p['category'], p['values'], p['duplicates']
    categories = p.get('categories')
    if categories is None:
        found = {}
        for row in rows:
            value = row.get(category)
            if kind(value) in ('n', 's'):
                found.setdefault((kind(value), value), value)
                if len(found) > MAX_CATEGORIES:
                    raise ValueError('The ' + category + ' field has more than ' + str(MAX_CATEGORIES) + ' values; list the categories to keep.')
        categories = [row[category] for row in ordered([{category: value} for value in found.values()], [{'field': category}])]
    prefixes = [prefix_of(value) for value in categories]
    generated = [[prefix + '_' + field for field in values] for prefix in prefixes]
    names = [column for group in generated for column in group]
    if len(names) + 1 > MAX_COLUMNS:
        raise ValueError('A pivot makes at most ' + str(MAX_COLUMNS - 1) + ' value columns; choose fewer categories or values.')
    bad = next((name for name in names if not COLUMN.fullmatch(name)), None)
    if bad:
        raise ValueError('Column ' + text(bad) + ' is not a plain name; list categories with plain names.')
    if len(set(names)) != len(names) or key in names:
        raise ValueError('Pivot columns repeat; choose categories, values and key that name distinct columns.')
    position = {(kind(value), value): index for index, value in enumerate(categories)}
    keyed, skipped, combined = {}, 0, 0
    for index, row in enumerate(rows):
        value, side = row.get(key), row.get(category)
        slot = position.get((kind(side), side)) if kind(side) in ('n', 's') else None
        if kind(value) not in ('n', 's') or slot is None:
            skipped += 1
            continue
        entry = keyed.setdefault((kind(value), value), {'key': value, 'cells': {}, 'seen': set()})
        if slot in entry['seen']:
            if duplicates == 'error':
                raise ValueError('Rows repeat ' + category + ' ' + text(side) + ' at ' + key + ' ' + text(value) + ' (row ' + str(index)
                                 + '); filter them first, or choose duplicates first, last or sum.')
            combined += 1
            if duplicates == 'first':
                continue
        entry['seen'].add(slot)
        for field, column in zip(values, generated[slot]):
            if duplicates == 'sum':
                number = number_of(row, field, index, 'pivot sums')
                cell = entry['cells'].setdefault(column, [])
                if number is not None:
                    cell.append(number)
            else:
                entry['cells'][column] = None if blank(row.get(field)) else row.get(field)
    split = {'first': 0, 'middle': len(generated) // 2, 'last': len(generated)}[p['key_position']]
    columns = [c for group in generated[:split] for c in group] + [key] + [c for group in generated[split:] for c in group]
    result = []
    for entry in keyed.values():
        cells = {column: added(cell, column) for column, cell in entry['cells'].items()} if duplicates == 'sum' else entry['cells']
        result.append({column: entry['key'] if column == key else cells.get(column) for column in columns})
    result = ordered(result, [{'field': key, 'direction': p['direction']}])
    return result, columns, {'input_count': len(rows), 'categories': list(categories), 'skipped': skipped, 'combined': combined}


def rows_totals(rows, p):
    group_by, sums, count_field = p['group_by'], p['sum'], p['count_field']
    if set(group_by) & set(sums):
        raise ValueError('A field cannot be both grouped and summed: ' + ', '.join(sorted(set(group_by) & set(sums))) + '.')
    columns = [*group_by, *sums, count_field]
    if count_field in (*group_by, *sums):
        raise ValueError('count_field ' + text(count_field) + ' repeats a grouped or summed field; choose another name.')
    unknown = [rule['field'] for rule in p['sort'] if rule['field'] not in columns]
    if unknown:
        raise ValueError('Sort totals by their output columns (' + ', '.join(columns) + '), not ' + ', '.join(unknown) + '.')
    groups = {}
    for index, row in enumerate(rows):
        identity = []
        for field in group_by:
            value = row.get(field)
            if not blank(value) and kind(value) is None:
                raise ValueError('Row ' + str(index) + ': ' + field + ' holds an object or list; group by plain values.')
            identity.append((None, None) if blank(value) else (kind(value), value))
        group = groups.get(tuple(identity))
        if group is None:
            group = groups[tuple(identity)] = {'row': {field: None if blank(row.get(field)) else row.get(field) for field in group_by},
                                               'numbers': {field: [] for field in sums}, 'count': 0}
        group['count'] += 1
        for field in sums:
            number = number_of(row, field, index, 'totals')
            if number is not None:
                group['numbers'][field].append(number)
    result = [{**group['row'], **{field: added(group['numbers'][field], field) for field in sums}, count_field: group['count']}
              for group in groups.values()]
    result = ordered(result, p['sort'])[:p.get('limit', MAX_ROWS)]
    return result, columns, {'input_count': len(rows), 'groups': len(groups)}


def rows_window(rows, p):
    field, center, count = p['field'], p['center'], p['count']
    eligible = sorted(((row[field], index, row) for index, row in enumerate(rows) if kind(row.get(field)) == 'n'),
                      key=lambda item: (item[0], item[1]))
    values = [item[0] for item in eligible]
    low = bisect.bisect_left(values, center) - 1
    high = low + 1
    while high - low - 1 < min(count, len(values)):
        if low < 0:
            high += 1
        elif high >= len(values) or center - values[low] <= values[high] - center:
            low -= 1
        else:
            high += 1
    chosen = eligible[low + 1:high]
    if p['direction'] == 'desc':
        chosen = sorted(chosen, key=lambda item: item[0], reverse=True)
    below = sum(1 for item in chosen if item[0] < center)
    result, columns = project([item[2] for item in chosen], p.get('fields'))
    return result, columns, {'input_count': len(rows), 'eligible': len(eligible), 'skipped': len(rows) - len(eligible),
                             'below': below, 'above': len(chosen) - below}


def instant(value, zone):
    """(aware datetime or None, trading date or None) for one row's timestamp; (None, None) when it has none."""
    if isinstance(value, bool) or blank(value):
        return None, None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, timezone.utc), None
    if not isinstance(value, str):
        raise ValueError('A timestamp is ' + text(value) + '; send ISO 8601 text, a date or epoch seconds.')
    if len(value) == 10:
        try:
            return None, date.fromisoformat(value)
        except ValueError:
            raise ValueError('A timestamp is ' + text(value) + ', not a date.') from None
    try:
        moment = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        raise ValueError('A timestamp is ' + text(value) + ', not ISO 8601.') from None
    if moment.tzinfo is None:
        raise ValueError('A timestamp ' + text(value) + ' has no UTC offset; add one so bars fall in the right session.')
    return moment, None


EPOCH_MONDAY = date(1970, 1, 5)


def bar_of(moment, day, p, zone, opening):
    """(sort key, bar start text) for one row: its bar in the caller's timezone and session."""
    unit, size = p['unit'], p['size']
    if moment is not None:
        wall = moment.astimezone(zone).replace(tzinfo=None) - opening
        day = wall.date()
    elif unit in ('minute', 'hour'):
        raise ValueError(unit.capitalize() + ' bars need timestamps with a time; a date row has none.')
    if unit in ('minute', 'hour'):
        length = size * (60 if unit == 'hour' else 1)
        index = int((wall - datetime.combine(day, time())).total_seconds() // (length * 60))
        start = datetime.combine(day, time()) + opening + timedelta(minutes=index * length)
        start = start.replace(tzinfo=zone).astimezone(timezone.utc)
        return start.timestamp(), start.astimezone(moment.tzinfo).isoformat()
    if unit == 'day':
        start = day
    elif unit == 'week':
        weeks = (day - EPOCH_MONDAY).days // 7 // size * size
        start = EPOCH_MONDAY + timedelta(weeks=weeks)
    else:
        months = (day.year * 12 + day.month - 1) // size * size
        start = date(months // 12, months % 12 + 1, 1)
    return start.toordinal(), start.isoformat()


def rows_resample(rows, p):
    zone = ZoneInfo(p['timezone'])
    hours, minutes = map(int, p['session_start'].split(':'))
    opening = timedelta(hours=hours, minutes=minutes)
    group = p.get('instrument')
    prices = [(p[f], f) for f in ('open', 'high', 'low', 'close')]
    timed, skipped = [], 0
    for index, row in enumerate(rows):
        moment, day = instant(row.get(p['timestamp']), zone)
        if moment is None and day is None:
            skipped += 1
            continue
        who = row.get(group) if group else None
        if group and not blank(who) and kind(who) is None:
            raise ValueError('Row ' + str(index) + ': ' + group + ' holds an object or list; name the instrument field.')
        order = moment.timestamp() if moment is not None else datetime.combine(day, time(), zone).timestamp()
        timed.append((None if blank(who) else (kind(who), who), order, index, row, moment, day))
    instruments = {}
    for entry in timed:
        instruments.setdefault(entry[0], []).append(entry)
    for part in instruments.values():
        part.sort(key=lambda entry: (entry[1], entry[2]))
    bars, result = {}, []
    for who, _, index, row, moment, day in timed:
        key, start = bar_of(moment, day, p, zone, opening)
        bar = bars.get((who, key))
        if bar is None:
            bar = bars[(who, key)] = {**({group: who[1] if who else None} if group else {}), p['timestamp']: start,
                                      p['open']: None, p['high']: None, p['low']: None, p['close']: None,
                                      p['volume']: [], p['count_field']: 0}
            result.append(bar)
        values = {name: number_of(row, name, index, 'bars') for name, _ in prices}
        if bar[p['open']] is None:
            bar[p['open']] = values[p['open']]
        if values[p['high']] is not None:
            bar[p['high']] = values[p['high']] if bar[p['high']] is None else max(bar[p['high']], values[p['high']])
        if values[p['low']] is not None:
            bar[p['low']] = values[p['low']] if bar[p['low']] is None else min(bar[p['low']], values[p['low']])
        if values[p['close']] is not None:
            bar[p['close']] = values[p['close']]
        volume = number_of(row, p['volume'], index, 'bars')
        if volume is not None:
            bar[p['volume']].append(volume)
        bar[p['count_field']] += 1
    for bar in result:
        bar[p['volume']] = added(bar[p['volume']], p['volume'])
    columns = ([group] if group else []) + [p['timestamp'], p['open'], p['high'], p['low'], p['close'], p['volume'],
                                            p['count_field']]
    return result, columns, {'input_count': len(rows), 'bars': len(result), 'skipped': skipped,
                             'instruments': len(instruments)}


def rows_studies(rows, p):
    from .engine import series
    from .pushed import numeric, row_time
    field, group = p['time'], p.get('instrument')
    start = row_time(p['from']) if 'from' in p else None
    timed, skipped = [], 0
    for index, row in enumerate(rows):
        value = row.get(field)
        if isinstance(value, bool) or blank(value):
            skipped += 1
            continue
        try:
            order = row_time(value)
            stamp = datetime.fromtimestamp(order, timezone.utc).isoformat()
        except (ValueError, TypeError, OverflowError, OSError):
            raise ValueError('Row ' + str(index) + ': the time ' + text(value) + ' is not ISO 8601 with a UTC offset, '
                             'a date or epoch seconds.') from None
        who = row.get(group) if group else None
        if group and not blank(who) and kind(who) is None:
            raise ValueError('Row ' + str(index) + ': ' + group + ' holds an object or list; name the instrument field.')
        timed.append((None if blank(who) else (kind(who), who), order, index, row, stamp))
    instruments = {}
    for entry in timed:
        instruments.setdefault(entry[0], []).append(entry)
    for part in instruments.values():
        part.sort(key=lambda entry: (entry[1], entry[2]))
    names = [(study, column, study['id'] + '_' + column) for study in p['studies']
             for column in CALCULATIONS[study['calculation']]['columns']]
    columns = ([group] if group else []) + [field] + [name for _, _, name in names]
    if len(set(columns)) != len(columns):
        raise ValueError('Invalid rows_studies parameters: a study column has the name of the time or instrument field.')
    returned = sum(1 for entry in timed if start is None or entry[1] >= start)
    if returned * len(columns) > MAX_STUDY_CELLS:
        raise ValueError('The answer would hold ' + str(returned * len(columns)) + ' values; at most ' + str(MAX_STUDY_CELLS)
                         + '. Send from, fewer rows or fewer studies.')
    result, warmup = [], {study['id']: None for study in p['studies']}
    for who, part in instruments.items():
        for before, after in zip(part, part[1:]):
            if after[1] <= before[1]:
                raise ValueError('Row ' + str(after[2]) + ' repeats the time ' + text(after[3].get(field))
                                 + (' of ' + text(who[1]) if who else '') + '; send one row per time.')
        stamps = [entry[4] for entry in part]
        outputs = {}
        for study in p['studies']:
            inputs = {}
            for role, source in study['inputs'].items():
                values = []
                for _, _, index, row, _ in part:
                    try:
                        values.append(numeric(row.get(source)))
                    except ValueError:
                        raise ValueError('Row ' + str(index) + ': ' + source + ' is ' + text(row.get(source))
                                         + '; study inputs must be numbers or null.') from None
                inputs[role] = values
            try:
                found = series(study['calculation'], inputs, study['parameters'], timestamps=stamps)
            except ValueError as exc:
                raise ValueError('Study ' + study['id'] + ': ' + str(exc)) from None
            for column in CALCULATIONS[study['calculation']]['columns']:
                outputs[study['id'] + '_' + column] = [float(v) if math.isfinite(v) else None
                                                       for v in found[column].tolist()]
            first = next((i for i in range(len(part)) if any(
                outputs[study['id'] + '_' + c][i] is not None for c in CALCULATIONS[study['calculation']]['columns'])), None)
            if first is not None and (warmup[study['id']] is None or first > warmup[study['id']]):
                warmup[study['id']] = first
        for position, (_, order, _, row, _) in enumerate(part):
            if start is not None and order < start:
                continue
            result.append({**({group: who[1] if who else None} if group else {}), field: row[field],
                           **{name: outputs[name][position] for _, _, name in names}})
    return result, columns, {'input_count': len(rows), 'rows': len(result), 'skipped': skipped,
                             'instruments': len(instruments), 'warmup_rows': warmup}


def operand(row, field):
    value = row.get(field)
    return value if kind(value) == 'n' else None


def derived(op, left, right):
    if left is None or right is None:
        return None
    try:
        if op == 'add':
            value = left + right
        elif op == 'subtract':
            value = left - right
        elif op == 'multiply':
            value = left * right
        elif right == 0:
            return None
        elif op == 'divide':
            value = left / right
        elif op == 'change_percent':
            value = (left - right) / right * 100
        else:
            value = left / right * 100
    except OverflowError:
        return None
    return value if kind(value) == 'n' else None


def rows_derive(rows, p):
    names = [column['name'] for column in p['columns']]
    if len(set(names)) != len(names):
        raise ValueError('Each derived column needs a name of its own.')
    result, made = [], dict.fromkeys(names, 0)
    for row in rows:
        row = dict(row)
        for column in p['columns']:
            right = column['value'] if 'value' in column else operand(row, column['right'])
            row[column['name']] = derived(column['op'], operand(row, column['left']), right)
            made[column['name']] += row[column['name']] is not None
        result.append(row)
    result, columns = project(result, p.get('fields'))
    return result, columns, {'input_count': len(rows), 'values': made}


def percentiles(rows, field):
    """Each row's percentile (0 to 100) among the rows with a number in field; ties share the average; None without one."""
    present = sorted((row[field], index) for index, row in enumerate(rows) if kind(row.get(field)) == 'n')
    found, start = {}, 0
    while start < len(present):
        end = start
        while end + 1 < len(present) and present[end + 1][0] == present[start][0]:
            end += 1
        share = 100.0 if len(present) == 1 else (start + end) / 2 / (len(present) - 1) * 100
        for _, index in present[start:end + 1]:
            found[index] = share
        start = end + 1
    return found


def rows_rank(rows, p):
    score_field, rank_field = p['score_field'], p['rank_field']
    ranked = [rule['field'] for rule in p['by']]
    named = [field + '_percentile' for field in ranked]
    if len(set(ranked)) != len(ranked):
        raise ValueError('Rank by each field once.')
    if len({*named, score_field, rank_field}) != len(named) + 2:
        raise ValueError('score_field and rank_field need names of their own.')
    shares = [percentiles(rows, rule['field']) for rule in p['by']]
    scored = []
    for index, row in enumerate(rows):
        row, total, weight = dict(row), 0.0, 0.0
        for rule, share, column in zip(p['by'], shares, named):
            value = share.get(index)
            if value is not None and rule['prefer'] == 'low':
                value = 100.0 - value
            row[column] = None if value is None else round(value, 4)
            if value is not None:
                total, weight = total + value * rule['weight'], weight + rule['weight']
        row[score_field] = round(total / weight, 4) if weight else None
        scored.append(row)
    scored = ordered(scored, [{'field': score_field, 'direction': 'desc'}])
    previous, place = None, 0
    for position, row in enumerate(scored, 1):
        if row[score_field] is None:
            row[rank_field] = None
            continue
        if row[score_field] != previous:
            previous, place = row[score_field], position
        row[rank_field] = place
    rated = sum(1 for row in scored if row[score_field] is not None)
    result, columns = project(scored[:p.get('limit', MAX_ROWS)], p.get('fields'))
    return result, columns, {'input_count': len(rows), 'scored': rated,
                             'counted': {rule['field']: len(share) for rule, share in zip(p['by'], shares)}}


def quantile(values, share):
    position = share * (len(values) - 1)
    low = math.floor(position)
    high = min(low + 1, len(values) - 1)
    return values[low] + (values[high] - values[low]) * (position - low)


def described(numbers, stat, field):
    if stat == 'count':
        return len(numbers)
    if not numbers:
        return None
    if stat == 'min':
        return numbers[0]
    if stat == 'max':
        return numbers[-1]
    if stat == 'mean':
        total = added(numbers, field)
        return total / len(numbers)
    return quantile(numbers, {'median': 0.5, 'p25': 0.25, 'p75': 0.75}[stat])


def rows_stats(rows, p):
    group_by, chosen, stats, focus = p['group_by'], p['fields'], p['stats'], p.get('focus')
    if set(group_by) & set(chosen):
        raise ValueError('A field cannot be both grouped and described: ' + ', '.join(sorted(set(group_by) & set(chosen))) + '.')
    columns = [*group_by, *(field + '_' + stat for field in chosen for stat in stats)]
    if focus:
        columns += [field + suffix for field in chosen for suffix in ('_focus', '_vs_median_percent', '_focus_percentile')]
    if len(columns) > MAX_COLUMNS:
        raise ValueError('The statistics make more than ' + str(MAX_COLUMNS) + ' columns; choose fewer fields or stats.')
    if len(set(columns)) != len(columns):
        raise ValueError('Statistic columns repeat; choose fields whose <field>_<stat> names differ from the grouped fields.')
    unknown = [rule['field'] for rule in p['sort'] if rule['field'] not in columns]
    if unknown:
        raise ValueError('Sort statistics by their output columns, not ' + ', '.join(unknown) + '.')

    def identity(row, index):
        found = []
        for field in group_by:
            value = row.get(field)
            if not blank(value) and kind(value) is None:
                raise ValueError('Row ' + str(index) + ': ' + field + ' holds an object or list; group by plain values.')
            found.append((None, None) if blank(value) else (kind(value), value))
        return tuple(found)

    target = None
    if focus:
        target = next((index for index, row in enumerate(rows) if same(row.get(focus['field']), focus['value'])), None)
        if target is None:
            return [], columns, {'input_count': len(rows), 'groups': 0, 'focus_found': False}
    wanted = identity(rows[target], target) if target is not None else None
    groups = {}
    for index, row in enumerate(rows):
        key = identity(row, index)
        if wanted is not None and key != wanted:
            continue
        group = groups.get(key)
        if group is None:
            group = groups[key] = {'row': {field: None if blank(row.get(field)) else row.get(field) for field in group_by},
                                   'numbers': {field: [] for field in chosen}}
        for field in chosen:
            number = number_of(row, field, index, 'statistics')
            if number is not None:
                group['numbers'][field].append(number)
    result = []
    for group in groups.values():
        out = dict(group['row'])
        for field in chosen:
            numbers = sorted(group['numbers'][field])
            for stat in stats:
                out[field + '_' + stat] = described(numbers, stat, field)
            if target is not None:
                mine = operand(rows[target], field)
                middle = quantile(numbers, 0.5) if numbers else None
                out[field + '_focus'] = mine
                out[field + '_vs_median_percent'] = (None if mine is None or not middle else
                                                     round((mine - middle) / abs(middle) * 100, 4))
                out[field + '_focus_percentile'] = (None if mine is None or not numbers else
                                                    round(bisect.bisect_right(numbers, mine) / len(numbers) * 100, 4))
        result.append(out)
    result = ordered(result, p['sort'])[:p.get('limit', MAX_ROWS)]
    details = {'input_count': len(rows), 'groups': len(groups)}
    if focus:
        details['focus_found'] = True
    return result, columns, details


def rows_volume_curve(rows, p):
    from .pushed import row_time
    zone = ZoneInfo(p['timezone'])
    hours, minutes = map(int, p['session_start'].split(':'))
    opening, size, group = timedelta(hours=hours, minutes=minutes), p['bucket_minutes'], p.get('instrument')
    until = row_time(p['until']) if 'until' in p else None
    days, skipped, later = {}, 0, 0
    for index, row in enumerate(rows):
        moment, day = instant(row.get(p['timestamp']), zone)
        volume = number_of(row, p['volume'], index, 'volume curves')
        if moment is None and day is None or volume is None:
            skipped += 1
            continue
        if moment is None:
            raise ValueError('Row ' + str(index) + ': ' + text(row.get(p['timestamp'])) + ' is a date; a volume curve '
                             'needs intraday bars, each with its time of day.')
        if volume < 0:
            raise ValueError('Row ' + str(index) + ': ' + p['volume'] + ' is below 0.')
        who = row.get(group) if group else None
        if group and not blank(who) and kind(who) is None:
            raise ValueError('Row ' + str(index) + ': ' + group + ' holds an object or list; name the instrument field.')
        wall = moment.astimezone(zone).replace(tzinfo=None) - opening
        trading = wall.date()
        if until is not None:
            ends = (datetime.combine(trading + timedelta(days=1), time()) + opening).replace(tzinfo=zone)
            if ends.timestamp() > until:
                later += 1
                continue
        bucket = (wall.hour * 60 + wall.minute) // size
        buckets = days.setdefault(None if blank(who) else (kind(who), who), {}).setdefault(trading, {})
        buckets[bucket] = buckets.get(bucket, 0) + volume
    start = hours * 60 + minutes
    result, curves = [], []
    for who, by_day in days.items():
        used = sorted(day for day, buckets in by_day.items() if sum(buckets.values()) > 0)[-p['days']:]
        if not used:
            continue
        shares = {}
        for day in used:
            total = math.fsum(by_day[day].values())
            for bucket, volume in by_day[day].items():
                shares.setdefault(bucket, []).append(volume / total)
        for bucket in sorted(shares):
            weight = round(math.fsum(shares[bucket]) / len(used), 8)
            if weight > 0:
                clock = (start + bucket * size) % 1440
                result.append({**({group: who[1] if who else None} if group else {}),
                               'time': f'{clock // 60:02d}:{clock % 60:02d}', 'weight': weight})
        curves.append({**({'instrument': who[1] if who else None} if group else {}), 'days': len(used),
                       'first_day': used[0].isoformat(), 'last_day': used[-1].isoformat()})
    columns = ([group] if group else []) + ['time', 'weight']
    return result, columns, {'input_count': len(rows), 'skipped': skipped, 'later': later, 'curves': curves}


RUNNERS = {'rows_filter': rows_filter, 'rows_pivot': rows_pivot, 'rows_totals': rows_totals, 'rows_window': rows_window,
           'rows_resample': rows_resample, 'rows_studies': rows_studies,
           'rows_derive': rows_derive, 'rows_rank': rows_rank, 'rows_stats': rows_stats,
           'rows_volume_curve': rows_volume_curve, 'rows_pair_stats': rows_pair_stats}


def calculate(name, rows, parameters):
    """(result rows, columns, details, resolved parameters) for rows already extracted from the pushed data."""
    parameters = resolve_parameters(name, parameters)
    limit = RESAMPLE_MAX_ROWS if name in LONG_ROW_CALCULATIONS else MAX_ROWS
    result, columns, details = RUNNERS[name](checked_rows(rows, limit), parameters)
    return result, columns, details, parameters


def compute(request, *, supplied_by='caller'):
    """One calculate_rows call over the rows pushed in `data`; the Calculator never fetches them."""
    if not isinstance(request, dict):
        raise ValueError('Send a ' + PULSE + ' request object.')
    error = next(Draft202012Validator(ENVELOPE).iter_errors(request), None)
    if error:
        raise ValueError('Invalid ' + PULSE + ' request: ' + problem(error))
    if 'data' not in request:
        raise ValueError('Push the rows in data; the Calculator never fetches them.')
    from .pushed import mapped
    name = request['calculation_name']
    rows = mapped(request['data'], request['mapping']['rows'])
    result, columns, details, parameters = calculate(name, rows, request['parameters'])
    source = request.get('data_source') or {}
    lineage = {**({'agent_id': source['agent_id'], 'pulse_name': source['pulse_name']} if source else {}),
               'delivery': 'push', 'supplied_by': str(supplied_by), 'input_count': len(rows)}
    return {'calculation_name': name, 'parameters': parameters, 'result_type': 'rows', 'result': result, 'columns': columns,
            'shape': [len(result), len(columns)], 'status': 'ready' if result else 'no_data', 'details': details,
            'lineage': lineage}

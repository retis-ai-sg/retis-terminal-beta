"""A Terminal tab's own look: its custom theme colors, its session name, where each Phema's window opens and its layout."""
import re

from fastapi import HTTPException

COLOR = re.compile(r'#[0-9a-fA-F]{6}')
COLORS = ('accent', 'background', 'surface', 'text')


def validate_custom_theme(value):
    if (not isinstance(value, dict) or set(value) != {'base', *COLORS} or value['base'] not in ('dark', 'light')
            or not all(isinstance(value[key], str) and COLOR.fullmatch(value[key]) for key in COLORS)):
        raise HTTPException(422, 'Choose a dark or light base and four #rrggbb colors.')


def session_name(value):
    """The name shown in this tab's title bar and browser tab; empty clears it."""
    if not isinstance(value, str):
        raise HTTPException(422, 'Enter a session name.')
    value = value.strip()
    if len(value) > 60 or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise HTTPException(422, 'Use up to 60 characters for the session name.')
    return value


PHEMA_WINDOWS = 100
CANVAS = ('x', 'y', 'width', 'height', 'maximized')
PLACE = ('phema', *CANVAS, 'own', 'at')
OWN = ('screen', 'x', 'y', 'width', 'height')
SCREEN = ('label', 'left', 'top', 'width', 'height', 'primary')
PIXELS = 100_000


def _number(item, low, high=PIXELS):
    return type(item) in (int, float) and low <= item <= high


def _own_place(own):
    """A Phema's own window (Separate windows): its screen, and its place relative to that screen's usable area."""
    if not isinstance(own, dict) or set(own) != set(OWN):
        return False
    screen = own['screen']
    return (_number(own['x'], -PIXELS) and _number(own['y'], -PIXELS)
            and _number(own['width'], 1) and _number(own['height'], 1)
            and isinstance(screen, dict) and set(screen) == set(SCREEN)
            and isinstance(screen['label'], str) and len(screen['label']) <= 120
            and _number(screen['left'], -PIXELS) and _number(screen['top'], -PIXELS)
            and _number(screen['width'], 1) and _number(screen['height'], 1)
            and isinstance(screen['primary'], bool))


def _place(row):
    if not isinstance(row, dict) or not {'phema', 'at'} <= set(row) <= set(PLACE):
        return False
    canvas = [key for key in CANVAS if key in row]
    if canvas and len(canvas) != len(CANVAS) or not canvas and 'own' not in row:
        return False
    return (isinstance(row['phema'], str) and 1 <= len(row['phema']) <= 200
            and type(row['at']) is int and 0 < row['at'] < 10 ** 14
            and (not canvas or (_number(row['x'], 0) and _number(row['y'], 0)
                                and _number(row['width'], 1) and _number(row['height'], 1)
                                and isinstance(row['maximized'], bool)))
            and ('own' not in row or _own_place(row['own'])))


def phema_windows(value):
    """Where this window last showed each Phema's window: one row per Phema (its id), newest 100. A row has the frame on
    the one-window canvas in CSS pixels and whether it was maximized there, its own window's screen and place in
    Separate windows (`own`), or both. The Terminal keeps them as they come; it knows nothing of the Phemas."""
    if (not isinstance(value, list) or len(value) > PHEMA_WINDOWS or not all(_place(row) for row in value)
            or len({row['phema'] for row in value}) != len(value)):
        raise HTTPException(422, 'Keep each Phema window\'s place once: its Phema, position, size, whether it is maximized, '
                                 'its own window\'s screen and place, and when.')
    return [{key: row[key] for key in PLACE if key in row} for row in value]


LAYOUTS = ('single', 'separate')


def layout_mode(value):
    """How this Terminal window draws its Phemas: in one page ('single'), or each in a Retis Window of its own with a
    Retis Terminal toolbar ('separate')."""
    if value not in LAYOUTS:
        raise HTTPException(422, 'Choose One window or Separate windows.')
    return value

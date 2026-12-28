"""The News Monitor: one list of stories across the news this person can reach, filtered by instrument, topic and source
(LSEG Workspace gaps doc, rank 7; Alvin, 2026-12-08: "implement all").

Local RSS owns it, as the doc's owner table says ("Local RSS with Local Analyst"). Each call carries its query and what
the Terminal supplied so far; nothing but the person's own articles (already kept here) is read from state. The stories
come from:

- the articles Local RSS keeps for the person's subscriptions (its own library);
- other sources' news through the person's Terminal, never at Local RSS's cost (AGENTS.md: processors never fetch): a
  `model-sources` item lists who serves the canonical `research.news.v1` (one stock's news: Fugle, FinMind, Local
  yfinance and others), `company.announcements.v1` (TWSE and TPEx material announcements) and `research.news_feed.v1`
  (market news by feed tags), then a `model-data` item reads each through that source's `data_fetch`;
- the tags analysts gave the stories (Local Analyst's tagging rules), asked of every agent the Terminal lists for its
  `analyst_local` pulse (`analyst_tags`, from the analyst's own index), as the RSS Viewer asks.

A story is linked to stocks by its source's ticker, by the stocks an analyst's tag names (its list members), and, for an
article, by the instrument's code or a name an analyst gave it appearing in the headline or summary.

Local Alerts asks the same operation with `local_only` for a news alert while the Terminal is closed; it answers the
`agents` item from the programs on its own computer, and the other sources are left out.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
import re

from phemacast.core.data_requests import AGENTS, MAX_ITEMS, MODEL_DATA, MODEL_SOURCES

ANALYST_PULSE = 'analyst_local'
NEWS = 'research.news.v1'
ANNOUNCEMENTS = 'company.announcements.v1'
FEED = 'research.news_feed.v1'
MODELS = (NEWS, ANNOUNCEMENTS, FEED)
NEWS_FIELDS = ['ticker', 'headline', 'publishedAt', 'url', 'publisher', 'summary']
ANNOUNCEMENT_FIELDS = ['ticker', 'publishedAt', 'eventAt', 'headline', 'summary', 'clause']
FEED_FIELDS = ['headline', 'publishedAt', 'url', 'publisher', 'summary', 'feed', 'feedTags']
KINDS = ('rss', 'news', 'announcements')
SOURCES_ITEM, ANALYSTS_ITEM = 'monitor-sources', 'monitor-analysts'
MAX_SOURCES = 6        # news sources read for one model
MAX_ANALYSTS = 3       # analysts asked for tags
MAX_TAGGED = 300       # stories one analyst is asked about (analyst_tags takes at most 300)
SOURCE_LIMIT = 50      # stories one source gives for one model
OWN_LIMIT = 500        # newest kept articles looked at
MAX_STORIES = 300      # stories one answer lists
SUMMARY = 600
WHEN = {'today': None, '24h': timedelta(hours=24), '3d': timedelta(days=3), '7d': timedelta(days=7), '30d': timedelta(days=30)}
TAIPEI = timezone(timedelta(hours=8))
SUFFIX = re.compile(r'\.[A-Z]{1,4}$')


def digest(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:20]


def short(value, limit=300) -> str:
    return ' '.join(str(value or '').split())[:limit]


def base(code) -> str:
    """A listing's code without its exchange suffix: 2330.TW and 2330.TWO and 2330 are all 2330."""
    return SUFFIX.sub('', str(code or '').strip().upper())


def moment(text):
    """An ISO time (or date) as a UTC datetime, or None."""
    if not isinstance(text, str) or not text.strip():
        return None
    value = text.strip().replace('Z', '+00:00')
    try:
        found = datetime.fromisoformat(value)
    except ValueError:
        try:
            found = datetime.fromisoformat(value[:10])
        except ValueError:
            return None
    if found.tzinfo is None:
        found = found.replace(tzinfo=TAIPEI)  # a date or local time as Taiwan's sources give it
    return found.astimezone(timezone.utc)


def cutoff(when, now):
    """The earliest time a story may have for the `when` chosen, or None for any time."""
    if when not in WHEN:
        return None
    if when == 'today':
        local = now.astimezone(TAIPEI)
        return local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    return now - WHEN[when]


def completed(entry):
    """What a supplied item gave, or ValueError saying why it failed."""
    if not isinstance(entry, dict) or entry.get('status') != 'completed':
        raise ValueError(short((entry or {}).get('error') if isinstance(entry, dict) else '', 200) or 'no answer')
    payload = entry.get('payload')
    payload = payload.get('response', payload) if isinstance(payload, dict) else {}
    return payload if isinstance(payload, dict) else {}


def rows_of(entry):
    data = completed(entry)
    for path in (('canonical_data', 'items'), ('data', 'items'), ('items',), ('rows',)):
        value = data
        for part in path:
            value = value.get(part) if isinstance(value, dict) else None
        if isinstance(value, list):
            return [row for row in value if isinstance(row, dict)]
    return []


# --- the items it asks the Terminal for ------------------------------------------------------------------------------
def first_items(local_only):
    items = [{'id': ANALYSTS_ITEM, 'kind': AGENTS, 'pulses': [ANALYST_PULSE]}]
    if not local_only:
        items.append({'id': SOURCES_ITEM, 'kind': MODEL_SOURCES, 'models': list(MODELS)})
    return items


def analysts_of(entry, myself=''):
    try:
        agents = completed_agents(entry)
    except ValueError:
        return []
    return [a for a in agents if a['agentId'] != myself][:MAX_ANALYSTS]


def completed_agents(entry):
    if not isinstance(entry, dict) or entry.get('status') != 'completed':
        raise ValueError('no answer')
    return [{'agentId': a['agentId'], 'name': short(a.get('name'), 80) or 'Analyst', 'local': a.get('local') is True}
            for a in entry.get('agents') or [] if isinstance(a, dict) and isinstance(a.get('agentId'), str) and a['agentId']]


def sources_of(entry, myself=''):
    """{model: [{agentId, name, local, modelRef}]} from a model-sources answer; Local RSS itself is left out (its own
    articles are already here)."""
    found = {model: [] for model in MODELS}
    if not isinstance(entry, dict) or entry.get('status') != 'completed':
        return found
    for source in entry.get('sources') or []:
        if (not isinstance(source, dict) or not isinstance(source.get('agentId'), str) or source.get('available') is False
                or source['agentId'] == myself):
            continue
        for model in source.get('models') or []:
            if isinstance(model, dict) and model.get('schema') in found and isinstance(model.get('modelRef'), dict):
                rows = found[model['schema']]
                if len(rows) < MAX_SOURCES and all(r['agentId'] != source['agentId'] for r in rows):
                    rows.append({'agentId': source['agentId'], 'name': short(source.get('name') or source.get('sourceId'), 80) or 'News',
                                 'local': source.get('local') is True or source['agentId'].startswith('local-'),
                                 'modelRef': model['modelRef']})
    return found


def source_items(sources, instrument):
    """One data_fetch per source and model: one stock's news and announcements when an instrument is chosen, and the
    market news feed."""
    items = []
    for model, fields in ((NEWS, NEWS_FIELDS), (ANNOUNCEMENTS, ANNOUNCEMENT_FIELDS), (FEED, FEED_FIELDS)):
        if model != FEED and not instrument:
            continue  # one stock's news and announcements need the stock
        for source in sources.get(model) or []:
            request = {'fields': list(fields), 'limit': SOURCE_LIMIT, **({'instruments': [instrument]} if model != FEED else {})}
            items.append({'id': 'monitor-' + digest(source['agentId'], model, instrument if model != FEED else ''), 'kind': MODEL_DATA,
                          'agentId': source['agentId'], 'pulse': 'data_fetch',
                          'parameters': {'target_model': source['modelRef'], 'model_request': request},
                          'echo': {'model': model, 'source': source['agentId'], 'name': source['name']}})
    return items[:MAX_ITEMS]


def tags_items(analysts, urls, receipt):
    urls = list(dict.fromkeys(u for u in urls if isinstance(u, str) and u))[:MAX_TAGGED]
    if not urls:
        return []
    return [{'id': 'monitor-tags-' + digest(a['agentId'], urls), 'kind': MODEL_DATA, 'agentId': a['agentId'], 'pulse': ANALYST_PULSE,
             'parameters': {'operation': 'analyst_tags', 'parameters': {'urls': urls}, 'request_key': receipt}}
            for a in analysts]


def tags_of(entries):
    """{story address: [{tag, by: [{analyst, rule, tagged_at, members}]}]}, as the RSS Viewer reads them (story.py); a
    failed answer adds nothing."""
    found = {}
    for entry in entries:
        try:
            rows = completed(entry).get('items') or []
        except ValueError:
            continue
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get('url'), str):
                continue
            analyst = row.get('analyst') if isinstance(row.get('analyst'), dict) else {}
            entities = [m for m in row.get('entities') or [] if isinstance(m, dict)]
            tags = found.setdefault(row['url'], {})
            for tag in row.get('tags') or []:
                if not isinstance(tag, str) or not tag:
                    continue
                members = [{'code': short(m.get('code'), 40), 'name': short(m.get('name'), 80)} for m in entities if m.get('list') == tag][:20]
                tags.setdefault(tag, []).append({'analyst': short(analyst.get('name'), 80), 'rule': short(row.get('rule'), 80),
                                                 'tagged_at': short(row.get('tagged_at'), 40), 'members': members})
    return {url: [{'tag': tag, 'by': by} for tag, by in sorted(tags.items())] for url, tags in found.items()}


# --- stories ---------------------------------------------------------------------------------------------------------
def own_stories(articles, groups):
    """The articles Local RSS keeps, as stories. `groups`: {group key: name}."""
    stories = []
    for a in articles:
        group = a.get('group') or ''
        stories.append({'key': 'rss-' + digest(a.get('feed'), a.get('id')), 'url': a.get('url') or '', 'title': short(a.get('title'), 500),
                        'summary': short(a.get('summary'), SUMMARY), 'publishedAt': a.get('published_at') or '',
                        'publisher': short(a.get('feed_name') or a.get('publisher'), 120),
                        'source': {'key': 'rss:' + group if group else 'rss', 'kind': 'rss',
                                   'name': groups.get(group) or 'Local RSS'},
                        'feed': a.get('feed'), 'id': a.get('id'), 'instruments': [], 'tags': []})
    return stories


def source_stories(entry, echo):
    """One source's answer for one model, as stories; the source's own ticker links each to its stock."""
    model = echo.get('model')
    kind = 'announcements' if model == ANNOUNCEMENTS else 'news'
    stories = []
    for row in rows_of(entry)[:SOURCE_LIMIT]:
        title = short(row.get('headline'), 500)
        if not title:
            continue
        ticker = short(row.get('ticker'), 40).upper()
        references = [short(r.get('ticker') if isinstance(r, dict) else r, 40).upper()
                      for r in row.get('instrumentReferences') or [] if r]
        url = row.get('url') if isinstance(row.get('url'), str) and row['url'].startswith(('http://', 'https://')) else ''
        stories.append({'key': kind[:4] + '-' + digest(echo.get('source'), url or title, row.get('publishedAt')), 'url': url,
                        'title': title, 'summary': short(row.get('summary'), SUMMARY), 'publishedAt': short(row.get('publishedAt'), 40),
                        'publisher': short(row.get('publisher') or echo.get('name'), 120),
                        'source': {'key': kind + ':' + echo.get('source', ''), 'kind': kind, 'name': echo.get('name') or 'News'},
                        'instruments': list(dict.fromkeys(t for t in [ticker, *references] if t))[:20],
                        'tags': [], **({'clause': short(row.get('clause'), 40)} if row.get('clause') else {}),
                        **({'eventAt': short(row.get('eventAt'), 40)} if row.get('eventAt') else {}),
                        **({'feedTags': [short(t, 30) for t in row.get('feedTags') or [] if isinstance(t, str)][:8]}
                           if isinstance(row.get('feedTags'), list) else {})})
    return stories


# A source that serves other listings only (TWSE's board or TPEx's, a market's own exchange) refuses a stock it doesn't
# list; that is no failure, and the person can do nothing about it.
NOT_COVERED = re.compile(r'does not cover these listings', re.IGNORECASE)


def source_note(name, error):
    """What the monitor says of a source whose read failed: its name once, then why; None for one that doesn't list the
    stock. The Terminal may already put the source's name before its error ("TPExDataSource:
    TPExDataSource: ...")."""
    reason = short(error, 200)
    if NOT_COVERED.search(reason):
        return None
    name = short(name, 80) or 'News'
    while reason.lower().startswith(name.lower() + ':'):
        reason = reason[len(name) + 1:].strip()
    return f'{name}: {reason or "no answer"}'


def link(stories, tags, instrument):
    """Give each story its analysts' tags and the stocks they name; an article that names the instrument (its code, or
    a name an analyst gave it) is linked to it. Returns the names found for the instrument."""
    wanted = base(instrument)
    names = set()
    for story in stories:
        story['tags'] = tags.get(story['url'], []) if story['url'] else []
        for tag in story['tags']:
            for by in tag['by']:
                for member in by['members']:
                    code = member.get('code') or ''
                    if code and code.upper() not in story['instruments']:
                        story['instruments'].append(code.upper())
                    if wanted and base(code) == wanted and len(member.get('name') or '') >= 2:
                        names.add(member['name'])
    if wanted:
        words = [re.compile(r'(?<![0-9A-Za-z])' + re.escape(wanted) + r'(?![0-9A-Za-z])')]
        words += [re.compile(re.escape(name)) for name in sorted(names)]
        for story in stories:
            if any(base(code) == wanted for code in story['instruments']):
                continue
            text = story['title'] + ' ' + story['summary']
            if any(word.search(text) for word in words):
                story['instruments'].append(instrument.upper())
    return sorted(names)


def topics_of(story):
    return [t['tag'] for t in story['tags']] + list(story.get('feedTags') or [])


def matches(story, query, since):
    instrument = base(query.get('instrument'))
    if instrument and not any(base(code) == instrument for code in story['instruments']):
        return False
    topic = (query.get('topic') or '').strip().lower()
    if topic and not any(topic == t.lower() for t in topics_of(story)):
        return False
    source = query.get('source') or ''
    if source and source != story['source']['kind'] and source != story['source']['key']:
        return False
    words = (query.get('words') or '').strip().lower()
    if words and not all(w in (story['title'] + ' ' + story['summary'] + ' ' + story.get('publisher', '')).lower() for w in words.split()):
        return False
    if since is not None:
        at = moment(story['publishedAt'])
        if at is None or at < since:
            return False
    return True


def facets(stories, query=None, since=None):
    """The sources and topics the stories come with, for the query bar's choices, most used first. Each counts the stories
    the rest of the query lets through: a source's count follows the stock, topic, words and time chosen, and a topic's the
    stock, source, words and time ("台股 (75)" beside 11 stories of 2330.TW). One with none left is
    left out, unless it is the one chosen."""
    query = query or {}
    chosen_source, chosen_topic = query.get('source') or '', (query.get('topic') or '').strip().lower()
    sources, topics = {}, {}
    for story in stories:
        key = story['source']['key']
        row = sources.setdefault(key, {**story['source'], 'count': 0})
        if matches(story, {**query, 'source': ''}, since):
            row['count'] += 1
        if matches(story, {**query, 'topic': ''}, since):
            for topic in topics_of(story):
                topics[topic] = topics.get(topic, 0) + 1
        elif chosen_topic:
            for topic in topics_of(story):
                if topic.lower() == chosen_topic:
                    topics.setdefault(topic, 0)
    rows = [r for r in sources.values() if r['count'] or r['key'] == chosen_source]
    named = [(t, n) for t, n in topics.items() if n or t.lower() == chosen_topic]
    return (sorted(rows, key=lambda r: (KINDS.index(r['kind']), -r['count'], r['name'])),
            [{'topic': t, 'count': n} for t, n in sorted(named, key=lambda kv: (-kv[1], kv[0]))][:60])


def answer(stories, query, now, notes, aliases):
    since = cutoff(query.get('when'), now)
    unique, seen = [], set()
    for story in stories:
        mark = story['url'] or story['key']
        if mark in seen:
            continue  # one story from two sources keeps its first: the person's own subscription
        seen.add(mark)
        unique.append(story)
    sources, topics = facets(unique, query, since)
    shown = [s for s in unique if matches(s, query, since)]
    shown.sort(key=lambda s: (moment(s['publishedAt']) or datetime.min.replace(tzinfo=timezone.utc)), reverse=True)
    return {'kind': 'monitor', 'query': {k: v for k, v in query.items() if v not in (None, '')}, 'stories': shown[:MAX_STORIES],
            'matched': len(shown), 'looked_at': len(unique), 'sources': sources, 'topics': topics, 'aliases': aliases,
            'checked_at': now.isoformat(timespec='seconds').replace('+00:00', 'Z'), **({'notes': notes} if notes else {})}


__all__ = ['ANALYST_PULSE', 'KINDS', 'MODELS', 'WHEN', 'answer', 'first_items', 'link', 'own_stories', 'source_items',
           'source_note', 'source_stories', 'sources_of', 'analysts_of', 'tags_items', 'tags_of']

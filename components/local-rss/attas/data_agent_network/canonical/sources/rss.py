"""The RSS source's canonical code: a listing's tagged stories and its feeds' newest items as news rows."""
import re

from ..finance import clean

# The fields each operation gives, for every model it answers (canonical/coverage.py ADAPTERS).
ADAPTERS = {
    'rss.stock_news': {'research.news.v1': {'headline', 'publishedAt', 'publisher', 'summary', 'ticker', 'url'}},
    'rss.news_list': {'research.news_feed.v1': {
        'feed', 'feedTags', 'headline', 'publishedAt', 'publisher', 'summary', 'url'}},
}


def operations(schema, fields, span):
    return {'research.news.v1':['rss.stock_news'],'research.news_feed.v1':['rss.news_list']}.get(schema, [])


def step_parameters(operation, params, ticker, symbols):
    if operation == 'rss.stock_news':
        # Taiwan news names a stock by its code without the listing suffix (台積電(2330)).
        params={'keyword':symbols.get(ticker) or re.sub(r'\.(TW|TWO)$','',ticker),'limit':20}
    return params


def rows(payload, step, plan, rows):
    ticker, operation = step['ticker'], step['operation']
    if operation == 'rss.stock_news':
        rows=[{**clean(row),'ticker':ticker,'headline':row.get('title'),'publishedAt':row.get('published_at'),
               'publisher':row.get('publisher'),'url':row.get('url'),'summary':row.get('summary')} for row in payload.get('items',[])]
    if operation == 'rss.news_list':
        # Items of no listing: no ticker; the feed and its declared tags travel with each item.
        rows=[{**clean(row),'headline':row.get('title'),'publishedAt':row.get('published_at'),'publisher':row.get('publisher'),
               'url':row.get('url'),'summary':row.get('summary'),'feed':row.get('feed'),
               'feedTags':[t for t in row.get('tags') or [] if isinstance(t,str)]} for row in payload.get('items',[])]
    return rows

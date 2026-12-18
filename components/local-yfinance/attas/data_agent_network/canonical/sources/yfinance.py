"""yfinance's canonical code: Yahoo's quotes, history, profiles, statements, estimates and news as model rows, and the
fund holdings and history analytics its research models read."""
import re
from datetime import datetime

from ..finance import clean, epoch_time, research_number as number
from ..research_models import ANALYTIC_SCHEMAS

LISTING_NOT_FOUND = 'No data for this listing.'
TAIWAN_LISTING_NOT_FOUND = 'No data for this listing. Taiwan OTC listings end in .TWO, listed ones in .TW.'


# The models this source also streams (provider_runtime/yfinance.py).
STREAMED_MODELS = ('market.quotes.v1',)


# The fields each operation gives, for every model it answers (canonical/coverage.py ADAPTERS).
ADAPTERS = {
    'Ticker.info': {
        'market.quotes.v1': {
            'change', 'changePercent', 'currency', 'exchange', 'last', 'observedAt', 'priceKind', 'ticker', 'volume',
            'volumeScope', 'volumeUnit'},
        'company.profile.v1': {
            'country', 'currency', 'description', 'dividendYieldPercent', 'epsBasis', 'epsTtm', 'fiftyTwoWeekHigh',
            'fiftyTwoWeekLow', 'industry', 'marketCap', 'name', 'nameEn', 'priceBook', 'priceEarnings', 'sector',
            'ticker', 'website'},
        'company.peers.v1': {'marketCap', 'operatingMargin', 'period', 'priceEarnings', 'revenueGrowth', 'ticker'},
    },
    'Ticker.history': {'market.history.v1': {
        'adjustedClose', 'adjustmentBasis', 'close', 'currency', 'high', 'low', 'open', 'ticker', 'timestamp',
        'volume', 'volumeScope', 'volumeUnit'}},
    'Search.all': {'research.news.v1': {
        'headline', 'instrumentReferences', 'publishedAt', 'publisher', 'ticker', 'url'}},
    'Ticker.income_stmt': {'company.financials.v1': {'netIncome', 'period', 'revenue'}},
    'Ticker.cashflow': {'company.financials.v1': {'freeCashFlow', 'period'}},
    'Ticker.earnings_dates': {
        'company.earnings.v1': {'eventAt', 'reportedEps', 'ticker'},
        'company.estimates.v1': {'estimatedEps', 'ticker'},
    },
    'Ticker.quarterly_income_stmt': {'company.earnings.v1': {'period', 'reportedEps', 'reportedRevenue', 'ticker'}},
    'Ticker.earnings_estimate': {'company.estimates.v1': {'asOf', 'estimatedEps', 'period', 'ticker'}},
    'Ticker.revenue_estimate': {'company.estimates.v1': {'asOf', 'estimatedRevenue', 'period', 'ticker'}},
}


def support_operation(endpoint):
    """The operation an endpoint of this source's catalog runs, as its models name it."""
    return str(endpoint.operation).removeprefix('yfinance.')


def operations(schema, fields, span):
    if schema == 'market.history.v1': return ['Ticker.history'] + (['Ticker.info'] if {'currency','volumeUnit'} & fields else [])
    # Yahoo retired the ticker news stream behind Ticker.news (404, read as []).
    if schema == 'research.news.v1': return ['Search.all']
    if schema == 'company.financials.v1': return ['Ticker.income_stmt','Ticker.cashflow','Ticker.info']
    if schema == 'company.estimates.v1' and 'estimatedRevenue' in fields: return ['Ticker.earnings_estimate','Ticker.revenue_estimate']
    if schema == 'company.earnings.v1' and 'reportedRevenue' in fields: return ['Ticker.earnings_dates','Ticker.quarterly_income_stmt']
    if schema in ('company.earnings.v1','company.estimates.v1'): return ['Ticker.earnings_dates']
    if schema in ('market.quotes.v1','company.profile.v1','company.peers.v1'): return ['Ticker.info']
    return []


def history_operation(operation):
    return operation == 'Ticker.history'


def history_parameters(span):
    return {'period':{'1D':'1d','1W':'5d','1M':'1mo','3M':'3mo','1Y':'1y'}[span],
            'interval':{'1D':'1m','1W':'5m'}.get(span,'1d'),'auto_adjust':False}


def step_parameters(operation, params, ticker, symbols):
    # yfinance accepts date strings or epoch seconds, but rejects
    # ISO datetimes. Preserve the exact UTC bounds supplied by a
    # historical replay instead of discarding its time of day.
    if operation=='Ticker.history':
        for key in ('start','end'):
            value=params.get(key)
            if isinstance(value,str) and 'T' in value:
                date=datetime.fromisoformat(value.replace('Z','+00:00'))
                if date.tzinfo is None:raise ValueError('Historical datetime bounds require a timezone.')
                params[key]=int(date.timestamp())
    if operation == 'Search.all':
        params={'query':params['symbol']}
    return params


def search_news(payload, step):
    """Yahoo search news is fuzzy; keep only items Yahoo tags with the listing,
    or, on an issuer retry, with a listing Yahoo names for that same issuer."""
    accepted={step.get('listing',step['parameters']['query']).upper()}
    if step.get('issuer'):
        accepted|={str(q.get('symbol','')).upper() for q in payload.get('quotes') or []
                   if isinstance(q,dict) and q.get('longname')==step['issuer']}
    rows=[]
    for item in payload.get('news') or []:
        if not isinstance(item,dict): continue
        tags=[t for t in dict.fromkeys(item.get('relatedTickers') or []) if isinstance(t,str)]
        if accepted.isdisjoint(t.upper() for t in tags): continue
        rows.append({**clean(item),'ticker':step['ticker'],'headline':item.get('title'),
                     'publishedAt':epoch_time(item.get('providerPublishTime')),'publisher':item.get('publisher'),
                     'url':item.get('link'),'instrumentReferences':tags,'_query':step['parameters']['query']})
    return rows


def retry_step(payload, step):
    """Yahoo search indexes no news under some listings, such as Taiwan symbols.
    Retry once by the issuer name Yahoo returned for that exact listing."""
    if step['operation']!='Search.all' or 'issuer' in step: return None
    listing=step['parameters']['query'].upper()
    quote=next((q for q in payload.get('quotes') or [] if isinstance(q,dict) and str(q.get('symbol','')).upper()==listing),{})
    # Yahoo matches news to the short name; the long name identifies the issuer's listings.
    if not quote.get('longname'): return None
    return {**step,'parameters':{'query':quote.get('shortname') or quote['longname']},'listing':listing,'issuer':quote['longname']}


def rows(payload, step, plan, rows):
    if step['operation'] == 'Search.all':
        rows=search_news(payload,step)
    return rows


def finish(row, schema):
    unit = 'shares' if str(row.get('quoteType','')).upper() in ('EQUITY','ETF') else 'provider-unspecified'
    if schema == 'market.quotes.v1': row.update(priceKind='provider-price',volumeUnit=unit,volumeScope='session-cumulative')
    if schema == 'market.history.v1': row.update(volumeUnit=unit,volumeScope='interval',adjustmentBasis='raw')
    if schema == 'company.profile.v1':
        row.update(description=row.get('longBusinessSummary'),epsBasis='source-unspecified')


def step_failures(payload, step):
    # Yahoo answers an unknown listing, such as an OTC code with .TW, with an empty quote.
    if step['operation']=='Ticker.info' and not (isinstance(payload,dict) and payload.get('quoteType')):
        taiwan=re.search(r'\.TWO?$',step['ticker'],re.IGNORECASE)
        return [{'endpointId':step['endpoint'].endpoint_id,'ticker':step['ticker'],'status':'not-found',
                 'reason':TAIWAN_LISTING_NOT_FOUND if taiwan else LISTING_NOT_FOUND}]
    return []


def joined(plan, rows):
    if plan['schema'] == 'market.history.v1':
        metadata = {row['ticker']:row for row in rows if row.get('_operation')=='Ticker.info'}
        for row in rows:
            info = metadata.get(row.get('ticker'), {})
            if row.get('_operation')=='Ticker.history':
                if str(info.get('quoteType','')).upper() in ('EQUITY','ETF'): row['volumeUnit']='shares'
                if info.get('currency'): row['currency']=info['currency']


# Research models: fund holdings, and analytics calculated from the listing's daily history.
RESEARCH_OPERATIONS = {
 'yfinance': {'fund.holdings.v1':'Ticker.funds_data',
              **{schema:'Ticker.history' for schema in ANALYTIC_SCHEMAS}},
}
# Yahoo keys a fund's holdings by holding: one record per key.
KEYED_RECORDS = True


def research_fields(source, schema):
    if schema == 'fund.holdings.v1':
        return ['ticker','holdingId','holdingName','weightPercent']
    return None


def research_parameters(operation, schema, ticker, symbols, args):
    params={'symbol':symbols.get(ticker,ticker)}
    if schema in ANALYTIC_SCHEMAS: params.update(period='2y',interval='1d',auto_adjust=False)
    return params


def research_row(source, schema, r, ticker, args, source_symbol):
    weight=number(r.get('Holding Percent',r.get('holdingPercent')))
    return {'ticker':ticker,'holdingId':r.get('holdingId',r.get('Symbol',r.get('symbol',r.get('index')))),
            'holdingName':r.get('Name',r.get('name')), 'weightPercent':weight*100 if weight is not None else None}

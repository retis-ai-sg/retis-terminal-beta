"""Calculation contracts shared by execution and Pulser schema publication."""
import copy
import math
from jsonschema import Draft202012Validator


def integer(default, minimum=1):
    return {'type':'integer','minimum':minimum,'maximum':1000,'default':default}


PERIOD=integer(20)
DDOF={'type':'integer','minimum':0,'maximum':999,'default':0}
DEVIATIONS={'type':'number','exclusiveMinimum':0,'maximum':10,'default':2}
WEIGHTS={'type':'object','minProperties':1,'maxProperties':32,
         'propertyNames':{'pattern':'^[A-Za-z_][A-Za-z0-9_]*$'},
         'additionalProperties':{'type':'number','minimum':-1e12,'maximum':1e12}}


def calculation(name,title,inputs=('value',),parameters=None,columns=None,description='',warmup='period observations',units='input'):
    return {'name':name,'title':title,'inputs':list(inputs),'parameters':parameters or {},
            'columns':columns or [name],'description':description,'warmup':warmup,'units':units}


SENTIMENT_PARAMETERS={
    'window_seconds':{'type':'integer','minimum':1,'maximum':31536000,'default':86400},
    'min_personas':{'type':'integer','minimum':1,'maximum':100,'default':1},
    'min_events':{'type':'integer','minimum':1,'maximum':10000,'default':1},
    'min_confidence':{'type':'number','minimum':0,'maximum':1,'default':.5},
    'weighting':{'enum':['confidence','equal'],'default':'confidence'},
    'analysis_scope':{'enum':['news','window_summary'],'default':'news'},
    'topic':{'enum':['all','earnings','macro'],'default':'all'},
}

CALCULATIONS={c['name']:c for c in [
    calculation('sentiment_window','News sentiment window',parameters=SENTIMENT_PARAMETERS,columns=['score','confidence','events'],description='Trailing availability-time window. Deduplicate each event/persona, confidence-weight personas within each event, then equally weight events. Raw opinion metadata is mandatory; no news yields null score and zero events.',warmup='min_events eligible distinct events',units='score: -100..100; confidence: 0..1; events: count'),
    calculation('sentiment_consensus','Analyst consensus',parameters=SENTIMENT_PARAMETERS,columns=['agreement','disagreement','analysts'],description='Mean event-level dominant-sign agreement and weighted score deviation, plus unique eligible analyst count. Never count repeated copies of an opinion.',warmup='min_events eligible distinct events',units='agreement: 0..1; disagreement: sentiment points; analysts: count'),
    calculation('sentiment_age','Sentiment age',parameters=SENTIMENT_PARAMETERS,description='Seconds since the newest eligible completed analysis; unavailable before analyzed_at. Uses the same event/persona window as sentiment_window.',warmup='min_events eligible distinct events',units='seconds'),
    *[calculation(n,t,parameters={'period':PERIOD},description='Trailing window '+t.lower()+'.')
      for n,t in [('sum','Sum'),('mean','Mean'),('median','Median'),('minimum','Minimum'),('maximum','Maximum'),('sma','SMA')]],
    *[calculation(n,t,parameters={'period':PERIOD,'ddof':DDOF},description='Trailing dispersion; ddof selects population or sample divisor.')
      for n,t in [('variance','Variance'),('stddev','Standard deviation')]],
    calculation('quantile','Quantile',parameters={'period':PERIOD,'quantile':{'type':'number','minimum':0,'maximum':1,'default':.5}},description='Linear-interpolated trailing quantile.'),
    calculation('percentile','Percentile',parameters={'period':PERIOD,'percentile':{'type':'number','minimum':0,'maximum':100,'default':50}},description='Linear-interpolated trailing percentile.'),
    *[calculation(n,t,parameters={'period':integer(1)},warmup='period + 1 observations',units=u,description=d)
      for n,t,u,d in [('change','Change','input','Current value minus value period observations ago.'),
                     ('simple_return','Simple return','fraction','Current price / lagged price minus one; zero denominator is null.'),
                     ('log_return','Log return','dimensionless','Natural logarithm of positive current / lagged price.')]],
    calculation('ema','EMA',parameters={'period':PERIOD},description='SMA seed, then alpha = 2 / (period + 1).'),
    calculation('wma','WMA',parameters={'period':PERIOD,'weights':{'type':'array','minItems':1,'maxItems':1000,'items':{'type':'number','minimum':0}}},description='Oldest-to-newest weights; default weights 1 through period.'),
    calculation('rsi','RSI',parameters={'period':integer(14)},warmup='period + 1 observations',units='0–100',description='Wilder smoothing of gains and losses; unchanged prices yield 50.'),
    calculation('bollinger_bands','Bollinger Bands',parameters={'period':PERIOD,'stddev':DEVIATIONS},columns=['lower','middle','upper'],description='SMA plus/minus population standard deviation times deviations.'),
    *[calculation('bollinger_'+n,'Bollinger '+n,parameters={'period':PERIOD,'stddev':DEVIATIONS},description='Selected Bollinger band.') for n in ('lower','middle','upper')],
    calculation('macd','MACD',parameters={'fast_period':integer(12),'slow_period':integer(26),'signal_period':integer(9)},columns=['macd','signal','histogram'],warmup='slow_period observations; signal needs signal_period more minus one',description='Fast EMA minus slow EMA; EMA signal and difference histogram.'),
    calculation('stochastic','Stochastic (KD)',('high','low','close'),{'period':integer(14),'k_period':integer(3),'d_period':integer(3),
        'smoothing':{'enum':['sma','taiwan'],'default':'sma'}},['k','d'],warmup='sma: period + k_period + d_period − 2 observations for D; taiwan: period observations, then K and D settle from 50 over about 10 × k_period more',units='0–100',
        description='RSV = close in the trailing high/low range (0–100). sma: K = SMA(RSV, k_period), D = SMA(K, d_period) (Western slow stochastic). taiwan: K = K₋₁ + (RSV − K₋₁) / k_period and D = D₋₁ + (K − D₋₁) / d_period, both starting at 50; a flat range keeps K and D (台灣 KD, usually period 9 with 3 and 3).'),
    calculation('atr','ATR',('high','low','close'),{'period':integer(14)},warmup='period + 1 observations',description='Wilder mean of true range using the previous close.'),
    calculation('adx','ADX / DI',('high','low','close'),{'period':integer(14)},['adx','plus_di','minus_di'],warmup='2 × period observations for ADX',units='0–100',description='Wilder-smoothed directional movement divided by true range.'),
    calculation('vwap','VWAP',('value','volume'),{'period':PERIOD,'mode':{'enum':['rolling','session'],'default':'rolling'},'timezone':{'type':'string','minLength':1,'maxLength':64,'default':'UTC'},'session_start':{'type':'string','pattern':r'^([01][0-9]|2[0-3]):[0-5][0-9]$','default':'00:00'}},description='Volume-weighted mapped price; explicit session labels in calculate, configurable timezone/session boundary in installed plans. Volume must be per observation, not cumulative session volume.',warmup='period observations, or first positive-volume session observation'),
    calculation('obv','OBV',('close','volume'),description='Signed cumulative volume, seeded by first volume; gaps restart the segment.',warmup='one observation',units='volume'),
    calculation('mfi','MFI',('high','low','close','volume'),{'period':integer(14)},warmup='period + 1 observations',units='0–100',description='Positive versus negative typical-price money flow; neutral flow yields 50.'),
    calculation('zscore','Z-score',parameters={'period':PERIOD,'ddof':DDOF},description='Latest value minus window mean, divided by window deviation; zero deviation is null.',units='dimensionless'),
    *[calculation(n,t,('x','y'),{'period':PERIOD,**({'ddof':DDOF} if n=='covariance' else {})},description=d,units=u)
      for n,t,d,u in [('correlation','Correlation','Pearson correlation of aligned x and y.','−1–1'),
                     ('covariance','Covariance','Covariance of aligned x and y.','x × y'),
                     ('regression_slope','Regression slope','Slope predicting y from independent x.','y / x'),
                     ('beta','Beta','Covariance(x,y) / variance(y); map asset returns to x and benchmark returns to y.','dimensionless')]],
    calculation('linear_combination','Linear combination',(),{'weights':WEIGHTS,'bias':{'type':'number','minimum':-1e12,'maximum':1e12,'default':0}},description='Bias plus weighted mapped inputs; zero weights ignore missing inputs.',warmup='one aligned observation',units='weighted inputs'),
    calculation('lag','Lag',parameters={'period':integer(1)},description='Value exactly period observations earlier; no forward fill.',warmup='period + 1 observations'),
    calculation('donchian_channels','Donchian channels',('high','low'),{'period':PERIOD,'offset':integer(1,0)},['lower','middle','upper'],description='Trailing low/high channel, shifted by offset observations. Default offset 1 excludes the current bar.',warmup='period + offset observations'),
    calculation('bollinger_bandwidth','Bollinger bandwidth',parameters={'period':PERIOD,'stddev':DEVIATIONS},description='(Upper band − lower band) / absolute middle band; zero middle is null.',units='fraction'),
    calculation('spread','Hedged price spread',('x','y'),{'hedge_ratio':{'type':'number','exclusiveMinimum':0,'maximum':1e12,'default':1}},description='x − hedge_ratio × y using observations aligned at the same timestamp.',warmup='one aligned observation',units='weighted price'),
    calculation('hedge_ratio','Hedge ratio',('x','y'),{
        'method':{'enum':['fixed','ols','tls','kalman'],'default':'ols'},'window':integer(120,10),
        'expanding':{'type':'boolean','default':False},'intercept':{'type':'boolean','default':True},
        'basis':{'enum':['price','log'],'default':'price'},
        'ratio':{'type':'number','exclusiveMinimum':0,'maximum':1e12,'default':1},
        'delta':{'type':'number','exclusiveMinimum':0,'maximum':.5,'default':1e-4}},
        ['beta','alpha','spread','units','residual_sd','r_squared','half_life','adf_pvalue'],
        description='Hedge ratio of x on y (x ≈ alpha + beta × y), causal at every bar. fixed: beta = ratio. ols / tls: least-squares or orthogonal (symmetric) fit on the last window bars, or every bar so far when expanding. kalman: alpha and beta follow slow random walks from the first window\'s OLS fit; delta sets their drift (memory about 1 / √delta bars). basis log fits log prices. spread = x − beta × y (fixed) or x − alpha − beta × y; units = reference units per primary unit (beta, or beta × x / y for log), null unless beta is positive. Statistics use the current line\'s residuals over the last window bars: residual_sd (n − 2), r_squared, half_life (bars, null when they do not revert) and adf_pvalue (one lag and a constant; MacKinnon, two variables, one for fixed).',
        warmup='window observations',units='selected component'),
    calculation('price_ratio','Price ratio',('x','y'),description='x / y at the same timestamp; zero denominator is null.',warmup='one aligned observation',units='dimensionless'),
    calculation('time_to_maturity','Time to maturity',parameters={'maturity_at':{'type':'string','format':'date-time'},'day_count':{'enum':[360,365],'default':360}},columns=['days','years'],description='Remaining time from each mapped observation timestamp to explicit maturity, clipped to zero. Requires timestamp mapping.',warmup='one timestamped observation',units='selected component'),
    calculation('rate_convert','Rate conversion',parameters={'mode':{'enum':['decimal','percent','futures_price'],'default':'decimal'}},description='Decimal rate, percentage / 100, or (100 - futures price) / 100. Use the source contract convention.',warmup='one observation',units='annual fraction'),
    calculation('rate_spread','Interest-rate spread',('base_rate','quote_rate'),description='Base annual rate minus quote annual rate; both must use decimal rates.',warmup='one aligned observation',units='annual fraction'),
    calculation('carry_score','Carry / volatility',('base_rate','quote_rate','volatility'),description='(Base rate - quote rate) / annual volatility. Nonpositive volatility is unavailable.',warmup='one aligned observation',units='dimensionless'),
    calculation('fx_forward','FX implied forward',('spot','base_rate','quote_rate'),{'tenor_days':{'type':'number','minimum':0,'maximum':36500,'default':90},'base_day_count':{'enum':[360,365],'default':360},'quote_day_count':{'enum':[360,365],'default':360},'compounding':{'enum':['simple','continuous'],'default':'simple'}},description='Quote units per base unit: spot * quote accumulation / base accumulation, with annual decimal rates. Nonpositive accumulation is unavailable.',warmup='one aligned observation',units='quote per base'),
    calculation('fx_forward_basis','FX forward basis',('spot','forward','base_rate','quote_rate'),{'tenor_days':{'type':'number','minimum':0,'maximum':36500,'default':90},'base_day_count':{'enum':[360,365],'default':360},'quote_day_count':{'enum':[360,365],'default':360},'compounding':{'enum':['simple','continuous'],'default':'simple'}},['fair_forward','basis','basis_bps'],description='Observed forward minus implied forward; basis_bps is 10000 * (observed / implied - 1), a relative price deviation, not annualized cross-currency basis.',warmup='one aligned observation',units='selected component'),
    # Chart indicators (chart catch-up plan P3, Alvin 2026-12-03 "All ten"); technical.py computes them and
    # INDICATORS.md writes out each definition with its Taiwan convention.
    calculation('bias','BIAS (乖離率)',parameters={'period':integer(6)},units='percent',
        description='100 × (value − SMA(value, period)) / SMA(value, period). Taiwan 乖離率 over closes, usually periods 6, 12 and 24. A zero average is null.'),
    calculation('psy','PSY (心理線)',parameters={'period':integer(12)},warmup='period + 1 observations',units='0–100',
        description='100 × the share of the last period observations that rose above the one before; unchanged counts as not rising. Taiwan 心理線, usually 12.'),
    calculation('williams_r','Williams %R (威廉指標)',('high','low','close'),{'period':integer(14),'scale':{'enum':['negative','positive'],'default':'negative'}},units='negative: −100–0; positive: 0–100',
        description='(highest high − close) / (highest high − lowest low) over period bars. negative: × −100, Larry Williams\' −100..0 (near 0 is overbought). positive: × 100, the 0..100 W%R Taiwan platforms show (above 80 oversold, below 20 overbought). A flat range is null.'),
    calculation('cci','CCI (順勢指標)',('high','low','close'),{'period':integer(20)},units='index points',
        description='Typical price (H + L + C) / 3 minus its SMA, divided by 0.015 × the mean absolute deviation from that SMA over period bars (Lambert). Zero deviation is null.'),
    calculation('parabolic_sar','Parabolic SAR (拋物線)',('high','low'),{
        'start':{'type':'number','exclusiveMinimum':0,'maximum':1,'default':.02},'step':{'type':'number','minimum':0,'maximum':1,'default':.02},
        'maximum':{'type':'number','exclusiveMinimum':0,'maximum':1,'default':.2}},['sar','direction'],warmup='two observations',units='sar: price; direction: +1 rising, −1 falling',
        description='Wilder\'s stop and reverse as TA-Lib computes it. The first two bars choose the direction (falling when the second bar\'s down move is positive and larger than its up move). Each bar SAR moves acceleration × (extreme point − SAR), never into the last two bars\' range; acceleration starts at start and grows by step at each new extreme up to maximum. A bar touching the SAR reverses it to the old extreme point. Drawn from the second bar.'),
    calculation('ichimoku','Ichimoku (一目均衡表)',('high','low'),{'conversion_period':integer(9),'base_period':integer(26),'span_b_period':integer(52),'displacement':integer(26)},
        ['tenkan','kijun','senkou_a','senkou_b'],warmup='span_b_period + displacement − 1 observations for senkou_b',units='price',
        description='tenkan (轉換線) and kijun (基準線) are the midpoints of the highest high and lowest low over conversion_period and base_period bars. senkou_a = (tenkan + kijun) / 2 and senkou_b = the span_b_period midpoint, each as drawn on this bar: computed displacement − 1 bars earlier (the current bar counts as the first, as in 26日先行). The lagging span (close drawn back) and the cloud ahead of the last bar are display shifts, not causal values, so they are not given.'),
    calculation('dmi','DMI (趨向指標)',('high','low','close'),{'period':integer(14)},['plus_di','minus_di','adx','adxr'],warmup='2 × period observations for ADX, 3 × period − 1 for ADXR',units='0–100',
        description='Wilder: +DI and −DI are Wilder-smoothed directional movement over Wilder ATR; ADX is the Wilder average of DX = |+DI − −DI| / (+DI + −DI); ADXR = (ADX + ADX period − 1 bars earlier) / 2, as TA-Lib counts it. Same +DI, −DI and ADX as the adx calculation.'),
    calculation('keltner_channels','Keltner channels',('high','low','close'),{'period':integer(20),'atr_period':integer(10),
        'multiplier':{'type':'number','exclusiveMinimum':0,'maximum':10,'default':2}},['lower','middle','upper'],warmup='the longer of period and atr_period + 1 observations',units='price',
        description='middle = EMA(close, period) seeded by its SMA; lower and upper = middle ∓ multiplier × Wilder ATR(atr_period) (Raschke\'s modern form, not Keltner\'s 1960 SMA of typical price).'),
    calculation('supertrend','SuperTrend',('high','low','close'),{'period':integer(10),'multiplier':{'type':'number','exclusiveMinimum':0,'maximum':10,'default':3}},
        ['supertrend','direction','up','down'],warmup='period + 1 observations',units='price; direction +1 rising, −1 falling',
        description='Bands (high + low) / 2 ∓ multiplier × Wilder ATR(period). The lower band only rises and the upper band only falls while the previous close stays beyond them. A run starts falling (line on the upper band), turns rising when a close is above the upper band and falling when a close is below the lower band. up and down repeat the line only while rising or falling, so each draws in its own colour.'),
    calculation('volume_ratio','VR (成交量比率)',('close','volume'),{'period':integer(26)},warmup='period + 1 observations',units='percent; 100 is balanced',
        description='Over the last period bars: 100 × (volume of rising bars + half the volume of unchanged bars) / (volume of falling bars + half the volume of unchanged bars), a bar rising when its close is above the previous close. Taiwan VR, usually 26. No falling or unchanged volume is null.'),
    calculation('heikin_ashi','Heikin-Ashi (平均K線)',('open','high','low','close'),columns=['ha_open','ha_high','ha_low','ha_close'],warmup='one observation',units='price',
        description='ha_close = (open + high + low + close) / 4; ha_open = (previous ha_open + previous ha_close) / 2, starting at (open + close) / 2; ha_high = max(high, ha_open, ha_close); ha_low = min(low, ha_open, ha_close). A missing bar restarts it.'),
]}

for name in ('fx_forward','fx_forward_basis'):CALCULATIONS[name]['optional_inputs']=['tenor_days']

# A formula the AI Phema Designer creates (Alvin, 2026-11-25): up to six steps of the calculations above, then one
# expression over the mapped inputs and the steps. Stateless: it is run on each call and nothing is kept.
FORMULA_ROLES=['value','open','high','low','close','volume']
FORMULA_NAME={'type':'string','pattern':'^[a-z][a-z0-9_]{0,23}$'}
FORMULA_STEP_CALCULATIONS=[n for n,c in CALCULATIONS.items() if not n.startswith('sentiment_') and n not in ('vwap','time_to_maturity','linear_combination')
                           and set(c['inputs'])<=set(FORMULA_ROLES)|{'x','y'}]
CALCULATIONS['formula']=calculation('formula','Formula',('value',),{
    'expression':{'type':'string','minLength':1,'maxLength':300,
                  'description':'Numbers, + - * / %, comparisons, and/or/not, and lag, diff, wilder, maximum, minimum, abs, where, isfinite, sqrt, log, exp, power, normal_cdf over the mapped inputs (value, open, high, low, close, volume) and the steps.'},
    'steps':{'type':'array','maxItems':6,'items':{'type':'object','additionalProperties':False,'required':['id','calculation','inputs'],'properties':{
        'id':FORMULA_NAME,'calculation':{'enum':FORMULA_STEP_CALCULATIONS},
        'inputs':{'type':'object','minProperties':1,'maxProperties':8,'propertyNames':{'pattern':'^[a-z_]{1,32}$'},'additionalProperties':FORMULA_NAME},
        'parameters':{'type':'object','maxProperties':16}}}}},
    description='One expression over the mapped inputs and up to six steps; each step is another calculation over inputs or earlier steps (a multi-output step names its component). Results that are not finite numbers are unavailable.',
    warmup='longest step window plus any lag',units='as the expression gives')
CALCULATIONS['formula']['optional_inputs']=FORMULA_ROLES[1:]

# What a calculation's parameters must satisfy together, as data. They are published with its description, so whoever
# builds a plan can say so before it is installed. `below`: the first parameter is smaller than the second; `at_most`:
# it is not larger; `matches`: the parameters, defaults included, follow this JSON schema.
RULES={
    **{name:[{'below':['ddof','period'],'message':'ddof must be smaller than period.'}]
       for name,spec in CALCULATIONS.items() if 'ddof' in spec['parameters']},
    'macd':[{'below':['fast_period','slow_period'],'message':'MACD fast_period must be smaller than slow_period.'}],
    'parabolic_sar':[{'at_most':[key,'maximum'],'message':'Parabolic SAR start and step cannot exceed maximum.'} for key in ('start','step')],
    'hedge_ratio':[{'matches':{'anyOf':[{'properties':{'expanding':{'const':False}}},{'properties':{'method':{'enum':['ols','tls']}}}]},
                    'message':'A full-period fit applies to OLS or orthogonal regression.'}],
    'linear_combination':[{'matches':{'properties':{'weights':{'not':{'additionalProperties':{'const':0}}}}},
                           'message':'Linear combination requires finite weights and at least one nonzero weight.'}],
}
for _name,_rules in RULES.items():CALCULATIONS[_name]['rules']=_rules


def broken_rule(rules, values):
    """What the first of these rules that `values` breaks says; None when they keep them all."""
    for rule in rules:
        if 'matches' in rule:kept=Draft202012Validator(rule['matches']).is_valid(values)
        else:
            low,high=(values.get(key) for key in rule.get('below') or rule['at_most'])
            kept=low is None or high is None or (low<high if 'below' in rule else low<=high)
        if not kept:return rule['message']
    return None


def parameter_schema(name, *, component=True):
    spec=CALCULATIONS[name];properties=copy.deepcopy(spec['parameters'])
    if component and len(spec['columns'])>1:properties['component']={'enum':spec['columns']}
    return {'type':'object','additionalProperties':False,'properties':properties,
            'required':['weights'] if name=='linear_combination' else ['maturity_at'] if name=='time_to_maturity' else ['expression'] if name=='formula' else []}


def resolve_parameters(name, parameters):
    schema=parameter_schema(name)
    error=next(Draft202012Validator(schema).iter_errors(parameters),None)
    if error:raise ValueError('Invalid '+name+' parameters: '+error.message)
    result=copy.deepcopy(parameters)
    for key,spec in schema['properties'].items():
        if 'default' in spec:result.setdefault(key,spec['default'])
    if any(isinstance(v,(int,float)) and not math.isfinite(v) for v in result.values()):raise ValueError('Parameters must be finite.')
    broken=broken_rule(CALCULATIONS[name].get('rules',()),result)
    if broken:raise ValueError(broken)
    if name=='vwap':
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        try:ZoneInfo(result['timezone'])
        except (ZoneInfoNotFoundError,ValueError) as exc:raise ValueError('VWAP timezone must be an IANA timezone.') from exc
    if name=='wma' and 'weights' in result:
        if len(result['weights'])!=result['period'] or not all(math.isfinite(v) for v in result['weights']) or sum(result['weights'])<=0:
            raise ValueError('WMA requires period finite weights with a positive sum.')
    if name=='linear_combination' and not all(math.isfinite(v) for v in result['weights'].values()):
        raise ValueError('Linear combination requires finite weights and at least one nonzero weight.')
    if name=='formula':
        from .formula import check
        result['steps']=check(result)
    return result


def describe(name):
    spec=CALCULATIONS[name]
    return {**copy.deepcopy(spec),'parameters':parameter_schema(name)}


INTEGRATION_DOCUMENTATION = """
Option strategies are published in the options category: covered_call, protective_put,
collar, bull_call_spread, bear_put_spread, bull_put_spread, bear_call_spread,
long_straddle, long_strangle, iron_condor, call_butterfly. Discover their exact
parameters and leg roles in strategy_template; never substitute stock prices for
option premiums or infer a contract from an underlying ticker. Contract terms are
explicit: right, strike, common expiry with timezone, underlying and multiplier.
Quoted basket value uses signed leg ratios times multipliers. Entry compares it
to a maximum value (negative means required credit); exits use account-currency
P/L or days before expiry. These templates are fixed-ratio baskets, not automatically
price-balanced pairs. Set contract terms together in Settings before backtesting.
Calculator executes installed option intrinsic formulas maximum(spot - strike, 0)
or maximum(strike - spot, 0), and signed linear basket values. These formulas
use its existing expression support. Intrinsic values are not pre-expiry trade prices.
Quote replay requires a published source and explicit mapping for every contract;
missing premiums stay unavailable. Paper-only lifecycle excludes exercise, early
assignment, automatic rolls and margin/collateral simulation. Zero quotes are valid
only for explicitly declared option legs. QuantLib Calculator separately owns
European model valuation/Greeks; do not confuse those with observed quotes.

Attas Calculator is an independent Pulser, separate from raw DataSources and
StrategyProducer. Discover it using Plaza's existing Pulser search for pulse_name
calculate, then inspect supported_pulses.calculate.input_schema.oneOf. Each variant
publishes its calculation_name, required input roles, parameter JSON schema,
output columns, units and warm-up via x-attas-calculation. Use the selected agent's
published schema as authority; do not assume a fixed RSI/Bollinger-only catalog.
calculate accepts calculation_name, data_source:{agent_id,pulse_name,parameters},
mapping:{rows,value or inputs:{role:field_path},instrument,timestamp,session},
Mapping is mandatory: rows must be present (empty string for a root array), and
every required role must have an explicit field path. Never substitute close for
last or adjustedClose unless the caller explicitly selects that mapping.
parameters, result_type:scalar|matrix, optional instrument and pushed data.
Scalar selects the latest value; multi-output scalar requires parameters.component.
Matrices keep input row alignment and null warm-up/gap results. Mapped timestamps
rise strictly: ISO 8601 instants with a UTC offset, epoch seconds, or calendar dates
(a daily bar's 2026-12-02 is that day's UTC midnight).
Installed plans bind named factors as {transform:calculation_name,
inputs:{role:factor_alias},parameters:{...}}. Select a component for multi-output
named factors. Raw field factors bind {source:declared_source_id,field:published_field}.
Calculator owns calculation definitions, input windows, results and stream delivery.
StrategyProducer consumes those results and evaluates separate in/out rules
{linear:{factor_alias:weight,...},operator:lt|gt|...,value:threshold}. Nonzero inputs
must be available; zero weights are ignored. Weights retain original units, so
explicitly choose normalization when combining different units.
The installed Strategy Monitor Phema uses the selected Calculator's schemas to add
and remove calculations, map their inputs, edit parameters/output components, and
set independent in/out weights and thresholds in the top-right settings dialog.
Strategy Producer publishes categorized strategy templates in the strategy_template Pulse
input_schema.oneOf variants, each carrying x-attas-strategy with its id, version,
parameter schema, calculations, description, category and markets. Discover these using the
existing Pulser schema mechanism. Invoke strategy_template with strategy_id,
template_id and parameters to retrieve an owner-scoped editable draft. It does not
register, update or start a strategy. The monitor Settings loader retrieves these
templates, lets users review required source mappings and then uses strategy_update
on Apply. Saved strategy settings reload through strategy_configuration.
Templates: moving_average_crossover, momentum, channel_breakout,
rsi_mean_reversion, bollinger_mean_reversion, volatility_squeeze_breakout, vwap,
pairs_trading, calendar_spread, intermarket_spread, fx_forward_basis, fx_carry, interest_rate_spread, sentiment_momentum, sentiment_acceleration,
sentiment_breakout, news_overreaction, relative_sentiment_pairs, analyst_consensus,
earnings_reaction and macro_sentiment.
Sentiment templates are categorized as news_sentiment. Calculator owns sentiment_window,
sentiment_consensus and sentiment_age, using analyzed_at as availability. AnalystDataSource
publishes analyst.strategy_sentiments, mandatory opinion mappings and a read-only polling
input. mode=poll with schema=analyst.sentiments.v1 reads persisted opinions without creating
collection jobs or invoking personas. Deduplicate event/persona identities; combine personas
within events before averaging events. Confidence is required to qualify an opinion; unknown
confidence never silently becomes one. Topic filters use explicit headline keywords for
earnings/macro, not an invented event classifier. Historical backfills analyzed today cannot
be used for entries before today. Summaries become available after the window ends and
analysis completes. Templates default to news rows; window summaries are an explicit choice.
Joint strategies use scope=joint and one primary instrument; fixed sources[].instrument bind references.
Category is persisted on Strategy Producer. The monitor can add mapped inputs, edit bounded scalar
expressions, choose exact/asof alignment, configure per-source max_age_seconds/max_skew_seconds,
and edit basket legs and optional accounting. Expressions stay in Calculator; source-published
mappings and provider credentials remain mandatory. Rate feeds need numeric timestamps, not
price fields. Rates use decimal/percent/futures_price conversion. Funding is accrued causally
from the prior known annual decimal factor and signed marked notional. Fees and slippage are
explicit; conversion_factor converts price P/L into report currency. Maturity signals an exit
and blocks entries. Rolls explicitly square and replace mapped contracts; no implicit continuous
contract or synthetic fill. Calculator publishes valid_until from each input age window; Producer
honors it. Backtest snapshots retain all contracts, source mappings, factors and accounting. Additional Calculator variants
are lag, donchian_channels (offset=1 excludes the current bar),
bollinger_bandwidth (fraction), spread (x - hedge_ratio*y), and price_ratio.
Chart indicators (each variant's description is its definition): bias (乖離率,
percent from the SMA), psy (心理線), williams_r (scale negative −100..0 or positive
0..100 as Taiwan shows W%R), cci, parabolic_sar (sar and direction ±1),
ichimoku (tenkan, kijun and lead spans as drawn on each bar), dmi (+DI, −DI, ADX,
ADXR), keltner_channels, supertrend (line, direction ±1, and up/down lines for
two colours), volume_ratio (Taiwan VR) and heikin_ashi (ha_open, ha_high, ha_low,
ha_close for candles). stochastic smoothing taiwan is the 台灣 KD: K and D start
at 50 and move 1/k_period and 1/d_period toward RSV and K each bar.
Fixed reference inputs declare sources[].instrument. Calculator fans those
observations into each primary ticker and aligns multi-input transforms at exact
timestamps; missing counterpart observations remain unavailable. Session VWAP
installed plans accept timezone and session_start; calculate still requires explicit
session labels. Use per-observation volume, not cumulative session volume.
Spread templates require a reference instrument, hedge ratio and explicit contract
multipliers in one accounting currency. execution_legs specifies instrument
($ticker for the primary), price_factor, signed ratio and multiplier. Producer
paper entry/exit receipts and before/after positions retain every leg. Manual
tickets may supply leg_prices keyed by each price_factor. Quantity denotes baskets;
partial exits scale both legs. P/L includes both legs and multipliers. Backtests use
one basket per entry and retain per-leg fill details. These are paper operations;
no broker orders, automatic futures roll or FX conversion is implied.
Monitor and Backtest tabs stay in the main view. Monitor Start selects manual paper execution: calculate every tick,
show all current outputs and signal values, highlight a met entry in red, then
owner-authenticated place_order opens the configured paper position and
square_position closes it. No live automatic fill is claimed in manual mode.
Settings uses Clear position and apply settings when positions remain. Its owner
confirmation selects square at fresh current prices (save closing trades/P&L) or
discard the current simulation without saving it. strategy_update accepts optional
position_resolution with mode, request_key, reviewed generation and nonzero
positions. The producer validates the replacement plan before atomically resolving
positions and updating settings. Keep the draft on cancellation or failed save;
do not clear positions in a separate prerequisite operation. Earlier runs and saved
backtest reports survive discard. This is a paper-only operation.
Offer resolution when any ticker is running, including when positions are all zero.
Both choices stop every ticker and leave the strategy stopped until explicit Start.
Discard clears the current shared run for all tickers, including flat tickers;
position_resolution.positions may be empty. Do not automatically resume on failure.
Automatic strategy_backtest uses the optional automatic object
{starts,periods,min_observations,max_observations,seed?} on factor_replay with
start/end bounds and one primary instrument. Calculator fetches one historical
snapshot, samples m distinct observed starts and n distinct observation counts,
then calculates all m × n isolated windows with fresh within-period warm-up.
Every strategy run starts flat. The seed and sampled plan are retained with the
saved batch snapshot. Bounds: m,n <=100; m × n <=400; m × n × maximum period
<=250000. Periods include warm-up and unavailable observations. Short history
fails explicitly. Independent/overlapping returns are summarized, not compounded.

strategy_backtest consumes factor_replay from Calculator with explicit historical
DataSource bindings, field mappings and supported tick/bar interval. Test period
selects start_end (inclusive UTC start, exclusive end), start_count (first N
observations on/after start) or end_count (last N before exclusive end). Count
modes require instrument, interval and observation_count (integer 1..10000).
Counts use actual distinct replay timestamps, including warm-up; source-owned
published date paths drive bounded history search. Short history and provider
limits are errors. Reports retain the requested and actual observed period.
It uses the saved strategy, one lot per entry, observed-price gross fills, retains
open positions at the end, and returns an UNSAVED temporary report. Only explicit
strategy_backtest_save(strategy_id, report_id) retains a report. New runs, execution
settings changes, simulation discard and monitor reload delete unsaved reports and
revoke pending results. Never label an automatically run result as saved.
strategy_backtest_history lists metadata for explicitly saved reports;
strategy_backtest_read retrieves a frozen report without consulting Calculator or
current sources. Save freezes strategy rules/parameters, Calculator specification
and calculation definitions, normalized historical input observations with timestamps,
all calculated rows (including warm-up), mappings, lineage, trades and P&L.
Reports have format attas.backtest/1 and source_mode snapshot; they remain readable
independently after changing/deleting the strategy or disconnecting data sources.
The monitor provides explicit Save, Delete unsaved, selection and report download.
Legacy automatic reports are unsaved; they cannot be saved without re-running to
capture their original historical inputs. Explicitly saved reports survive cleanup.
Preserve ticker parameters and the
Calculator reference. Reuse this installed renderer for producer strategy controls.
This catalog does not extend the separate pair-research backtest executor's fields.

Row-set calculations lay out rows a viewer's Terminal pushed; they are not strategy
factors and have their own pulse, calculate_rows (read supported_pulses.calculate_rows
.input_schema.oneOf; each variant's x-attas-calculation has kind rows). A request is
{calculation_name, mapping:{rows}, data, parameters, optional data_source for lineage};
the Calculator never fetches the rows. Fields are named inputs and nothing is evaluated.
rows_filter keeps rows meeting every condition {field, op: eq|ne|in|lt|le|gt|ge|is_null|
not_null, value}, with optional sort [{field, direction}], limit and output fields.
rows_pivot gives one row per key value with each category's value fields as
<category>_<field> columns, sorted by key; duplicates error|first|last|sum.
rows_totals groups by group_by fields, sums numeric sum fields (nulls ignored) and counts
rows into count_field, with optional sort and limit. rows_window keeps the count rows
whose numeric field is nearest center, an input a page binds (e.g. from a quote).
rows_resample merges price bars into size × unit bars (minute, hour, day, week,
month) counted in an IANA timezone from session_start, so intraday bars never span
two sessions: open first, high max, low min, close last, volume summed, count merged
rows; same field names out, bar start as timestamp. rows_studies runs up to 16 calculate
variants over named row fields in one call, columns named <id>_<column>, every study over
every row (exact warm-up) and only rows at or after from returned. rows_derive adds columns,
each one fixed operation on two numbers (add, subtract, multiply, divide, change_percent,
ratio_percent; right is a field or a constant value). rows_rank scores rows on up to 8
fields by percentile (prefer high or low, weights) and ranks them best first. rows_stats
gives count, min, max, mean, median, p25 and p75 per group; focus keeps one row's group
and says where that row stands against the median. rows_volume_curve averages intraday bars'
shares of each day's volume over the newest days trading days (only those ended by until),
in bucket_minutes buckets from session_start in an IANA timezone: one {time HH:MM, weight}
row per bucket, weights adding up to 1, as a VWAP order's volume curve. rows_pair_stats gives
every pair of instruments (or the pairs named) its correlation and covariance over 20, 60, 90
and 252 days of daily returns, folded on the days both have, and its hedge (beta, spread
z-score, half-life, ADF p-value). At most 5000 rows (rows_resample, rows_studies,
rows_volume_curve and rows_pair_stats take 20000). Results are {result_type: rows, result: [row objects], columns, shape, status,
details, lineage}. Chain them for layouts: filter first, then pivot, total or window.
"""

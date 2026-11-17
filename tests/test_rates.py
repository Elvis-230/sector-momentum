import pandas as pd
import pytest
from rates import parse_treasury_spread,rate_signal


def test_rate_cap_and_information_cutoff():
    spread=parse_treasury_spread('observation_date,T10Y2Y\n2026-11-12,-0.1\n2026-11-13,0.2\n2026-11-16,.\n')
    assert rate_signal(spread,'2026-11-13')['relative_tilt_cap']==.05
    assert rate_signal(spread,'2026-11-16')['relative_tilt_cap']==.10
    assert rate_signal(spread,'2026-11-16')['observation_date']=='2026-11-13'
    with pytest.raises(ValueError,match='recent'):
        rate_signal(spread,'2026-11-25')
    with pytest.raises(ValueError):
        parse_treasury_spread('date,T10Y2Y\n2026-11-12,garbage\n')


def test_live_portfolio_uses_five_percent_cap_when_inverted():
    import numpy as np
    import pandas_market_calendars as mcal
    from portfolio import build_portfolio
    from sector_tilt import ASSETS
    from strategy import SECTORS
    days=mcal.get_calendar('NYSE').schedule('2022-10-01','2024-01-04').index
    t=np.arange(len(days))[:,None]
    prices=pd.DataFrame(100*np.exp(t*np.linspace(.0001,.001,len(ASSETS))+np.sin(t)*.001),index=days,columns=ASSETS)
    b=pd.DataFrame([[.38,*([.62/10]*10)]],columns=SECTORS,index=pd.to_datetime(['2023-01-03']))
    r=build_portfolio(prices,b,treasury_spread=pd.Series(-.2,index=days))
    assert r['relative_tilt']==.05
    assert max(abs(f['effective_relative_adjustment']) for f in r['factors'])<=.05+1e-12
    assert sum(r['weights'].values())==pytest.approx(1)
    assert min(r['weights'].values())>0

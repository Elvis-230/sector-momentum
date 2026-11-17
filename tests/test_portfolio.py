import numpy as np
import pandas as pd
import pandas_market_calendars as mcal
import pytest
from portfolio import build_portfolio
from sector_tilt import ASSETS
from strategy import SECTORS


def test_budget_all_sectors_and_historical_cutoff():
    sessions=mcal.get_calendar('NYSE').schedule('2022-10-01','2024-01-04').index
    steps=np.arange(len(sessions))[:,None]
    prices=pd.DataFrame(100*np.exp(steps*np.linspace(.0001,.001,len(ASSETS))+np.sin(steps)*.001),index=sessions,columns=ASSETS)
    old=pd.Series(1/11,index=SECTORS)
    new=pd.Series([.38,*([.62/10]*10)],index=SECTORS)
    snapshots=pd.DataFrame([old,new],index=pd.to_datetime(['2023-01-03','2024-01-05']))
    spread=pd.Series(.2,index=sessions)
    result=build_portfolio(prices,snapshots,treasury_spread=spread,available_on='2024-01-05')
    previous=build_portfolio(prices,snapshots,treasury_spread=spread,available_on='2024-01-04')
    assert result['initial_investment']==100000
    assert set(result['weights'])==set(SECTORS)
    assert min(result['weights'].values())>0
    assert sum(result['weights'].values())==pytest.approx(1)
    assert sum(round(row['target_dollars']*100) for row in result['factors'])==10000000
    assert result['benchmark_available_date']=='2024-01-05'
    assert result['weights'] != previous['weights']
    # New preview weights must never leak into earlier historical signals.
    assert result['benchmark_comparison']==previous['benchmark_comparison']
    for m in result['benchmark_comparison']['metrics'].values():
        assert m['ending_value']==pytest.approx(100000*(1+m['total_return']))
    with pytest.raises(ValueError,match='positive'):
        build_portfolio(prices,snapshots,treasury_spread=spread,initial_investment=0)

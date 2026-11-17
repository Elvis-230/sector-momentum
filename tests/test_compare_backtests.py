import pytest
from compare_backtests import compare_saved_backtest


def sample():
    return {
        'equity_curve': [{'date':'2024-04-01','one_etf_rotation':.999,'SPY':.999},
                         {'date':'2024-04-02','one_etf_rotation':1.1,'SPY':1.02}],
        'rebalances':[{'signal_date':'2024-03-28','execution_date':'2024-04-01'}],
        'metrics':{'one_etf_rotation':{'cumulative_traded_fraction':1.},
                   'SPY':{'cumulative_traded_fraction':1.}},
    }


def test_saved_results_include_initial_cost_and_actual_turnover():
    result=compare_saved_backtest(sample())
    assert result['metrics']['one_etf_rotation']['total_return']==pytest.approx(.1)
    assert result['metrics']['one_etf_rotation']['max_drawdown']==pytest.approx(-.001)
    assert result['metrics']['SPY']['cumulative_traded_fraction']==1


def test_missing_turnover_fails_instead_of_inventing_value():
    data=sample()
    del data['metrics']['one_etf_rotation']['cumulative_traded_fraction']
    with pytest.raises(KeyError): compare_saved_backtest(data)


def test_missing_equity_fails_instead_of_copying_spy():
    data=sample()
    data['equity_curve'][1]['one_etf_rotation']=None
    with pytest.raises(ValueError): compare_saved_backtest(data)

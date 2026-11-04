import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, select, func
from strategy import SECTORS, calculate_factors, allocate_weights
from pipeline import run, prices_table, factors_table, audit_table


def sample():
    rng = np.random.default_rng(42)
    return pd.DataFrame(100*np.exp(np.cumsum(rng.normal(.001, .01, (300, 11)), axis=0)),
                        index=pd.bdate_range('2024-01-01', periods=300), columns=SECTORS)


def test_matches_professor_baseline():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location('professor', Path(__file__).parents[1]/'baseline/professor_strategy.py')
    baseline = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(baseline)
    p = sample()
    factors = calculate_factors(p)
    pd.testing.assert_series_equal(factors.composite_score, baseline.calculate_factor_scores(p), check_names=False)
    expected = baseline.allocate_weights(baseline.calculate_factor_scores(p))
    actual = allocate_weights(factors)
    assert actual.pop('CASH') == 0
    assert actual == pytest.approx(expected)


def test_momentum_skips_last_month():
    p = sample()
    expected = p.iloc[-22]/p.iloc[-253]-1
    np.testing.assert_allclose(calculate_factors(p).momentum_12_1, expected)
    p.iloc[-21:] *= 2
    np.testing.assert_allclose(calculate_factors(p).momentum_12_1, expected)


def test_all_cash_below_trend():
    p = sample()
    p.iloc[-1] = .01
    assert allocate_weights(calculate_factors(p)) == {'CASH': 1.0}


@pytest.mark.parametrize('kind', ['short', 'missing', 'zero', 'duplicate', 'constant', 'ticker'])
def test_bad_data_rejected(kind):
    p = sample()
    if kind == 'short': p = p.iloc[-252:]
    if kind == 'missing': p.iloc[-2, 0] = np.nan
    if kind == 'zero': p.iloc[-1, 0] = 0
    if kind == 'duplicate': p.index = pd.DatetimeIndex([p.index[0]]*len(p))
    if kind == 'constant': p.iloc[:, 0] = 100
    if kind == 'ticker': p = p.drop(columns=['XLK'])
    with pytest.raises(ValueError): calculate_factors(p)


def test_atomic_repeatable_audit():
    engine = create_engine('sqlite:///:memory:')
    p = sample()
    first = run(p, engine)
    assert run(p, engine) == first
    with engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(prices_table)) == 3300
        assert conn.scalar(select(func.count()).select_from(factors_table)) == 11
        assert conn.scalar(select(func.count()).select_from(audit_table)) == len(first['weights'])
        assert set(conn.execute(select(audit_table.c.execution_status)).scalars()) == {'DRY_RUN'}
    assert sum(first['weights'].values()) == pytest.approx(1)

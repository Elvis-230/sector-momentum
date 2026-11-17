"""Validated replacement for Brandon8886's refresh3.py from f764c17.

Real sector targets and performance are published together by refresh.main.
For saved quarterly/one-ETF comparisons use compare_backtests.py instead.
"""
from refresh import main as run_refresh_pipeline


if __name__ == '__main__':
    run_refresh_pipeline()

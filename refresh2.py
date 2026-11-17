"""Compatibility entry point for Brandon8886's comparing-refresh.py branch.

The original metric helper remains importable. Publication uses the validated
scheduled refresh instead of uploading placeholder allocations and factors.
"""
from performance import compute_spy_comparison
from refresh import main as run_refresh_pipeline


if __name__ == '__main__':
    run_refresh_pipeline()

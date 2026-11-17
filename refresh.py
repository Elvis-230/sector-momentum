"""After-close research refresh. Never executes broker orders."""
import json
import logging
import os
from datetime import datetime, timezone
from google.cloud import storage
from google.api_core.exceptions import NotFound, PreconditionFailed
from sqlalchemy import create_engine
from market_schedule import latest_completed_session
from pipeline import fetch_prices, run
from strategy import SECTORS
from performance import benchmark_comparison

log = logging.getLogger(__name__)
RESULT_SCHEMA_VERSION = 2


def read_current(blob):
    try:
        blob.reload()
        generation = blob.generation
        # Pin the read to the generation used for the eventual atomic replacement.
        data = json.loads(blob.download_as_text(if_generation_match=generation))
        return data, generation
    except NotFound:
        return {}, 0


def publish(bucket, result):
    """Atomic latest pointer; concurrent/late runs cannot roll dates backwards."""
    payload = json.dumps(result, allow_nan=False)
    archive = bucket.blob(f"history/{result['as_of']}.json")
    try:
        archive.upload_from_string(payload, content_type='application/json', if_generation_match=0)
    except PreconditionFailed:
        pass  # Keep the original historical research snapshot for this session.
    latest = bucket.blob('latest.json')
    for _ in range(3):
        try:
            previous, generation = read_current(latest)
            if (previous.get('as_of', '') > result['as_of'] or
                    (previous.get('as_of', '') == result['as_of'] and
                     previous.get('schema_version', 1) >= result.get('schema_version', 1))):
                log.info('Current results are already at least as recent: %s', previous['as_of'])
                return False
            latest.upload_from_string(payload, content_type='application/json',
                                      if_generation_match=generation)
            return True
        except PreconditionFailed:
            continue
    raise RuntimeError('Concurrent update prevented publication; retry the job')


def main():
    logging.basicConfig(level=logging.INFO)
    expected = latest_completed_session()
    bucket = storage.Client().bucket(os.environ['RESULTS_BUCKET'])
    current, _ = read_current(bucket.blob('latest.json'))
    if (current.get('as_of', '') > str(expected) or
            (current.get('as_of', '') == str(expected) and
             current.get('schema_version', 1) >= RESULT_SCHEMA_VERSION)):
        log.info('No update needed for %s (holiday/weekend or duplicate run)', expected)
        return
    # If the provider has not published the completed bar, fail and preserve prior results.
    history = fetch_prices(through_date=expected, include_spy=True)
    prices = history.loc[:, SECTORS]
    comparison = benchmark_comparison(prices, history['SPY'])
    engine = create_engine('sqlite:///:memory:')
    result = run(prices, engine)
    result['schema_version'] = RESULT_SCHEMA_VERSION
    result['benchmark_comparison'] = comparison
    result['updated_at'] = datetime.now(timezone.utc).isoformat()
    result['price_records'] = int(prices.notna().sum().sum())
    result['schedule'] = '5:30 PM America/New_York on weekdays; NYSE holidays skipped'
    changed = publish(bucket, result)
    log.info('Refresh complete: session=%s published=%s', result['as_of'], changed)

if __name__ == '__main__':
    main()

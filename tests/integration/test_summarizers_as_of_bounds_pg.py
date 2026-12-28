"""FEAT-REPLAY-001 D8 on a real Postgres: the production catalyst-news,
8-K and reflection-memory statements, bounded by a replay instant, run
against rows seeded in the schema's own tables.

The spec measured the unbounded news statement on a local Postgres 16:
with as_of 2026-11-16 08:45 ET it admitted headlines stamped 08:45:00,
16:30 and the next morning. These tests seed the same shape and read
what the bounded statements return.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
import sqlalchemy

import lib.agents.summarizers as s

NY = ZoneInfo('America/New_York')
AS_OF = datetime(2026, 11, 16, 8, 45, tzinfo=NY)
TICKER = 'ZZRPL'      # a ticker no other test writes


@pytest.fixture
def seeded(db_engine):
    with db_engine.begin() as conn:
        for table in ('news_sentiment', 'sec_filings', 'journal_entries'):
            conn.execute(sqlalchemy.text(f'DELETE FROM {table} WHERE ticker = :t'), {'t': TICKER})
        for at, title in ((datetime(2026, 11, 16, 8, 44, 59, tzinfo=NY), 'before'),
                          (datetime(2026, 11, 16, 8, 45, 0, tzinfo=NY), 'at the instant'),
                          (datetime(2026, 11, 16, 16, 30, tzinfo=NY), 'afternoon'),
                          (datetime(2026, 11, 17, 8, 0, tzinfo=NY), 'next morning')):
            conn.execute(sqlalchemy.text(
                "INSERT INTO news_sentiment (ticker, published_ts, title, relevance_score, "
                "overall_sentiment_score, overall_sentiment_label, topics) VALUES "
                "(:t, :ts, :title, 0.9, 0.2, 'Bullish', ARRAY['earnings'])"),
                {'t': TICKER, 'ts': at, 'title': title})
        for day in (date(2026, 11, 13), date(2026, 11, 16)):
            conn.execute(sqlalchemy.text(
                "INSERT INTO sec_filings (ticker, cik, accession_number, form, filing_date, items) "
                "VALUES (:t, '0000', :acc, '8-K', :d, ARRAY['8.01'])"),
                {'t': TICKER, 'acc': uuid.uuid4().hex[:18], 'd': day})
        vec = '[' + ','.join(['0.1'] * 768) + ']'
        for exit_ts, created_at, ret in (
                (AS_OF, datetime(2026, 11, 15, 10, tzinfo=NY), 1.0),
                (datetime(2026, 11, 16, 7, tzinfo=NY), datetime(2026, 11, 16, 9, tzinfo=NY), 2.0),
                (datetime(2026, 11, 13, 15, tzinfo=NY), datetime(2026, 11, 13, 16, tzinfo=NY), 3.0)):
            conn.execute(sqlalchemy.text(
                "INSERT INTO journal_entries (ticker, direction, entry_ts, exit_ts, entry_price, "
                "return_pct, created_at, embedding) VALUES (:t, 'CALL', :entry, :exit, 1.0, :ret, "
                ":created, CAST(:vec AS vector))"),
                {'t': TICKER, 'entry': datetime(2026, 11, 13, 10, tzinfo=NY), 'exit': exit_ts,
                 'ret': ret, 'created': created_at, 'vec': vec})
    yield
    with db_engine.begin() as conn:
        for table in ('news_sentiment', 'sec_filings', 'journal_entries'):
            conn.execute(sqlalchemy.text(f'DELETE FROM {table} WHERE ticker = :t'), {'t': TICKER})


def _events(result, kind):
    return [e for e in result['events'] if e['kind'] == kind]


def test_the_bounded_statements_on_postgres(seeded, monkeypatch):
    monkeypatch.setattr(s, '_query', s._query_strict)   # a failed statement raises here
    result = s.summarize_catalysts(TICKER, AS_OF)
    assert [e['name'] for e in _events(result, 'news_topic')] == ['before']
    assert [e['date'] for e in _events(result, 'sec_8k')] == ['2026-11-13']

    unbounded = s.summarize_catalysts(TICKER, date(2026, 11, 16))
    assert sorted(e['name'] for e in _events(unbounded, 'news_topic')) == [
        'afternoon', 'at the instant', 'before']   # the date-only window: the whole day
    assert [e['date'] for e in _events(unbounded, 'sec_8k')] == ['2026-11-13', '2026-11-16']

    refs = s.retrieve_similar_journal(TICKER, [0.1] * 768, k=5, as_of=AS_OF)
    assert [r.return_pct for r in refs] == [3.0]
    assert len(s.retrieve_similar_journal(TICKER, [0.1] * 768, k=5)) == 3

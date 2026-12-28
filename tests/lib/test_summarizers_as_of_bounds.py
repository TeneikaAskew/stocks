"""FEAT-REPLAY-001 D8: a replay instant bounds the catalyst news, the 8-K
filings and the reflection memory it reads.

Spec: docs/superpowers/specs/2026-11-17-feat-replay-001-full-pull-replay-r2.md
(Design 6). The query stub below evaluates exactly the predicate forms a
statement may hold (the merge base's and the bounded ones) over rows given
in the test, and raises on any other text, so a statement that changes
shape fails here rather than passing on an empty answer.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

import lib.agents.summarizers as s

NY = ZoneInfo('America/New_York')
AS_OF = datetime(2026, 11, 16, 8, 45, tzinfo=NY)
NEXT_DAY = datetime(2026, 11, 17, 8, 45, tzinfo=NY)


def _instant(value) -> datetime:
    if isinstance(value, datetime):
        return value
    text = str(value)
    if len(text) == 10:
        return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)
    return datetime.fromisoformat(text)


def _date(value) -> date:
    return value if isinstance(value, date) and not isinstance(value, datetime) else \
        date.fromisoformat(str(value)[:10])


class Stub:
    def __init__(self, news=(), filings=(), journal=()):
        self.news, self.filings, self.journal = list(news), list(filings), list(journal)
        self.seen: list = []

    def __call__(self, sql, params=None):
        params = params or {}
        self.seen.append((sql, dict(params)))
        if 'FROM economic_events' in sql or 'FROM earnings_calendar' in sql:
            return pd.DataFrame()
        if 'FROM news_sentiment' in sql:
            start = _instant(params['start'])
            if "published_ts <= CAST(:end AS timestamptz) + INTERVAL '23 hours 59 minutes'" in sql:
                end = _instant(params['end']) + timedelta(hours=23, minutes=59)
                keep = [r for r in self.news if start <= r['published_ts'] <= end]
            elif 'published_ts < CAST(:as_of AS timestamptz)' in sql:
                keep = [r for r in self.news if start <= r['published_ts'] < _instant(params['as_of'])]
            else:
                raise AssertionError(f'unexpected news statement: {sql}')
            return pd.DataFrame(keep, columns=['published_ts', 'title', 'topics', 'relevance_score',
                                               'overall_sentiment_score', 'overall_sentiment_label'])
        if 'FROM sec_filings' in sql:
            start = _date(params['start'])
            if 'filing_date <= CAST(:end AS date)' in sql:
                keep = [r for r in self.filings if start <= r['filing_date'] <= _date(params['end'])]
            elif 'filing_date < CAST(:session AS date)' in sql:
                keep = [r for r in self.filings if start <= r['filing_date'] < _date(params['session'])]
            else:
                raise AssertionError(f'unexpected filings statement: {sql}')
            return pd.DataFrame(keep, columns=['filing_date', 'form', 'items'])
        if 'FROM journal_entries' in sql:
            bounded = ('AND exit_ts < CAST(:as_of AS timestamptz) '
                       'AND created_at < CAST(:as_of AS timestamptz)')
            rows = self.journal
            if bounded in sql:
                cut = _instant(params['as_of'])
                rows = [r for r in rows if r['exit_ts'] < cut and r['created_at'] < cut]
            elif 'exit_ts' in sql or 'created_at' in sql:
                raise AssertionError(f'unexpected journal statement: {sql}')
            return pd.DataFrame([{k: r[k] for k in ('id', 'ticker', 'direction', 'return_pct')}
                                 | {'cosine_distance': 0.1} for r in rows],
                                columns=['id', 'ticker', 'direction', 'return_pct', 'cosine_distance'])
        raise AssertionError(f'unexpected statement: {sql}')


@pytest.fixture
def stub(monkeypatch):
    def install(**rows):
        q = Stub(**rows)
        monkeypatch.setattr(s, '_query', q)
        monkeypatch.setattr(s, '_query_strict', q)
        return q
    return install


def _headline(at, title):
    return {'published_ts': at, 'title': title, 'topics': ['earnings'], 'relevance_score': 0.9,
            'overall_sentiment_score': 0.2, 'overall_sentiment_label': 'Bullish'}


def _kinds(result) -> dict:
    out: dict = {}
    for c in result.get('events', []):
        out.setdefault(c.get('kind'), []).append(c)
    return out


def test_catalyst_news_stops_at_the_instant(stub):
    q = stub(news=[_headline(datetime(2026, 11, 16, 8, 44, 59, tzinfo=NY), 'before'),
                   _headline(datetime(2026, 11, 16, 8, 45, 0, tzinfo=NY), 'at the instant'),
                   _headline(datetime(2026, 11, 17, 8, 0, tzinfo=NY), 'next morning')])
    result = s.summarize_catalysts('SPY', AS_OF)
    names = [c['name'] for c in _kinds(result).get('news_topic', [])]
    assert len(names) == 1 and 'before' in names[0], result
    # the merge base's window admits all three
    base = Stub(news=q.news)
    rows = base("SELECT ... FROM news_sentiment WHERE ticker = :ticker "
                "AND published_ts >= CAST(:start AS timestamptz) "
                "AND published_ts <= CAST(:end AS timestamptz) + INTERVAL '23 hours 59 minutes'",
                {'start': str(AS_OF.date() - timedelta(days=3)), 'end': str(AS_OF)})
    assert len(rows) == 3


def _filing(day):
    return {'filing_date': day, 'form': '8-K', 'items': ['8.01']}


def test_same_day_filings_are_left_out_of_a_replay(stub):
    stub(filings=[_filing(date(2026, 11, 16))])
    left_out = s.summarize_catalysts('SPY', AS_OF)
    assert _kinds(left_out).get('sec_8k', []) == []
    stub(filings=[_filing(date(2026, 11, 16))])
    kept = s.summarize_catalysts('SPY', NEXT_DAY)
    assert [c['date'] for c in _kinds(kept).get('sec_8k', [])] == ['2026-11-16'], kept


def _entry(id_, exit_ts, created_at, ret):
    return {'id': id_, 'ticker': 'SPY', 'direction': 'CALL', 'return_pct': ret,
            'exit_ts': exit_ts, 'created_at': created_at}


def test_reflection_memory_stops_at_the_instant(stub):
    stub(journal=[
        _entry('closed-at-instant', AS_OF, datetime(2026, 11, 15, 10, tzinfo=NY), 1.0),
        _entry('written-after', datetime(2026, 11, 16, 7, tzinfo=NY),
               datetime(2026, 11, 16, 9, 0, tzinfo=NY), 2.0),
        _entry('day-before', datetime(2026, 11, 13, 15, tzinfo=NY),
               datetime(2026, 11, 13, 16, tzinfo=NY), 3.0),
    ])
    refs = s.retrieve_similar_journal('SPY', [0.1, 0.2], k=5, as_of=AS_OF)
    assert [r.id for r in refs] == ['day-before']


# The merge base's three statements (origin/main 0a98ed7cb), recorded by
# running them with the clock fixed at 2026-11-16 13:45Z.
BASE_NEWS = (
    "SELECT published_ts, title, topics, relevance_score,        overall_sentiment_score, "
    "overall_sentiment_label FROM news_sentiment WHERE ticker = :ticker   AND published_ts >= "
    "CAST(:start AS timestamptz)   AND published_ts <= CAST(:end AS timestamptz) + INTERVAL "
    "'23 hours 59 minutes'   AND relevance_score >= 0.7   AND topics && ARRAY['mergers_and_"
    "acquisitions','earnings','ipo','economy_monetary']::TEXT[] ORDER BY published_ts DESC LIMIT 6")
BASE_SEC = (
    "SELECT filing_date, form, items FROM sec_filings WHERE ticker = :ticker   AND form = '8-K'"
    "   AND filing_date >= CAST(:start AS date)   AND filing_date <= CAST(:end AS date)   AND "
    "items && ARRAY['1.01','2.01','5.02','7.01','8.01']::TEXT[] ORDER BY filing_date DESC LIMIT 5")
BASE_JOURNAL = (
    "SELECT id::text AS id, ticker, direction, return_pct,        (embedding <=> CAST(:vec AS "
    "vector)) AS cosine_distance FROM journal_entries WHERE embedding IS NOT NULL AND ticker = "
    ":ticker AND user_email IS NULL ORDER BY embedding <=> CAST(:vec AS vector) ASC LIMIT :k")


@pytest.mark.parametrize('as_of', [None, date(2026, 11, 16)])
def test_no_instant_changes_nothing(stub, monkeypatch, as_of):
    class Fixed(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 11, 16, 13, 45, tzinfo=timezone.utc)
    monkeypatch.setattr(s, 'datetime', Fixed)
    q = stub()
    s.summarize_catalysts('SPY', as_of)
    bounded = [(sql, p) for sql, p in q.seen if 'news_sentiment' in sql or 'sec_filings' in sql]
    assert bounded == [
        (BASE_NEWS, {'ticker': 'SPY', 'start': '2026-11-13', 'end': '2026-11-16'}),
        (BASE_SEC, {'ticker': 'SPY', 'start': '2026-11-11', 'end': '2026-11-16'}),
    ]
    q.seen.clear()
    s.retrieve_similar_journal('SPY', [0.1, 0.2], k=5)
    assert [sql for sql, _ in q.seen] == [BASE_JOURNAL]
    assert set(q.seen[0][1]) == {'vec', 'ticker', 'k'}


def test_the_orchestrator_passes_its_instant_to_the_reflection_memory():
    import inspect

    from lib.agents import orchestrator

    src = inspect.getsource(orchestrator)
    assert 'retrieve_similar_journal(ticker, query_embedding, k=5, as_of=' in src

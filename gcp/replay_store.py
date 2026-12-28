"""The replay store's run context, table map and write fence (FEAT-REPLAY-001).

Spec: docs/superpowers/specs/2026-11-17-feat-replay-001-full-pull-replay-r2.md,
Design 1 and 2.

A replay run is named by its run id. While a run is set, every DBAPI
connection gcp.database and lib.agents.model_routing.connect() hand out is
wrapped by `fence`, whose cursors refuse, before the statement reaches the
driver, any write whose target is not in schema replay or a temporary
table. With no run set nothing here is consulted and the drivers' own
objects are handed out.

This is the one module that reads REPLAY_RUN_ID. Every other module asks
`current_run()`. The command line of gcp.replay_full_pull holds its run
with `run_context` instead of the environment.

The bucket adapter writes only under replay/v1/ and reads only there and
under premarket-as-read/v1/ (the refresh run's own reads).
"""
from __future__ import annotations

import logging
import os
import re
import threading
from contextlib import contextmanager
from typing import Optional

logger = logging.getLogger(__name__)

RUN_ENV = 'REPLAY_RUN_ID'
RUN_ID_RE = re.compile(r'^[a-z][a-z0-9-]{2,56}$')

REPLAY_SCHEMA = 'replay'
# live table -> its mirror in schema replay
MIRRORS: dict[str, str] = {
    'market_data_intraday': 'replay.intraday_bars',
    'intraday_bar_flags': 'replay.intraday_bar_flags',
    'intraday_bar_flag_coverage': 'replay.intraday_bar_flag_coverage',
    'premarket_analysis': 'replay.premarket_analysis',
    'premarket_analysis_history': 'replay.premarket_analysis_history',
    'strat_levels': 'replay.strat_levels',
    'insight_runs': 'replay.insight_runs',
    'insight_reports': 'replay.insight_reports',
    'insight_reports_history': 'replay.insight_reports_history',
}
REPLAY_TABLES: tuple[str, ...] = (
    'replay.runs', 'replay.pulls', 'replay.premarket', *MIRRORS.values())

OBJECT_PREFIX = 'replay/v1'
AS_READ_PREFIX = 'premarket-as-read/v1'

# The premarket reads of a session (spec Design 4): the 08:20 and 09:20
# refreshes' reads and the nightly's 09:30 read.
READ_KINDS = ('refresh_0820', 'refresh_0920', 'nightly_0930')


class ReplayConfigError(ValueError):
    """A replay was started wrong: a malformed run id, a run id that
    conflicts with the one in force, a missing setting."""


class ReplayWriteRefused(RuntimeError):
    """A write under a replay run named a target outside schema replay, or
    a statement the fence cannot classify. Never caught by a broad handler:
    every `except Exception` on a replay path re-raises it."""

    def __init__(self, statement: str, targets: tuple, where: str):
        self.statement = statement
        self.targets = tuple(targets) if targets is not None else ()
        self.where = where
        shown = ', '.join(self.targets) if targets is not None else 'unclassifiable'
        super().__init__(
            f'replay write refused at {where}: target {shown} is outside schema '
            f'{REPLAY_SCHEMA}: {statement[:200]!r}')

    def __reduce__(self):
        return (type(self), (self.statement, self.targets, self.where))


class ReplayRowMissing(LookupError):
    """A row the run should hold is not there (the fix or the brief was not
    run for it): never read as 'no data'."""


# -- the run context ------------------------------------------------------------

_held: list[str] = []
_held_lock = threading.Lock()


def _valid(run_id: str) -> str:
    if not isinstance(run_id, str) or not RUN_ID_RE.match(run_id):
        raise ReplayConfigError(
            f'replay run id {run_id!r} does not match {RUN_ID_RE.pattern}')
    return run_id


def _env_run() -> Optional[str]:
    raw = os.environ.get(RUN_ENV)
    if raw is None or not raw.strip():
        return None
    return _valid(raw)


def current_run() -> Optional[str]:
    """The run `run_context` holds, else REPLAY_RUN_ID read on each call.
    Blank is no run; a value that is not a run id raises ReplayConfigError."""
    if _held:
        return _held[-1]
    return _env_run()


@contextmanager
def run_context(run_id: str):
    """Hold `run_id` for the extent of the block: `current_run()` returns it
    and every connection made inside it is fenced. Refuses a malformed id
    and a REPLAY_RUN_ID set to another run."""
    _valid(run_id)
    env = _env_run()
    if env is not None and env != run_id:
        raise ReplayConfigError(
            f'{RUN_ENV} is {env!r} while the command names run {run_id!r}')
    with _held_lock:
        _held.append(run_id)
    try:
        yield run_id
    finally:
        with _held_lock:
            _held.pop()


def replay_table(live: str) -> str:
    """The schema replay mirror of a live table. KeyError for a table with
    no mirror."""
    return MIRRORS[live]


# -- the run's own reads ----------------------------------------------------------

_PREMARKET_VALUES = (
    'pre_high', 'pre_low', 'pre_vwap', 'pre_volume', 'gap_pct', 'pre_range_atr',
    'pre_fetched_at', 'pre_excluded_stale_prints', 'pre_excluded_spikes',
    'pre_filter_status', 'pre_filter_params')
READ_PREMARKET_SQL = (
    "SELECT status, " + ", ".join(_PREMARKET_VALUES) + " FROM replay.premarket "
    "WHERE replay_run_id = :r AND ticker = :t AND date = :d AND read_kind = :k"
)
READ_LEVEL_BASIS_SQL = (
    "SELECT level_basis FROM replay.premarket_analysis "
    "WHERE replay_run_id = :r AND ticker = :t AND analysis_date = :d"
)


def read_premarket(query_fn, run_id: str, ticker: str, session, read_kind: str) -> Optional[dict]:
    """The session premarket the run's fix computed for `read_kind`, in the
    shape lib.strat_levels.premarket_snapshot_from_row returns. None when the
    row says no_premarket_bars (the session had no premarket bar before the
    cutoff); ReplayRowMissing when there is no row. `query_fn` must raise on
    failure (gcp.database.query_to_dataframe_strict)."""
    import json  # noqa: PLC0415

    from lib.strat_levels import premarket_snapshot_from_row  # noqa: PLC0415

    if read_kind not in READ_KINDS:
        raise ReplayConfigError(f'read kind {read_kind!r} is not one of {READ_KINDS}')
    frame = query_fn(READ_PREMARKET_SQL, {'r': run_id, 't': ticker, 'd': session, 'k': read_kind})
    if frame is None or frame.empty:
        raise ReplayRowMissing(
            f'replay.premarket holds no {read_kind} row for run {run_id} {ticker} {session}: '
            'run `fix` for the run first')
    row = frame.iloc[0].to_dict()
    if row['status'] == 'no_premarket_bars':
        return None
    params = row.get('pre_filter_params')
    if isinstance(params, str):
        row['pre_filter_params'] = json.loads(params)
    return premarket_snapshot_from_row(row, session)


def read_level_basis(query_fn, run_id: str, ticker: str, session) -> dict:
    """The level_basis of the run's canonical replay.premarket_analysis row
    for the ticker and session; ReplayRowMissing when there is none."""
    import json  # noqa: PLC0415

    frame = query_fn(READ_LEVEL_BASIS_SQL, {'r': run_id, 't': ticker, 'd': session})
    if frame is None or frame.empty or frame.iloc[0]['level_basis'] is None:
        raise ReplayRowMissing(
            f'replay.premarket_analysis holds no level basis for run {run_id} {ticker} {session}: '
            'run the replay brief for the session first')
    basis = frame.iloc[0]['level_basis']
    return json.loads(basis) if isinstance(basis, str) else dict(basis)


# -- the statement classifier --------------------------------------------------

_IDENT = 'ident'      # an unquoted identifier or keyword, folded to lower case
_QIDENT = 'qident'    # a quoted identifier, its case kept: never a keyword
_STRING = 'string'
_PUNCT = 'punct'

# Statements whose first keyword reads or controls the session only.
_READ_LEADS = frozenset({
    'select', 'with', 'values', 'table', 'show', 'set', 'reset', 'begin', 'start',
    'commit', 'end', 'rollback', 'abort', 'savepoint', 'release', 'explain',
    'fetch', 'close', 'declare', 'move',
})
_WRITE_LEADS = frozenset({
    'insert', 'update', 'delete', 'merge', 'truncate', 'copy', 'create', 'alter', 'drop',
})
# Statements the fence cannot see into, refused under a run.
_UNCLASSIFIABLE_LEADS = frozenset({
    'do', 'call', 'execute', 'prepare', 'refresh', 'vacuum', 'cluster', 'reindex',
    'grant', 'revoke', 'comment', 'lock', 'notify', 'listen', 'unlisten', 'load',
    'import', 'security', 'discard', 'checkpoint', 'analyze', 'analyse', 'reassign',
    'deallocate',
})
_CREATE_MODIFIERS = frozenset({
    'or', 'replace', 'temp', 'temporary', 'unlogged', 'global', 'local', 'materialized',
    'unique', 'recursive', 'trusted', 'procedural', 'default', 'constraint',
})
_TEMP_WORDS = frozenset({'temp', 'temporary'})
# The transaction control a statement's first keyword makes (ROLLBACK TO
# SAVEPOINT counted as a rollback: the fence then forgets more, never less).
_TRANSACTION_EVENTS = {'begin': 'begin', 'start': 'begin', 'commit': 'commit', 'end': 'commit',
                       'rollback': 'rollback', 'abort': 'rollback'}


def _tokens(sql: str) -> list[tuple[str, str]]:
    """The statement text as (kind, text) tokens: unquoted identifiers and
    keywords folded to lower case as Postgres folds them, a quoted
    identifier without its quotes and with its case kept, string literals
    with their content, single punctuation characters. Comments are dropped
    and a dollar-quoted body is one string token. A Unicode-escaped string
    or identifier (U&'...', U&"...") cannot be read."""
    out: list[tuple[str, str]] = []
    i, n = 0, len(sql)
    while i < n:
        c = sql[i]
        if c.isspace():
            i += 1
        elif sql.startswith('--', i):
            j = sql.find('\n', i)
            i = n if j < 0 else j + 1
        elif sql.startswith('/*', i):
            depth, i = 1, i + 2
            while i < n and depth:
                if sql.startswith('/*', i):
                    depth, i = depth + 1, i + 2
                elif sql.startswith('*/', i):
                    depth, i = depth - 1, i + 2
                else:
                    i += 1
        elif c == "'" or (c in 'eE' and i + 1 < n and sql[i + 1] == "'"):
            escapes = c in 'eE'
            i += 2 if escapes else 1
            buf = []
            while i < n:
                if escapes and sql[i] == '\\' and i + 1 < n:
                    buf.append(sql[i + 1])
                    i += 2
                elif sql[i] == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        buf.append("'")
                        i += 2
                    else:
                        i += 1
                        break
                else:
                    buf.append(sql[i])
                    i += 1
            out.append((_STRING, ''.join(buf)))
        elif c == '"':
            j = i + 1
            buf = []
            while j < n:
                if sql[j] == '"':
                    if j + 1 < n and sql[j + 1] == '"':
                        buf.append('"')
                        j += 2
                        continue
                    break
                buf.append(sql[j])
                j += 1
            out.append((_QIDENT, ''.join(buf)))
            i = j + 1
        elif c == '$':
            m = re.match(r'\$([A-Za-z_][A-Za-z0-9_]*)?\$', sql[i:])
            if m:
                tag = m.group(0)
                end = sql.find(tag, i + len(tag))
                end = n if end < 0 else end
                out.append((_STRING, sql[i + len(tag):end]))
                i = end + len(tag)
            else:
                j = i + 1
                while j < n and sql[j].isdigit():
                    j += 1
                out.append((_PUNCT, sql[i:j]))
                i = j
        elif c in 'uU' and sql.startswith('&', i + 1) and sql[i + 2:i + 3] in ('"', "'"):
            raise _Unclassifiable
        elif c.isalpha() or c == '_':
            j = i + 1
            while j < n and (sql[j].isalnum() or sql[j] in '_$'):
                j += 1
            out.append((_IDENT, sql[i:j].lower()))
            i = j
        else:
            out.append((_PUNCT, c))
            i += 1
    return out


class _Unclassifiable(Exception):
    pass


class _Classified:
    __slots__ = ('targets', 'temp_created', 'temp_dropped', 'temp_commit_drop', 'events')

    def __init__(self):
        self.targets: list[str] = []
        self.temp_created: set[str] = set()
        self.temp_dropped: set[str] = set()
        # Temporary tables created ON COMMIT DROP, gone at their commit.
        self.temp_commit_drop: set[str] = set()
        # Transaction control in statement order: 'begin', 'commit', 'rollback'.
        self.events: list[str] = []


def _name_at(toks, i) -> tuple[str, int]:
    """The (possibly qualified) relation name starting at token i, and the
    index after it."""
    if i >= len(toks) or toks[i][0] not in (_IDENT, _QIDENT):
        raise _Unclassifiable
    parts = [toks[i][1]]
    i += 1
    while (i + 1 < len(toks) and toks[i] == (_PUNCT, '.')
           and toks[i + 1][0] in (_IDENT, _QIDENT)):
        parts.append(toks[i + 1][1])
        i += 2
    if any('.' in part or not part for part in parts):
        raise _Unclassifiable   # "replay.x" is one name in public, not replay.x
    return '.'.join(parts), i


def _regclass_name(text: str) -> str:
    """The relation a regclass string names (nextval('...')), read as
    Postgres reads it: unquoted parts folded, quoted parts kept."""
    toks = _tokens(text)
    name, j = _name_at(toks, 0)
    if j != len(toks):
        raise _Unclassifiable
    return name


def _skip(toks, i, *words) -> int:
    while i < len(toks) and toks[i][0] == _IDENT and toks[i][1] in words:
        i += 1
    return i


def _skip_if_exists(toks, i) -> int:
    if i < len(toks) and toks[i] == (_IDENT, 'if'):
        i = _skip(toks, i + 1, 'not')
        if i < len(toks) and toks[i] == (_IDENT, 'exists'):
            return i + 1
        raise _Unclassifiable
    return i


def _names_list(toks, i) -> tuple[list[str], int]:
    names = []
    while True:
        i = _skip(toks, i, 'only')
        name, i = _name_at(toks, i)
        names.append(name)
        if i < len(toks) and toks[i] == (_PUNCT, '*'):
            i += 1
        if i < len(toks) and toks[i] == (_PUNCT, ','):
            i += 1
            continue
        return names, i


def _word(toks, i) -> Optional[str]:
    return toks[i][1] if 0 <= i < len(toks) and toks[i][0] == _IDENT else None


def _statements(toks):
    current = []
    for t in toks:
        if t == (_PUNCT, ';'):
            if current:
                yield current
            current = []
        else:
            current.append(t)
    if current:
        yield current


def _lead(stmt) -> Optional[str]:
    for kind, text in stmt:
        if (kind, text) == (_PUNCT, '('):
            continue
        return text if kind == _IDENT else None
    return None


def _classify_each(sql: str) -> list[_Classified]:
    """One _Classified for each statement of the text, in order."""
    out = []
    for stmt in _statements(_tokens(sql)):
        lead = _lead(stmt)
        if lead is None or lead in _UNCLASSIFIABLE_LEADS:
            raise _Unclassifiable
        if lead not in _READ_LEADS and lead not in _WRITE_LEADS:
            raise _Unclassifiable
        result = _Classified()
        if lead in _TRANSACTION_EVENTS:
            result.events.append(_TRANSACTION_EVENTS[lead])
        _scan(stmt, result)
        out.append(result)
    return out


def _classify(sql: str) -> _Classified:
    """Every statement of the text taken together (write_targets)."""
    result = _Classified()
    for part in _classify_each(sql):
        result.targets.extend(part.targets)
        result.temp_created |= part.temp_created
        result.temp_dropped |= part.temp_dropped
        result.temp_commit_drop |= part.temp_commit_drop
        result.events.extend(part.events)
    return result


def _on_commit_drop(toks, i) -> bool:
    return any(_word(toks, k) == 'on' and _word(toks, k + 1) == 'commit'
               and _word(toks, k + 2) == 'drop' for k in range(i, len(toks)))


def _scan(t, result: _Classified) -> None:
    for i, (kind, text) in enumerate(t):
        if kind == _STRING:
            continue
        prev = _word(t, i - 1)
        if kind == _IDENT and text in ('nextval', 'setval') and t[i + 1:i + 2] == [(_PUNCT, '(')]:
            arg = t[i + 2] if i + 2 < len(t) else None
            if not arg or arg[0] != _STRING:
                raise _Unclassifiable
            result.targets.append(_regclass_name(arg[1]))
            continue
        if kind != _IDENT:
            continue
        if text == 'insert' and _word(t, i + 1) == 'into':
            name, _ = _name_at(t, i + 2)
            result.targets.append(name)
        elif text == 'merge' and _word(t, i + 1) == 'into':
            name, _ = _name_at(t, i + 2)
            result.targets.append(name)
        elif text == 'delete' and prev != 'on':
            if _word(t, i + 1) != 'from':
                if prev in ('then', 'grant', 'revoke', ','):
                    continue   # MERGE ... THEN DELETE acts on the MERGE target
                raise _Unclassifiable
            name, _ = _name_at(t, _skip(t, i + 2, 'only'))
            result.targets.append(name)
        elif text == 'update' and prev not in ('for', 'key', 'do', 'on', 'then', 'no', ','):
            j = _skip(t, i + 1, 'only')
            name, j = _name_at(t, j)
            if _word(t, j) == 'as':
                j += 1
            if _word(t, j) not in ('set', None) and _word(t, j + 1) == 'set':
                j += 1
            if _word(t, j) != 'set':
                raise _Unclassifiable
            result.targets.append(name)
        elif text == 'truncate':
            names, _ = _names_list(t, _skip(t, i + 1, 'table'))
            result.targets.extend(names)
        elif text == 'copy' and (i == 0 or prev is None):
            if t[i + 1:i + 2] == [(_PUNCT, '(')]:
                continue   # COPY (query) TO: the query is scanned on its own
            name, j = _name_at(t, i + 1)
            if t[j:j + 1] == [(_PUNCT, '(')]:
                depth = 0
                while j < len(t):
                    if t[j] == (_PUNCT, '('):
                        depth += 1
                    elif t[j] == (_PUNCT, ')'):
                        depth -= 1
                        if depth == 0:
                            j += 1
                            break
                    j += 1
            direction = _word(t, j)
            if direction == 'from':
                result.targets.append(name)
            elif direction != 'to':
                raise _Unclassifiable
        elif text == 'into' and prev not in ('insert', 'merge'):
            j = i + 1
            temp = _word(t, j) in _TEMP_WORDS
            j = _skip(t, j, 'temp', 'temporary', 'unlogged', 'table')
            name, _ = _name_at(t, j)
            result.targets.append(name)
            if temp:
                result.temp_created.add(name)
        elif text == 'create' and prev is None:
            j = i + 1
            words = set()
            while _word(t, j) in _CREATE_MODIFIERS:
                words.add(_word(t, j))
                j += 1
            obj = _word(t, j)
            if obj is None:
                raise _Unclassifiable
            j = _skip(t, j + 1, 'concurrently')
            if obj == 'index':
                while j < len(t) and _word(t, j) != 'on':
                    j += 1
                name, _ = _name_at(t, _skip(t, j + 1, 'only'))
            else:
                if obj == 'foreign':
                    j = _skip(t, j, 'table', 'data', 'wrapper')
                name, _ = _name_at(t, _skip_if_exists(t, j))
            result.targets.append(name)
            if obj == 'table' and words & _TEMP_WORDS:
                result.temp_created.add(name)
                if _on_commit_drop(t, j):
                    result.temp_commit_drop.add(name)
        elif text in ('alter', 'drop') and prev is None:
            j = i + 1
            obj = _word(t, j)
            if obj is None:
                raise _Unclassifiable
            j = _skip(t, j + 1, 'materialized', 'view', 'table', 'concurrently', 'foreign')
            if obj == 'default':
                raise _Unclassifiable
            j = _skip_if_exists(t, j)
            if text == 'drop':
                names, _ = _names_list(t, j)
                result.targets.extend(names)
                if obj == 'table':
                    result.temp_dropped.update(names)
            else:
                name, _ = _name_at(t, _skip(t, j, 'only'))
                result.targets.append(name)


def write_targets(sql: str) -> Optional[tuple[str, ...]]:
    """The relations a statement writes, lower case, as written (schema
    kept): () for a read, None when it cannot be classified. Comments,
    string literals and dollar-quoted bodies are not read for verbs; a
    data-modifying CTE is."""
    try:
        return tuple(_classify(sql).targets)
    except _Unclassifiable:
        return None


def _allowed(target: str, temp_tables) -> bool:
    parts = target.split('.')
    if len(parts) == 2 and parts[0] == REPLAY_SCHEMA and parts[1]:
        return True
    if len(parts) == 2 and parts[0] == 'pg_temp' and parts[1]:
        return True
    return len(parts) == 1 and target in temp_tables


def _check(sql: str, temp_tables, where: str) -> _Classified:
    """Refuse the text unless every statement, in order, writes only
    replay.<name>, pg_temp.<name> or a temporary table that exists when it
    runs: one created by an earlier statement (or the statement itself)
    and not dropped since. Returns the text's net effect: the temporary
    tables it leaves created (those of them ON COMMIT DROP) and dropped."""
    try:
        parts = _classify_each(sql)
    except _Unclassifiable:
        raise ReplayWriteRefused(sql, None, where) from None
    targets = [t for part in parts for t in part.targets]
    events = [e for part in parts for e in part.events]
    if events and (any(part.temp_created for part in parts)
                   or any(not _allowed(t, frozenset()) for t in targets)):
        # One text that ends or opens a transaction and creates or writes a
        # temporary table: which name exists when is not known here.
        raise ReplayWriteRefused(sql, None, where)
    before = set(temp_tables)
    temps, created, commit_drop = set(before), set(), set()
    refused: list[str] = []
    for part in parts:
        here = temps | part.temp_created
        refused.extend(t for t in part.targets if not _allowed(t, here) and t not in refused)
        gone = part.temp_dropped - part.temp_created
        temps = (temps | part.temp_created) - gone
        created = (created | part.temp_created) - gone
        commit_drop = ((commit_drop - part.temp_created) | part.temp_commit_drop) - gone
    if refused:
        raise ReplayWriteRefused(sql, tuple(refused), where)
    found = _Classified()
    found.targets = targets
    found.events = events
    found.temp_created = created & temps
    found.temp_dropped = before - temps
    found.temp_commit_drop = commit_drop & temps
    return found


def check_statement(sql: str, *, temp_tables: frozenset = frozenset(),
                    where: str = 'driver') -> frozenset:
    """Raise ReplayWriteRefused unless every target of `sql` is
    replay.<name>, pg_temp.<name> or a name in `temp_tables`; a statement
    that cannot be classified is refused. Returns the temporary tables the
    statement creates, for the caller's set."""
    return frozenset(_check(sql, temp_tables, where).temp_created)


def check_table(helper: str, table: str) -> None:
    """With no run, nothing. With a run, refuse a gcp.database helper's
    table unless it is replay.<name>, naming the helper."""
    if current_run() is None:
        return
    parts = str(table).lower().split('.')
    if not (len(parts) == 2 and parts[0] == REPLAY_SCHEMA and parts[1]):
        raise ReplayWriteRefused(f'{helper}({table!r})', (str(table),), helper)


# -- the fence -----------------------------------------------------------------

class _FencedCursor:
    """A driver cursor whose execute, executemany, copy_from and
    copy_expert check the statement before delegating. Every other
    attribute reads and writes through to the driver's cursor."""

    def __init__(self, cursor, owner: '_FencedConnection'):
        object.__setattr__(self, '_replay_cursor', cursor)
        object.__setattr__(self, '_replay_owner', owner)

    def execute(self, operation, *args, **kwargs):
        found = self._replay_owner._replay_check(operation)
        out = self._replay_cursor.execute(operation, *args, **kwargs)
        self._replay_owner._replay_ran(found)
        return out

    def executemany(self, operation, *args, **kwargs):
        found = self._replay_owner._replay_check(operation)
        out = self._replay_cursor.executemany(operation, *args, **kwargs)
        self._replay_owner._replay_ran(found)
        return out

    def copy_from(self, file, table, *args, **kwargs):
        # psycopg2 (>= 2.9) quotes the table: the string is one identifier,
        # case kept, and a dot in it is part of the name.
        self._replay_owner._replay_check_target(str(table), 'copy_from')
        return self._replay_cursor.copy_from(file, table, *args, **kwargs)

    def copy_expert(self, sql, file, *args, **kwargs):
        found = self._replay_owner._replay_check(sql)
        out = self._replay_cursor.copy_expert(sql, file, *args, **kwargs)
        self._replay_owner._replay_ran(found)
        return out

    def __getattr__(self, name):
        return getattr(self._replay_cursor, name)

    def __setattr__(self, name, value):
        setattr(self._replay_cursor, name, value)

    def __iter__(self):
        return iter(self._replay_cursor)

    def __enter__(self):
        self._replay_cursor.__enter__()
        return self

    def __exit__(self, *exc):
        return self._replay_cursor.__exit__(*exc)


# Driver connection methods that run SQL, or end a transaction, without a
# cursor (pg8000.dbapi.Connection's, pg8000.native's run, the two-phase
# commit calls): refused on a fenced connection, whatever the statement.
_CURSORLESS = frozenset({
    'execute_simple', 'execute_unnamed', 'execute_named', 'prepare_statement',
    'send_QUERY', 'send_PARSE', 'run',
    'tpc_begin', 'tpc_prepare', 'tpc_commit', 'tpc_rollback', 'tpc_recover',
})


def _refuse_cursorless(name: str, *args, **kwargs):
    statement = args[0] if args and isinstance(args[0], str) else ''
    raise ReplayWriteRefused(f'{name}({statement!r})', None, 'driver')


class _FencedConnection:
    """A driver connection whose cursors are fenced for `replay_run_id`. It
    keeps the run id it was made with and tracks the temporary tables that
    exist on it: a name is allowed from the statement that creates it until
    it is dropped, its transaction rolls back, or (ON COMMIT DROP) its
    transaction commits. The driver's own ways of running SQL without a
    cursor are refused. Every other attribute reads and writes through to
    the driver's object (pg8000's py_types and autocommit included)."""

    def __init__(self, conn, run_id: str):
        object.__setattr__(self, '_replay_conn', conn)
        object.__setattr__(self, 'replay_run_id', run_id)
        object.__setattr__(self, '_replay_temp', set())
        object.__setattr__(self, '_replay_txn_created', set())
        object.__setattr__(self, '_replay_txn_commit_drop', set())
        object.__setattr__(self, '_replay_block', False)

    def _replay_check(self, operation) -> _Classified:
        sql = operation if isinstance(operation, str) else str(operation)
        return _check(sql, frozenset(self._replay_temp), 'driver')

    def _replay_ran(self, found: _Classified) -> None:
        """The driver ran a checked statement: its temporary tables exist
        now, and its transaction control takes effect."""
        self._replay_temp.update(found.temp_created)
        self._replay_temp.difference_update(found.temp_dropped - found.temp_created)
        self._replay_txn_created.update(found.temp_created)
        self._replay_txn_commit_drop.update(found.temp_commit_drop)
        for event in found.events:
            if event == 'begin':
                object.__setattr__(self, '_replay_block', True)
            else:
                self._replay_end(committed=event == 'commit')
        if getattr(self._replay_conn, 'autocommit', False) is True and not self._replay_block:
            self._replay_end(committed=True)   # the statement was its own transaction

    def _replay_end(self, committed: bool) -> None:
        gone = self._replay_txn_commit_drop if committed else self._replay_txn_created
        self._replay_temp.difference_update(gone)
        self._replay_txn_created.clear()
        self._replay_txn_commit_drop.clear()
        object.__setattr__(self, '_replay_block', False)

    def _replay_forget(self) -> None:
        """The session's temporary tables are gone (or may be): forget every name."""
        self._replay_temp.clear()
        self._replay_end(committed=False)

    def commit(self):
        try:
            out = self._replay_conn.commit()
        except BaseException:
            self._replay_end(committed=False)   # a failed commit rolls back
            raise
        self._replay_end(committed=True)
        return out

    def rollback(self):
        try:
            return self._replay_conn.rollback()
        finally:
            self._replay_end(committed=False)

    def _replay_check_target(self, target: str, statement: str) -> None:
        """`target` is one quoted identifier: only a temporary table of
        exactly that name is allowed."""
        if '.' in target or target not in self._replay_temp:
            raise ReplayWriteRefused(f'{statement}({target!r})', (target,), 'driver')

    def cursor(self, *args, **kwargs):
        return _FencedCursor(self._replay_conn.cursor(*args, **kwargs), self)

    def __getattr__(self, name):
        found = getattr(self._replay_conn, name)
        if name in _CURSORLESS:
            return lambda *args, **kwargs: _refuse_cursorless(name, *args, **kwargs)
        if name == 'reset':
            # psycopg2's reset() rolls back and discards the session's
            # temporary tables.
            def reset(*args, **kwargs):
                try:
                    return found(*args, **kwargs)
                finally:
                    self._replay_forget()
            return reset
        return found

    def __setattr__(self, name, value):
        setattr(self._replay_conn, name, value)

    def __enter__(self):
        self._replay_conn.__enter__()
        return self

    def __exit__(self, exc_type, exc, tb):
        # The driver's own exit runs: psycopg2 commits there (rolls back on
        # an exception) and keeps the connection, pg8000 closes it. The
        # fence ends the transaction the same way, or forgets every name.
        try:
            out = self._replay_conn.__exit__(exc_type, exc, tb)
        except BaseException:
            self._replay_forget()
            raise
        if _open_psycopg2(self._replay_conn):
            self._replay_end(committed=exc_type is None)
        else:
            self._replay_forget()
        return out


def _open_psycopg2(conn) -> bool:
    try:
        import psycopg2.extensions  # noqa: PLC0415
    except ImportError:
        return False
    return isinstance(conn, psycopg2.extensions.connection) and not conn.closed


def fence(conn, run_id: str):
    """`conn` behind the write fence of `run_id`."""
    return _FencedConnection(conn, _valid(run_id))


def is_fenced(conn) -> bool:
    return isinstance(conn, _FencedConnection)


# -- the bucket ----------------------------------------------------------------

def _clean_name(name: str) -> str:
    if not isinstance(name, str) or not name or name.startswith('/'):
        raise ValueError(f'bad object name {name!r}')
    if any(part in ('', '.', '..') for part in name.split('/')[:-1]) or name.endswith('/..'):
        raise ValueError(f'bad object name {name!r}')
    return name


class ReplayBucket:
    """The replay's view of the bucket: writes only under replay/v1/,
    create-only and without retry; reads only under replay/v1/ and
    premarket-as-read/v1/."""

    def __init__(self, bucket: str, client=None):
        name = bucket[len('gs://'):] if bucket.startswith('gs://') else bucket
        self.bucket_name = name.strip('/')
        if not self.bucket_name:
            raise ReplayConfigError('no bucket named')
        self._client = client

    def _bucket(self):
        if self._client is None:
            from google.cloud import storage  # noqa: PLC0415
            self._client = storage.Client()
        return self._client.bucket(self.bucket_name)

    @staticmethod
    def _under(name: str, prefixes) -> str:
        name = _clean_name(name)
        if not any(name.startswith(p + '/') for p in prefixes):
            raise ValueError(f'{name!r} is outside {", ".join(prefixes)}')
        return name

    def write(self, name: str, data: bytes) -> None:
        name = self._under(name, (OBJECT_PREFIX,))
        self._bucket().blob(name).upload_from_string(
            data, if_generation_match=0, retry=None)

    def read(self, name: str) -> Optional[bytes]:
        from google.api_core.exceptions import NotFound  # noqa: PLC0415
        name = self._under(name, (OBJECT_PREFIX, AS_READ_PREFIX))
        try:
            return self._bucket().blob(name).download_as_bytes()
        except NotFound:
            return None

    def delete(self, name: str) -> None:
        """Delete one object under replay/v1/ (drop --commit only)."""
        name = self._under(name, (OBJECT_PREFIX,))
        self._bucket().blob(name).delete(retry=None)

    def names(self, prefix: str) -> list[str]:
        prefix = self._under(prefix if prefix.endswith('/') else prefix + '/',
                             (OBJECT_PREFIX, AS_READ_PREFIX)) if prefix else None
        if prefix is None:
            raise ValueError('a listing needs a prefix')
        if self._client is None:
            self._bucket()
        return sorted(b.name for b in self._client.list_blobs(self.bucket_name, prefix=prefix))


def replay_bucket() -> ReplayBucket:
    bucket = os.environ.get('GCS_BUCKET')
    if not bucket or not bucket.strip():
        raise ReplayConfigError('GCS_BUCKET is not set')
    return ReplayBucket(bucket.strip())

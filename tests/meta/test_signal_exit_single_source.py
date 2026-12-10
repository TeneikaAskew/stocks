"""The exit policy of a signal is written once, in lib/signal_exits.py
(FEAT-SIGNAL-001 replayable signal exits, done_when item 4).

Spec: docs/superpowers/specs/2026-12-02-feat-signal-001-replayable-signal-exits.md
(Design 1 and 2). By AST, over the source as committed:

- SignalMonitor._check_exits (gcp/signal_monitor.py) and
  EODResolver._detect_exit (gcp/signal_monitor_eod_resolver.py) compare
  nothing against a target, a time stop, a horizon or an RSI threshold
  themselves, and each calls lib.signal_exits.exit_reason;
- _check_exits and _open_position read no host clock (no datetime.now):
  the exit clock is the monitor's own _now(), which follows the replay
  clock;
- scripts/replay_signal_monitor.py defines no simulate_exit, the separate
  exit walk the monitor's own exit check replaced.

The detectors are proven on the shapes they exist to refuse (the last
tests), so a rule that matched nothing would fail here and not pass
silently.
"""

from __future__ import annotations

import ast
import re
import textwrap
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MONITOR = "gcp/signal_monitor.py"
EOD_RESOLVER = "gcp/signal_monitor_eod_resolver.py"
REPLAY = "scripts/replay_signal_monitor.py"

# An identifier that names one of the policy's own terms: the target, the
# time stop, a fixed horizon, or the RSI and its thresholds.
_POLICY_TERM = re.compile(r"target|time_stop|horizon|rsi", re.IGNORECASE)
# The attribute names a host clock is read through (see host_clock_reads).
_CLOCK_CALLS = frozenset({"now", "utcnow", "today"})


def _tree(rel: str) -> ast.Module:
    return ast.parse((REPO / rel).read_text())


def _function(tree: ast.AST, name: str) -> ast.AST:
    found = [n for n in ast.walk(tree)
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    assert len(found) == 1, f"expected one def {name}, found {len(found)}"
    return found[0]


def _identifiers(node: ast.AST):
    """Every name a node reads: bare names, attributes, constant string keys."""
    for n in ast.walk(node):
        if isinstance(n, ast.Name):
            yield n.id
        elif isinstance(n, ast.Attribute):
            yield n.attr
        elif isinstance(n, ast.Constant) and isinstance(n.value, str):
            yield n.value


def policy_comparisons(fn: ast.AST) -> list:
    """``(line, source)`` of every comparison in ``fn`` that reads a target,
    a time stop, a horizon or an RSI value or threshold."""
    return [(n.lineno, ast.unparse(n)) for n in ast.walk(fn)
            if isinstance(n, ast.Compare)
            and any(_POLICY_TERM.search(i) for i in _identifiers(n))]


def _module_names_for(tree: ast.Module, module: str, attr: str) -> set:
    """The dotted call targets by which ``tree`` can reach ``module.attr``:
    ``signal_exits.exit_reason`` after ``from lib import signal_exits``,
    ``exit_reason`` after ``from lib.signal_exits import exit_reason``."""
    package, _, leaf = module.rpartition(".")
    names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.module == package:
            names |= {f"{a.asname or a.name}.{attr}" for a in n.names if a.name == leaf}
        elif isinstance(n, ast.ImportFrom) and n.module == module:
            names |= {a.asname or a.name for a in n.names if a.name == attr}
        elif isinstance(n, ast.Import):
            names |= {f"{a.asname or a.name}.{attr}" for a in n.names if a.name == module}
    return names


def _dotted(node: ast.AST):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        head = _dotted(node.value)
        return None if head is None else f"{head}.{node.attr}"
    return None


def calls_shared_policy(tree: ast.Module, fn: ast.AST) -> bool:
    """Whether ``fn`` calls lib.signal_exits.exit_reason, through whichever
    name the module imported it under."""
    targets = _module_names_for(tree, "lib.signal_exits", "exit_reason")
    return any(isinstance(n, ast.Call) and _dotted(n.func) in targets
               for n in ast.walk(fn))


def host_clock_reads(fn: ast.AST) -> list:
    """``(line, source)`` of every host clock read in ``fn``: a call of
    ``.now`` / ``.utcnow`` / ``.today`` on anything (``datetime.now()``,
    ``pd.Timestamp.now()``, ``date.today()``) or of ``time.time``. The
    monitor's own ``self._now()`` is not one."""
    reads = []
    for n in ast.walk(fn):
        if not isinstance(n, ast.Call):
            continue
        f = n.func
        if isinstance(f, ast.Attribute) and (
                f.attr in _CLOCK_CALLS or _dotted(f) in ("time.time", "time.monotonic")):
            reads.append((n.lineno, ast.unparse(n)))
    return reads


def defines(tree: ast.AST, name: str) -> bool:
    """Whether ``tree`` binds ``name`` anywhere: a def, a class, an
    assignment or an import."""
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name == name:
            return True
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and n.id == name:
            return True
        if isinstance(n, (ast.Import, ast.ImportFrom)) and any(
                (a.asname or a.name) == name for a in n.names):
            return True
    return False


# --- the committed source ---------------------------------------------------

def test_check_exits_compares_nothing_against_the_policys_terms_itself():
    fn = _function(_tree(MONITOR), "_check_exits")
    assert policy_comparisons(fn) == []


def test_check_exits_calls_the_shared_exit_policy():
    tree = _tree(MONITOR)
    assert calls_shared_policy(tree, _function(tree, "_check_exits"))


def test_detect_exit_compares_nothing_against_the_policys_terms_itself():
    fn = _function(_tree(EOD_RESOLVER), "_detect_exit")
    assert policy_comparisons(fn) == []


def test_detect_exit_calls_the_shared_exit_policy():
    tree = _tree(EOD_RESOLVER)
    assert calls_shared_policy(tree, _function(tree, "_detect_exit"))


def test_check_exits_reads_no_host_clock():
    fn = _function(_tree(MONITOR), "_check_exits")
    assert host_clock_reads(fn) == []
    # Its clock is the monitor's: the wall clock live, the bar in a replay.
    assert any(isinstance(n, ast.Call) and _dotted(n.func) == "self._now"
               for n in ast.walk(fn))


def test_open_position_reads_no_host_clock():
    fn = _function(_tree(MONITOR), "_open_position")
    assert host_clock_reads(fn) == []


def test_the_replay_defines_no_simulate_exit():
    assert not defines(_tree(REPLAY), "simulate_exit")


# --- the detectors, on the shapes they refuse -------------------------------

_INLINE_POLICY = textwrap.dedent("""
    from datetime import datetime

    class M:
        def _check_exits(self, ticker, latest, current_price):
            now_utc = datetime.now()
            for pos in self.active_positions[ticker]:
                elapsed_min = (now_utc - pos['alert_ts']).total_seconds() / 60.0
                exit_reason = None
                if self.exit.call_exit_mode == 'fixed_horizon':
                    if elapsed_min >= self.exit.call_fixed_horizon_minutes:
                        exit_reason = 'fixed_horizon'
                elif current_price >= pos['target_price']:
                    exit_reason = 'target_hit'
                elif elapsed_min >= pos['time_stop_minutes']:
                    exit_reason = 'time_stop'
                elif current_rsi is not None and current_rsi >= self.exit.call_rsi_exit:
                    exit_reason = 'rsi_extreme'
""")


def test_an_exit_check_that_spells_the_policy_out_is_refused():
    """The shape both functions had before this spec: each rule compared in
    place. Every one of the four terms is caught, and so is the clock."""
    tree = ast.parse(_INLINE_POLICY)
    fn = _function(tree, "_check_exits")
    found = " | ".join(src for _, src in policy_comparisons(fn))
    for term in ("fixed_horizon_minutes", "target_price", "time_stop_minutes", "rsi_exit"):
        assert term in found
    assert not calls_shared_policy(tree, fn)
    assert [src for _, src in host_clock_reads(fn)] == ["datetime.now()"]


def test_each_way_of_importing_the_policy_is_recognised_and_a_namesake_is_not():
    for header, call in (
        ("from lib import signal_exits", "signal_exits.exit_reason(d)"),
        ("from lib import signal_exits as se", "se.exit_reason(d)"),
        ("from lib.signal_exits import exit_reason", "exit_reason(d)"),
        ("import lib.signal_exits", "lib.signal_exits.exit_reason(d)"),
    ):
        tree = ast.parse(f"{header}\ndef f(d):\n    return {call}\n")
        assert calls_shared_policy(tree, _function(tree, "f")), header
    for source in (
        # A local function of the same name is not the shared policy.
        "def exit_reason(d):\n    return None\ndef f(d):\n    return exit_reason(d)\n",
        # Nor is another module's.
        "from lib import backtest\ndef f(d):\n    return backtest.exit_reason(d)\n",
        # Nor a reference that is never called.
        "from lib import signal_exits\ndef f(d):\n    return signal_exits.exit_reason\n",
    ):
        tree = ast.parse(source)
        assert not calls_shared_policy(tree, _function(tree, "f")), source


def test_the_clock_detector_passes_the_monitors_own_clock_only():
    def reads(body: str) -> list:
        fn = _function(ast.parse(f"def f(self):\n    return {body}\n"), "f")
        return [src for _, src in host_clock_reads(fn)]

    assert reads("self._now()") == []
    assert reads("self._now(_ET)") == []
    for clock in ("datetime.now()", "datetime.datetime.now(tz)", "datetime.utcnow()",
                  "pd.Timestamp.now('UTC')", "date.today()", "time.time()"):
        assert reads(clock) == [clock]


def test_a_simulate_exit_is_found_however_it_is_bound():
    for source in (
        "def simulate_exit(engine, fire):\n    return None\n",
        "class C:\n    def simulate_exit(self):\n        return None\n",
        "simulate_exit = lambda engine, fire: None\n",
        "from lib.backtest import simulate_exit\n",
        "from lib.backtest import exit_walk as simulate_exit\n",
    ):
        assert defines(ast.parse(source), "simulate_exit"), source
    assert not defines(ast.parse("def simulate_entry():\n    return None\n"), "simulate_exit")

"""The consumers this spec changes read a bar's level touches only through
lib.bar_prints.touch_extremes (FEAT-SIGNAL-001 misprint-aware consumers r3,
done_when item 10).

Spec: docs/superpowers/specs/2026-11-30-feat-signal-001-misprint-aware-consumers-r3.md
(Design 6). By AST, over the source as committed:

- no function in gcp/signal_monitor.py or gcp/premarket_playbook_resolver.py
  compares a bar's stored high or low with a trigger, target or stop price,
  and every comparison of a bar price with one of those levels reads
  touch_high or touch_low;
- gcp/signal_monitor_eod_resolver.py's _detect_exit reads no bar high or low
  at all (its exit compares the close, as SignalMonitor._check_exits does).

scripts/replay_signal_monitor.py::simulate_exit, which this file named as
outside that spec and pinned by hash, is gone: the replay's exits are the
monitor's own exit check (tests/meta/test_signal_exit_single_source.py).

A stored price is a constant-key read of high / low / High / Low (subscript,
attribute or ``.get``) or a local name assigned from one; a touch value is
the same for touch_high / touch_low. A level is a name or attribute whose
identifier holds trigger, target or stop, one of t1 / t2 / t3 / tp, or a
loop variable drawn from such a name (``for t in targets``).
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CONSUMERS = ("gcp/signal_monitor.py", "gcp/premarket_playbook_resolver.py")
EOD_RESOLVER = "gcp/signal_monitor_eod_resolver.py"
STORED = frozenset({"high", "low", "High", "Low"})
TOUCH = frozenset({"touch_high", "touch_low"})
_LEVEL = re.compile(r"trigger|target|stop", re.IGNORECASE)
_LEVEL_NAMES = frozenset({"t1", "t2", "t3", "tp"})


def _source(rel: str) -> str:
    return (REPO / rel).read_text()


def _functions(tree: ast.AST):
    return [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]


def _key(node: ast.AST):
    """The constant column or attribute a node reads, if any."""
    if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant):
        return node.slice.value
    if isinstance(node, ast.Attribute):
        return node.attr
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "get" and node.args and isinstance(node.args[0], ast.Constant)):
        return node.args[0].value
    return None


def _reads(node: ast.AST, keys: frozenset, names: set) -> bool:
    return any(_key(n) in keys or (isinstance(n, ast.Name) and n.id in names)
               for n in ast.walk(node))


def _bound(fn: ast.AST, keys: frozenset) -> set:
    """Local names assigned from an expression that reads ``keys``, to a
    fixed point (``h = bars['high'].to_numpy()``; ``x = h[j]``)."""
    names: set = set()
    while True:
        before = len(names)
        for n in ast.walk(fn):
            if isinstance(n, ast.Assign) and _reads(n.value, keys, names):
                names |= {t.id for tgt in n.targets for t in ast.walk(tgt) if isinstance(t, ast.Name)}
        if len(names) == before:
            return names


def _identifiers(node: ast.AST):
    for n in ast.walk(node):
        if isinstance(n, ast.Name):
            yield n.id
        elif isinstance(n, ast.Attribute):
            yield n.attr


def _level_names(fn: ast.AST) -> set:
    """Loop variables drawn from a level-named iterable (``for t in targets``,
    ``for k, t in enumerate(leg_target)``)."""
    out: set = set()
    for n in ast.walk(fn):
        if isinstance(n, ast.For) and any(_LEVEL.search(i) for i in _identifiers(n.iter)):
            out |= {t.id for t in ast.walk(n.target) if isinstance(t, ast.Name)}
    return out


def _is_level(node: ast.AST, loop_names: set) -> bool:
    return any(_LEVEL.search(i) or i in _LEVEL_NAMES or i in loop_names
               for i in _identifiers(node))


def level_comparisons(rel: str):
    """Every comparison in ``rel`` with a level on one side and a bar price
    on another: (function, line, text, reads_stored, reads_touch)."""
    src = _source(rel)
    out = []
    for fn in _functions(ast.parse(src)):
        stored, touch, loops = _bound(fn, STORED), _bound(fn, TOUCH), _level_names(fn)
        for n in ast.walk(fn):
            if not isinstance(n, ast.Compare):
                continue
            ops = [n.left, *n.comparators]
            levels = [o for o in ops if _is_level(o, loops)]
            prices = [o for o in ops if o not in levels and
                      (_reads(o, STORED, stored) or _reads(o, TOUCH, touch))]
            if levels and prices:
                out.append((fn.name, n.lineno, ast.unparse(n),
                            any(_reads(o, STORED, stored) for o in prices),
                            any(_reads(o, TOUCH, touch) for o in prices)))
    return out


def test_no_consumer_compares_a_stored_high_or_low_with_a_level():
    offenders = [f"{rel}:{line} {fn}: {text}"
                 for rel in CONSUMERS
                 for fn, line, text, stored, _touch in level_comparisons(rel) if stored]
    assert offenders == [], "\n".join(offenders)


def test_every_level_comparison_in_the_resolver_walks_reads_touch_values():
    found = level_comparisons("gcp/premarket_playbook_resolver.py")
    assert all(touch for *_, touch in found), found
    # Not vacuous: each walk the spec names compares touch values with its levels.
    walks = {fn for fn, *_ in found}
    assert {"resolve_leg", "_traded_exit", "resolve_plan"} <= walks, walks


def test_the_monitor_hands_the_leg_trackers_and_the_extremes_touch_values():
    tree = ast.parse(_source("gcp/signal_monitor.py"))
    fns = {fn.name: fn for fn in _functions(tree)}
    calls = [n for n in ast.walk(fns["_fold_judged_into_leg_trackers"])
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "update"]
    assert calls, "the leg trackers are never updated"
    for call in calls:
        kw = {k.arg: k.value for k in call.keywords}
        assert {"touch_high", "touch_low"} <= set(kw), ast.unparse(call)
        assert _reads(kw["touch_high"], TOUCH, set()) and _reads(kw["touch_low"], TOUCH, set())
    assert _reads(fns["_update_session_extremes"], TOUCH, set())
    assert not _reads(fns["_update_session_extremes"], frozenset({"High", "Low"}), set())


def test_the_eod_resolvers_exit_reads_no_high_or_low():
    tree = ast.parse(_source(EOD_RESOLVER))
    [detect] = [fn for fn in _functions(tree) if fn.name == "_detect_exit"]
    reads = sorted({_key(n) for n in ast.walk(detect)} & STORED)
    assert reads == [], f"_detect_exit reads {reads}"

"""gcp/earnings_sunday_chain.py: the Sunday reaction run and its four readers,
each started after the one before has completed and not before its time
(FEAT-DEPLOY-001 spec C r2 Design 4, done_when[3]).

google.cloud.run_v2 is faked through injection: a fake module whose
executions complete against a fake Eastern clock and whose calls can take
clock time, so every wait is driven by the clock.
"""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from gcp import earnings_sunday_chain as chain
from lib.eastern_time import as_utc_instant, localize_assuming_eastern

SUNDAY = localize_assuming_eastern(datetime(2026, 11, 22, 19, 30))
CONSUMERS = ['earnings-long-watchlist', 'refresh-earnings-views', 'earnings-sweep', 'premarket-brief']
SECONDS = {'earnings-long-watchlist': 26, 'refresh-earnings-views': 52, 'earnings-sweep': 657, 'premarket-brief': 110}
NOT_BEFORE = {step.job: step.not_before for step in chain.STEPS}


class FakeClock:
    def __init__(self, start):
        self.at = start

    def now(self):
        return self.at

    def sleep(self, seconds):
        assert seconds >= 0, seconds
        self.at = self.at + timedelta(seconds=seconds)


def _fake_run_v2(clock, reaction, modes, delays, seconds, costs):
    """A fake google.cloud.run_v2 whose calls take clock time.

    JobsClient.run_job takes costs['run_job'] seconds and ExecutionsClient.
    get_execution costs['get_execution'] seconds; a call whose cost passes
    the timeout it was given raises TimeoutError at that timeout, as a call
    past its deadline does. The reaction's execution completes `reaction`
    after run_job returns, each consumer's `delays` plus `seconds` after it
    (the delay is the gap before the task's own start). A mode per job:
    'ok', 'failed_counts' (failed_count=1), 'cancelled' (cancelled_count=1),
    'never' (never completes), 'refused' (run_job raises RuntimeError),
    'poll_raises' (get_execution raises ConnectionError), 'no_name'
    (run_job's operation carries no execution) or 'nameless_failed' (the
    execution read back has failed_count=1 and no name)."""
    rec = SimpleNamespace(started=[], names=[], completed={}, calls=[], executions={})

    def take(cost, timeout, what):
        if timeout is not None and cost > timeout:
            clock.sleep(timeout)
            raise TimeoutError(what)
        clock.sleep(cost)

    class Execution:
        def __init__(self, name, mode, completion_time):
            failed = 1 if mode in ('failed_counts', 'nameless_failed') else 0
            cancelled = 1 if mode == 'cancelled' else 0
            done = completion_time is not None
            self.name = '' if mode == 'nameless_failed' else name
            self.succeeded_count = 1 if done and not (failed or cancelled) else 0
            self.failed_count, self.cancelled_count = failed, cancelled
            self.completion_time = completion_time

        def __contains__(self, field):  # proto-plus presence: unset fields are not "in"
            return getattr(self, field, None) is not None

    class Operation:
        def __init__(self, job, at):
            self.mode = modes.get(job, 'ok')
            self.name = (f'projects/proj/locations/us-east1/jobs/{job}/executions/'
                         f'{job}-x{len(rec.started) - 1}')
            run = reaction if job == 'compute-earnings-reactions' else timedelta(
                seconds=delays.get(job, 0) + seconds.get(job, SECONDS[job]))
            self.completes = None if self.mode in ('never', 'poll_raises') else at + run
            if self.completes is not None:
                rec.completed[job] = self.completes
            rec.executions[self.name] = self
            # run_job's operation metadata: the Execution it started, by name
            self.metadata = None if self.mode == 'no_name' else SimpleNamespace(name=self.name)

        def snapshot(self):
            done = self.completes is not None and clock.now() >= self.completes
            return Execution(self.name, self.mode, as_utc_instant(self.completes) if done else None)

    class EnvVar:
        def __init__(self, name, value):
            self.name, self.value = name, value

    class ContainerOverride:
        def __init__(self, args=None, env=None):
            self.args, self.env = list(args or []), list(env or [])

    class Overrides:
        def __init__(self, container_overrides=None):
            self.container_overrides = list(container_overrides or [])

    Overrides.ContainerOverride = ContainerOverride

    class RunJobRequest:
        def __init__(self, name, overrides=None):
            self.name, self.overrides = name, overrides

    RunJobRequest.Overrides = Overrides

    class JobsClient:
        def run_job(self, request, timeout=None, retry='default'):
            job = request.name.rsplit('/', 1)[1]
            rec.names.append(request.name)
            rec.calls.append(('run_job', job, timeout, retry))
            if modes.get(job) == 'refused':
                raise RuntimeError('refused')
            container = (request.overrides.container_overrides[0]
                         if request.overrides is not None else ContainerOverride())
            rec.started.append((job, clock.now(), container.args,
                                [(e.name, e.value) for e in container.env]))
            take(costs.get('run_job', 0), timeout, 'run_job deadline')
            return Operation(job, clock.now())

    class ExecutionsClient:
        def get_execution(self, name=None, timeout=None, retry='default'):
            op = rec.executions[name]
            rec.calls.append(('get_execution', name.split('/')[-3], timeout, retry))
            take(costs.get('get_execution', 0), timeout, 'get_execution deadline')
            if op.mode == 'poll_raises':
                raise ConnectionError('poll failed')
            return op.snapshot()

    return SimpleNamespace(JobsClient=JobsClient, ExecutionsClient=ExecutionsClient,
                           RunJobRequest=RunJobRequest, EnvVar=EnvVar, started=rec.started,
                           names=rec.names, completed=rec.completed, calls=rec.calls)


def chain_fakes(monkeypatch, start, *, reaction, modes=None, delays=None, seconds=None, costs=None):
    monkeypatch.setenv('GCP_PROJECT', 'proj')
    monkeypatch.setenv('GCP_REGION', 'us-east1')
    clock = FakeClock(start)
    return clock, _fake_run_v2(clock, reaction, modes or {}, delays or {}, seconds or {}, costs or {})


def completions(run_v2):
    """The completion times of the first four started jobs, in order."""
    return [run_v2.completed[job] for job, _, _, _ in run_v2.started[:4]]


def _steps(text):
    return [line[line.index('step='):] for line in text.splitlines() if 'step=' in line]


def test_consumers_start_after_the_reaction_execution(monkeypatch, caplog):
    caplog.set_level('INFO', logger=chain.log.name)
    # the 70-minute peak: each consumer after its predecessor completed, none before its time
    clock, run_v2 = chain_fakes(monkeypatch, SUNDAY, reaction=timedelta(minutes=70))
    assert chain.main([], run_v2=run_v2, now=clock.now, sleep=clock.sleep) == 0
    started = run_v2.started  # [(job, at, args, env), ...] in call order
    assert [s[0] for s in started] == ['compute-earnings-reactions'] + CONSUMERS
    assert started[0][1] == SUNDAY
    for (job, at, _, _), prev_done in zip(started[1:], completions(run_v2)):
        assert at >= prev_done and at.time() >= NOT_BEFORE[job]
    assert started[3][2] == ['--options-insights']
    assert started[4][3] == [('BRIEF_TRIGGERED_BY', 'cloud-scheduler:earnings-sunday-chain')]
    assert run_v2.names[0] == 'projects/proj/locations/us-east1/jobs/compute-earnings-reactions'
    assert caplog.text.count('step=') == 5

    # on time: the four start at their present times
    clock, run_v2 = chain_fakes(monkeypatch, SUNDAY, reaction=timedelta(minutes=8))
    assert chain.main([], run_v2=run_v2, now=clock.now, sleep=clock.sleep) == 0
    assert [s[1].strftime('%H:%M:%S') for s in run_v2.started[1:]] == ['19:45:00', '20:00:00', '20:30:00', '21:00:00']

    # a failed consumer, both failure shapes, does not stop the next one
    clock, run_v2 = chain_fakes(monkeypatch, SUNDAY, reaction=timedelta(minutes=8),
                                modes={'refresh-earnings-views': 'cancelled', 'earnings-sweep': 'failed_counts'})
    assert chain.main([], run_v2=run_v2, now=clock.now, sleep=clock.sleep) == 1
    assert [s[0] for s in run_v2.started][-1] == 'premarket-brief'

    # a reaction still running at 22:30: logged, the four still start, exit 1
    clock, run_v2 = chain_fakes(monkeypatch, SUNDAY, reaction=timedelta(hours=5))
    assert chain.main([], run_v2=run_v2, now=clock.now, sleep=clock.sleep) == 1
    assert 'reactions_unfinished' in caplog.text and [s[0] for s in run_v2.started][1:] == CONSUMERS
    assert run_v2.started[1][1].strftime('%H:%M') == '22:30'

    # every consumer unfinished (spec C r2 change (c)): each cut at its task timeout plus 300 s, the brief by 23:45
    caplog.clear()
    clock, run_v2 = chain_fakes(monkeypatch, SUNDAY, reaction=timedelta(hours=5),
                                modes={job: 'never' for job in CONSUMERS[:3]})
    assert chain.main([], run_v2=run_v2, now=clock.now, sleep=clock.sleep) == 1
    assert [s[1].strftime('%H:%M') for s in run_v2.started[1:]] == ['22:30', '22:45', '23:10', '23:45']
    # three consumers logged outcome=unfinished; the reaction's own step line,
    # cut at 22:30, reads unfinished too
    unfinished = [s.split()[0] for s in _steps(caplog.text) if 'outcome=unfinished' in s]
    assert unfinished == ['step=compute-earnings-reactions'] + [f'step={j}' for j in CONSUMERS[:3]]

    # a task that starts 240 s after its 19:45 request and completes at 19:58:30 is not cut at 19:55
    caplog.clear()
    clock, run_v2 = chain_fakes(monkeypatch, SUNDAY, reaction=timedelta(minutes=8),
                                delays={'earnings-long-watchlist': 240}, seconds={'earnings-long-watchlist': 570})
    assert chain.main([], run_v2=run_v2, now=clock.now, sleep=clock.sleep) == 0
    assert 'step=earnings-long-watchlist' in caplog.text and 'outcome=unfinished' not in caplog.text
    assert run_v2.started[2][1].strftime('%H:%M:%S') == '20:00:00'

    # a Monday: exit 2, nothing started
    clock, run_v2 = chain_fakes(monkeypatch, SUNDAY + timedelta(days=1), reaction=timedelta(minutes=8))
    assert chain.main([], run_v2=run_v2, now=clock.now, sleep=clock.sleep) == 2 and run_v2.started == []


def test_every_step_line_names_its_times_and_outcome(monkeypatch, caplog):
    caplog.set_level('INFO', logger=chain.log.name)
    clock, run_v2 = chain_fakes(monkeypatch, SUNDAY, reaction=timedelta(minutes=8))
    assert chain.main([], run_v2=run_v2, now=clock.now, sleep=clock.sleep) == 0
    steps = _steps(caplog.text)
    assert steps[0] == ('step=compute-earnings-reactions execution=compute-earnings-reactions-x0 '
                        'not_before=2026-11-22T19:30:00-05:00 started=2026-11-22T19:30:00-05:00 '
                        'completed=2026-11-22T19:38:00-05:00 outcome=succeeded')
    assert [s.split()[0] for s in steps] == ['step=compute-earnings-reactions'] + [f'step={j}' for j in CONSUMERS]


def test_a_refused_start_is_not_started_and_the_next_step_runs(monkeypatch, caplog):
    caplog.set_level('INFO', logger=chain.log.name)
    clock, run_v2 = chain_fakes(monkeypatch, SUNDAY, reaction=timedelta(minutes=8),
                                modes={'earnings-long-watchlist': 'refused'})
    assert chain.main([], run_v2=run_v2, now=clock.now, sleep=clock.sleep) == 1
    line = next(s for s in _steps(caplog.text) if s.startswith('step=earnings-long-watchlist '))
    assert 'outcome=not_started' in line and 'error=RuntimeError' in line and 'started=-' in line
    assert [s[0] for s in run_v2.started] == ['compute-earnings-reactions'] + CONSUMERS[1:]
    assert run_v2.started[1][1].strftime('%H:%M:%S') == '20:00:00'


def test_a_poll_that_raises_is_retried_until_the_step_wait_limit(monkeypatch, caplog):
    caplog.set_level('INFO', logger=chain.log.name)
    clock, run_v2 = chain_fakes(monkeypatch, SUNDAY, reaction=timedelta(minutes=8),
                                modes={'earnings-sweep': 'poll_raises'})
    assert chain.main([], run_v2=run_v2, now=clock.now, sleep=clock.sleep) == 1
    assert 'poll_error=ConnectionError' in caplog.text and 'poll failed' not in caplog.text
    line = next(s for s in _steps(caplog.text) if s.startswith('step=earnings-sweep '))
    assert 'outcome=unfinished' in line
    sweep, brief = run_v2.started[3], run_v2.started[4]
    assert (sweep[0], brief[0]) == ('earnings-sweep', 'premarket-brief')
    assert brief[1] - sweep[1] == timedelta(seconds=2100)


def test_project_and_region_come_from_the_environment(monkeypatch):
    clock, run_v2 = chain_fakes(monkeypatch, SUNDAY, reaction=timedelta(minutes=8))
    monkeypatch.delenv('GCP_REGION')
    with pytest.raises(RuntimeError, match='GCP_REGION'):
        chain.main([], run_v2=run_v2, now=clock.now, sleep=clock.sleep)
    assert run_v2.started == [] and run_v2.names == []


def test_consumer_wait_limits_are_their_task_timeouts_plus_the_margin():
    from scripts.maintenance.doc_inventory import REPO, deploy_jobs

    timeouts = {row['name']: int(row['task_timeout']) for row in deploy_jobs(REPO)}
    consumers = [step for step in chain.STEPS if step.job != 'compute-earnings-reactions']
    assert [step.job for step in consumers] == CONSUMERS
    for step in consumers:
        assert step.wait_seconds == timeouts[step.job] + chain.WAIT_MARGIN_SECONDS, step.job
    assert chain.WAIT_MARGIN_SECONDS == 300
    assert chain.STEPS[0].job == 'compute-earnings-reactions' and chain.STEPS[0].wait_seconds is None


def test_allow_any_day_runs_on_a_monday(monkeypatch):
    clock, run_v2 = chain_fakes(monkeypatch, SUNDAY + timedelta(days=1), reaction=timedelta(minutes=8))
    assert chain.main(['--allow-any-day'], run_v2=run_v2, now=clock.now, sleep=clock.sleep) == 0
    assert [s[0] for s in run_v2.started] == ['compute-earnings-reactions'] + CONSUMERS


def test_the_chain_brief_is_a_scheduled_run(monkeypatch):
    """The chain's brief is recorded as a scheduled run, as
    premarket-brief-sunday's is (gcp/premarket_brief.py:3837-3856)."""
    from gcp import premarket_brief

    brief = next(step for step in chain.STEPS if step.job == 'premarket-brief')
    monkeypatch.delenv('BRIEF_AS_OF', raising=False)
    monkeypatch.delenv('BRIEF_UPDATE', raising=False)
    for name, value in brief.env:
        monkeypatch.setenv(name, value)
    assert premarket_brief._resolve_run_kind_and_update(False) == (False, 'scheduled')


def test_a_failed_execution_keeps_the_name_it_started_with(monkeypatch, caplog):
    """A step whose execution failed is named in its step line by the
    execution run_job started, even when the execution read back names
    nothing (reviewer's L3 on spec C). Before the fix the line read
    execution=-."""
    caplog.set_level('INFO', logger=chain.log.name)
    clock, run_v2 = chain_fakes(monkeypatch, SUNDAY, reaction=timedelta(minutes=8),
                                modes={'earnings-sweep': 'nameless_failed'})
    assert chain.main([], run_v2=run_v2, now=clock.now, sleep=clock.sleep) == 1
    line = next(s for s in _steps(caplog.text) if s.startswith('step=earnings-sweep '))
    assert 'execution=earnings-sweep-x3 ' in line and line.endswith('outcome=failed'), line


@pytest.mark.parametrize('costs', [
    {'run_job': 60, 'get_execution': 20},    # every call slow but answered
    {'run_job': 60, 'get_execution': 600},   # every read stalls past its deadline
], ids=['slow', 'stalled'])
def test_slow_cloud_run_calls_keep_every_wait_bounded(monkeypatch, caplog, costs):
    """A Cloud Run call that is slow, or never answers, uses up the step's
    own wait and no more: with every consumer unfinished the starts are the
    ones done_when[3] names and the brief starts at 23:45 ET, no later
    (reviewer's B1 on spec C: with 600 s stalled reads the brief started
    Mon 00:11). run_job has a 60 s deadline and no retry; each read has a
    deadline of at most 20 s and never past the wait end, and no retry."""
    caplog.set_level('INFO', logger=chain.log.name)
    clock, run_v2 = chain_fakes(monkeypatch, SUNDAY, reaction=timedelta(hours=5),
                                modes={job: 'never' for job in CONSUMERS[:3]}, costs=costs)
    assert chain.main([], run_v2=run_v2, now=clock.now, sleep=clock.sleep) == 1
    assert [s[1].strftime('%a %H:%M:%S') for s in run_v2.started] == \
        ['Sun 19:30:00', 'Sun 22:30:00', 'Sun 22:45:00', 'Sun 23:10:00', 'Sun 23:45:00']
    unfinished = [s.split()[0] for s in _steps(caplog.text) if 'outcome=unfinished' in s]
    assert unfinished[:4] == ['step=compute-earnings-reactions'] + [f'step={j}' for j in CONSUMERS[:3]]
    assert clock.now() <= localize_assuming_eastern(datetime(2026, 11, 23, 0, 20))
    runs = [c for c in run_v2.calls if c[0] == 'run_job']
    reads = [c for c in run_v2.calls if c[0] == 'get_execution']
    assert len(runs) == 5 and all(c[2] == 60 and c[3] is None for c in runs), runs
    assert reads and all(0 < c[2] <= 20 and c[3] is None for c in reads)
    if costs['get_execution'] > 20:
        assert 'poll_error=TimeoutError job=earnings-long-watchlist' in caplog.text


def test_a_start_that_names_no_execution_is_failed_not_waited_on(monkeypatch, caplog):
    """run_job's operation names the execution it started; without that
    name there is nothing to wait on, so the step is failed at once and the
    next step runs at its own time."""
    caplog.set_level('INFO', logger=chain.log.name)
    clock, run_v2 = chain_fakes(monkeypatch, SUNDAY, reaction=timedelta(minutes=8),
                                modes={'earnings-long-watchlist': 'no_name'})
    assert chain.main([], run_v2=run_v2, now=clock.now, sleep=clock.sleep) == 1
    assert 'execution_name_unavailable job=earnings-long-watchlist' in caplog.text
    line = next(s for s in _steps(caplog.text) if s.startswith('step=earnings-long-watchlist '))
    assert 'execution=-' in line and line.endswith('outcome=failed'), line
    assert not [c for c in run_v2.calls if c[0] == 'get_execution' and c[1] == 'earnings-long-watchlist']
    assert run_v2.started[2][1].strftime('%H:%M:%S') == '20:00:00'

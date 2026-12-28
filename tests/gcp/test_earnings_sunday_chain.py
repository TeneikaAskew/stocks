"""gcp/earnings_sunday_chain.py: the Sunday reaction run and its four readers,
each started after the one before has completed and not before its time
(FEAT-DEPLOY-001 spec C r2 Design 4, done_when[3]).

google.cloud.run_v2 is faked through injection: a fake module whose operation
completes against a fake Eastern clock, so every wait is driven by the clock.
"""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from gcp import earnings_sunday_chain as chain
from lib.eastern_time import localize_assuming_eastern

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


def _fake_run_v2(clock, reaction, modes, delays, seconds):
    """A fake google.cloud.run_v2: the reaction's execution completes
    `reaction` after its start, each consumer `delays` plus `seconds` after
    its run_job request. A mode per job: 'ok', 'failed_counts' (result()
    returns failed_count=1), 'failed_raises' (result() raises, metadata
    holds failed_count=1), 'never' (done() stays False), 'refused' (run_job
    raises RuntimeError) or 'poll_raises' (done() raises ConnectionError)."""
    rec = SimpleNamespace(started=[], names=[], completed={})

    def execution(name, mode):
        failed = 1 if mode in ('failed_counts', 'failed_raises', 'failed_lost') else 0
        return SimpleNamespace(name=name, succeeded_count=1 - failed, failed_count=failed,
                               cancelled_count=0)

    class Operation:
        def __init__(self, job, at):
            self.job, self.mode = job, modes.get(job, 'ok')
            self.name = f'{job}-x{len(rec.started) - 1}'
            run = reaction if job == 'compute-earnings-reactions' else timedelta(
                seconds=delays.get(job, 0) + seconds.get(job, SECONDS[job]))
            self.completes = None if self.mode in ('never', 'poll_raises') else at + run
            if self.completes is not None:
                rec.completed[job] = self.completes
            self._metadata = execution(self.name, self.mode)

        @property
        def metadata(self):
            # 'failed_lost': once the operation is done its refreshed
            # metadata no longer holds the execution.
            if self.mode == 'failed_lost' and self.completes is not None and clock.now() >= self.completes:
                return None
            return self._metadata

        def done(self):
            if self.mode == 'poll_raises':
                raise ConnectionError('poll failed')
            return self.completes is not None and clock.now() >= self.completes

        def result(self):
            assert self.done()
            if self.mode in ('failed_raises', 'failed_lost'):
                raise RuntimeError('execution failed')
            return execution(self.name, self.mode)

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
        def run_job(self, request):
            job = request.name.rsplit('/', 1)[1]
            rec.names.append(request.name)
            if modes.get(job) == 'refused':
                raise RuntimeError('refused')
            container = (request.overrides.container_overrides[0]
                         if request.overrides is not None else ContainerOverride())
            rec.started.append((job, clock.now(), container.args,
                                [(e.name, e.value) for e in container.env]))
            return Operation(job, clock.now())

    return SimpleNamespace(JobsClient=JobsClient, RunJobRequest=RunJobRequest, EnvVar=EnvVar,
                           started=rec.started, names=rec.names, completed=rec.completed)


def chain_fakes(monkeypatch, start, *, reaction, modes=None, delays=None, seconds=None):
    monkeypatch.setenv('GCP_PROJECT', 'proj')
    monkeypatch.setenv('GCP_REGION', 'us-east1')
    clock = FakeClock(start)
    return clock, _fake_run_v2(clock, reaction, modes or {}, delays or {}, seconds or {})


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
                                modes={'refresh-earnings-views': 'failed_raises', 'earnings-sweep': 'failed_counts'})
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
    execution it started, even when the finished operation no longer carries
    it (reviewer's L3 on spec C). Before the fix the line read execution=-."""
    caplog.set_level('INFO', logger=chain.log.name)
    clock, run_v2 = chain_fakes(monkeypatch, SUNDAY, reaction=timedelta(minutes=8),
                                modes={'earnings-sweep': 'failed_lost'})
    assert chain.main([], run_v2=run_v2, now=clock.now, sleep=clock.sleep) == 1
    line = next(s for s in _steps(caplog.text) if s.startswith('step=earnings-sweep '))
    assert 'execution=earnings-sweep-x3 ' in line and line.endswith('outcome=failed'), line

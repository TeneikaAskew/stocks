#!/usr/bin/env python3
"""Cloud Run Job: start the Sunday earnings reaction run and its four readers in order, each after the one before has completed.

FEAT-DEPLOY-001 spec C r2 Design 4. Fired by the `earnings-sunday-chain`
scheduler entry at 19:30 ET on Sunday, it starts five Cloud Run Job
executions through `google.cloud.run_v2`, one at a time:
compute-earnings-reactions, then earnings-long-watchlist, refresh-earnings-views,
earnings-sweep and premarket-brief. Each step waits until its not-before time on
the run's Eastern date (its old cron time), starts its job, and waits for that
execution to complete, so a reaction run that finishes on time keeps every
reader at its old time and one that runs long moves each reader after its
predecessor.

The waits are bounded so the brief still builds Sunday's weekly brief: the
reaction wait ends at 22:30 ET (logged `reactions_unfinished`; the execution
keeps running under its own timeout), and each reader's wait ends at its task
timeout plus WAIT_MARGIN_SECONDS after this chain's start request, because a
task's timeout runs from the task's own start and not from the request. In the
worst case the brief starts by 23:45 ET.

Every Cloud Run call is bounded inside those waits, because the client's own
defaults are not: `run_job` has no default deadline, and refreshing its
long-running operation retries for up to 600 s a call. So `run_job` is called
with a RUN_JOB_TIMEOUT_SECONDS deadline and no retry (a retried RunJob could
start a second execution); the execution it started is named once, from the
operation's metadata, right after it returns (a step whose operation names
none is failed, not waited on); and that execution is then read with
`ExecutionsClient.get_execution` every POLL_SECONDS, each read with a deadline
of at most POLL_TIMEOUT_SECONDS and never past the wait end, and no retry. The
step is complete when the execution's `completion_time` is set, and its
outcome comes from the execution's counts. A read that fails is logged by
class and read again inside the bound.

A failed or unstarted step does not stop the next one (before the chain, the
five started independently). Every step logs one line:
`step=<job> execution=<name> not_before=<ET> started=<ET> completed=<ET> outcome=<succeeded|failed|unfinished|not_started>`.
No line carries an exception's text, only its class name.

Exit code: 0 when all five steps succeeded, 1 otherwise, 2 on a day that is not
Sunday in Eastern time (nothing started) unless `--allow-any-day` is passed, as
a replay may. GCP_PROJECT and GCP_REGION come from the job's own environment;
either missing raises before anything starts. The job reads no database and no
secret.
"""
from __future__ import annotations

import argparse
import importlib
import logging
import os
import sys
import time as _time
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Callable

from lib.eastern_time import as_eastern_time, as_utc_instant, eastern_now, localize_assuming_eastern
from lib.logging_config import setup_logging

setup_logging()
log = logging.getLogger(__name__)

REACTION_JOB = 'compute-earnings-reactions'
# The reaction wait ends here on the run's Eastern date, so the four readers
# still run on Sunday evening (spec C r2 Design 4, Decision 2).
REACTION_WAIT_ENDS = time(22, 30)
# Added to each reader's task timeout: the timeout runs from the task's own
# start, which comes after this chain's request once a container is placed
# (spec C r2, change (c)).
WAIT_MARGIN_SECONDS = 300
POLL_SECONDS = 30
# Deadlines on every Cloud Run call (reviewer's B1 on spec C): google-cloud-run
# sets none on run_job or get_execution, and an operation refresh retries for
# up to 600 s, so an unanswered call would otherwise hold the chain.
RUN_JOB_TIMEOUT_SECONDS = 60
POLL_TIMEOUT_SECONDS = 20


@dataclass(frozen=True)
class Step:
    job: str
    not_before: time
    # None for the reaction, whose wait ends at REACTION_WAIT_ENDS.
    wait_seconds: int | None
    args: tuple[str, ...] = ()
    env: tuple[tuple[str, str], ...] = ()


# The five Sunday steps, in order, each at the time its own scheduler entry
# used to fire. A reader's wait_seconds is its task timeout in gcp/deploy.sh
# plus WAIT_MARGIN_SECONDS (earnings-long-watchlist 600 s, refresh-earnings-views
# 1,200 s, earnings-sweep 1,800 s, premarket-brief 1,800 s), counted from the
# chain's start request, so the run_job call and every execution read of the
# step fall inside it.
#
# refresh-earnings-views runs with its job's default --mode=weekly.
#
# earnings-sweep: --options-insights is REQUIRED here, not decoration. The
# bare sweep never touches earnings_options_strategy_winners (only the
# insights mode persists it, scripts/calibrate_earnings.py:306-308), and that
# table's calculation_date is what earnings-long-watchlist's freshness gate
# reads. With a weekly insights run the snapshot is at most about 7 days old
# at every Sunday watchlist run, half the gate's 14-day cap; unscheduled, the
# gate failed closed every second week (issue #1091). Manual plain-sweep runs
# keep their behavior: the override rides only this step.
#
# premarket-brief: a BRIEF_TRIGGERED_BY starting `cloud-scheduler` makes the
# brief record a scheduled run (gcp/premarket_brief.py,
# _resolve_run_kind_and_update), as premarket-brief-sunday's did.
STEPS: tuple[Step, ...] = (
    Step(REACTION_JOB, time(19, 30), None),
    Step('earnings-long-watchlist', time(19, 45), 600 + WAIT_MARGIN_SECONDS),
    Step('refresh-earnings-views', time(20, 0), 1200 + WAIT_MARGIN_SECONDS),
    Step('earnings-sweep', time(20, 30), 1800 + WAIT_MARGIN_SECONDS,
         args=('--options-insights',)),
    Step('premarket-brief', time(21, 0), 1800 + WAIT_MARGIN_SECONDS,
         env=(('BRIEF_TRIGGERED_BY', 'cloud-scheduler:earnings-sunday-chain'),)),
)


@dataclass
class StepResult:
    job: str
    execution: str | None
    not_before: datetime
    started: datetime | None
    completed: datetime | None
    outcome: str  # succeeded, failed, unfinished or not_started


def _seconds_until(current: datetime, target: datetime) -> float:
    """Seconds from one aware instant to another, measured in UTC."""
    return (as_utc_instant(target) - as_utc_instant(current)).total_seconds()


def _et(value: datetime | None) -> str:
    return as_eastern_time(value).isoformat(timespec='seconds') if value is not None else '-'


def _started_execution(op) -> str | None:
    """The resource name of the execution run_job started, from the
    operation's metadata (an Execution; read without a refresh)."""
    metadata = op.metadata
    name = str(metadata.name) if metadata is not None else ''
    return name or None


def _request(run_v2, project: str, region: str, step: Step):
    name = f'projects/{project}/locations/{region}/jobs/{step.job}'
    if not (step.args or step.env):
        return run_v2.RunJobRequest(name=name)
    override = {}
    if step.args:
        override['args'] = list(step.args)
    if step.env:
        override['env'] = [run_v2.EnvVar(name=key, value=value) for key, value in step.env]
    overrides = run_v2.RunJobRequest.Overrides(container_overrides=[
        run_v2.RunJobRequest.Overrides.ContainerOverride(**override)])
    return run_v2.RunJobRequest(name=name, overrides=overrides)


def _succeeded(execution) -> bool:
    return (execution is not None and execution.failed_count == 0
            and execution.cancelled_count == 0 and execution.succeeded_count >= 1)


def _wait(executions, name: str, job: str, wait_end: datetime,
          now: Callable[[], datetime], sleep: Callable[[float], None]):
    """Read the execution every POLL_SECONDS until its completion_time is set
    (the execution is returned) or the wait ends (None). No read outlasts the
    wait end; a read that raises is logged by class and read again."""
    while True:
        left = _seconds_until(now(), wait_end)
        if left <= 0:
            return None
        try:
            execution = executions.get_execution(
                name=name, timeout=min(POLL_TIMEOUT_SECONDS, left), retry=None)
        except Exception as exc:  # the next read retries; the wait stays bounded
            log.warning('poll_error=%s job=%s', type(exc).__name__, job)
        else:
            if 'completion_time' in execution:
                return execution
        left = _seconds_until(now(), wait_end)
        if left <= 0:
            return None
        sleep(min(POLL_SECONDS, left))


def _run_step(run_v2, client, executions, step: Step, *, project: str, region: str,
              run_date: date, now: Callable[[], datetime],
              sleep: Callable[[float], None]) -> StepResult:
    not_before = localize_assuming_eastern(datetime.combine(run_date, step.not_before))
    current = now()
    while current < not_before:
        sleep(_seconds_until(current, not_before))
        current = now()
    result = StepResult(step.job, None, not_before, None, None, 'not_started')
    requested = now()
    try:
        op = client.run_job(request=_request(run_v2, project, region, step),
                            timeout=RUN_JOB_TIMEOUT_SECONDS, retry=None)
    except Exception as exc:  # named below; the next step still runs
        log.error('step=%s execution=- not_before=%s started=- completed=- outcome=not_started error=%s',
                  step.job, _et(not_before), type(exc).__name__)
        return result
    result.started = requested
    # The execution run_job started, named once here, so a step line names it
    # whatever a later read returns (reviewer's L3 on spec C).
    name = _started_execution(op)
    if name is None:
        log.error('execution_name_unavailable job=%s: run_job named no execution, '
                  'so there is nothing to wait on', step.job)
        result.outcome = 'failed'
    else:
        result.execution = name.rsplit('/', 1)[-1]
        wait_end = (localize_assuming_eastern(datetime.combine(run_date, REACTION_WAIT_ENDS))
                    if step.wait_seconds is None
                    else as_utc_instant(requested) + timedelta(seconds=step.wait_seconds))
        execution = _wait(executions, name, step.job, wait_end, now, sleep)
        if execution is not None:
            result.completed = execution.completion_time
            result.outcome = 'succeeded' if _succeeded(execution) else 'failed'
        else:
            result.outcome = 'unfinished'
            if step.wait_seconds is None:
                log.error('reactions_unfinished execution=%s', result.execution)
    (log.info if result.outcome == 'succeeded' else log.error)(
        'step=%s execution=%s not_before=%s started=%s completed=%s outcome=%s',
        step.job, result.execution or '-', _et(not_before), _et(result.started),
        _et(result.completed), result.outcome)
    return result


def run_chain(run_v2, *, project: str, region: str, run_date: date,
              now: Callable[[], datetime], sleep: Callable[[float], None]) -> list[StepResult]:
    """Run the five STEPS in order on `run_date` (an Eastern date)."""
    client = run_v2.JobsClient()
    executions = run_v2.ExecutionsClient()
    return [_run_step(run_v2, client, executions, step, project=project, region=region,
                      run_date=run_date, now=now, sleep=sleep) for step in STEPS]


def _required_env(name: str) -> str:
    value = os.environ.get(name, '').strip()
    if not value:
        raise RuntimeError(f'{name} is required: set it on the earnings-sunday-chain job')
    return value


def main(argv: list[str] | None = None, *, run_v2=None,
         now: Callable[[], datetime] | None = None,
         sleep: Callable[[float], None] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--allow-any-day', action='store_true',
                        help='Run on a day that is not Sunday in Eastern time (a replay).')
    args = parser.parse_args(argv)
    project = _required_env('GCP_PROJECT')
    region = _required_env('GCP_REGION')
    now = now or eastern_now
    sleep = sleep or _time.sleep
    run_date = as_eastern_time(now()).date()
    if run_date.weekday() != 6 and not args.allow_any_day:
        log.error('earnings-sunday-chain: %s is not a Sunday in Eastern time; nothing started '
                  '(pass --allow-any-day to run anyway)', run_date.isoformat())
        return 2
    if run_v2 is None:
        run_v2 = importlib.import_module('google.cloud.run_v2')
    results = run_chain(run_v2, project=project, region=region, run_date=run_date,
                        now=now, sleep=sleep)
    succeeded = sum(r.outcome == 'succeeded' for r in results)
    (log.info if succeeded == len(results) else log.error)(
        'earnings-sunday-chain: %d of %d steps succeeded (%s)', succeeded, len(results),
        ', '.join(f'{r.job}={r.outcome}' for r in results))
    return 0 if succeeded == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())

"""Reachability invariants for gcp/deploy.sh — #829 (K1), #834 (D2), #831 (K3).

Three audit findings were one missing invariant. `gamma-levels-daily`
scheduled a job (`p2-build-gamma-levels`) that no `deploy_*` function
created: the job was made by hand, so its image, memory, timeout and
retries lived nowhere in version control (#829, #834). Three Discord
backing-job deploy functions were defined but unreachable from the
dispatcher, and `all)` deployed neither the slash-command service nor its
jobs (#831). Nothing checked that a scheduler's target is a job the script
creates, or that `./gcp/deploy.sh all` reproduces what production runs, so
a fresh-environment rebuild would silently come up partial.

These tests parse deploy.sh statically (comment lines stripped) and pin:

1. every `_schedule*` target is a job or service some `deploy_*` creates;
2. every `deploy_*` function is reachable from the dispatcher;
3. `all)` (transitively) creates every scheduled job and service;
4. the captured `p2-build-gamma-levels` spec matches the live job
   (`gcloud run jobs describe`, 2026-09-07): research image, cpu 2,
   memory 2Gi, max-retries 0, task-timeout 5400.
"""
from __future__ import annotations

import json
import os
import re
import stat
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
DEPLOY_SH = (REPO / "gcp/deploy.sh").read_text()
# Comment lines would otherwise register phantom targets (a commented-out
# `_schedule_with_args "p7b-classifier-daily" ...` line still exists).
CODE = "\n".join(l for l in DEPLOY_SH.splitlines() if not l.lstrip().startswith("#"))

_FN_RE = re.compile(r"^([a-z_][a-z0-9_]*)\(\)\s*\{", re.M)


def _functions() -> dict[str, str]:
    bodies = {}
    for name in _FN_RE.findall(CODE):
        m = re.search(r"^" + name + r"\(\)\s*\{(.*?)^\}", CODE, re.M | re.S)
        assert m, f"could not delimit function {name}"
        bodies[name] = m.group(1)
    return bodies


FNS = _functions()
DISPATCH = CODE[CODE.index('case "${1:-help}" in'):]
ALL_BLOCK = re.search(r"\n\s+all\)\s*\n(.*?)\n\s+;;", DISPATCH, re.S).group(1)


def _closure(seed: set[str]) -> set[str]:
    reach, stack = set(), list(seed)
    while stack:
        f = stack.pop()
        if f in reach:
            continue
        reach.add(f)
        stack.extend(g for g in FNS if g not in reach and re.search(r"\b" + g + r"\b", FNS[f]))
    return reach


def _called_from(text: str) -> set[str]:
    return {f for f in FNS if re.search(r"\b" + f + r"\b", text)}


def _created_by(fns: set[str]) -> set[str]:
    out = set()
    for f in fns:
        out |= set(re.findall(r"gcloud run jobs create\s+([A-Za-z0-9\-]+)", FNS[f]))
        out |= set(re.findall(r"gcloud run deploy\s+([A-Za-z0-9\-]+)", FNS[f]))
    return out


# Every scheduler variant takes (name, cron, target) as its first three
# positional args, possibly split across `\`-continued lines.
_SCHED_RE = re.compile(
    r'_schedule[a-z_]*\s+"[^"]+"\s*(?:\\\n\s*)?"[^"]+"\s*(?:\\\n\s*)?"([^"]+)"'
)
SCHEDULED = set(_SCHED_RE.findall(FNS["deploy_schedulers"]))
# The notifier service is deployed under a variable name and is not a
# scheduler target, so it does not participate in the target checks.
DEPLOY_FNS = sorted(f for f in FNS if f.startswith("deploy_"))


def test_schedulers_were_parsed():
    assert {"phase6-playbook", "signal-monitor", "discord-interactions"} <= SCHEDULED
    assert "p2-build-gamma-levels" in SCHEDULED, "the K1 target must be visible to the parser"
    assert "p7b-next-candle-classifier" not in SCHEDULED, "commented-out schedule lines must be ignored"
    assert len(SCHEDULED) > 30


def test_every_schedule_target_is_created_by_some_deploy_function():
    """#829: a scheduler pointing at a job nothing creates is a rebuild trap."""
    created = _created_by(set(FNS))
    missing = sorted(SCHEDULED - created)
    assert not missing, (
        f"_schedule targets with no `gcloud run jobs create`/`gcloud run deploy` "
        f"in any deploy function: {missing}"
    )


def test_every_deploy_function_is_reachable_from_the_dispatcher():
    """#831: an unreachable deploy_* reads as available infrastructure but
    can never run."""
    reach = _closure(_called_from(DISPATCH))
    dead = sorted(f for f in DEPLOY_FNS if f not in reach)
    assert not dead, f"deploy_* functions unreachable from any dispatcher target: {dead}"


def test_all_target_creates_every_scheduled_job_and_service():
    """#829/#831 definition of done: `./gcp/deploy.sh all` on an empty
    project must produce every job and service its schedulers target."""
    created = _created_by(_closure(_called_from(ALL_BLOCK)))
    missing = sorted(SCHEDULED - created)
    assert not missing, f"scheduled targets `all)` never creates: {missing}"


def test_all_target_deploys_discord_service_and_its_backing_jobs():
    """#831 (Codex on #802): the slash-command service and the three jobs
    it dispatches (gcp/discord_interactions/main.py execute()s
    backfill-ticker, validate-brief, backtest) must survive a rebuild."""
    created = _created_by(_closure(_called_from(ALL_BLOCK)))
    for job in ("discord-interactions", "backfill-ticker", "validate-brief", "backtest"):
        assert job in created, f"{job} is not created by all)"


def test_all_target_creates_the_job_both_cloud_build_triggers_update():
    """Codex on #1022: apply-schema-cloudbuild.yaml and the staging deploy
    both `gcloud run jobs update apply-schema-migrations`, which requires
    the job to exist, and only the separate `apply-schema)` target created
    it. A rebuild from `all)` then left every staging deploy unable to
    reach its `deploy` step."""
    created = _created_by(_closure(_called_from(ALL_BLOCK)))
    assert "apply-schema-migrations" in created, "apply-schema-migrations is not created by all)"
    assert "deploy_apply_schema_migrations" in _called_from(ALL_BLOCK)


def test_discord_target_deploys_service_and_backing_jobs_together():
    m = re.search(r"\n\s+discord\)\s*(.*?);;", DISPATCH, re.S)
    assert m, "discord) dispatcher target missing"
    created = _created_by(_closure(_called_from(m.group(1))))
    assert {"discord-interactions", "backfill-ticker", "validate-brief", "backtest"} <= created


def test_market_data_target_deploys_only_the_two_price_fetchers():
    """#1188 changes the symbol every AlphaVantage price call sends. Its two
    jobs were reachable only through `fetchers`, which deploys about thirty
    jobs, or through `all`."""
    arms = _dispatch_arms()
    assert "market-data" in arms, "market-data) dispatcher target missing"
    created = _created_by(_closure(_called_from(arms["market-data"])))
    assert created == {"fetch-market-data", "fetch-premarket-refresh"}, created


def test_historical_signals_target_deploys_only_the_nightly_writer():
    """#1167 changes the tags `run_historical_signals` writes, and its job was
    reachable only through `insights`, which also deploys the insight pipeline
    and its Discord push, or through `all`. Deploying that change meant
    deploying jobs it does not touch."""
    arms = _dispatch_arms()
    assert "historical-signals" in arms, "historical-signals) dispatcher target missing"
    created = _created_by(_closure(_called_from(arms["historical-signals"])))
    assert created == {"historical-signals-watchlist"}, created


def _gamma_levels_body() -> str:
    assert "deploy_p2_build_gamma_levels" in FNS, \
        "deploy_p2_build_gamma_levels() must exist (#834: the job's config lives nowhere in the repo)"
    return FNS["deploy_p2_build_gamma_levels"]


@pytest.mark.parametrize("flag", [
    # The research image, resolved to a digest at deploy time (#1171); it
    # was the floating `${IMAGE}:research` tag.
    r'research_image=\$\(_research_image_ref\) \|\| return 1',
    r'--image\s+"\$\{research_image\}"',
    r"--memory\s+2Gi",
    r"--cpu\s+2\b",
    r"--max-retries\s+0",
    r"--task-timeout\s+5400",
    r'--service-account\s+"\$\{SA_EMAIL\}"',
    r'--command\s+"python"',
    r'--args="-m,gcp\.research\.p2_build_gamma_levels"',
    r"--set-secrets=DB_PASS=db-trading-pass:latest",
    r'--set-env-vars\s+"\$\{ENV_STRING\}"',
])
def test_p2_build_gamma_levels_reproduces_the_live_spec(flag):
    """#834: captured from `gcloud run jobs describe p2-build-gamma-levels`
    on 2026-09-07 — image trading-system:research, python -m
    gcp.research.p2_build_gamma_levels, cpu 2, memory 2Gi, maxRetries 0,
    timeoutSeconds 5400, SA trading-runner, env CLOUD_SQL_CONNECTION_NAME/
    DB_USER/DB_NAME/GCS_BUCKET + DB_PASS secret. Default args only, so the
    nightly run rebuilds the current year (see the module's --start-year)."""
    body = _gamma_levels_body()
    assert re.search(flag, body), f"{flag} not found in deploy_p2_build_gamma_levels"


def test_p2_build_gamma_levels_create_and_update_carry_the_same_command():
    body = _gamma_levels_body()
    assert body.count('--args="-m,gcp.research.p2_build_gamma_levels"') == 2, \
        "both the create and the update branch must set the module explicitly"


def test_gamma_levels_dispatcher_target_uses_the_research_image_without_rebuilding_latest():
    m = re.search(r"\n\s+gamma-levels\)\s*(.*?);;", DISPATCH, re.S)
    assert m, "gamma-levels) dispatcher target missing (#829)"
    assert "deploy_p2_build_gamma_levels" in m.group(1)
    assert "build_image" not in m.group(1), \
        "research-image jobs deploy from :research; do not rebuild :latest for them"


def test_all_builds_the_research_image_before_any_research_job():
    """Codex on #1022: deploy_indicator_correlation deploys from
    ${IMAGE}:research and ran before build_research_image in `all)`, so it
    stayed on the previous research digest (or failed on a fresh project
    where the tag did not exist yet). The research build must precede the
    first function that deploys from that tag."""
    order = [f for f in re.findall(r"^\s*([a-z_][a-z0-9_]*)\s*$", ALL_BLOCK, re.M) if f in FNS]
    assert "build_research_image" in order, "all) must build the research image"
    build_at = order.index("build_research_image")
    # A research deploy reads the image through _research_image_ref (#1171),
    # which returns what build_research_image built in this run, so a deploy
    # ordered before the build would pin the previous research digest.
    research_users = [f for f in order
                      if "_research_image_ref" in FNS[f] and f != "build_research_image"]
    assert research_users, "expected at least one research-image deploy in all)"
    early = [f for f in research_users if order.index(f) < build_at]
    assert not early, f"research-image deploys before build_research_image: {early}"


@pytest.mark.parametrize("fn, flag", [
    ("deploy_build_options_greeks", r"--task-timeout\s+7200"),
    ("deploy_strat_engine", r"--memory\s+16Gi"),
])
def test_research_jobs_newly_in_all_declare_their_live_sizing(fn, flag):
    """Codex on #1022: `all` now redeploys these jobs, and their declared
    sizing was below the values raised by hand after production failures
    (greeks timeout 3600 vs live 7200; strat-engine 8Gi vs live 16Gi, read
    with `gcloud run jobs describe` on 2026-09-07). Both branches carry the
    live value so a redeploy converges rather than halves the budget."""
    body = FNS[fn]
    assert len(re.findall(flag, body)) == 2, f"{fn}: {flag} must be on the create and update branches"


def test_backfill_ticker_declares_max_retries_zero_on_both_branches():
    """Internal review of #1022 (capacity): backfill-ticker carried
    `--max-retries 1` with no justification at the flag (Rule 0.5), and
    the update branch omitted it, so a live job kept whatever it had. A
    retry on a permanent failure (bad ticker, AV outage) only doubles the
    AV calls and the /replay caller's wait; the job is dispatched
    per calendar month with --wait, so the caller re-runs on failure."""
    body = _functions()["deploy_backfill_ticker"]
    create, update = body.split("gcloud run jobs update", 1)
    assert "--max-retries 0" in create, create
    assert "--max-retries 1" not in body
    assert "--max-retries 0" in update, "the update branch must converge max-retries too"


# ── the DB_SECRET_FLAG exemption list (#1022) ─────────────────────────────


def _flag_exempt_targets() -> set[str]:
    """The dispatcher labels that skip resolving DB_SECRET_FLAG."""
    m = re.search(r"\ncase \"\$\{1:-\}\" in\n\s*([^)]+)\)\s*_NEEDS_DEPLOY_CREDS=0", CODE)
    assert m, "the deploy-credentials case statement moved or changed shape"
    # The pattern list wraps over several lines with `\` continuations.
    flat = m.group(1).replace("\\", " ").replace("\n", " ")
    return {lbl.strip().strip('"') for lbl in flat.split("|") if lbl.strip()}


def test_no_flag_exempt_target_consumes_the_secret_flag():
    """Skipping the probe for a target that DOES use ${DB_SECRET_FLAG}
    or ${ENV_STRING}
    would deploy that job with an empty --set-secrets, i.e. silently strip
    its credentials. The exemption is therefore only valid for targets that
    never reach the flag, and this is the check that keeps the list honest
    as targets are added."""
    exempt = _flag_exempt_targets()
    arms = _dispatch_arms()
    for label in sorted(exempt):
        if label in ("help", ""):
            continue
        assert label in arms, f"exempt label {label!r} is not a dispatcher target"
        for token in ("DB_SECRET_FLAG", "ENV_STRING"):
            assert not _reaches_token(arms[label], token), (
                f"./gcp/deploy.sh {label} skips resolving {token} but uses it")


def test_setup_and_the_secret_bootstraps_are_exempt():
    """setup enables the Secret Manager API and setup-notifier-secrets
    creates secrets; neither can require them to be readable first."""
    exempt = _flag_exempt_targets()
    for label in ("setup", "setup-notifier-secrets"):
        assert label in exempt, f"{label} must not gate on a Secret Manager read"


def _dispatch_arms() -> dict[str, str]:
    body = DISPATCH[:DISPATCH.index("\nesac")]
    arms: dict[str, str] = {}
    for m in re.finditer(r"^\s{4}([a-z0-9|_\-\"]+)\)(.*?);;", body, re.S | re.M):
        for lbl in m.group(1).split("|"):
            arms[lbl.strip().strip('"')] = m.group(2)
    return arms


def _reaches_token(body: str, token: str, seen: set[str] | None = None) -> bool:
    seen = set() if seen is None else seen
    if token in body:
        return True
    for fn in FNS:
        if fn in seen or not re.search(r"\b" + fn + r"\b", body):
            continue
        seen.add(fn)
        if _reaches_token(FNS[fn], token, seen):
            return True
    return False


def test_p2_build_gamma_levels_takes_only_the_database_password():
    """The live job holds exactly one secret (`gcloud run jobs describe
    p2-build-gamma-levels`, 2026-09-08: DB_PASS <- db-trading-pass, plus
    four plain env vars), and the module reads no API key or webhook.
    Deploying it through the shared ${DB_SECRET_FLAG} would hand it the
    AlphaVantage key and three Discord webhooks on the next run of this
    target — a capture that widens what it captured."""
    body = _gamma_levels_body()
    assert "DB_SECRET_FLAG" not in body, (
        "the shared secret set grants more than this job uses")
    assert body.count("--set-secrets=DB_PASS=db-trading-pass:latest") == 2, (
        "both the create and the update branch must name the one secret")


def _reaches_a_secret_read(body: str) -> bool:
    """True when the target resolves ANY Secret Manager value — either
    through the two eagerly-gated variables or by calling `_secret`
    itself (the `non_secret_env` locals do the latter)."""
    return any(_reaches_token(body, t)
               for t in ("DB_SECRET_FLAG", "ENV_STRING", "_secret "))


def test_targets_that_read_no_secret_are_exempt_from_the_eager_probe():
    """Codex on #1022: `./gcp/deploy.sh schedulers` fell through to
    `*) _NEEDS_DEPLOY_CREDS=1`, so it resolved db-trading-pass, the four
    API keys, cloud-sql-connection-name and db-trading-user before the
    dispatcher ran — while `deploy_schedulers` and its seven `_schedule*`
    helpers reference none of them. `set -e` on a failed probe means a
    scheduler administrator without Secret Manager payload access cannot
    repair a cron at all, and every run hands the session secrets it has
    no use for.

    The exemption list is therefore an invariant in both directions: the
    sibling test forbids exempting a target that DOES read a secret, and
    this one forbids gating a target that reads none."""
    exempt = _flag_exempt_targets()
    offenders = sorted(
        label for label, body in _dispatch_arms().items()
        if label not in exempt and label != "help" and not _reaches_a_secret_read(body))
    assert not offenders, (
        f"these targets resolve no Secret Manager value yet gate on one: {offenders}")


# The late premarket run (FEAT-DEPLOY-001, 2026-11-14 premarket-late-run).

# A gcloud that records every argv as one JSON line and keeps scheduler
# entries as state, so a create or update is followed by a truthful read back.
# STUB_EXISTING (comma list) makes describe succeed before any write;
# STUB_PAUSED makes such an entry read back PAUSED after its update;
# STUB_DRIFT_CRON=NAME makes that entry read back another cron.
# STUB_FAIL_RUN_CREATE=1 makes every `run jobs create` exit 1, so a deploy
# function's update branch runs.
# STUB_ABSENT_JOBS (comma list) makes `run jobs describe NAME` exit 1;
# STUB_FAIL_WRITE (comma list) makes a scheduler create or update of NAME
# exit 1; a scheduler delete of NAME marks it deleted, so describe answers
# NOT_FOUND after it, and exits 1 for names in STUB_FAIL_DELETE;
# STUB_DRIFT=NAME:FIELD:VALUE overrides one stored field (schedule,
# time_zone, uri, state) in NAME's read back.
_STATEFUL_GCLOUD = r"""#!/usr/bin/env python3
import base64, json, os, pathlib, sys
a = sys.argv[1:]
out = pathlib.Path(os.environ["OUT"])
with (out / "argv.jsonl").open("a") as f:
    f.write(json.dumps(a) + "\n")
def listed(var, name):
    return name in os.environ.get(var, "").split(",")
if a[:3] == ["run", "jobs", "create"] and os.environ.get("STUB_FAIL_RUN_CREATE") == "1":
    sys.exit(1)
if a[:3] == ["run", "jobs", "describe"] and listed("STUB_ABSENT_JOBS", a[3]):
    sys.stderr.write(f"ERROR: (gcloud.run.jobs.describe) Cannot find job [{a[3]}].\n")
    sys.exit(1)
if a[:2] != ["scheduler", "jobs"]:
    sys.exit(0)
store = out / "sched"
store.mkdir(exist_ok=True)
def flag(name):
    for i, x in enumerate(a):
        if x == name:
            return a[i + 1]
        if x.startswith(name + "="):
            return x.split("=", 1)[1]
    return None
verb = a[2]
name = a[4] if verb in ("create", "update") else a[3]
path = store / (name + ".json")
deleted = store / (name + ".deleted")
seeded = name in os.environ.get("STUB_EXISTING", "").split(",")
if verb == "delete":
    if listed("STUB_FAIL_DELETE", name):
        sys.exit(1)
    deleted.write_text("")
    sys.exit(0)
if verb in ("create", "update"):
    if listed("STUB_FAIL_WRITE", name):
        sys.exit(1)
    if deleted.exists():
        deleted.unlink()
    old = json.loads(path.read_text()) if path.exists() else {}
    headers = flag("--headers") or flag("--update-headers") or ""
    paused = seeded and name in os.environ.get("STUB_PAUSED", "").split(",")
    path.write_text(json.dumps({
        "schedule": flag("--schedule"), "time_zone": flag("--time-zone"),
        "uri": flag("--uri"), "body": flag("--message-body") or "",
        "override": dict(h.split("=", 1) for h in headers.split(",") if h).get("X-HTTP-Method-Override", ""),
        "state": old.get("state", "PAUSED" if paused else "ENABLED"),
    }))
    sys.exit(0)
if verb == "describe":
    if deleted.exists():
        sys.stderr.write("ERROR: NOT_FOUND: job not found\n")
        sys.exit(1)
    if not path.exists():
        if not seeded:
            sys.stderr.write("ERROR: NOT_FOUND: job not found\n")
            sys.exit(1)
        sys.exit(0)
    row = json.loads(path.read_text())
    if os.environ.get("STUB_DRIFT_CRON") == name:
        row["schedule"] = "0 0 * * *"
    drift = os.environ.get("STUB_DRIFT", "").split(":", 2)
    if len(drift) == 3 and drift[0] == name:
        row[drift[1]] = drift[2]
    fmt = flag("--format") or ""
    fields = {"schedule": row["schedule"], "timeZone": row["time_zone"] or "",
              "httpTarget.uri": row["uri"], "state": row["state"],
              "httpTarget.headers.X-HTTP-Method-Override": row["override"],
              "httpTarget.body": base64.b64encode(row["body"].encode()).decode()}
    if fmt.startswith("value(") and fmt.endswith(")"):
        print("\t".join(fields.get(k, "") for k in fmt[6:-1].split(",")))
sys.exit(0)
"""

_URI = "https://us-east1-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/proj/jobs/{}:run"
_LATE = {"premarket-refresh-late": "fetch-premarket-refresh", "premarket-brief-late": "premarket-brief"}
_LATE_BODY = {"overrides": {"containerOverrides": [{"env": [
    {"name": "BRIEF_TRIGGERED_BY", "value": "cloud-scheduler:premarket-brief-late"},
    {"name": "BRIEF_RUN_SLOT", "value": "late"}]}]}}
_UNCHANGED = {
    "premarket-refresh-daily": ("20 8 * * 1-5", "fetch-premarket-refresh"),
    "premarket-brief-daily": ("30 8 * * 1-5", "premarket-brief"),
    "earnings-reactions-brief-daily": ("35 8 * * 1-5", "earnings-reactions-brief"),
    "insight-pipeline-daily": ("45 8 * * 1-5", "insight-pipeline"),
    "insight-discord-push-daily": ("15 9 * * 1-5", "insight-discord-push"),
    "signal-monitor-daily": ("25 9 * * 1-5", "signal-monitor"),
}


def _run_schedulers(tmp_path, call="deploy_schedulers", **stub_env):
    """Run `call` with every function deploy_schedulers reaches, against the stateful stub.

    Returns (completed process, argv lists, scheduler state by entry name)."""
    binder = tmp_path / "bin"
    binder.mkdir(parents=True)
    g = binder / "gcloud"
    g.write_text(_STATEFUL_GCLOUD)
    g.chmod(g.stat().st_mode | stat.S_IEXEC)
    env = dict(os.environ, PATH=f"{binder}:{os.environ['PATH']}", OUT=str(tmp_path), **stub_env)
    defs = "\n".join(f"{n}() {{{FNS[n]}}}" for n in sorted(_closure({"deploy_schedulers"})))
    script = ("set -uo pipefail\n"
              "PROJECT_ID=proj; REGION=us-east1; SA_EMAIL=sa@proj.iam.gserviceaccount.com\n"
              f"{defs}\n{call}\necho \"rc=$?\"\n")
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                       env=env, cwd=str(REPO), timeout=300)
    log = tmp_path / "argv.jsonl"
    argv = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    sched = {p.stem: json.loads(p.read_text()) for p in (tmp_path / "sched").glob("*.json")}
    return r, argv, sched


def _writes(argv, name):
    return [a for a in argv if a[:2] == ["scheduler", "jobs"] and a[2] in ("create", "update") and a[4] == name]


def test_late_premarket_schedulers_are_declared_and_converge(tmp_path):
    # a project without the entries: both are created, read back and reported verified
    r, argv, sched = _run_schedulers(tmp_path / "fresh")
    assert r.stdout.endswith("All schedulers configured.\nrc=0\n"), r.stdout[-800:] + r.stderr[-800:]
    for name, job in _LATE.items():
        assert (sched[name]["schedule"], sched[name]["time_zone"], sched[name]["uri"], sched[name]["state"]) == \
            ("20 9 * * 1-5", "America/New_York", _URI.format(job), "ENABLED"), name
        assert [a[2] for a in _writes(argv, name)] == ["create"], name
        assert f"  {name}: verified 20 9 * * 1-5" in r.stdout, name
    body = sched["premarket-brief-late"]["body"]
    assert json.loads(body) == _LATE_BODY
    assert body.index("BRIEF_TRIGGERED_BY") < body.index("BRIEF_RUN_SLOT")
    assert sched["premarket-refresh-late"]["body"] == ""
    for name, (cron, job) in _UNCHANGED.items():
        assert (sched[name]["schedule"], sched[name]["time_zone"], sched[name]["uri"]) == \
            (cron, "America/New_York", _URI.format(job)), name

    # entries that already exist: one update each, carrying the same cron, zone, uri and body
    r, argv, sched = _run_schedulers(tmp_path / "existing", STUB_EXISTING=",".join(_LATE))
    assert r.stdout.endswith("rc=0\n"), r.stderr[-800:]
    for name, job in _LATE.items():
        assert [a[2] for a in _writes(argv, name)] == ["update"], name
        assert (sched[name]["schedule"], sched[name]["time_zone"], sched[name]["uri"]) == \
            ("20 9 * * 1-5", "America/New_York", _URI.format(job)), name
    assert json.loads(sched["premarket-brief-late"]["body"]) == _LATE_BODY

    # a read back that differs: the helper returns nonzero and deploy_schedulers counts it
    for name in _LATE:
        r, _, _ = _run_schedulers(tmp_path / f"drift-{name}", STUB_DRIFT_CRON=name)
        assert r.stdout.endswith("rc=1\n") and "All schedulers configured." not in r.stdout, name
        assert f"ERROR: {name} read back as [0 0 * * *" in r.stderr, r.stderr[-800:]

    # a paused entry is reported, not passed over as configured
    r, _, sched = _run_schedulers(tmp_path / "paused", STUB_EXISTING="premarket-brief-late",
                                  STUB_PAUSED="premarket-brief-late")
    assert sched["premarket-brief-late"]["state"] == "PAUSED"
    assert r.stdout.endswith("rc=1\n") and "ERROR: premarket-brief-late read back as" in r.stderr, r.stderr[-800:]


def test_schedule_brief_slot_refuses_a_fourth_argument_that_is_not_key_value(tmp_path):
    for i, bad in enumerate(("BRIEF_RUN_SLOT", "=late", "")):
        r, argv, sched = _run_schedulers(
            tmp_path / str(i), call=f"_schedule_brief_slot n '20 9 * * 1-5' premarket-brief '{bad}'")
        assert r.stdout.endswith("rc=1\n") and argv == [] and sched == {}, (bad, r.stdout, r.stderr)
        assert "must be KEY=VALUE" in r.stderr, bad


def test_late_brief_scheduler_needs_the_late_slot_in_the_image():
    from gcp import premarket_brief
    assert "late" in premarket_brief.RUN_SLOTS


# The reaction job's sizing (FEAT-DEPLOY-001 spec C r2 Design 3).

def _run_deploy_fn(tmp_path, fn, **stub_env):
    """Run deploy function `fn`, with every function it reaches defined,
    against the recording stub. Returns the recorded `run jobs create|update`
    argv lists, in order."""
    binder = tmp_path / "bin"
    binder.mkdir(parents=True)
    g = binder / "gcloud"
    g.write_text(_STATEFUL_GCLOUD)
    g.chmod(g.stat().st_mode | stat.S_IEXEC)
    env = dict(os.environ, PATH=f"{binder}:{os.environ['PATH']}", OUT=str(tmp_path), **stub_env)
    defs = "\n".join(f"{n}() {{{FNS[n]}}}" for n in sorted(_closure({fn})))
    script = ("set -uo pipefail\n"
              "PROJECT_ID=proj; REGION=us-east1; SA_EMAIL=sa@proj.iam.gserviceaccount.com\n"
              "IMAGE_REF=img@sha256:0; DB_SECRET_FLAG=--set-secrets=DB_PASS=db-trading-pass:latest\n"
              "ENV_STRING=DB_NAME=trading\n"
              f"{defs}\n{fn}\necho \"rc=$?\"\n")
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                       env=env, cwd=str(REPO), timeout=120)
    assert r.stdout.endswith("rc=0\n"), r.stdout[-800:] + r.stderr[-800:]
    log = tmp_path / "argv.jsonl"
    argv = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    return [a for a in argv if a[:2] == ["run", "jobs"] and a[2] in ("create", "update")]


def _flag(argv, name):
    for i, x in enumerate(argv):
        if x == name:
            return argv[i + 1]
        if x.startswith(name + "="):
            return x.split("=", 1)[1]
    return None


def test_compute_earnings_reactions_declares_its_sizing_on_both_branches(tmp_path):
    """Both branches carry the 19,800 s timeout, no retry, 2Gi and 1 CPU, so
    a fresh create matches the live job and an update converges on it
    (spec C r2 Design 3, done_when[2]). On main the create passed 1800,
    --max-retries 1 and 1Gi, and the update 1800 with neither --max-retries
    nor --memory."""
    created = _run_deploy_fn(tmp_path / "create", "deploy_compute_earnings_reactions")
    assert [a[2:4] for a in created] == [["create", "compute-earnings-reactions"]]
    both = _run_deploy_fn(tmp_path / "update", "deploy_compute_earnings_reactions",
                          STUB_FAIL_RUN_CREATE="1")
    assert [a[2:4] for a in both] == [["create", "compute-earnings-reactions"],
                                      ["update", "compute-earnings-reactions"]]
    for a in created + both:
        assert (_flag(a, "--task-timeout"), _flag(a, "--max-retries"), _flag(a, "--memory"),
                _flag(a, "--cpu")) == ("19800", "0", "2Gi", "1"), a


def test_earnings_sunday_chain_declares_its_sizing_on_both_branches(tmp_path):
    """The chain job (spec C r2 Design 4, Deploy): 512Mi, 1 CPU, no retry, an
    18,000 s timeout and its own project and region on both branches, no
    database secret, and deployed with the fetchers."""
    created = _run_deploy_fn(tmp_path / "create", "deploy_earnings_sunday_chain")
    assert [a[2:4] for a in created] == [["create", "earnings-sunday-chain"]]
    both = _run_deploy_fn(tmp_path / "update", "deploy_earnings_sunday_chain",
                          STUB_FAIL_RUN_CREATE="1")
    assert [a[2:4] for a in both] == [["create", "earnings-sunday-chain"],
                                      ["update", "earnings-sunday-chain"]]
    for a in created + both:
        assert (_flag(a, "--memory"), _flag(a, "--cpu"), _flag(a, "--max-retries"),
                _flag(a, "--task-timeout"), _flag(a, "--service-account"), _flag(a, "--command"),
                _flag(a, "--set-env-vars")) == (
            "512Mi", "1", "0", "18000", "sa@proj.iam.gserviceaccount.com",
            "python,-m,gcp.earnings_sunday_chain", "GCP_PROJECT=proj,GCP_REGION=us-east1"), a
        assert not any(x.startswith("--set-secrets") for x in a), a
    assert "earnings-sunday-chain" in _created_by(_closure({"deploy_fetchers"}))


# The Sunday scheduler swap (FEAT-DEPLOY-001 spec C r2 Design 5).

_SUNDAY_OLD = ["weekly-earnings-refresh-reactions", "earnings-long-watchlist-sunday",
               "refresh-earnings-views-weekly", "earnings-sweep-sunday", "premarket-brief-sunday"]
_WEEKDAY_OLD = ["daily-earnings-refresh-history", "daily-earnings-refresh-reactions"]


def _sched_calls(argv, verbs, names):
    return [a for a in argv if a[:2] == ["scheduler", "jobs"] and a[2] in verbs
            and (a[4] if a[2] in ("create", "update") else a[3]) in names]


def test_sunday_chain_replaces_the_five_sunday_entries(tmp_path):
    """The chain's entry is created and read back (cron, time zone, target,
    state) before the five Sunday entries go; when the job is absent or the
    entry does not verify, none goes and the deploy fails; the two weekday
    entries are neither declared nor touched (spec C r2 Design 5,
    done_when[4]). On main deploy_schedulers creates all seven when absent."""
    seeded = ",".join(_SUNDAY_OLD + _WEEKDAY_OLD)
    r, argv, sched = _run_schedulers(tmp_path / "swap", STUB_EXISTING=seeded)
    assert r.stdout.endswith("All schedulers configured.\nrc=0\n"), r.stdout[-800:] + r.stderr[-800:]
    chain = sched["earnings-sunday-chain"]
    assert (chain["schedule"], chain["time_zone"], chain["uri"], chain["state"]) == \
        ("30 19 * * 0", "America/New_York", _URI.format("earnings-sunday-chain"), "ENABLED")
    readback = max(i for i, a in enumerate(argv) if a[:4] == ["scheduler", "jobs", "describe", "earnings-sunday-chain"])
    deletes = {a[3]: i for i, a in enumerate(argv) if a[:3] == ["scheduler", "jobs", "delete"]}
    assert set(deletes) == set(_SUNDAY_OLD) and min(deletes.values()) > readback
    assert _sched_calls(argv, ("create", "update", "delete"), _WEEKDAY_OLD) == []

    for case, env in (("absent", {"STUB_ABSENT_JOBS": "earnings-sunday-chain"}),
                      ("create", {"STUB_FAIL_WRITE": "earnings-sunday-chain"}),
                      ("cron", {"STUB_DRIFT": "earnings-sunday-chain:schedule:0 0 * * *"}),
                      ("zone", {"STUB_DRIFT": "earnings-sunday-chain:time_zone:UTC"}),
                      ("uri", {"STUB_DRIFT": "earnings-sunday-chain:uri:" + _URI.format("earnings-sweep")}),
                      ("state", {"STUB_DRIFT": "earnings-sunday-chain:state:PAUSED"})):
        r, argv, sched = _run_schedulers(tmp_path / case, STUB_EXISTING=seeded, **env)
        assert r.stdout.endswith("rc=1\n") and "All schedulers configured." not in r.stdout, case
        assert _sched_calls(argv, ("delete",), _SUNDAY_OLD) == [], case
        assert _sched_calls(argv, ("create", "update", "delete"), _WEEKDAY_OLD) == [], case
        if case == "absent":
            assert "earnings-sunday-chain" not in sched and "job earnings-sunday-chain not found" in r.stderr

    # Review Focus 5: a later deploy over a live chain entry converges and exits 0
    r, argv, _ = _run_schedulers(tmp_path / "again", STUB_EXISTING="earnings-sunday-chain")
    assert r.stdout.endswith("rc=0\n") and _sched_calls(argv, ("update",), ["earnings-sunday-chain"])

    assert "earnings-sunday-chain" in SCHEDULED and not (set(_SUNDAY_OLD + _WEEKDAY_OLD) & SCHEDULED)
    declared = set(re.findall(r'_schedule[a-z_]*\s+"([^"]+)"', FNS["deploy_schedulers"]))
    assert "earnings-sunday-chain" in declared and not (set(_SUNDAY_OLD + _WEEKDAY_OLD) & declared)
    assert "earnings-sunday-chain" in _created_by(_closure({"deploy_fetchers"}))


# The weekday retirement target (FEAT-DEPLOY-001 spec C r2 Design 5, Close-out step 4).

def _run_target(tmp_path, *args, **stub_env):
    """Run `bash gcp/deploy.sh ARGS` against the recording stub; returns the
    completed process and the recorded argv lists."""
    binder = tmp_path / "bin"
    binder.mkdir(parents=True)
    g = binder / "gcloud"
    g.write_text(_STATEFUL_GCLOUD)
    g.chmod(g.stat().st_mode | stat.S_IEXEC)
    env = dict(os.environ, PATH=f"{binder}:{os.environ['PATH']}", OUT=str(tmp_path),
               PROJECT_ID="proj", **stub_env)
    r = subprocess.run(["bash", "gcp/deploy.sh", *args], capture_output=True, text=True,
                       env=env, cwd=str(REPO), timeout=120)
    log = tmp_path / "argv.jsonl"
    return r, [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def test_retire_weekday_earnings_target(tmp_path):
    """./gcp/deploy.sh retire-weekday-earnings deletes the two weekday
    entries, reads each back as NOT_FOUND, builds nothing, touches no other
    scheduler or job, and fails when a delete fails (done_when[5]). On main
    the target does not exist."""
    r, argv = _run_target(tmp_path / "ok", "retire-weekday-earnings", STUB_EXISTING=",".join(_WEEKDAY_OLD))
    assert r.returncode == 0, r.stdout[-800:] + r.stderr[-800:]
    for name in _WEEKDAY_OLD:
        delete = argv.index(next(a for a in argv if a[:4] == ["scheduler", "jobs", "delete", name]))
        assert any(a[:4] == ["scheduler", "jobs", "describe", name] for a in argv[delete + 1:]), name
        assert f"{name}: NOT_FOUND" in r.stdout, r.stdout
    assert argv and all(a[:2] == ["scheduler", "jobs"] and a[2] in ("describe", "delete")
                        and a[3] in _WEEKDAY_OLD for a in argv), argv

    r, argv = _run_target(tmp_path / "fail", "retire-weekday-earnings", STUB_EXISTING=",".join(_WEEKDAY_OLD),
                          STUB_FAIL_DELETE="daily-earnings-refresh-reactions")
    assert r.returncode != 0 and "ERROR:" in r.stderr, r.stdout[-800:] + r.stderr[-800:]
    assert "daily-earnings-refresh-history: NOT_FOUND" in r.stdout
    assert all(a[:2] == ["scheduler", "jobs"] and a[3] in _WEEKDAY_OLD for a in argv), argv

    assert "retire-weekday-earnings" in _flag_exempt_targets()

"""Recommender release operations shared by CLI and HTTP."""

from rankgate.credential import policy as release_policy
from rankgate.credential.service import partial as partial_state
from rankgate.credential.service import policy_release
from rankgate.intake.contracts import digest, integer, key, object_fields
from rankgate.intake.service import configure as configure_experiment
from rankgate.intake.service import receive, record_key
from rankgate.ledger.service import Ledger
from rankgate.routing.service import resolve
from rankgate.snapshot.service import build as build_snapshot
from rankgate.snapshot.service import summary as snapshot_summary

# Present only to produce an explicit error instead of "unexpected fields".
POLICY_FIELDS = {"policy", "strategy", "mode", "partial"}


def required(raw, *names):
    object_fields(raw, set(names), {"generation"})


def request_generation(raw):
    if "generation" not in raw:
        return None
    return integer(raw["generation"], "generation", 0, 2**53 - 1)


def configure(state, raw):
    required(raw, "config")
    candidate = configure_experiment(raw["config"])
    if candidate == state.configuration:
        return {"experiment": candidate["experiment"], "status": "unchanged"}
    if state.configuration is not None:
        raise ValueError("one ledger serves exactly one ranking experiment")
    state.configuration = candidate
    return {"experiment": candidate["experiment"], "status": "configured"}


def upload(state, raw):
    required(raw, "receipt")
    receipt = receive(raw["receipt"], state.must_configure())
    name = record_key(receipt)
    previous = state.receipts.get(name)
    if previous is not None and previous["digest"] != receipt["digest"]:
        raise ValueError("shard receipt conflicts with stored evidence")
    state.receipts[name] = receipt
    return {
        "model": receipt["model"],
        "generation": receipt["generation"],
        "cohort": receipt["cohort"],
        "shard": receipt["shard"],
        "digest": receipt["digest"],
        "impressions": len(receipt["rows"]),
    }


def snapshot(state, raw):
    required(raw, "model", "evidence_generation")
    record = build_snapshot(
        state.must_configure(), list(state.receipts.values()),
        raw["model"], raw["evidence_generation"])
    state.record_snapshot(record)
    return {
        "digest": record["digest"],
        "summary": snapshot_summary(record),
        "coverage": record["coverage"],
        "policy": release_policy.describe(record, state.must_configure()),
    }


def release(state, raw):
    if isinstance(raw, dict) and raw.keys() & POLICY_FIELDS:
        raise ValueError(
            "release policy is fixed by the deployment and cannot be selected "
            "per request")
    required(raw, "request", "snapshot")
    config = state.must_configure()
    request = key(raw["request"], "request")
    fingerprint = digest({"snapshot": raw["snapshot"]})
    prior = state.requests.get(request)
    if prior is not None:
        if prior["fingerprint"] != fingerprint:
            raise ValueError("release request was already used for another snapshot")
        return prior["result"]
    record = state.snapshots.get(raw["snapshot"])
    if record is None:
        raise ValueError("unknown evidence snapshot")
    if state.current_snapshots.get(
            f"{record['model']}:{record['generation']}") != record["digest"]:
        raise ValueError(
            "release requires the current evidence snapshot for that model")
    current = build_snapshot(
        config, list(state.receipts.values()),
        record["model"], record["generation"])
    if current["digest"] != record["digest"]:
        raise ValueError(
            "release requires the current evidence snapshot; receipts changed "
            "after this snapshot was sealed")
    supersedes = state.active.get(record["experiment"])
    baseline_snapshot = state.baseline_snapshot()
    credential = policy_release(
        record, config, request, supersedes=supersedes,
        baseline_snapshot=baseline_snapshot)
    decision = "release" if record["coverage"]["ready"] else "canary"
    if decision == "canary":
        # A canary credential is still a release, but we keep a durable record
        # of which cohorts remain on the baseline and what evidence is missing.
        held = partial_state(
            record, config, decision="canary", active=supersedes,
            baseline_snapshot=baseline_snapshot)
        state.record_partial({**held, "credential": credential["digest"]})
    state.credentials[credential["digest"]] = credential
    state.active[record["experiment"]] = credential["digest"]
    if supersedes is not None:
        state.retire_superseded_holds(supersedes, credential["digest"])
    result = {
        "request": request,
        "credential": credential,
        "supersedes": supersedes,
        "decision": decision,
        "policy": release_policy.describe(record, config),
        "hold": state.holds.get(record["digest"]),
    }
    state.requests[request] = {
        "fingerprint": fingerprint,
        "result": result,
    }
    return result


def route(state, raw):
    required(raw, "cohort")
    credential = state.active_credential()
    model = resolve(credential["model_map"], raw["cohort"])
    return {
        "ticket": credential["ticket"],
        "cohort": raw["cohort"],
        "model": model,
        "snapshot": credential["snapshot"],
        "scope": credential["scope"],
        "policy": credential.get("policy", "global"),
        "evidence": credential.get("evidence", {}).get("cohorts", {}).get(
            raw["cohort"]),
    }


class Workbench:
    MUTATIONS = {
        "configure": configure,
        "upload": upload,
        "snapshot": snapshot,
        "release": release,
    }
    READS = {"status", "active", "evidence", "route", "receipts",
             "history", "integrity", "hold"}

    def __init__(self, database):
        self.ledger = Ledger(database)

    def routes(self):
        return sorted([*self.MUTATIONS, *self.READS])

    def execute(self, action, data):
        if not isinstance(data, dict):
            raise ValueError("request payload must be an object")
        if action in self.MUTATIONS:
            return self.ledger.apply(
                action, lambda state: self.MUTATIONS[action](state, data),
                expected_generation=request_generation(data))
        state = self.ledger.state()
        if action == "status":
            object_fields(data, set())
            return state.describe()
        if action == "active":
            object_fields(data, set())
            return state.active_credential()
        if action == "evidence":
            required(data, "snapshot")
            record = state.snapshots.get(data["snapshot"])
            if record is None:
                raise ValueError("unknown evidence snapshot")
            return record
        if action == "route":
            return route(state, data)
        if action == "receipts":
            object_fields(data, set())
            return state.receipt_history()
        if action == "history":
            object_fields(data, set(), {"after", "limit"})
            return self.ledger.history(**data)
        if action == "hold":
            object_fields(data, set(), {"snapshot"})
            if "snapshot" in data:
                record = state.holds.get(data["snapshot"])
                if record is None:
                    raise ValueError("unknown hold record")
                return record
            return state.hold_history()
        if action == "integrity":
            object_fields(data, set())
            return state.integrity_check()
        raise ValueError(f"unknown operation: {action}")

"""Issue credentials only for currently sealed release evidence."""

from rankgate.intake.contracts import digest, key
from rankgate.credential import policy as release_policy
from rankgate.credential.contracts import ReleaseCredential
from rankgate.routing.service import build_map
from rankgate.snapshot.service import validate


def cohort_evidence(snapshot, cohort):
    """Sealed evidence fact for one cohort in one snapshot."""
    coverage = snapshot["coverage"]["cohorts"][cohort]
    return {
        "snapshot": snapshot["digest"],
        "model": snapshot["model"],
        "generation": snapshot["generation"],
        "exposure": coverage["observed"],
        "required": coverage["required"],
        "missing": coverage["missing"],
        "ready": coverage["ready"],
        "weighted_delta": snapshot["cohorts"][cohort]["weighted_delta"],
        "gain_bps": snapshot["cohorts"][cohort]["gain_bps"],
        "sources": list(coverage["shards"]),
    }


def evidence_digest(snapshot, config, mapping, baseline_snapshot=None):
    """Per-cohort evidence the credential promises to have routed on.

    Every cohort records the model it was assigned plus the evidence that
    supports that assignment.  A cohort kept on the baseline records the
    baseline snapshot it falls back to, not the incomplete candidate evidence.
    """
    cohorts = {}
    for cohort, model in sorted(mapping.items()):
        uses_candidate = model == snapshot["model"]
        source = snapshot if uses_candidate else baseline_snapshot
        if source is None or source["model"] != model:
            # Only reachable through the low-level API without baseline
            # evidence; the workbench always supplies it.  Record the gap
            # honestly instead of inventing evidence.
            cohorts[cohort] = {
                "model": model,
                "snapshot": None,
                "ready": False,
                "bound": False,
            }
            continue
        row = cohort_evidence(source, cohort)
        row["bound"] = True
        if uses_candidate:
            row["candidate"] = cohort_evidence(snapshot, cohort)
        elif cohort in snapshot["cohorts"]:
            # The retained cohort still shows the partial candidate evidence
            # that justified holding it back, without routing on it.
            row["candidate"] = cohort_evidence(snapshot, cohort)
        cohorts[cohort] = row
    return {
        "policy": release_policy.POLICY,
        "experiment": config["experiment"],
        "snapshot": snapshot["digest"],
        "model": snapshot["model"],
        "generation": snapshot["generation"],
        "cohorts_covered": sorted(mapping),
        "candidate_cohorts": sorted(
            cohort for cohort, model in mapping.items()
            if model == snapshot["model"]),
        "retained_cohorts": sorted(
            cohort for cohort, model in mapping.items()
            if model != snapshot["model"]),
        "cohorts": cohorts,
    }


def ticket_for(request, snapshot, mapping):
    return "RC-" + digest({
        "request": request,
        "snapshot": snapshot["digest"],
        "mapping": mapping["mapping"],
    })[:16]


def build_credential(snapshot, config, request, mapping, scope, supersedes,
                     baseline_snapshot=None):
    return ReleaseCredential(
        ticket=ticket_for(request, snapshot, mapping),
        request=key(request, "request"),
        experiment=config["experiment"],
        snapshot=snapshot["digest"],
        model_map=mapping,
        scope=scope,
        supersedes=supersedes,
        policy=release_policy.POLICY,
        evidence=evidence_digest(
            snapshot, config, mapping["mapping"], baseline_snapshot),
    ).as_record()


def issue_global(snapshot, config, request, supersedes=None,
                 baseline_snapshot=None):
    validity = validate(snapshot, config)
    if not validity["globally_ready"]:
        raise ValueError("global release requires complete cohort evidence")
    mapping = build_map(
        config, {cohort: snapshot["model"] for cohort in config["cohorts"]})
    return build_credential(
        snapshot, config, request, mapping, "global", supersedes,
        baseline_snapshot=snapshot)


def issue_map(snapshot, config, request, mapping, supersedes=None,
              baseline_snapshot=None):
    validity = validate(snapshot, config)
    route = build_map(config, mapping)
    uses_candidate = False
    for cohort, model in route["mapping"].items():
        if model != snapshot["model"]:
            continue
        if not validity["cohorts"][cohort]["ready"]:
            raise ValueError("candidate model is assigned to an incomplete cohort")
        uses_candidate = True
    if not uses_candidate:
        raise ValueError("release map does not use the snapshot model")
    return build_credential(
        snapshot, config, request, route, "cohort", supersedes,
        baseline_snapshot=baseline_snapshot)


def issue_policy(snapshot, config, request, supersedes=None,
                 baseline_snapshot=None):
    """Apply the deployment's fixed partial-cohort policy.

    ``cohort-canary`` assigns the candidate only to cohorts whose evidence is
    complete and keeps every other cohort on the baseline.  A snapshot that is
    fully ready becomes an ordinary global release, so the normal chain is
    unchanged.  The caller cannot pick a different policy.
    """
    validity = validate(snapshot, config)
    facts = release_policy.describe(snapshot, config)
    if validity["globally_ready"]:
        return issue_global(snapshot, config, request, supersedes,
                            baseline_snapshot=baseline_snapshot)
    if not facts["candidate_cohorts"]:
        raise ValueError(
            "partial release requires at least one complete cohort")
    if baseline_snapshot is None:
        raise ValueError(
            "partial release requires sealed baseline evidence "
            "(build and seal a baseline snapshot first)")
    baseline_snapshot = validate_snapshot_record(baseline_snapshot, config)
    if baseline_snapshot["model"] != config["baseline_model"]:
        raise ValueError("partial release requires baseline evidence")
    for cohort in facts["retained_cohorts"]:
        if not baseline_snapshot["coverage"]["cohorts"][cohort]["ready"]:
            raise ValueError(
                f"retained cohort {cohort} lacks complete baseline evidence")
    mapping = build_map(config, release_policy.canary_mapping(snapshot, config))
    return build_credential(
        snapshot, config, request, mapping, "cohort", supersedes,
        baseline_snapshot=baseline_snapshot)


def validate_snapshot_record(record, config):
    validate(record, config)
    return record


def partial_record(snapshot, config, decision="hold", active=None,
                   baseline_snapshot=None):
    """Persist what a full candidate release still lacks.

    Produced for every partial candidate under the fixed policy, whether the
    deployment routes it as a canary or holds it.  It names the missing
    cohorts and exposure and the evidence already sealed.
    """
    facts = release_policy.describe(snapshot, config)
    coverage = snapshot["coverage"]["cohorts"]
    missing = []
    for cohort in facts["retained_cohorts"]:
        row = {
            "cohort": cohort,
            "observed": coverage[cohort]["observed"],
            "required": coverage[cohort]["required"],
            "missing": coverage[cohort]["missing"],
            "gain_bps": snapshot["cohorts"][cohort]["gain_bps"],
            "weighted_delta": snapshot["cohorts"][cohort]["weighted_delta"],
        }
        if baseline_snapshot is not None:
            row["baseline"] = cohort_evidence(baseline_snapshot, cohort)
        missing.append(row)
    return {
        "policy": release_policy.POLICY,
        "decision": decision,
        "experiment": config["experiment"],
        "snapshot": snapshot["digest"],
        "model": snapshot["model"],
        "generation": snapshot["generation"],
        "active_credential": active,
        "required_cohorts": sorted(config["cohorts"]),
        "ready_cohorts": facts["candidate_cohorts"],
        "retained_cohorts": facts["retained_cohorts"],
        "missing": missing,
        "evidence": evidence_digest(
            snapshot, config,
            {cohort: snapshot["model"] for cohort in config["cohorts"]},
            baseline_snapshot=baseline_snapshot),
        "credential": None,
    }


def hold_record(snapshot, config, active=None, baseline_snapshot=None):
    """A global-hold record (retained cohorts stay on the baseline)."""
    return partial_record(snapshot, config, "hold", active, baseline_snapshot)


def validate_credential(record):
    ReleaseCredential.from_record(record)
    return record


def credential_summary(record):
    credential = ReleaseCredential.from_record(record)
    mapping = credential.model_map["mapping"]
    return {
        "ticket": credential.ticket,
        "experiment": credential.experiment,
        "snapshot": credential.snapshot,
        "scope": credential.scope,
        "policy": credential.policy,
        "model_map": mapping,
        "candidate_cohorts": sorted(
            cohort for cohort, model in mapping.items()
            if model == credential.model_map["candidate_model"]),
        "cohorts": {
            cohort: {
                "model": model,
                "evidence": credential.evidence["cohorts"].get(cohort),
            }
            for cohort, model in sorted(mapping.items())
        },
        "supersedes": credential.supersedes,
    }


def credential_difference(before, after):
    old = ReleaseCredential.from_record(before)
    new = ReleaseCredential.from_record(after)
    if old.experiment != new.experiment:
        raise ValueError("credential comparison requires one experiment")
    return {
        "before": before["digest"],
        "after": after["digest"],
        "scope": {"before": old.scope, "after": new.scope},
        "policy": {"before": old.policy, "after": new.policy},
        "mapping": {
            cohort: {"before": old.model_map["mapping"].get(cohort),
                     "after": new.model_map["mapping"].get(cohort)}
            for cohort in sorted(
                old.model_map["mapping"].keys()
                | new.model_map["mapping"].keys())
            if old.model_map["mapping"].get(cohort)
            != new.model_map["mapping"].get(cohort)
        },
        "supersedes": new.supersedes,
    }


def require_snapshot_handle(record, snapshot_record):
    credential = ReleaseCredential.from_record(record)
    if credential.snapshot != snapshot_record["digest"]:
        raise ValueError("credential is bound to another snapshot")
    if credential.experiment != snapshot_record["experiment"]:
        raise ValueError("credential and snapshot belong to different experiments")
    return True


def route_scope(record):
    credential = ReleaseCredential.from_record(record)
    mapping = credential.model_map["mapping"]
    return {
        "scope": credential.scope,
        "policy": credential.policy,
        "cohorts": sorted(mapping),
        "models": sorted(set(mapping.values())),
        "candidate_cohorts": sorted(
            cohort for cohort, model in mapping.items()
            if model == credential.model_map["candidate_model"]),
    }


def supersession_summary(records):
    by_digest = {record["digest"]: record for record in records}
    roots = []
    for record in records:
        if record["supersedes"] is None:
            roots.append(record["digest"])
        elif record["supersedes"] not in by_digest:
            raise ValueError("credential history has a missing predecessor")
    return {
        "roots": sorted(roots),
        "latest": sorted(
            record["digest"] for record in records
            if not any(other["supersedes"] == record["digest"]
                       for other in records)),
    }


def route_receipt(record, cohort):
    credential = ReleaseCredential.from_record(record)
    if cohort not in credential.model_map["mapping"]:
        raise ValueError("routing map has no version for the requested cohort")
    return {
        "ticket": credential.ticket,
        "cohort": cohort,
        "model": credential.model_map["mapping"][cohort],
        "snapshot": credential.snapshot,
        "scope": credential.scope,
        "policy": credential.policy,
        "evidence": credential.evidence["cohorts"].get(cohort),
    }

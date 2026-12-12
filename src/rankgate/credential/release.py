"""Issue credentials only for currently sealed release evidence."""

from rankgate.intake.contracts import digest, key
from rankgate.credential.contracts import ReleaseCredential
from rankgate.routing.service import build_map
from rankgate.snapshot.service import validate


def issue_global(snapshot, config, request, supersedes=None):
    validity = validate(snapshot, config)
    if not validity["globally_ready"]:
        raise ValueError("global release requires complete cohort evidence")
    mapping = build_map(
        config, {cohort: snapshot["model"] for cohort in config["cohorts"]})
    ticket = "RC-" + digest({
        "request": request,
        "snapshot": snapshot["digest"],
        "mapping": mapping["mapping"],
    })[:16]
    return ReleaseCredential(
        ticket=ticket,
        request=key(request, "request"),
        experiment=config["experiment"],
        snapshot=snapshot["digest"],
        model_map=mapping,
        scope="global",
        supersedes=supersedes,
    ).as_record()


def issue_map(snapshot, config, request, mapping, supersedes=None):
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
    ticket = "RC-" + digest({
        "request": request,
        "snapshot": snapshot["digest"],
        "mapping": route["mapping"],
    })[:16]
    return ReleaseCredential(
        ticket=ticket,
        request=key(request, "request"),
        experiment=config["experiment"],
        snapshot=snapshot["digest"],
        model_map=route,
        scope="cohort",
        supersedes=supersedes,
    ).as_record()


def validate_credential(record):
    ReleaseCredential.from_record(record)
    return record


def credential_summary(record):
    credential = ReleaseCredential.from_record(record)
    return {
        "ticket": credential.ticket,
        "experiment": credential.experiment,
        "snapshot": credential.snapshot,
        "scope": credential.scope,
        "model_map": credential.model_map["mapping"],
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
        "cohorts": sorted(mapping),
        "models": sorted(set(mapping.values())),
        "candidate_cohorts": sorted(
            cohort for cohort, model in mapping.items()
            if model != credential.model_map["baseline_model"]),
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
    model = credential.model_map["mapping"][cohort]
    return {
        "ticket": credential.ticket,
        "cohort": cohort,
        "model": model,
        "snapshot": credential.snapshot,
        "scope": credential.scope,
    }

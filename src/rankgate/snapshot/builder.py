"""Build evidence snapshots from current shard receipts."""

from rankgate.coverage.service import inspect as inspect_coverage
from rankgate.merge.service import merge as merge_gains
from rankgate.snapshot.contracts import EvidenceSnapshot


def source_handles(receipts, model, generation):
    return {
        f"{receipt['cohort']}:{receipt['shard']}": receipt["digest"]
        for receipt in receipts
        if receipt["model"] == model and receipt["generation"] == generation
    }


def build_snapshot(config, receipts, model, generation):
    gains = merge_gains(config, receipts, model, generation)
    coverage = inspect_coverage(config, gains)
    snapshot = EvidenceSnapshot(
        experiment=config["experiment"],
        model=model,
        generation=generation,
        cohorts=gains["cohorts"],
        coverage=coverage,
        sources=source_handles(receipts, model, generation),
    )
    return snapshot.as_record()


def validate_snapshot(record, config):
    snapshot = EvidenceSnapshot.from_record(record)
    if snapshot.experiment != config["experiment"]:
        raise ValueError("snapshot belongs to another experiment")
    if snapshot.model not in {
            config["baseline_model"], config["candidate_model"]}:
        raise ValueError("snapshot names an unknown model")
    cohorts = set(snapshot.cohorts)
    if cohorts != set(config["cohorts"]):
        raise ValueError("snapshot cohort set does not match the experiment")
    return {
        "valid": True,
        "model": snapshot.model,
        "generation": snapshot.generation,
        "globally_ready": snapshot.globally_ready,
        "missing": snapshot.coverage["missing"],
        "cohorts": snapshot.coverage["cohorts"],
        "sources": sorted(snapshot.sources),
    }


def snapshot_summary(record):
    snapshot = EvidenceSnapshot.from_record(record)
    return {
        "experiment": snapshot.experiment,
        "model": snapshot.model,
        "generation": snapshot.generation,
        "globally_ready": snapshot.globally_ready,
        "cohorts": {
            cohort: {
                "exposure": row["exposure"],
                "gain_bps": row["gain_bps"],
                "ready": snapshot.coverage["cohorts"][cohort]["ready"],
            }
            for cohort, row in sorted(snapshot.cohorts.items())
        },
    }


def source_delta(before, after):
    old = EvidenceSnapshot.from_record(before)
    new = EvidenceSnapshot.from_record(after)
    if old.experiment != new.experiment:
        raise ValueError("snapshot comparison requires one experiment")
    return {
        "model": {"before": old.model, "after": new.model},
        "generation": {"before": old.generation, "after": new.generation},
        "sources": {
            name: {"before": old.sources.get(name),
                   "after": new.sources.get(name)}
            for name in sorted(old.sources.keys() | new.sources.keys())
            if old.sources.get(name) != new.sources.get(name)
        },
    }


def audit_snapshot(record, config):
    snapshot = EvidenceSnapshot.from_record(record)
    report = validate_snapshot(record, config)
    missing_sources = []
    for cohort, row in snapshot.coverage["cohorts"].items():
        for shard in row["shards"]:
            source = f"{cohort}:{shard}"
            if source not in snapshot.sources:
                missing_sources.append(source)
    if missing_sources:
        raise ValueError("snapshot omits source handles")
    return {
        "valid": report["valid"],
        "globally_ready": report["globally_ready"],
        "missing": report["missing"],
        "sources": len(snapshot.sources),
        "cohorts": len(snapshot.cohorts),
    }


def cohort_evidence(record, cohort):
    snapshot = EvidenceSnapshot.from_record(record)
    if cohort not in snapshot.cohorts:
        raise ValueError("snapshot does not contain the requested cohort")
    row = snapshot.cohorts[cohort]
    coverage = snapshot.coverage["cohorts"][cohort]
    return {
        "cohort": cohort,
        "model": snapshot.model,
        "generation": snapshot.generation,
        "exposure": row["exposure"],
        "gain_bps": row["gain_bps"],
        "shards": coverage["shards"],
        "ready": coverage["ready"],
        "sources": {
            name: digest for name, digest in snapshot.sources.items()
            if name.startswith(cohort + ":")
        },
    }


def source_count(record):
    snapshot = EvidenceSnapshot.from_record(record)
    counts = {}
    for name in snapshot.sources:
        cohort = name.split(":", 1)[0]
        counts[cohort] = counts.get(cohort, 0) + 1
    return dict(sorted(counts.items()))


def ready_cohorts(record):
    snapshot = EvidenceSnapshot.from_record(record)
    return tuple(sorted(
        cohort for cohort, row in snapshot.coverage["cohorts"].items()
        if row["ready"]))

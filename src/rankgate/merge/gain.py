"""Merge impression-level gains without double-counting."""

from collections import defaultdict
from rankgate.intake.contracts import digest
from rankgate.merge.contracts import GainAggregate


def selected_receipts(receipts, model, generation):
    return [
        receipt for receipt in receipts
        if receipt["model"] == model and receipt["generation"] == generation
    ]


def unique_rows(receipts, cohort):
    rows = {}
    for receipt in receipts:
        if receipt["cohort"] != cohort:
            continue
        for row in receipt["rows"]:
            impression = row["impression"]
            prior = rows.get(impression)
            if prior is not None and prior != row:
                raise ValueError("one impression has conflicting shard gains")
            rows[impression] = row
    return rows


def aggregate_cohort(receipts, cohort):
    rows = unique_rows(receipts, cohort)
    shards = tuple(sorted({receipt["shard"] for receipt in receipts
                           if receipt["cohort"] == cohort}))
    weighted = sum(row["delta_bps"] for row in rows.values())
    return GainAggregate(cohort, len(rows), weighted, shards)


def merge_gains(config, receipts, model, generation):
    chosen = selected_receipts(receipts, model, generation)
    cohorts = {}
    for cohort in config["cohorts"]:
        cohorts[cohort] = aggregate_cohort(chosen, cohort).as_record()
    content = {
        "experiment": config["experiment"],
        "model": model,
        "generation": generation,
        "cohorts": cohorts,
    }
    return {**content, "digest": digest(content)}


def cohort_gain(record, cohort):
    if cohort not in record["cohorts"]:
        raise ValueError("gain record does not contain the requested cohort")
    return record["cohorts"][cohort]


def total_exposure(record):
    return sum(row["exposure"] for row in record["cohorts"].values())


def weighted_candidate_gain(record, active_map):
    numerator = 0
    denominator = 0
    for cohort, row in record["cohorts"].items():
        if active_map.get(cohort) != record["model"]:
            continue
        numerator += row["weighted_delta"]
        denominator += row["exposure"]
    return numerator // denominator if denominator else 0


def gain_difference(before, after):
    result = {}
    for cohort in sorted(before["cohorts"].keys() | after["cohorts"].keys()):
        old = before["cohorts"].get(cohort, {})
        new = after["cohorts"].get(cohort, {})
        result[cohort] = {
            "exposure": new.get("exposure", 0) - old.get("exposure", 0),
            "weighted_delta": new.get("weighted_delta", 0)
            - old.get("weighted_delta", 0),
            "gain_bps": new.get("gain_bps", 0) - old.get("gain_bps", 0),
        }
    return result


def shard_contributions(receipts, cohort):
    selected = [
        receipt for receipt in receipts
        if receipt["cohort"] == cohort
    ]
    return {
        receipt["shard"]: {
            "model": receipt["model"],
            "generation": receipt["generation"],
            "impressions": len(receipt["rows"]),
            "total_delta": sum(row["delta_bps"] for row in receipt["rows"]),
            "digest": receipt["digest"],
        }
        for receipt in sorted(selected, key=lambda row: row["shard"])
    }


def gain_extremes(record, cohort):
    row = cohort_gain(record, cohort)
    return {
        "gain_bps": row["gain_bps"],
        "weighted_delta": row["weighted_delta"],
        "exposure": row["exposure"],
        "per_impression_delta": row["weighted_delta"] / row["exposure"]
        if row["exposure"] else 0.0,
    }


def candidate_cohorts(record, candidate_model):
    return tuple(sorted(
        cohort for cohort, row in record["cohorts"].items()
        if row["exposure"] and row["shards"] and record["model"] == candidate_model))


def merge_manifest(config, record):
    return {
        "experiment": config["experiment"],
        "model": record["model"],
        "generation": record["generation"],
        "cohorts": sorted(record["cohorts"]),
        "exposure": total_exposure(record),
        "digest": record["digest"],
    }


def shard_difference(before, after):
    old = {receipt["shard"]: receipt for receipt in before
           if receipt["cohort"] == after[0]["cohort"]} if after else {}
    new = {receipt["shard"]: receipt for receipt in after}
    return {
        "added": sorted(new.keys() - old.keys()),
        "removed": sorted(old.keys() - new.keys()),
        "changed": sorted(
            shard for shard in old.keys() & new.keys()
            if old[shard]["digest"] != new[shard]["digest"]),
    }


def cohort_total(record, cohort):
    row = cohort_gain(record, cohort)
    return {
        "exposure": row["exposure"],
        "weighted_delta": row["weighted_delta"],
    }

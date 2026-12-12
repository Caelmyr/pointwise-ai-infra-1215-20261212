"""Normalize reranking experiment plans and evidence shards."""

from rankgate.intake.contracts import digest, integer, key, object_fields


def normalize_config(raw):
    object_fields(raw, {"experiment", "baseline_model", "candidate_model",
                        "cohorts", "min_lift_bps"})
    cohorts = raw["cohorts"]
    if not isinstance(cohorts, dict) or not 1 <= len(cohorts) <= 32:
        raise ValueError("cohorts must contain one to 32 exposure requirements")
    normalized = {}
    for cohort, required in cohorts.items():
        name = key(cohort, "cohort")
        normalized[name] = integer(required, "required exposure", 1, 2**53 - 1)
    return {
        "experiment": key(raw["experiment"], "experiment"),
        "baseline_model": key(raw["baseline_model"], "baseline model"),
        "candidate_model": key(raw["candidate_model"], "candidate model"),
        "cohorts": dict(sorted(normalized.items())),
        "min_lift_bps": integer(raw["min_lift_bps"], "minimum lift", 0, 10000),
    }


def normalize_row(raw):
    object_fields(raw, {"impression", "delta_bps"})
    return {
        "impression": integer(raw["impression"], "impression", 0, 2**53 - 1),
        "delta_bps": integer(raw["delta_bps"], "delta bps", -10000, 10000),
    }


def normalize_receipt(raw, config):
    object_fields(raw, {"experiment", "cohort", "shard", "model",
                        "generation", "chunks"})
    if key(raw["experiment"], "experiment") != config["experiment"]:
        raise ValueError("evidence belongs to another experiment")
    cohort = key(raw["cohort"], "cohort")
    if cohort not in config["cohorts"]:
        raise ValueError("evidence names an undeclared cohort")
    model = key(raw["model"], "model")
    if model not in {config["baseline_model"], config["candidate_model"]}:
        raise ValueError("evidence names an unknown ranking model")
    chunks = raw["chunks"]
    if not isinstance(chunks, list) or not 1 <= len(chunks) <= 32768:
        raise ValueError("chunks must contain one to 32768 arrays")
    rows = {}
    for chunk in chunks:
        if not isinstance(chunk, list) or len(chunk) > 32768:
            raise ValueError("each chunk must be an array")
        for value in chunk:
            row = normalize_row(value)
            prior = rows.get(row["impression"])
            if prior is not None and prior != row:
                raise ValueError("one impression carries conflicting gains")
            rows[row["impression"]] = row
    if not rows:
        raise ValueError("evidence shard contains no impressions")
    content = {
        "experiment": config["experiment"],
        "cohort": cohort,
        "shard": key(raw["shard"], "shard"),
        "model": model,
        "generation": integer(
            raw["generation"], "generation", 1, 2**53 - 1),
        "rows": [rows[impression] for impression in sorted(rows)],
    }
    return {**content, "digest": digest(content)}


def receipt_key(receipt):
    return (f"{receipt['model']}:{receipt['generation']}:"
            f"{receipt['cohort']}:{receipt['shard']}")


def receipt_summary(receipt):
    gains = [row["delta_bps"] for row in receipt["rows"]]
    return {
        "model": receipt["model"],
        "generation": receipt["generation"],
        "cohort": receipt["cohort"],
        "shard": receipt["shard"],
        "digest": receipt["digest"],
        "impressions": len(gains),
        "minimum_delta": min(gains),
        "maximum_delta": max(gains),
        "total_delta": sum(gains),
    }


def receipt_inventory(receipts, config):
    inventory = {
        cohort: {"baseline": [], "candidate": []}
        for cohort in config["cohorts"]
    }
    for receipt in receipts:
        bucket = (
            "baseline" if receipt["model"] == config["baseline_model"]
            else "candidate")
        inventory[receipt["cohort"]][bucket].append(receipt["shard"])
    for row in inventory.values():
        row["baseline"].sort()
        row["candidate"].sort()
    return inventory


def model_presence(receipts):
    result = {}
    for receipt in receipts:
        key = f"{receipt['model']}:{receipt['generation']}"
        item = result.setdefault(key, {
            "model": receipt["model"],
            "generation": receipt["generation"],
            "cohorts": set(),
            "impressions": 0,
        })
        item["cohorts"].add(receipt["cohort"])
        item["impressions"] += len(receipt["rows"])
    return {
        key: {
            **value,
            "cohorts": sorted(value["cohorts"]),
        }
        for key, value in sorted(result.items())
    }


def receipt_delta(previous, current):
    if (previous["cohort"] != current["cohort"]
            or previous["shard"] != current["shard"]):
        raise ValueError("receipt delta requires one cohort and shard")
    old = {row["impression"]: row["delta_bps"] for row in previous["rows"]}
    new = {row["impression"]: row["delta_bps"] for row in current["rows"]}
    changed = [
        {"impression": impression,
         "before": old[impression],
         "after": new[impression]}
        for impression in sorted(old.keys() & new.keys())
        if old[impression] != new[impression]
    ]
    return {
        "cohort": current["cohort"],
        "shard": current["shard"],
        "added": len(new.keys() - old.keys()),
        "removed": len(old.keys() - new.keys()),
        "changed": changed,
    }

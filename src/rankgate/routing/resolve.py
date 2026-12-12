"""Build and resolve cohort model mappings."""

from rankgate.routing.contracts import ModelMap


def validate_mapping(config, mapping):
    if not isinstance(mapping, dict):
        raise ValueError("model mapping must be an object")
    if set(mapping) != set(config["cohorts"]):
        raise ValueError("model mapping must cover every cohort")
    allowed = {config["baseline_model"], config["candidate_model"]}
    for cohort, model in mapping.items():
        if model not in allowed:
            raise ValueError("model mapping names an unknown ranking model")
    return dict(sorted(mapping.items()))


def build_map(config, mapping):
    return ModelMap(
        config["experiment"], config["baseline_model"],
        config["candidate_model"], validate_mapping(config, mapping)).as_record()


def resolve_record(record, cohort):
    if cohort not in record["mapping"]:
        raise ValueError("routing map has no version for the requested cohort")
    return record["mapping"][cohort]


def global_map(config):
    return build_map(
        config, {cohort: config["candidate_model"]
                 for cohort in config["cohorts"]})


def baseline_map(config):
    return build_map(
        config, {cohort: config["baseline_model"]
                 for cohort in config["cohorts"]})


def mapping_difference(before, after):
    if before["experiment"] != after["experiment"]:
        raise ValueError("routing comparison requires one experiment")
    return {
        cohort: {"before": before["mapping"].get(cohort),
                 "after": after["mapping"].get(cohort)}
        for cohort in sorted(before["mapping"].keys() | after["mapping"].keys())
        if before["mapping"].get(cohort) != after["mapping"].get(cohort)
    }


def traffic_split(record, cohort_exposure):
    total = sum(cohort_exposure.values())
    split = {}
    for cohort, model in record["mapping"].items():
        weight = cohort_exposure.get(cohort, 0)
        split[model] = split.get(model, 0) + weight
    return {
        model: {
            "exposure": exposure,
            "fraction_bps": exposure * 10000 // total if total else 0,
        }
        for model, exposure in sorted(split.items())
    }


def mapped_cohorts(record, model):
    return tuple(sorted(
        cohort for cohort, value in record["mapping"].items()
        if value == model))


def mapping_audit(record, expected_cohorts):
    actual = set(record["mapping"])
    expected = set(expected_cohorts)
    return {
        "complete": actual == expected,
        "missing": sorted(expected - actual),
        "extra": sorted(actual - expected),
        "models": sorted(set(record["mapping"].values())),
    }


def mapping_from_ready(config, ready_cohorts):
    ready = set(ready_cohorts)
    return build_map(config, {
        cohort: config["candidate_model"] if cohort in ready
        else config["baseline_model"]
        for cohort in config["cohorts"]
    })


def model_counts(record):
    counts = {}
    for model in record["mapping"].values():
        counts[model] = counts.get(model, 0) + 1
    return dict(sorted(counts.items()))


def projected_traffic(record, cohort_exposure):
    total = sum(cohort_exposure.values())
    rows = {}
    for cohort, model in record["mapping"].items():
        exposure = cohort_exposure.get(cohort, 0)
        item = rows.setdefault(model, {
            "exposure": 0,
            "cohorts": [],
        })
        item["exposure"] += exposure
        item["cohorts"].append(cohort)
    for item in rows.values():
        item["cohorts"].sort()
        item["fraction_bps"] = (
            item["exposure"] * 10000 // total if total else 0)
    return rows


def threshold_scope(record, cohort_exposure, minimum_bps):
    traffic = projected_traffic(record, cohort_exposure)
    return {
        model: row for model, row in traffic.items()
        if row["fraction_bps"] >= minimum_bps
    }


def candidate_share(record, cohort_exposure):
    rows = projected_traffic(record, cohort_exposure)
    baseline = record["baseline_model"]
    total = sum(row["exposure"] for row in rows.values())
    candidate_exposure = sum(
        row["exposure"] for model, row in rows.items() if model != baseline)
    return {
        "candidate_exposure": candidate_exposure,
        "total_exposure": total,
        "fraction_bps": (
            candidate_exposure * 10000 // total if total else 0),
    }

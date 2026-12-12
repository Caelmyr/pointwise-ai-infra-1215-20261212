"""Check cohort exposure against experiment requirements."""

from rankgate.coverage.contracts import CohortCoverage


def coverage_for(config, gain_record):
    cohorts = {}
    for cohort, required in config["cohorts"].items():
        row = gain_record["cohorts"].get(cohort, {})
        cohorts[cohort] = CohortCoverage(
            cohort, row.get("exposure", 0), required,
            tuple(row.get("shards", []))).as_record()
    return cohorts


def inspect_coverage(config, gain_record):
    cohorts = coverage_for(config, gain_record)
    return {
        "ready": all(row["ready"] for row in cohorts.values()),
        "cohorts": cohorts,
        "missing": {
            cohort: row["missing"]
            for cohort, row in cohorts.items()
            if row["missing"]
        },
    }


def incomplete_cohorts(report):
    return tuple(sorted(
        cohort for cohort, row in report["cohorts"].items()
        if not row["ready"]))


def coverage_delta(before, after):
    result = {}
    for cohort in sorted(before["cohorts"].keys() | after["cohorts"].keys()):
        old = before["cohorts"].get(cohort, {"observed": 0})
        new = after["cohorts"].get(cohort, {"observed": 0})
        result[cohort] = {
            "observed_delta": new["observed"] - old["observed"],
            "newly_ready": not old.get("ready", False)
            and new.get("ready", False),
        }
    return result


def scope_for_ready(report, cohorts):
    chosen = set(cohorts)
    return {
        "cohorts": sorted(chosen),
        "all_ready": all(
            report["cohorts"][cohort]["ready"] for cohort in chosen),
        "missing": {
            cohort: report["cohorts"][cohort]["missing"]
            for cohort in sorted(chosen)
            if not report["cohorts"][cohort]["ready"]
        },
    }


def coverage_matrix(config, record):
    rows = {}
    for cohort in config["cohorts"]:
        item = record["cohorts"].get(cohort, {})
        observed = item.get("exposure", 0)
        required = config["cohorts"][cohort]
        rows[cohort] = {
            "observed": observed,
            "required": required,
            "fraction_bps": observed * 10000 // required if required else 0,
            "ready": observed >= required,
        }
    return rows


def readiness_config(config):
    return {
        "total_required": sum(config["cohorts"].values()),
        "cohorts": dict(sorted(config["cohorts"].items())),
    }


def gap_order(report):
    return tuple(sorted(
        report["missing"].keys(),
        key=lambda cohort: (report["missing"][cohort], cohort)))


def readiness_timeline(config, records):
    timeline = []
    for record in records:
        report = inspect_coverage(config, record)
        timeline.append({
            "model": record["model"],
            "generation": record["generation"],
            "ready": report["ready"],
            "missing": report["missing"],
        })
    return sorted(timeline, key=lambda row: (row["model"], row["generation"]))


def coverage_balance(config, report):
    total_required = sum(config["cohorts"].values())
    total_observed = sum(
        row["observed"] for row in report["cohorts"].values())
    return {
        "total_required": total_required,
        "total_observed": total_observed,
        "fraction_bps": (
            total_observed * 10000 // total_required
            if total_required else 0),
        "incomplete": sorted(report["missing"]),
    }


def projected_readiness(config, report, throughput):
    if type(throughput) is not int or throughput <= 0:
        raise ValueError("throughput must be a positive integer")
    projection = {}
    for cohort, required in config["cohorts"].items():
        observed = report["cohorts"][cohort]["observed"]
        missing = max(0, required - observed)
        projection[cohort] = {
            "missing": missing,
            "cycles": (missing + throughput - 1) // throughput,
        }
    return projection


def readiness_gate(config, report, cohorts):
    selection = tuple(sorted(set(cohorts)))
    if not selection:
        raise ValueError("readiness gate requires at least one cohort")
    unknown = set(selection) - set(config["cohorts"])
    if unknown:
        raise ValueError("readiness gate contains an unknown cohort")
    return {
        "cohorts": selection,
        "ready": all(report["cohorts"][name]["ready"] for name in selection),
        "missing": {
            name: report["cohorts"][name]["missing"]
            for name in selection
            if not report["cohorts"][name]["ready"]
        },
    }

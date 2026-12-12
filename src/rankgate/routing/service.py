"""Public routing map operations."""

from rankgate.routing.resolve import (baseline_map, build_map, global_map,
                                      candidate_share, mapped_cohorts,
                                      mapping_audit,
                                      mapping_from_ready, model_counts,
                                      mapping_difference, resolve_record,
                                      projected_traffic, threshold_scope,
                                      traffic_split,
                                      validate_mapping)


def build(config, mapping):
    return build_map(config, mapping)


def validate(config, mapping):
    return validate_mapping(config, mapping)


def resolve(record, cohort):
    return resolve_record(record, cohort)


def candidate_global(config):
    return global_map(config)


def baseline_global(config):
    return baseline_map(config)


def difference(before, after):
    return mapping_difference(before, after)


def traffic(record, cohort_exposure):
    return traffic_split(record, cohort_exposure)


def cohorts_for(record, model):
    return mapped_cohorts(record, model)


def audit(record, expected_cohorts):
    return mapping_audit(record, expected_cohorts)


def from_ready(config, ready_cohorts):
    return mapping_from_ready(config, ready_cohorts)


def counts(record):
    return model_counts(record)


def projection(record, exposure):
    return projected_traffic(record, exposure)


def threshold(record, exposure, minimum_bps):
    return threshold_scope(record, exposure, minimum_bps)


def share(record, exposure):
    return candidate_share(record, exposure)

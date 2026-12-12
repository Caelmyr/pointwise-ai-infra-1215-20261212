"""Public snapshot sealing operations."""

from rankgate.snapshot.builder import (audit_snapshot, build_snapshot,
                                       cohort_evidence, ready_cohorts,
                                       snapshot_summary, source_count,
                                       source_delta, validate_snapshot)


def build(config, receipts, model, generation):
    return build_snapshot(config, receipts, model, generation)


def validate(record, config):
    return validate_snapshot(record, config)


def summary(record):
    return snapshot_summary(record)


def compare(before, after):
    return source_delta(before, after)


def audit(record, config):
    return audit_snapshot(record, config)


def cohort(record, name):
    return cohort_evidence(record, name)


def sources(record):
    return source_count(record)


def ready(record):
    return ready_cohorts(record)

"""Public exposure coverage operations."""

from rankgate.coverage.exposure import (coverage_delta, coverage_for,
                                        coverage_matrix, gap_order,
                                        incomplete_cohorts, inspect_coverage,
                                        coverage_balance, readiness_config,
                                        projected_readiness, readiness_gate,
                                        readiness_timeline, scope_for_ready)


def inspect(config, gain_record):
    return inspect_coverage(config, gain_record)


def cohorts(config, gain_record):
    return coverage_for(config, gain_record)


def incomplete(report):
    return incomplete_cohorts(report)


def difference(before, after):
    return coverage_delta(before, after)


def scope(report, names):
    return scope_for_ready(report, names)


def matrix(config, record):
    return coverage_matrix(config, record)


def requirements(config):
    return readiness_config(config)


def gaps(report):
    return gap_order(report)


def timeline(config, records):
    return readiness_timeline(config, records)


def balance(config, report):
    return coverage_balance(config, report)


def projection(config, report, throughput):
    return projected_readiness(config, report, throughput)


def gate(config, report, cohorts):
    return readiness_gate(config, report, cohorts)

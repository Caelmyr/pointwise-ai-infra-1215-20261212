"""Public gain merge operations."""

from rankgate.merge.gain import (cohort_gain, gain_difference, merge_gains,
                                 candidate_cohorts, gain_extremes,
                                 cohort_total,
                                 merge_manifest, shard_contributions,
                                 shard_difference,
                                 total_exposure, weighted_candidate_gain)


def merge(config, receipts, model, generation):
    return merge_gains(config, receipts, model, generation)


def cohort(record, name):
    return cohort_gain(record, name)


def exposure(record):
    return total_exposure(record)


def candidate_gain(record, active_map):
    return weighted_candidate_gain(record, active_map)


def difference(before, after):
    return gain_difference(before, after)


def shards(receipts, cohort_name):
    return shard_contributions(receipts, cohort_name)


def extremes(record, cohort_name):
    return gain_extremes(record, cohort_name)


def candidate_groups(record, model):
    return candidate_cohorts(record, model)


def manifest(config, record):
    return merge_manifest(config, record)


def shard_diff(before, after):
    return shard_difference(before, after)


def cohort_sum(record, name):
    return cohort_total(record, name)

"""Public release credential operations."""

from rankgate.credential.release import (cohort_evidence as cohort_evidence_record,
                                          credential_difference,
                                          credential_summary,
                                          evidence_digest, hold_record,
                                          issue_global, issue_map,
                                          partial_record,
                                          issue_policy, require_snapshot_handle,
                                          route_receipt, route_scope,
                                          supersession_summary,
                                          validate_credential)


def global_release(snapshot, config, request, supersedes=None):
    return issue_global(snapshot, config, request, supersedes)


def cohort_release(snapshot, config, request, mapping, supersedes=None):
    return issue_map(snapshot, config, request, mapping, supersedes)


def policy_release(snapshot, config, request, supersedes=None,
                   baseline_snapshot=None):
    return issue_policy(snapshot, config, request, supersedes,
                        baseline_snapshot)


def hold(snapshot, config, active=None, baseline_snapshot=None):
    return hold_record(snapshot, config, active, baseline_snapshot)


def partial(snapshot, config, decision="hold", active=None,
            baseline_snapshot=None):
    return partial_record(snapshot, config, decision, active,
                          baseline_snapshot)


def cohort_evidence(snapshot, cohort):
    return cohort_evidence_record(snapshot, cohort)


def evidence(snapshot, config, mapping, baseline_snapshot=None):
    return evidence_digest(snapshot, config, mapping, baseline_snapshot)


def validate(record):
    return validate_credential(record)


def summary(record):
    return credential_summary(record)


def difference(before, after):
    return credential_difference(before, after)


def matches_snapshot(record, snapshot):
    return require_snapshot_handle(record, snapshot)


def scope(record):
    return route_scope(record)


def history(records):
    return supersession_summary(records)


def route(record, cohort):
    return route_receipt(record, cohort)

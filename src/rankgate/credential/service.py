"""Public release credential operations."""

from rankgate.credential.release import (credential_difference,
                                          credential_summary, issue_global,
                                          issue_map, require_snapshot_handle,
                                          route_receipt, route_scope,
                                          supersession_summary,
                                          validate_credential)


def global_release(snapshot, config, request, supersedes=None):
    return issue_global(snapshot, config, request, supersedes)


def cohort_release(snapshot, config, request, mapping, supersedes=None):
    return issue_map(snapshot, config, request, mapping, supersedes)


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

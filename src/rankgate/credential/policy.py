"""Fixed partial-cohort release policy.

The policy is a property of this deployment, never of a request.  Callers can
read it from ``status`` or from an issued credential, but they cannot select a
different behaviour by adding a field to ``release``.
"""

POLICY = "cohort-canary"


def ready_cohorts(snapshot):
    """Cohorts whose candidate evidence reaches the configured exposure."""
    return tuple(sorted(
        cohort for cohort, row in snapshot["coverage"]["cohorts"].items()
        if row["ready"]))


def retained_cohorts(snapshot, config):
    """Cohorts that must stay on the baseline model for this release."""
    ready = set(ready_cohorts(snapshot))
    return tuple(sorted(set(config["cohorts"]) - ready))


def canary_mapping(snapshot, config):
    """Assign the snapshot model to complete cohorts and baseline elsewhere.

    The mapping always covers every configured cohort, so a canary credential
    is a complete routing table rather than a partial override.
    """
    ready = set(ready_cohorts(snapshot))
    return {
        cohort: (snapshot["model"] if cohort in ready
                 else config["baseline_model"])
        for cohort in config["cohorts"]
    }


def describe(snapshot, config):
    """Public facts about the policy applied to one evidence snapshot."""
    ready = ready_cohorts(snapshot)
    retained = retained_cohorts(snapshot, config)
    return {
        "policy": POLICY,
        "mode": "canary" if retained else "global",
        "candidate_cohorts": list(ready),
        "retained_cohorts": list(retained),
        "missing": dict(sorted(snapshot["coverage"]["missing"].items())),
    }

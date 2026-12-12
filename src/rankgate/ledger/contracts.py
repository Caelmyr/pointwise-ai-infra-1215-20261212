"""Persistent release state."""

from dataclasses import dataclass, field
import json
from rankgate.credential.policy import POLICY
from rankgate.intake.contracts import canonical


class Conflict(ValueError):
    """A request acted on a stale ledger generation."""


@dataclass
class LedgerState:
    generation: int = 0
    configuration: dict | None = None
    receipts: dict = field(default_factory=dict)
    snapshots: dict = field(default_factory=dict)
    current_snapshots: dict = field(default_factory=dict)
    credentials: dict = field(default_factory=dict)
    active: dict = field(default_factory=dict)
    requests: dict = field(default_factory=dict)
    holds: dict = field(default_factory=dict)

    def content(self):
        return {
            "configuration": self.configuration,
            "receipts": self.receipts,
            "snapshots": self.snapshots,
            "current_snapshots": self.current_snapshots,
            "credentials": self.credentials,
            "active": self.active,
            "requests": self.requests,
            "holds": self.holds,
        }

    def encode(self):
        return canonical(self.content())

    @classmethod
    def from_storage(cls, generation, raw):
        content = json.loads(raw)
        known = {
            "configuration", "receipts", "snapshots", "current_snapshots",
            "credentials", "active", "requests", "holds",
        }
        unknown = content.keys() - known
        if unknown:
            raise ValueError(f"ledger has unknown fields: {sorted(unknown)}")
        if not content.get("current_snapshots") and content.get("snapshots"):
            content["current_snapshots"] = {
                f"{record['model']}:{record['generation']}": digest
                for digest, record in content["snapshots"].items()
            }
        return cls(generation, **content)

    def must_configure(self):
        if self.configuration is None:
            raise ValueError("configure an experiment before recording evidence")
        return self.configuration

    def active_credential(self):
        experiment = self.configuration["experiment"]
        digest = self.active.get(experiment)
        if digest is None:
            raise ValueError("experiment has no active release credential")
        return self.credentials[digest]

    def optional_active_credential(self):
        if self.configuration is None:
            return None
        digest = self.active.get(self.configuration["experiment"])
        return None if digest is None else self.credentials[digest]

    def record_snapshot(self, record):
        self.snapshots[record["digest"]] = record
        self.current_snapshots[
            f"{record['model']}:{record['generation']}"] = record["digest"]

    def current_snapshot(self, model, generation):
        return self.snapshots.get(
            self.current_snapshots.get(f"{model}:{generation}"))

    def active_snapshot(self):
        """Evidence snapshot the active credential is bound to, if any."""
        credential = self.optional_active_credential()
        if credential is None:
            return None
        return self.snapshots.get(credential["snapshot"])

    def baseline_snapshot(self):
        """Sealed baseline evidence this release should retain.

        Prefer whatever the active credential already routes retained cohorts
        to, so chained canaries keep a stable baseline; otherwise use the most
        recent sealed baseline snapshot.
        """
        config = self.must_configure()
        active = self.active_snapshot()
        if active is not None and active["model"] == config["baseline_model"]:
            return active
        credential = self.optional_active_credential()
        if credential is not None:
            evidence = credential.get("evidence") or {}
            for row in (evidence.get("cohorts") or {}).values():
                digest = row.get("snapshot")
                record = self.snapshots.get(digest)
                if record is not None and record["model"] == config["baseline_model"]:
                    return record
        candidates = [
            record for record in self.snapshots.values()
            if record["model"] == config["baseline_model"]
        ]
        if not candidates:
            return None
        return max(candidates,
                   key=lambda record: (record["generation"], record["digest"]))

    def record_partial(self, record):
        """Store the durable hold/canary record for one candidate snapshot."""
        self.holds[record["snapshot"]] = record

    def retire_superseded_holds(self, superseded, replacement):
        """Annotate the hold behind a credential that has been replaced."""
        for snapshot, record in self.holds.items():
            if (record.get("credential") == superseded
                    and record.get("superseded_by") is None):
                self.holds[snapshot] = {**record, "superseded_by": replacement}

    def hold_history(self):
        return [self.holds[digest] for digest in sorted(self.holds)]

    def receipt_history(self):
        return [
            {
                "key": name,
                "model": receipt["model"],
                "generation": receipt["generation"],
                "cohort": receipt["cohort"],
                "shard": receipt["shard"],
                "impressions": len(receipt["rows"]),
                "digest": receipt["digest"],
            }
            for name, receipt in sorted(self.receipts.items())
        ]

    def describe(self):
        models = {}
        if self.configuration is not None:
            for cohort in self.configuration["cohorts"]:
                values = [
                    receipt["model"] for receipt in self.receipts.values()
                    if receipt["cohort"] == cohort
                ]
                models[cohort] = sorted(set(values))
        active = None
        for experiment, digest in self.active.items():
            credential = self.credentials[digest]
            active = {
                "experiment": experiment,
                "ticket": credential["ticket"],
                "digest": digest,
                "scope": credential["scope"],
                "policy": credential.get("policy", "global"),
                "model_map": credential["model_map"]["mapping"],
                "supersedes": credential["supersedes"],
                "evidence": credential.get("evidence", {}),
            }
        return {
            "generation": self.generation,
            "experiment": None if self.configuration is None
            else self.configuration["experiment"],
            "policy": POLICY,
            "models": models,
            "snapshots": sorted(self.snapshots),
            "current_snapshots": dict(sorted(self.current_snapshots.items())),
            "credentials": sorted(self.credentials),
            "active": active,
            "holds": [
                {
                    "snapshot": record["snapshot"],
                    "model": record["model"],
                    "decision": record["decision"],
                    "missing": record["missing"],
                    "credential": record["credential"],
                }
                for record in self.hold_history()
            ],
            "requests": sorted(self.requests),
        }

    def integrity_check(self):
        problems = []
        for name, receipt in self.receipts.items():
            expected = (f"{receipt['model']}:{receipt['generation']}:"
                        f"{receipt['cohort']}:{receipt['shard']}")
            if name != expected:
                problems.append(f"receipt key mismatch: {name}")
        for digest, record in self.snapshots.items():
            if record.get("digest") != digest:
                problems.append(f"snapshot key mismatch: {digest}")
        for model_generation, digest in self.current_snapshots.items():
            record = self.snapshots.get(digest)
            if record is None:
                problems.append(
                    f"current snapshot missing for {model_generation}")
            elif f"{record['model']}:{record['generation']}" != model_generation:
                problems.append(
                    f"current snapshot mismatch for {model_generation}")
        for credential in self.credentials.values():
            if credential["snapshot"] not in self.snapshots:
                problems.append(
                    f"missing snapshot for credential {credential['ticket']}")
            if (credential["supersedes"] is not None
                    and credential["supersedes"] not in self.credentials):
                problems.append(
                    f"missing superseded credential {credential['ticket']}")
            problems.extend(self._credential_problems(credential))
        for experiment, digest in self.active.items():
            if digest not in self.credentials:
                problems.append(
                    f"active credential missing for {experiment}")
        for record in self.holds.values():
            if record["snapshot"] not in self.snapshots:
                problems.append(
                    f"hold references a missing snapshot: {record['snapshot']}")
            if (record["credential"] is not None
                    and record["credential"] not in self.credentials):
                problems.append(
                    f"hold references a missing credential: "
                    f"{record['credential']}")
        return {"healthy": not problems, "problems": problems}

    def _credential_problems(self, credential):
        problems = []
        config = self.configuration
        if config is None:
            return ["credential exists without a configured experiment"]
        record = self.snapshots.get(credential["snapshot"])
        if record is None:
            return problems
        mapping = credential["model_map"]["mapping"]
        allowed = {config["baseline_model"], config["candidate_model"]}
        if set(mapping) != set(config["cohorts"]):
            problems.append(
                f"credential {credential['ticket']} does not cover every cohort")
        else:
            ready = record["coverage"]["cohorts"]
            for cohort, model in mapping.items():
                if model not in allowed:
                    problems.append(
                        f"credential {credential['ticket']} routes {cohort} "
                        "to an unknown model")
                if model == record["model"] and not ready[cohort]["ready"]:
                    problems.append(
                        f"credential {credential['ticket']} routes {cohort} "
                        "to a candidate with incomplete evidence")
        if credential["experiment"] != config["experiment"]:
            problems.append(
                f"credential {credential['ticket']} belongs to another experiment")
        evidence = credential.get("evidence") or {}
        if not evidence:
            # Credentials written before the evidence handle existed still
            # route correctly; their coverage was checked above.
            return problems
        if evidence.get("snapshot") != record["digest"]:
            problems.append(
                f"credential {credential['ticket']} evidence handle is stale")
        elif evidence.get("policy") != credential.get("policy", "global"):
            problems.append(
                f"credential {credential['ticket']} evidence policy disagrees")
        for cohort in mapping:
            row = (evidence.get("cohorts") or {}).get(cohort)
            if row is None:
                problems.append(
                    f"credential {credential['ticket']} has no evidence "
                    f"for cohort {cohort}")
            elif mapping[cohort] != row.get("model"):
                problems.append(
                    f"credential {credential['ticket']} evidence model for "
                    f"{cohort} disagrees with its routing map")
            elif row.get("bound") is False:
                problems.append(
                    f"credential {credential['ticket']} has unbound evidence "
                    f"for cohort {cohort}")
        return problems

    def credential_history(self):
        return [
            {
                "digest": digest,
                "ticket": credential["ticket"],
                "scope": credential["scope"],
                "policy": credential.get("policy", "global"),
                "snapshot": credential["snapshot"],
                "supersedes": credential["supersedes"],
            }
            for digest, credential in sorted(self.credentials.items())
        ]

    def active_map(self):
        credential = self.active_credential()
        return dict(credential["model_map"]["mapping"])

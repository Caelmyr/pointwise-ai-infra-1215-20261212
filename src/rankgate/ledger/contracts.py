"""Persistent release state."""

from dataclasses import dataclass, field
import json
from rankgate.intake.contracts import canonical


class Conflict(ValueError):
    """A request acted on a stale ledger generation."""


@dataclass
class LedgerState:
    generation: int = 0
    configuration: dict | None = None
    receipts: dict = field(default_factory=dict)
    snapshots: dict = field(default_factory=dict)
    credentials: dict = field(default_factory=dict)
    active: dict = field(default_factory=dict)
    requests: dict = field(default_factory=dict)

    def content(self):
        return {
            "configuration": self.configuration,
            "receipts": self.receipts,
            "snapshots": self.snapshots,
            "credentials": self.credentials,
            "active": self.active,
            "requests": self.requests,
        }

    def encode(self):
        return canonical(self.content())

    @classmethod
    def from_storage(cls, generation, raw):
        return cls(generation, **json.loads(raw))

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
                "model_map": credential["model_map"]["mapping"],
            }
        return {
            "generation": self.generation,
            "experiment": None if self.configuration is None
            else self.configuration["experiment"],
            "models": models,
            "snapshots": sorted(self.snapshots),
            "credentials": sorted(self.credentials),
            "active": active,
            "requests": sorted(self.requests),
        }

    def integrity_check(self):
        problems = []
        for name, receipt in self.receipts.items():
            expected = (f"{receipt['model']}:{receipt['generation']}:"
                        f"{receipt['cohort']}:{receipt['shard']}")
            if name != expected:
                problems.append(f"receipt key mismatch: {name}")
        for credential in self.credentials.values():
            if credential["snapshot"] not in self.snapshots:
                problems.append(
                    f"missing snapshot for credential {credential['ticket']}")
            if (credential["supersedes"] is not None
                    and credential["supersedes"] not in self.credentials):
                problems.append(
                    f"missing superseded credential {credential['ticket']}")
        for experiment, digest in self.active.items():
            if digest not in self.credentials:
                problems.append(
                    f"active credential missing for {experiment}")
        return {"healthy": not problems, "problems": problems}

    def credential_history(self):
        return [
            {
                "digest": digest,
                "ticket": credential["ticket"],
                "scope": credential["scope"],
                "snapshot": credential["snapshot"],
                "supersedes": credential["supersedes"],
            }
            for digest, credential in sorted(self.credentials.items())
        ]

    def active_map(self):
        credential = self.active_credential()
        return dict(credential["model_map"]["mapping"])

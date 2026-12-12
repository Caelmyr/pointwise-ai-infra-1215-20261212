"""Evidence handle used by release credentials."""

from dataclasses import dataclass
from rankgate.intake.contracts import digest


@dataclass(frozen=True)
class EvidenceSnapshot:
    experiment: str
    model: str
    generation: int
    cohorts: dict
    coverage: dict
    sources: dict

    @property
    def globally_ready(self):
        return self.coverage["ready"]

    def content(self):
        return {
            "experiment": self.experiment,
            "model": self.model,
            "generation": self.generation,
            "cohorts": self.cohorts,
            "coverage": self.coverage,
            "sources": dict(sorted(self.sources.items())),
        }

    def as_record(self):
        content = self.content()
        return {**content, "digest": digest(content)}

    @classmethod
    def from_record(cls, record):
        names = ("experiment", "model", "generation", "cohorts",
                 "coverage", "sources")
        content = {name: record[name] for name in names}
        if digest(content) != record["digest"]:
            raise ValueError("snapshot checksum does not match its evidence")
        return cls(**content)

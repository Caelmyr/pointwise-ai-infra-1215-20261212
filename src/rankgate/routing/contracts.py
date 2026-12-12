"""Validated cohort-to-model maps."""

from dataclasses import dataclass
from rankgate.intake.contracts import digest


@dataclass(frozen=True)
class ModelMap:
    experiment: str
    baseline_model: str
    candidate_model: str
    mapping: dict

    def content(self):
        return {
            "experiment": self.experiment,
            "baseline_model": self.baseline_model,
            "candidate_model": self.candidate_model,
            "mapping": dict(sorted(self.mapping.items())),
        }

    def as_record(self):
        content = self.content()
        return {**content, "digest": digest(content)}

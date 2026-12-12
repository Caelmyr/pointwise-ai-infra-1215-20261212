"""Coverage facts for one evidence generation."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CohortCoverage:
    cohort: str
    observed: int
    required: int
    shards: tuple

    @property
    def ready(self):
        return self.observed >= self.required

    @property
    def missing(self):
        return max(0, self.required - self.observed)

    def as_record(self):
        return {
            "observed": self.observed,
            "required": self.required,
            "missing": self.missing,
            "ready": self.ready,
            "shards": list(self.shards),
        }

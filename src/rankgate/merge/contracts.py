"""Per-cohort gain aggregate records."""

from dataclasses import dataclass


@dataclass(frozen=True)
class GainAggregate:
    cohort: str
    exposure: int
    weighted_delta: int
    shards: tuple

    @property
    def gain_bps(self):
        return self.weighted_delta // self.exposure if self.exposure else 0

    def as_record(self):
        return {
            "exposure": self.exposure,
            "weighted_delta": self.weighted_delta,
            "gain_bps": self.gain_bps,
            "shards": list(self.shards),
        }

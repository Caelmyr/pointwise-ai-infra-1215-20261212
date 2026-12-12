"""Release credential bound to evidence and routing."""

from dataclasses import dataclass
from rankgate.intake.contracts import digest


@dataclass(frozen=True)
class ReleaseCredential:
    ticket: str
    request: str
    experiment: str
    snapshot: str
    model_map: dict
    scope: str
    supersedes: str | None

    def content(self):
        return {
            "ticket": self.ticket,
            "request": self.request,
            "experiment": self.experiment,
            "snapshot": self.snapshot,
            "model_map": self.model_map,
            "scope": self.scope,
            "supersedes": self.supersedes,
        }

    def as_record(self):
        content = self.content()
        return {**content, "digest": digest(content)}

    @classmethod
    def from_record(cls, record):
        names = ("ticket", "request", "experiment", "snapshot",
                 "model_map", "scope", "supersedes")
        content = {name: record[name] for name in names}
        if digest(content) != record["digest"]:
            raise ValueError("release credential checksum is invalid")
        return cls(**content)

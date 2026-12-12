from dataclasses import dataclass
from typing import Literal

GISRole = Literal["data", "spatial", "evaluation", "evidence", "report", "governance"]


@dataclass(frozen=True)
class GISAgentEnvelope:
    role: GISRole
    tool: str
    snapshot_id: int
    run_id: int | None
    data: dict
    sources: dict
    elapsed_ms: int

    def payload(self):
        return {"role": self.role, "tool": self.tool, "snapshot_id": self.snapshot_id, "run_id": self.run_id,
                "data": self.data, "sources": self.sources, "elapsed_ms": self.elapsed_ms}

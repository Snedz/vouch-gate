"""ERC-8004-style Agent Card draft. No keys. Badge is explicitly unverified until founder ID."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

@dataclass
class AgentCard:
    name: str = "deadline-guard"
    description: str = (
        "A deadline-accountability agent: it queues or recommends time-critical "
        "actions, and a verified human remains accountable for any sign, pay, or submit."
    )
    version: str = "0.1.0"
    registrations: list | None = None
    # Headline Concordium feature. Do not flip this locally.
    concordium_badge: str = "unverified"
    trust_model: str = "human-in-the-loop; badge proves a person is accountable, never who"

    def to_json(self) -> str:
        data = asdict(self)
        data["registrations"] = data["registrations"] or []
        return json.dumps(data, indent=2)

def write_card(path: Path) -> Path:
    path.write_text(AgentCard().to_json())
    return path

if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "agent-card.json"
    write_card(out)
    print(f"wrote {out}")

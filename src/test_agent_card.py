from pathlib import Path
import json, sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_card import AgentCard, write_card

def test_badge_stays_unverified(tmp_path: Path):
    p = write_card(tmp_path / "card.json")
    data = json.loads(p.read_text())
    assert data["concordium_badge"] == "unverified"
    assert data["name"] == "deadline-guard"
    assert "human" in data["trust_model"]

if __name__ == "__main__":
    import tempfile
    test_badge_stays_unverified(Path(tempfile.mkdtemp()))
    print("ok")

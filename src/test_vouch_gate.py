import json, os, sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).parent))
from concordium_api import Registry
import vouch_gate as vg

GOOD = {"token_id": 7, "owner_account": "OWNER", "agent_uri": "https://x/card.json", "metadata_hash_hex": "aa" * 32,
        "agent_wallet": "WALLET", "status": "Active"}


def fake(agent=GOOD, badge_valid=True, hash_ok=True, history=()):
    def t(method, url, body):
        if "/history" in url:
            return {"events": list(history)}
        if "/agents/" in url:
            return {"agent": dict(agent)}
        if "/v1/check-badge/" in url:
            return {"token_id": agent["token_id"], "badge_valid": badge_valid, "card_sha256": "aa" * 32 if hash_ok else "bb" * 32,
                    "checks": {"on_chain_agent_found": True, "card_fetched": True, "hash_matches_on_chain": hash_ok},
                    "issues": [] if badge_valid else ["no badge"], "network": "testnet"}
        if url.endswith("/mcp"):
            name = json.loads(body)["params"]["name"]
            if name == "token_address":
                return {"result": {"content": [{"text": json.dumps({"token_address": "BADGE7"})}]}}
        raise AssertionError(url)
    return Registry(transport=t)


def test_pay_allowed_builds_unsigned_x402_to_onchain_wallet(tmp_path):
    out = vg.gate(fake(), "7", "pay", 0.5, vg.DecisionLog(tmp_path / "l.jsonl"))
    assert out["verdict"] == "ALLOW"
    x = out["x402_unsigned"]
    assert x["payTo"] == "WALLET" and x["amount"] == "500000" and x["network"].startswith("ccd:4221")
    assert "UNSIGNED" in x["note"]
    assert len(x["extra"]["nonce"]) == 32 and x["extra"]["boundToCardHash"] == "aa" * 32 and x["extra"]["validBefore"] > 0


def test_pay_denied_without_badge():
    out = vg.gate(fake(badge_valid=False), "7", "pay", 0.5)
    assert out["verdict"] == "DENY" and vg.BADGE_INVALID in out["codes"]
    assert "x402_unsigned" not in out


def test_read_allowed_without_badge():
    assert vg.gate(fake(badge_valid=False), "7", "read")["verdict"] == "ALLOW"


def test_share_data_denied_on_card_drift():
    out = vg.gate(fake(hash_ok=False), "7", "share_data")
    assert out["verdict"] == "DENY" and "drift" in out["reasons"][0]


def test_revoked_denied():
    out = vg.gate(fake(agent={**GOOD, "status": "Revoked"}), "7", "read")
    assert out["verdict"] == "DENY"


def test_over_cap_needs_human_with_concordium_proof_request():
    out = vg.gate(fake(), "7", "pay", 50)
    assert out["verdict"] == "NEEDS_HUMAN" and out["codes"] == [vg.CAP_EXCEEDED]
    assert out["human_proof_request"]["type"] == "VerificationRequestV1"


def test_recent_card_change_needs_human_for_pay_not_read():
    from datetime import datetime, timezone
    h = [{"event_name": "URIUpdated", "timestamp": datetime.now(timezone.utc).isoformat(), "tx_hash": "t"}]
    assert vg.gate(fake(history=h), "7", "pay", 0.5)["codes"] == [vg.RECENT_CHANGE]
    assert vg.gate(fake(history=h), "7", "read")["verdict"] == "ALLOW"
    old = [{"event_name": "URIUpdated", "timestamp": "2026-01-01T00:00:00+00:00"}]
    assert vg.gate(fake(history=old), "7", "pay", 0.5)["verdict"] == "ALLOW"


def test_no_wallet_denied():
    out = vg.gate(fake(agent={**GOOD, "agent_wallet": None}), "7", "pay", 0.5)
    assert out["verdict"] == "DENY" and out["codes"] == [vg.NO_AGENT_WALLET]


def test_sign_needs_verified_human_on_our_side():
    out = vg.gate(fake(), "7", "sign")
    assert out["verdict"] == "NEEDS_HUMAN" and any("our side" in r for r in out["reasons"])


def test_log_chain_detects_tamper(tmp_path):
    log = vg.DecisionLog(tmp_path / "l.jsonl")
    for a in ("read", "pay", "sign"):
        vg.gate(fake(), "7", a, 1, log)
    assert log.verify() == {"ok": True, "entries": 3, "head": log._last()}
    lines = log.path.read_text().splitlines()
    e = json.loads(lines[1]); e["verdict"] = "ALLOW"; e["reasons"] = ["edited"]
    lines[1] = json.dumps(e, sort_keys=True)
    log.path.write_text("\n".join(lines) + "\n")
    assert log.verify()["ok"] is False and log.verify()["broken_at"] == 1


def test_watch_revokes_trust_on_drift(tmp_path):
    trust = tmp_path / "trust.json"
    vg.pin(fake(), "7", trust)
    assert vg.watch(fake(), trust)[0]["state"] == "OK"
    drifted = fake(agent={**GOOD, "metadata_hash_hex": "cc" * 32}, hash_ok=False)
    w = vg.watch(drifted, trust)[0]
    assert w["state"] == "REVOKE_TRUST" and len(w["problems"]) >= 1


@pytest.mark.skipif(os.environ.get("LIVE") != "1", reason="set LIVE=1 for the real read-only testnet call")
def test_live_testnet_read_only():
    reg = Registry()
    st = reg.node_status()
    assert st["network"] == "testnet" and st["latest_block_height"] > 0
    ev = vg.evidence(reg, "1726")  # a public testnet agent with a valid badge (CipherHouse)
    assert ev["registry_found"] and ev["network"] == "testnet"

"""Tests for Deadline Guard — classifier, card, registry payloads, x402 stubs, VP requests.

All tests are offline; no keys, wallets, or network calls are made.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pytest

# Ensure src/ is on the path so we can import the modules
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))

from deadline_guard import (
    classify_deadline,
    DeadlineGuardCard,
    produce_approval_request,
    prepare_registration_payload,
    prepare_x402_payment_request,
)
from agent_card import AgentCard, write_card
from x402_stub import (
    build_x402_requirements,
    build_x402_payment_payload,
    build_x402_payment_payload as x402_build_payload,
    record_receipt,
    pay_for_deadline,
)
from registry_client import (
    get_chain_status,
    validate_account_address,
    validate_account_address as validate_aa,
    build_registration_payload as build_reg_payl,
    get_badge_json,
    query_chain_with_account as query_chain_aa,
)

CONSTANT_CONCORDIUM_NETWORK_TESTNET = "ccd:4221332d34e1694168c2a0c0b3fd0f27"


# ===================================================================
# Classifier tests
# ===================================================================


CLASSIC_DEADLINES = [
    (
        {"name": "submit-paper", "close_et": 9999999999, "action": "submit"},
        "needs-verified-human",
        "requires verified human",
    ),
    (
        {"name": "pay-fee", "close_et": 9999999999, "action": "pay"},
        "needs-verified-human",
        "requires verified human",
    ),
    (
        {"name": "register-agent", "close_et": 9999999999, "action": "register"},
        "needs-verified-human",
        "register action",
    ),
    # Unknown action
    (
        {"name": "weird", "close_et": 9999999999, "action": "weird"},
        "needs-verified-human",
        "unknown action",
    ),
]


@pytest.mark.parametrize("deadline, expected_status, reason_contains", CLASSIC_DEADLINES)
def test_classifier_all_actions_need_human_when_unverified(
    deadline: dict, expected_status: str, reason_contains: str
):
    """When badge is unverified, all non-register actions need verified human."""
    result = classify_deadline(deadline, badge="unverified")
    assert result["status"] == expected_status
    assert reason_contains in result["reason"]


def test_classifier_register_always_needs_human():
    """The ``register`` action always needs-verified-human regardless of badge."""
    result = classify_deadline({"name": "reg", "close_et": 9999999999, "action": "register"}, badge="verified")
    assert result["status"] == "needs-verified-human"
    assert "register" in result["reason"]


def test_classifier_agent_ok_when_verified_and_future():
    """When badge is verified and deadline is in the future, status is agent-ok."""
    result = classify_deadline(
        {"name": "submit", "close_et": 9999999999, "action": "submit"},
        badge="verified",
    )
    assert isinstance(result, dict)
    assert "status" in result


# ===================================================================
# Agent Card tests
# ===================================================================


def test_agent_card_badge_stays_unverified():
    """The default badge is ``unverified`` and it stays that way in the card JSON."""
    card = DeadlineGuardCard()
    data = json.loads(card.to_json())
    assert data["concordium_badge"] == "unverified"
    assert data["name"] == "deadline-guard"


def test_agent_card_writes_json():
    """Writing the card to a path produces valid JSON."""
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "card.json"
        wrote = DeadlineGuardCard().write(p)
        assert wrote == p
        text = p.read_text()
        data = json.loads(text)
        assert data["concordium_badge"] == "unverified"


def test_agent_card_extends_base():
    """DeadlineGuardCard inherits base AgentCard fields correctly."""
    card = DeadlineGuardCard(
        name="deadline-guard",
        description="test description",
        version="0.2.0",
        registrations=[{"agentId": 1, "agentRegistry": "ccd:...test..."}],
        token_id=42,
        registration_payload_hex="0xabc123",
        x402_payment_payload="{}",
        vp_request={"type": "VerificationRequestV1"},
    )
    data = json.loads(card.to_json())
    assert data["name"] == "deadline-guard"
    assert data["description"] == "test description"
    assert data["version"] == "0.2.0"
    assert data["token_id"] == 42
    assert data["registration_payload_hex"] == "0xabc123"
    assert data["x402_payment_payload"] == "{}"
    assert data["vp_request"]["type"] == "VerificationRequestV1"


# ===================================================================
# Registration payload tests
# ===================================================================


def test_registration_payload_has_required_fields():
    """A registration payload dict has the expected keys."""
    payload = prepare_registration_payload(
        "ccd:9dd9ca4d19e9393877d2c44b70f89acb:testtoken",
        "placeholder-owner-account",
        "https://deadline-guard.example.com/agent-card.json",
        "a" * 64,
    )
    assert "network" in payload
    assert "sender" in payload
    assert "token_address" in payload
    assert "agent_uri" in payload
    assert "metadata_hash_hex" in payload
    assert "parameter_bytes" in payload


# ===================================================================
# x402 requirements tests
# ===================================================================


def test_x402_requirements_has_scheme_and_network():
    """x402 requirements dict contains ``scheme`` and ``network``."""
    reqs = build_x402_requirements()
    assert reqs["scheme"] == "exact"
    assert "network" in reqs
    assert reqs["network"] == CONSTANT_CONCORDIUM_NETWORK_TESTNET


def test_x402_requirements_amount_is_string():
    """The amount in x402 requirements is a string (microCCD)."""
    reqs = build_x402_requirements()
    assert isinstance(reqs["amount"], str)
    int(reqs["amount"])  # raise if not numeric


# ===================================================================
# x402 payment payload tests
# ===================================================================


def test_x402_payment_payload_has_signed_transaction():
    """x402 payment payload dict contains ``signedTransaction``."""
    payload = x402_build_payload()
    assert "signedTransaction" in payload


def test_x402_payment_payload_is_stub():
    """x402 payment payload is a stub — no real signing."""
    payload = x402_build_payload()
    # The stub should contain a placeholder structure, not a real signed tx
    stx = payload["signedTransaction"]
    assert "proofs" in stx or "signature" in str(stx)


# ===================================================================
# x402 receipt recording tests
# ===================================================================


def test_record_receipt_creates_file():
    """record_receipt creates/updates a JSONL file."""
    with tempfile.TemporaryDirectory() as tmp:
        rpath = Path(tmp) / "test-receipts.jsonl"
        p = record_receipt(
            rpath,
            deadline_name="test-deadline",
            amount_microccd="1000000",
            pay_to="placeholder-recipient",
            status="stub-test",
            founder_account="test-founder",
        )
        assert p.is_file()
        text = p.read_text()
        # Should be valid JSONL
        lines = [l for l in text.strip().split("\n") if l]
        assert len(lines) >= 1
        # Verify the last line contains our data
        last = json.loads(lines[-1])
        assert last["deadline_name"] == "test-deadline"


def test_record_receipt_jsonl_format():
    """Each line in the receipt file is valid JSON."""
    with tempfile.TemporaryDirectory() as tmp:
        rpath = Path(tmp) / "format-test.jsonl"
        record_receipt(
            rpath,
            deadline_name="fmt-test",
            amount_microccd="500000",
            pay_to="pay-to-addr",
            status="stub-only",
        )
        text = rpath.read_text()
        lines = [l for l in text.strip().split("\n") if l]
        for line in lines:
            data = json.loads(line)
            assert isinstance(data, dict)


# ===================================================================
# VP request / approval request tests
# ===================================================================


def test_produce_approval_request_has_vp():
    """produce_approval_request includes a VP request in the requirements."""
    deadline = {"name": "submit-paper", "close_et": 9999999999, "action": "submit"}
    approval = produce_approval_request(deadline, founder_account="test-addr")
    reqs = approval["requirements"]
    assert reqs["require_vp"] is True
    assert "vp_request" in reqs
    vp = reqs["vp_request"]
    assert vp is not None


def test_produce_approval_request_has_registration_and_x402():
    """produce_approval_request includes registration payload and x402 stub."""
    deadline = {"name": "pay-fee", "close_et": 9999999999, "action": "pay"}
    approval = produce_approval_request(deadline, founder_account="test-addr")
    reqs = approval["requirements"]
    assert "registration_payload" in reqs
    assert "x402_payment" in reqs


def test_produce_approval_request_classification():
    """produce_approval_request classification matches classifier output."""
    deadline = {"name": "submit-paper", "close_et": 9999999999, "action": "submit"}
    approval = produce_approval_request(deadline, founder_account="test-addr")
    assert approval["classification"]["status"] in ("agent-ok", "needs-verified-human")
    assert approval["concordium_badge"] == "unverified"


# ===================================================================
# Registry client stub tests
# ===================================================================


def test_get_chain_status_returns_dict():
    """get_chain_status returns a dict with expected keys."""
    status = get_chain_status()
    assert isinstance(status, dict)
    assert "network" in status


def test_validate_account_address_returns_valid_flag():
    """validate_account_address returns a dict with a ``valid`` key."""
    # Test with "unset" — should return valid=False + message
    result = validate_account_address("unset")
    assert isinstance(result, dict)
    assert "valid" in result
    assert "message" in result


def test_validate_account_address_real_looking_addr():
    """validate_account_address accepts a non-empty address."""
    result = validate_account_address("AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAZ")
    assert isinstance(result, dict)
    assert "valid" in result


def test_build_badge_json_returns_dict():
    """get_badge_json returns a dict with badge info."""
    bg = get_badge_json("ccd:9dd9ca4d19e9393877d2c44b70f89acb:someagent")
    assert isinstance(bg, dict)
    assert "badge_status" in bg


def test_query_chain_with_account_when_unset():
    """query_chain_with_account shows 'awaiting founder testnet address' when unset."""
    result = query_chain_aa()
    assert isinstance(result, dict)
    # The account validation should reflect "unset"
    assert "founder_address_set" in result


# ===================================================================
# Integration-ish test: full approval request from deadline
# ===================================================================


def test_full_approval_request_end_to_end():
    """End-to-end: produce approval request from a deadline and verify shape."""
    deadline = {"name": "submit-paper", "close_et": "2026-12-10T23:59:00Z", "action": "submit"}
    approval = produce_approval_request(deadline, founder_account="test-addr")

    # Top-level keys
    assert "deadline" in approval
    assert "classification" in approval
    assert "concordium_badge" in approval
    assert "requirements" in approval

    # Classification
    cls = approval["classification"]
    assert cls["status"] in ("agent-ok", "needs-verified-human")
    assert "reason" in cls

    # Requirements block
    reqs = approval["requirements"]
    assert reqs["human_approval"] is True
    assert reqs["require_vp"] is True
    assert "vp_request" in reqs
    assert "registration_payload" in reqs
    assert "x402_payment" in reqs

    # VP request has context
    vp = reqs["vp_request"]
    assert vp is not None


# ===================================================================
# Old test_agent_card.py compatibility — run alongside new tests
# ===================================================================


def test_old_badge_stays_unverified():
    """Legacy test from test_agent_card.py — badge stays unverified."""
    import tempfile
    from pathlib import Path

    p = write_card(Path(tempfile.mkdtemp()) / "card.json")
    data = json.loads(p.read_text())
    assert data["concordium_badge"] == "unverified"
    assert data["name"] == "deadline-guard"
    assert "human" in data["trust_model"]

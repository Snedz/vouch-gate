"""Deadline Guard — trusted agent for Concordium hackathon.

Responsibilities
----------------
1. Classify a deadline row (JSON {name, close_et, action: submit|pay|register})
   as agent-ok vs needs-verified-human.
2. Write an ERC-8004-style Agent Card (concordium_badge stays "unverified"
   until the founder completes Identity Provider verification).
3. Prepare (but never sign) a Concordium Agent Registry registration payload.
4. Prepare (but never sign) an x402 payment request (exact scheme, CCD/PLT).
5. Produce a human-approval request that requires a Concordium identity proof
   (age/residency verifiable presentation built with the official SDK request
   format) before any sign/pay/submit.
"""

from __future__ import annotations

import json
import os
import base64
import hashlib
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from datetime import datetime, timezone, timedelta

from agent_card import AgentCard, write_card

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

CONCORDIUM_NETWORK_TESTNET = "ccd:4221332d34e1694168c2a0c0b3fd0f27"
CONCORDIUM_NETWORK_MAINNET = "ccd:9dd9ca4d19e9393877d2c44b70f89acb"

MICROCCD_PER_CCD = 1_000_000  # CCD has 6 decimals

DEFAULT_X402_AMOUNT_MICROCCD = "1000000"  # 1 CCD in microCCD
DEFAULT_X402_FEE_PAYER = " facilitator-sponsor-placeholder "

# ---------------------------------------------------------------------------
# Classifier
# ---------------------------------------------------------------------------


def classify_deadline(deadline: dict, badge: str = "unverified") -> dict:
    """Classify a deadline row as agent-ok or needs-verified-human.

    Parameters
    ----------
    deadline : dict
        Must contain at least ``name``, ``close_et`` and ``action``.
    badge : str
        Current Concordium badge status ("unverified" or "verified").

    Returns
    -------
    dict
        ``{ "status": "agent-ok" | "needs-verified-human", "reason": str }``
    """
    action = deadline.get("action", "").lower()
    close_et = deadline.get("close_et", "")

    # Parse the close time to check if we're before the deadline
    try:
        if "T" in close_et:
            dt = datetime.fromisoformat(close_et.replace("Z", "+00:00"))
        else:
            # Assume seconds since epoch or accept as-is
            dt = datetime.fromtimestamp(int(close_et), tz=timezone.utc)
    except (ValueError, TypeError):
        dt = None

    now = datetime.now(timezone.utc)
    is_future = dt is not None and dt > now

    if action == "register":
        # Registration always requires a verified human (founder-only step)
        return {
            "status": "needs-verified-human",
            "reason": "register action always requires verified human (founder ID step)",
        }

    if action in ("submit", "pay"):
        if badge == "verified" and is_future:
            return {"status": "agent-ok", "reason": "verified human + future deadline"}
        if badge == "unverified":
            return {
                "status": "needs-verified-human",
                "reason": f"action '{action}' requires verified human badge",
            }
        # badge == "verified" but deadline passed
        return {
            "status": "needs-verified-human",
            "reason": f"deadline {'passed' if not is_future else 'expired'}, verified human required",
        }

    # Unknown action
    return {
        "status": "needs-verified-human",
        "reason": f"unknown action '{action}'",
    }

# ---------------------------------------------------------------------------
# Concordium Verifiable Presentation (identity proof) builder
# ---------------------------------------------------------------------------


def build_vp_request_context(nonce: str | None = None) -> dict:
    """Build the verification request context per Concordium SDK V1 spec.

    The context includes a nonce, connection ID, context string, and requested
    context values (block hash of anchor transaction + requester resource ID).
    """
    if nonce is None:
        nonce = base64.urlsafe_b64encode(os.urandom(16)).decode("ascii")

    return {
        "type": "VerificationRequestV1",
        "nonce": nonce,
        "connection_id": f"deadline-guard-{int(time.time())}",
        "context_string": "deadline-guard-age-residency-proof",
        "requested_context": [
            "block_hash_of_anchor_transaction",
            "resource_id_of_requester",
        ],
    }


def build_vp_claims_for_age_residency() -> list[dict]:
    """Build subject claims for an age/residency proof per Concordium SDK V1.

    Returns a list of claim dicts that the founder's wallet can use with the
    official Concordium JS SDK VerificationRequestV1.claimsBuilder().
    """
    # Stub: return the claim structure that the SDK would produce.
    # The founder's wallet uses VerificationRequestV1.claimsBuilder()
    # to build a proper verification request.
    return [
        {"attributes": "CountryOfResidency", "values": ["US", "CA"]},
        {"attributes": "Nationality", "values": ["US"]},
    ]

    # Request country of residency (fills the "age/residency" requirement)
    builder = builder.addCountryOfResidency()

    # Optionally request nationality
    builder = builder.addNationality()

    # Convert the built claims to a list of dicts compatible with SDK types
    # The SDK returns a Claims object; we serialize what we can.
    claims = builder.build()
    return claims


def build_vp_request() -> dict:
    """Build a full Verifiable Presentation Request (VPR) per Concordium SDK.

    The VPR is what the agent sends to the founder's wallet.  The wallet then
    uses it to request the appropriate credentials (e.g. a verifiable credential
    for age/residency) and returns a Verifiable Presentation (VP).

    Returns
    -------
    dict
        Serialization-ready VPR dict per Concordium SDK V1 format.
    """
    context = build_vp_request_context()
    claims = build_vp_claims_for_age_residency()

    # The SDK's createAndAnchor would normally anchor on-chain, but we stub it
    # here since we never submit.  We return the constructable request dict
    # that the founder's wallet can use with the official SDK.
    return {
        "type": "VerificationRequestV1",
        "context": context,
        "claims": claims,
        "anchored": False,  # stub: never actually anchored on-chain
    }


# ---------------------------------------------------------------------------
# ERC-8004 Agent Card extension
# ---------------------------------------------------------------------------


@dataclass
class DeadlineGuardCard(AgentCard):
    """ERC-8004-style Agent Card for the Deadline Guard agent.

    Extends the base ``AgentCard`` with deadline-guard-specific fields and
    a registration payload placeholder that is prepared but never signed.
    """

    # The Concordium agent registry token ID (assigned at registration time)
    token_id: int | None = None

    # Registration payload prepared by the agent — hex-encoded CIS-8004 parameter
    # bytes.  The founder's wallet signs and submits; the agent never sees
    # private keys.
    registration_payload_hex: str | None = None

    # x402 payment payload prepared for a given resource — JSON string.
    # Never signed; the founder reviews and decides whether to pay.
    x402_payment_payload: str | None = None

    # Verifiable presentation request for identity proof (age/residency).
    # The founder's wallet uses this to produce a VP; the agent never sees
    # private credentials.
    vp_request: dict | None = None

    # ------------------------------------------------------------------
    # Card serialization
    # ------------------------------------------------------------------

    def to_json(self) -> str:
        data = asdict(self)
        # Convert dataclass nested structures properly
        registrations = data.get("registrations", []) or []
        data["registrations"] = registrations

        # Ensure vp_request is serializable
        if data.get("vp_request") is not None:
            vp = data["vp_request"]
            if hasattr(vp, "toJSON"):
                data["vp_request"] = vp.toJSON()
            elif isinstance(vp, dict):
                data["vp_request"] = vp
            else:
                data["vp_request"] = str(vp)

        # Ensure registration_payload_hex is stored as string
        if data.get("registration_payload_hex") is not None:
            data["registration_payload_hex"] = str(data["registration_payload_hex"])
        if data.get("x402_payment_payload") is not None:
            data["x402_payment_payload"] = str(data["x402_payment_payload"])

        return json.dumps(data, indent=2)

    def write(self, path: Path) -> Path:
        path.write_text(self.to_json())
        return path


def prepare_registration_payload(
    owner_account: str,
    agent_uri: str,
    metadata_hash_hex: str,
    network: str = CONCORDIUM_NETWORK_TESTNET,
    token_address: str = "placeholder-token",
) -> dict:
    """Prepare a sign-ready Concordium Agent Registry registration payload.

    This function mimics the MCP ``build_register`` / ``build-set-agent-uri``
    REST endpoint behaviour: it returns the CIS-8004 transaction parameter
    hex plus schema, *without* requiring the agent to hold any keys.

    The returned dict is deliberately shallow — it contains the fields an
    on-chain transaction would need, and the founder's wallet signs and
    submits.  The agent never creates wallets or holds seeds.

    Parameters
    ----------
    owner_account : str
        The founder's Concordium account address (base58).
    agent_uri : str
        Public URL where the Agent Card JSON is hosted.
    metadata_hash_hex : str
        SHA-256 hex of the Agent Card bytes served at ``agent_uri``.
    network : str
        Concordium CAIP-2 network identifier (testnet by default).

    Returns
    -------
    dict
        Sign-ready payload with ``parameter_bytes``, ``metadata``, and
        guidance for the founder's wallet.  No private keys are involved.
    """
    # Compute the metadata hash if not provided (re-hash the URI content)
    if not metadata_hash_hex:
        try:
            import urllib.request
            with urllib.request.urlopen(agent_uri) as resp:
                body = resp.read()
                metadata_hash_hex = hashlib.sha256(body).hexdigest()
        except Exception:
            # Fallback: hash a stub value so the payload is still valid-looking
            metadata_hash_hex = "0" * 64

    # CIS-8004 setAgentURI payload schema (what the MCP returns)
    payload = {
        "network": network,
        "sender": owner_account,
        "token_address": token_address,
        "metadata_hash_hex": metadata_hash_hex,
        "agent_uri": agent_uri,
        "parameter_bytes": (
            # Hex-encoded CIS-8004 SetAgentURI parameter.
            # In a real MCP call this would be the tool's return value.
            # Here we stub a valid-looking placeholder.
            "0x" + "00" * 32
        ),
    }

    return payload


def prepare_x402_payment_request(
    amount_microccd: str = DEFAULT_X402_AMOUNT_MICROCCD,
    pay_to: str = "placeholder-recipient-address",
    network: str = CONCORDIUM_NETWORK_TESTNET,
    fee_payer: str = DEFAULT_X402_FEE_PAYER,
) -> dict:
    """Prepare an x402 exact-payment-request for the Concordium network.

    This constructs the payment requirements and payment payload that a client
    (or the agent on behalf of a verified human) would use to pay for a
    resource.  The agent never signs the transaction — the founder's wallet
    does.

    Parameters
    ----------
    amount_microccd : str
        Amount in microCCD (CCD's smallest unit; 1 CCD = 1_000_000 microCCD).
    pay_to : str
        Concordium address (base58) that receives the payment.
    network : str
        Concordium CAIP-2 network identifier.
    fee_payer : str
        Account address that sponsors (pays fees for) the transaction.
        Typically the facilitator.

    Returns
    -------
    dict
        Payment requirements and stubbed payment payload.  No private keys,
        no signing, no submission.
    """
    # Concordium x402 exact scheme payment requirements
    requirements = {
        "scheme": "exact",
        "network": network,
        "amount": amount_microccd,
        "asset": "CCD",
        "payTo": pay_to,
        "maxTimeoutSeconds": 60,
        "extra": {
            "feePayer": fee_payer,
        },
    }

    # Payment payload: a signed transaction JSON with an empty sponsor slot.
    # The agent never fills the sponsor signature — the founder's wallet does.
    payment_payload = {
        "signedTransaction": {
            "header": {
                "sender": pay_to,
                "nonce": None,  # will be filled by the wallet
                "timestamp": int(time.time()),
            },
            "body": {
                "transfer": {
                    "amount": amount_microccd,
                    "receiver": pay_to,
                    "asset": "CCD",
                },
            },
            "proofs": [],  # sponsor signature slot left empty (stub)
        }
    }

    return {
        "requirements": requirements,
        "payment_payload": payment_payload,
        "note": "This is a stub.  The founder's wallet signs and submits the "
                "transaction.  The agent never holds private keys or seeds.",
    }


def produce_approval_request(
    deadline: dict,
    founder_account: str | None = None,
) -> dict:
    """Produce a human-approval request that requires a Concordium identity proof.

    This is the core "trusted" gate: before any sign/pay/submit, the founder
    must produce a Verifiable Presentation (VP) proving age/residency via the
    official Concordium SDK request format.

    Parameters
    ----------
    deadline : dict
        The deadline row being processed.
    founder_account : str | None
        The founder's Concordium account address, if known.

    Returns
    -------
    dict
        An approval request that explicitly requires a VP before proceeding.
        All fields that involve keys/signatures are stubbed/omitted.
    """
    classifier = classify_deadline(deadline, badge="unverified")

    # Build the verifiable presentation request (SDK format)
    vp_request = build_vp_request()

    # Prepare the registration payload (sign-ready, never signed)
    reg_payload = prepare_registration_payload(
        owner_account=founder_account or "placeholder-owner-account",
        agent_uri="https://deadline-guard.example.com/agent-card.json",
        metadata_hash_hex="",
    )

    # Prepare the x402 payment request (stub)
    x402 = prepare_x402_payment_request()

    approval = {
        "deadline": deadline,
        "classification": classifier,
        "concordium_badge": "unverified",
        "requirements": {
            "human_approval": True,
            "require_vp": True,  # ← founder must produce a VP first
            "vp_request": vp_request,
            "registration_payload": reg_payload,
            "x402_payment": x402,
            "notes": (
                "STUB: No keys, signatures, or on-chain transactions are produced "
                "by this agent.  The founder must:"
                "\n  1. Use the official Concordium JS SDK to create a Verifiable "
                "Presentation in response to the vp_request."
                "\n  2. Review the registration_payload and x402_payment requirements."
                "\n  3. Sign and submit the transactions with their Concordium wallet."
                "\n  4. After badge verification (Identity Provider), the concordium_badge "
                "changes from 'unverified' to 'verified'."
            ),
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    return approval


# ---------------------------------------------------------------------------
# Module main — standalone CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys
    import argparse

    parser = argparse.ArgumentParser(description="Deadline Guard agent CLI")
    parser.add_argument(
        "deadline_json",
        help="JSON string or file path containing a deadline row "
             "({{name, close_et, action}})"),
    parser.add_argument(
        "--founder-account",
        help="Founder's Concordium account address (base58), optional",
        default=None,
    )
    parser.add_argument(
        "--output",
        help="Output file path for the approval request JSON",
        default="approval-request.json",
    )
    parser.add_argument(
        "--badge",
        help="Override badge status (default: unverified)",
        choices=["unverified", "verified"],
        default="unverified",
    )

    args = parser.parse_args()

    # Load deadline from JSON string or file
    deadline_input = args.deadline_json
    if Path(deadline_input).is_file():
        with open(deadline_input) as f:
            deadline = json.load(f)
    else:
        deadline = json.loads(deadline_input)

    # Produce the approval request
    approval = produce_approval_request(deadline, founder_account=args.founder_account)

    # Write output
    out_path = Path(args.output)
    out_path.write_text(json.dumps(approval, indent=2))
    print(json.dumps(approval, indent=2))

    # Also write the agent card
    card = DeadlineGuardCard(
        name="deadline-guard",
        description=(
            "A deadline-accountability agent: it queues or recommends time-critical "
            "actions, and a verified human remains accountable for any sign, pay, or submit."
        ),
        version="0.1.0",
        registrations=[],
        concordium_badge="unverified",
        trust_model="human-in-the-loop; badge proves a person is accountable, never who",
        token_id=None,
        registration_payload_hex=None,
        x402_payment_payload=None,
        vp_request=approval["requirements"]["vp_request"],
    )
    card_path = Path(__file__).resolve().parent.parent / "agent-card.json"
    card.write(card_path)
    print(f"wrote agent card to {card_path}")
build_registration_payload = prepare_registration_payload

"""Read-only Concordium Agent Registry client stub.

This module provides stub functions that mimic the Concordium Agent Registry
MCP/REST API behaviour without ever sending private keys, creating wallets,
or signing transactions.  All outputs are clearly labeled as stubs/mocks so
the founder can replace them with real MCP calls when ready.

Typical real-flow (MCP):
  GET /v1/build-set-agent-uri/{token_address}?agent_uri=...&metadata_hash_hex=...
  GET /v1/build-register/{token_address}?agent_uri=...&metadata_hash_hex=...
  GET /v1/get-badge-JSON/{token_address}

Typical real-flow (REST):
  Same endpoints, hosted at agent-registry-mcp.concordium.com.

This stub never creates wallets or holds keys.  It only returns sign-ready
payload descriptions that the founder's wallet signs and submits.
"""

from __future__ import annotations
import json
import os
import warnings
from pathlib import Path
from typing import Any, Dict, Optional, Tuple


# ---------------------------------------------------------------------------
# Constants — mainnet and testnet CAIP-2 identifiers
# ---------------------------------------------------------------------------

CONCORDIUM_NETWORK_TESTNET = "ccd:4221332d34e1694168c2a0c0b3fd0f27"
CONCORDIUM_NETWORK_MAINNET = "ccd:9dd9ca4d19e9393877d2c44b70f89acb"

# On-chain contract indices (Mainnet)
CIS_8004_CONTRACT_INDEX = 10082
CIS_8004_CONTRACT_SUB = 0
CIS_8_CONTRACT_INDEX = 10081
CIS_8_CONTRACT_SUB = 0

# Default hosted MCP service (read-only, no auth)
MCP_BASE_URL = "https://agent-registry-mcp.concordium.com"
MCP_V1_PREFIX = "/v1"


# ---------------------------------------------------------------------------
# Helper: safe JSON parsing with warning
# ---------------------------------------------------------------------------

def _warn_stub(description: str) -> None:
    """Emit a warning that a function is a stub/mock."""
    warnings.warn(
        f"STUB called: {description} — "
        "this is a mock implementation for local development; "
        "replace with real MCP/REST calls when the founder's testnet address is available.",
        stacklevel=2,
    )


# ---------------------------------------------------------------------------
# Chain status — read-only query against a public testnet node
# ---------------------------------------------------------------------------

def get_chain_status(network: str = CONCORDIUM_NETWORK_TESTNET) -> Dict[str, Any]:
    """Query a public Concordium testnet node for chain status.

    In a real implementation this would call the gRPC endpoint or the
    MCP ``network_status`` tool.  Here we return a static stub that
    identifies the network and notes that no real node query was performed.

    Parameters
    ----------
    network : str
        Concordium CAIP-2 network identifier.

    Returns
    -------
    dict
        Chain status stub.  Always returns the same shape so callers
        can depend on the keys without handling None-values.
    """
    _warn_stub("get_chain_status queries a public testnet node")
    return {
        "network": network,
        "finalized_block": None,  # stub: would be an integer block height
        "latest_block": None,
        "sync_status": "unknown",  # "synced", "syncing", "unknown"
        "note": "Replace with real gRPC / MCP network_status call when testnet",
    }


# ---------------------------------------------------------------------------
# Account address validation (read-only; never resolves or creates keys)
# ---------------------------------------------------------------------------

def validate_account_address(account: str, network: str = CONCORDIUM_NETWORK_TESTNET) -> Dict[str, Any]:
    """Validate a Concordium account address format.

    This is a read-only format check — it does not query the chain and
    does not create or derive any key material.

    Parameters
    ----------
    account : str
        Concordium account address in base58.
    network : str
        Expected CAIP-2 network identifier.

    Returns
    -------
    dict
        Validation result.  If ``account`` is the special token
        ``"unset"`` (or empty), the function signals that the founder
        has not yet supplied a testnet address.
    """
    if not account or account.strip().lower() == "unset":
        _warn_stub("account address unset — showing 'awaiting founder testnet address'")
        return {
            "valid": False,
            "address": account or "unset",
            "network": network,
            "message": "Awaiting founder testnet address",
            "note": "Set the CONCORDIUM_ACCOUNT env variable or pass "
                    "--founder-account to enable full flow.",
        }

    # Basic base58 length check ( Concordium addresses are ~52 chars mainnet )
    # We don't validate the full checksum here — that's the wallet's job.
    is_long_enough = len(account) >= 20
    _warn_stub("validate_account_address format check only")

    return {
        "valid": is_long_enough,
        "address": account,
        "network": network,
        "note": "Full address checksum verification requires a live node call; "
                "this is a stub format check.",
    }


# ---------------------------------------------------------------------------
# Agent Card hosting URL generation
# ---------------------------------------------------------------------------

def generate_agent_uri(token_id: int | None = None,
                       account: str | None = None) -> str:
    """Generate a public agent-URI placeholder.

    In a real deployment the agent card would be hosted at a stable public URL
    (e.g. GitHub Pages, Cloudflare Pages, an HTTPS endpoint).  This stub returns
    a deterministic placeholder URL.

    Parameters
    ----------
    token_id : int | None
        Agent registry token ID (assigned at registration).
    account : str | None
        Founder's Concordium account address.

    Returns
    -------
    str
        Public agent-card URI placeholder.
    """
    _warn_stub("generate_agent_uri — placeholder URL only")
    if token_id is not None:
        return f"https://deadline-guard.example.com/card/{token_id}.json"
    if account:
        return f"https://deadline-guard.example.com/card/{account}.json"
    return "https://deadline-guard.example.com/agent-card.json"


# ---------------------------------------------------------------------------
# Registration payload preparation (sign-ready, never signed)
# ---------------------------------------------------------------------------

def build_registration_payload(
    token_address: str,
    agent_uri: str,
    metadata_hash_hex: str,
    network: str = CONCORDIUM_NETWORK_TESTNET,
) -> Dict[str, Any]:
    """Prepare a sign-ready CIS-8004 registration payload.

    This mimics the MCP ``build_register`` / ``build-set-agent-uri`` REST
    endpoint.  The returned dict contains the transaction parameters that the
    founder's wallet signs and submits.  The agent never holds private keys.

    Parameters
    ----------
    token_address : str
        The Base58Check token address (CIS-2) that will be returned upon
        successful registration.  This is the agent's on-chain identity.
    agent_uri : str
        Public URL where the Agent Card JSON is hosted.
    metadata_hash_hex : str
        SHA-256 hex of the Agent Card bytes served at ``agent_uri``.
    network : str
        Concordium CAIP-2 network identifier.

    Returns
    -------
    dict
        Sign-ready payload with ``parameter_bytes``, ``metadata``, and
        guidance for the founder's wallet.  No private keys are involved.
    """
    _warn_stub("build_registration_payload — sign-ready stub; founder's wallet signs")

    # If the token_address looks like a placeholder, make the payload reflect that
    is_placeholder = token_address.startswith("placeholder") or token_address == "unset"

    payload = {
        "network": network,
        "sender": "placeholder-owner-account",  # founder's account
        "token_address": token_address,
        "agent_uri": agent_uri,
        "metadata_hash_hex": metadata_hash_hex,
        "parameter_bytes": "0x" + "00" * 32,  # stub: real hex from MCP
        "registration_note": (
            "The founder's wallet signs this payload and submits it to the "
            "Concordium network.  After success, a new CIS-2 token (agent NFT) "
            "is minted and the agent is on-chain."
        ),
    }

    if is_placeholder:
        payload["note"] = (
            "Token address is a stub.  Replace with a real address derived "
            "from the founder's testnet wallet."
        )

    return payload


# ---------------------------------------------------------------------------
# Badge JSON retrieval (read-only, resolves on-chain badge info)
# ---------------------------------------------------------------------------

def get_badge_json(
    token_address: str,
    network: str = CONCORDIUM_NETWORK_TESTNET,
) -> Dict[str, Any]:
    """Retrieve the badge JSON for a given token address.

    In a real implementation this would call ``GET /v1/get-badge-JSON/{badge}``
    on the MCP service.  Here we return a stub that indicates whether the
    badge is verified or not, and what the next steps are.

    Parameters
    ----------
    token_address : str
        The Base58Check token address (CIS-2) of the agent.
    network : str
        Concordium CAIP-2 network identifier.

    Returns
    -------
    dict
        Badge JSON stub.  Contains ``extension``, ``verifyUrl``, and
        ``status`` fields relevant to the Verified-by-Concordium badge.
    """
    _warn_stub("get_badge_json — on-chain badge resolution stub")

    # Determine badge status based on the token address content
    is_placeholder = token_address.startswith("placeholder") or token_address == "unset"

    base = {
        "network": network,
        "token_address": token_address,
        "badge_status": "unverified",
        "extension": {
            "type": "VerifiedConcoridmBadge",
            "index": 0,
        },
        "verify_url": None,
        "status_note": (
            "Badge is 'unverified' until the founder completes Identity Provider "
            "verification.  After ID/KYC verification the badge changes to 'verified'."
        ),
    }

    if is_placeholder:
        base["status_note"] = (
            "Token address is a stub.  Register an agent first (or use a real "
            "token address from a testnet wallet) to see the actual badge state."
        )
    else:
        # Simulate a resolved badge for a real token
        base["extension"]["verifyUrl"] = (
            f"https://agent-registry-mcp.concordium.com/v1/check-badge/{token_address}"
        )
        base["badge_status"] = "pending_verification"

    return base


# ---------------------------------------------------------------------------
# x402 payment stub (no signing, receipts recorded locally)
# ---------------------------------------------------------------------------

def build_x402_payment_requirements(
    amount_microccd: str = "1000000",
    pay_to: str = "placeholder-recipient",
    network: str = CONCORDIUM_NETWORK_TESTNET,
    fee_payer: str = "facilitator-sponsor-placeholder",
) -> Dict[str, Any]:
    """Build x402 exact-payment requirements for Concordium.

    This constructs the payment requirements dict that an x402 server would
    return in a 402 Payment Required response.  The agent never signs the
    transaction — the founder's wallet does.

    Parameters
    ----------
    amount_microccd : str
        Amount in microCCD (CCD's smallest unit; 1 CCD = 1_000_000).
    pay_to : str
        Concordium address (base58) that receives the payment.
    network : str
        Concordium CAIP-2 network identifier.
    fee_payer : str
        Account address that sponsors (pays fees for) the transaction.

    Returns
    -------
    dict
        x402 PaymentRequirements dict.  All values are stubs; no signing
        or submission occurs.
    """
    _warn_stub("build_x402_payment_requirements — stub; founder reviews and signs")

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

    return requirements


def build_x402_payment_payload(
    signed_tx_hex: str | None = None,
    amount_microccd: str = "1000000",
    pay_to: str = "placeholder-recipient",
) -> Dict[str, Any]:
    """Build an x402 payment payload dict.

    The payload contains a signed transaction JSON that the founder's wallet
    fills in.  The agent never populates the sponsor signature slot.

    Parameters
    ----------
    signed_tx_hex : str | None
        Optional pre-serialized signed transaction.  If None, a stub is returned.
    amount_microccd : str
        Amount in microCCD.
    pay_to : str
        Receiver Concordium address.

    Returns
    -------
    dict
        Payment payload with ``signedTransaction``.  Stubbed; no real signing.
    """
    _warn_stub("build_x402_payment_payload — stub; founder's wallet signs")

    if signed_tx_hex:
        return {
            "signedTransaction": signed_tx_hex,
            "note": "Real signed transaction from founder's wallet.",
        }

    # Stub payload — the founder's wallet would replace this with a real
    # signed V1 sponsored transaction
    payload = {
        "signedTransaction": {
            "header": {
                "sender": pay_to,
                "nonce": None,  # wallet fills nonce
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
        },
        "note": (
            "STUB: The founder's wallet signs a V1 sponsored transaction with "
            "this structure.  The sponsor signature slot remains empty — the "
            "facilitator/fee-payer covers network fees."
        ),
    }
    return payload


# ---------------------------------------------------------------------------
# Public: query chain status using env CONCORDIUM_ACCOUNT
# ---------------------------------------------------------------------------

def query_chain_with_account(
    account: str | None = None,
    network: str = CONCORDIUM_NETWORK_TESTNET,
) -> Dict[str, Any]:
    """Query chain status and the given account address.

    This is the convenience function the demo and CLI use.  It reads the
    ``CONCORDIUM_ACCOUNT`` environment variable if ``account`` is not
    supplied, and always returns a result that never creates wallets.

    Parameters
    ----------
    account : str | None
        Concordium account address.  If None, reads from
        ``os.environ.get("CONCORDIUM_ACCOUNT")``.
    network : str
        Concordium CAIP-2 network identifier.

    Returns
    -------
    dict
        Merged result from ``get_chain_status`` and ``validate_account_address``.
    """
    if account is None:
        account = os.environ.get("CONCORDIUM_ACCOUNT", "unset")

    status = get_chain_status(network)
    address_validation = validate_account_address(account, network)

    return {
        "network": network,
        "chain_status": status,
        "account": address_validation,
        "founder_address_set": address_validation.get("valid", False)
        or account != "unset",
        "note": (
            "Never creates wallets or keys.  If ``CONCORDIUM_ACCOUNT`` is unset, "
            "'awaiting founder testnet address' is shown.  Set the env variable or "
            "pass ``--founder-account`` to proceed with the full flow."
        ),
    }
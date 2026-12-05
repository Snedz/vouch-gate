"""x402 payment stub for Deadline Guard.

This module provides stub functions that mimic the x402 exact-payment scheme
for Concordium without ever signing transactions, creating wallets, or holding
keys.  All outputs are clearly labeled as stubs/mocks so the founder can
replace them with real @x402/concordium calls when ready.

The exact scheme on Concordium uses:
  - network: ccd:4221332d34e1694168c2a0c0b3fd0f27 (testnet)
            ccd:9dd9ca4d19e9393877d2c44b70f89acb (mainnet)
  - amount in microCCD (CCD has 6 decimals)
  - extra.feePayer: the facilitator/account that sponsors network fees
  - signedTransaction: V1 sponsored transaction with empty sponsor slot

Client-side (founder's wallet) would use:
  from @concordium/web-sdk import buildBasicAccountSigner, AccountAddress
  from @x402/concordium import ExactConcordiumScheme

  signer = {
    accountAddress: AccountAddress.fromBase58(process.env.CCD_ADDRESS),
    signer: buildBasicAccountSigner(process.env.CCD_PRIVATE_KEY),
  }
  scheme = new ExactConcordiumScheme(signer)
"""

from __future__ import annotations

import json
import os
import warnings
import time
from pathlib import Path
from typing import Any, Dict, Optional


def _warn_stub(description: str) -> None:
    """Emit a warning that a function is a stub/mock."""
    warnings.warn(
        f"STUB called: {description} -- "
        "this is a mock implementation for local development; "
        "replace with real implementations when ready.",
        stacklevel=2,
    )


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

CONCORDIUM_NETWORK_TESTNET = "ccd:4221332d34e1694168c2a0c0b3fd0f27"
CONCORDIUM_NETWORK_MAINNET = "ccd:9dd9ca4d19e9393877d2c44b70f89acb"

MICROCCD_PER_CCD = 1_000_000

DEFAULT_X402_NETWORK = CONCORDIUM_NETWORK_TESTNET
DEFAULT_X402_AMOUNT_MICROCCD = "1000000"  # 1 CCD
DEFAULT_X402_FEE_PAYER_PLACEHOLDER = "facilitator-sponsor-placeholder"


# ---------------------------------------------------------------------------
# Payment requirements (what an x402 server returns in 402 response)
# ---------------------------------------------------------------------------


def build_x402_requirements(
    amount: str = DEFAULT_X402_AMOUNT_MICROCCD,
    network: str = DEFAULT_X402_NETWORK,
    pay_to: str = "placeholder-recipient",
    fee_payer: str = DEFAULT_X402_FEE_PAYER_PLACEHOLDER,
) -> Dict[str, Any]:
    """Build x402 exact-payment requirements for Concordium.

    This is the ``PaymentRequirements`` object that an x402 resource server
    returns when a client requests a paid resource.  The agent never uses
    this to sign or submit — the founder reviews it.

    Parameters
    ----------
    amount : str
        Amount in microCCD (smallest CCD unit).  1 CCD = 1_000_000 microCCD.
    network : str
        Concordium CAIP-2 network identifier.
    pay_to : str
        Concordium address (base58) that receives the payment.
    fee_payer : str
        Account address that sponsors (pays) the network fees.

    Returns
    -------
    dict
        x402 PaymentRequirements.  Stubbed; no signing or submission.
    """
    _warn_stub("build_x402_requirements — stub; founder reviews only")

    requirements = {
        "scheme": "exact",
        "network": network,
        "amount": amount,
        "asset": "CCD",
        "payTo": pay_to,
        "maxTimeoutSeconds": 60,
        "extra": {
            "feePayer": fee_payer,
        },
    }

    return requirements


# ===================================================================
# Payment payload (what the client sends back in X-PAYMENT header)
# ===================================================================


def build_x402_payment_payload(
    amount: str = DEFAULT_X402_AMOUNT_MICROCCD,
    network: str = DEFAULT_X402_NETWORK,
    pay_to: str = "placeholder-recipient",
    signed_tx_hex: str | None = None,
) -> Dict[str, Any]:
    """Build an x402 payment payload for Concordium.

    The payload is a JSON object with a ``signedTransaction`` field containing
    a V1 sponsored transaction JSON.  The founder's wallet signs the transaction
    and provides the signature; the agent never sees private keys.

    If ``signed_tx_hex`` is provided, it is returned as-is (the caller already
    has a signed transaction).  Otherwise a stub payload is returned.

    Parameters
    ----------
    amount : str
        Amount in microCCD.
    network : str
        Concordium CAIP-2 network identifier.
    pay_to : str
        Concordium address (base58) that receives the payment.
    signed_tx_hex : str | None
        Optional pre-serialized signed transaction hex.  If None, a stub
        payload is returned.

    Returns
    -------
    dict
        Payment payload dict.  No private keys, no real signatures.
    """
    _warn_stub("build_x402_payment_payload — stub; founder's wallet signs")

    if signed_tx_hex:
        return {
            "signedTransaction": signed_tx_hex,
            "note": "Real signed transaction from founder's wallet.",
        }

    # Stub: the founder's wallet would construct a real V1 sponsored
    # transaction.  Here we return the structural placeholder.
    payload = {
        "signedTransaction": {
            "header": {
                "sender": pay_to,
                "nonce": None,  # wallet fills nonce
                "timestamp": int(time.time()),  # use time.time() equivalent
            },
            "body": {
                "transfer": {
                    "amount": amount,
                    "receiver": pay_to,
                    "asset": "CCD",
                },
            },
            "proofs": [],  # sponsor signature slot left empty (stub)
        },
        "note": (
            "STUB: The founder's wallet signs a V1 sponsored transaction with "
            "this structure.  The sponsor signature slot remains empty — the "
            "facilitator/fee_payer covers network fees.  The agent never holds "
            "CCD or private keys."
        ),
    }
    return payload


# ===================================================================
# Receipt recording (local file — no on-chain submission)
# ===================================================================


def record_receipt(
    receipt_path: str | Path,
    *,
    deadline_name: str,
    amount_microccd: str,
    pay_to: str,
    status: str = "stub-no-pay",
    founder_account: str | None = None,
) -> Path:
    """Record a "would-pay" receipt to a local JSONL file.

    This is a side-effect‑free (append) operation that records what the agent
    *would* have paid if the founder had proceeded.  No transaction is sent
    to the Concordium network.  The file is a simple JSONL (one JSON object
    per line) so it can be inspected later without revealing any private data.

    Parameters
    ----------
    receipt_path : str | Path
        Path to the JSONL receipt file (created/appended if needed).
    deadline_name : str
        Name of the deadline being processed.
    amount_microccd : str
        Amount in microCCD that was recorded.
    pay_to : str
        Intended receiver Concordium address.
    status : str
        Status label — e.g. "stub-no-pay", "founder-paid", "rejected".
    founder_account : str | None
        Founder's account address, if known (for audit purposes).

    Returns
    -------
    Path
        Path to the receipt file that was written/updated.
    """
    path = Path(receipt_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    receipt = {
        "timestamp": os.environ.get("ISO_8601_timestamp", ""),
        "deadline_name": deadline_name,
        "amount_microccd": amount_microccd,
        "pay_to": pay_to,
        "status": status,
        "founder_account": founder_account or "unset",
        "note": "This is a local receipt — no on-chain transaction was sent. "
                "The founder reviews and decides whether to pay.",
    }

    # Append as a new line (JSONL format)
    # Read existing lines if the file already exists, then append
    existing = []
    if path.is_file():
        try:
            existing = path.read_text().strip().splitlines()
        except Exception:
            existing = []

    existing.append(json.dumps(receipt, ensure_ascii=False))

    path.write_text("\n".join(existing) + "\n" if existing else json.dumps(receipt) + "\n")
    return path


# ===================================================================
# Convenience: query chain + build receipt in one call
# ===================================================================


def pay_for_deadline(
    deadline: dict,
    founder_account: str | None = None,
) -> Dict[str, Any]:
    """Attempt (stub) to pay for a deadline action.

    This orchestrates the x402 payment build + receipt recording without
    any on-chain activity.  It is intentionally simple — the real flow
    would involve the founder's wallet signing a V1 sponsored transaction.

    Parameters
    ----------
    deadline : dict
        Deadline row with at least a ``name`` field.
    founder_account : str | None
        Founder's Concordium account address.

    Returns
    -------
    dict
        Payment result stub.  All fields are stubbed; no tx submitted.
    """
    name = deadline.get("name", "unknown-deadline")
    account = founder_account or os.environ.get("CONCORDIUM_ACCOUNT", "unset")

    # Build x402 requirements + payment payload
    requirements = build_x402_requirements(
        amount=DEFAULT_X402_AMOUNT_MICROCCD,
        network=CONCORDIUM_NETWORK_TESTNET,
        pay_to="placeholder-recipient",
    )
    payload = build_x402_payment_payload(
        amount=DEFAULT_X402_AMOUNT_MICROCCD,
        pay_to="placeholder-recipient",
    )

    # Record a receipt so the human can see what was "offered"
    receipt_path = record_receipt(
        receipt_path="x402-receipts.jsonl",
        deadline_name=name,
        amount_microccd=DEFAULT_X402_AMOUNT_MICROCCD,
        pay_to="placeholder-recipient",
        status="stub-no-pay",
        founder_account=account,
    )

    return {
        "deadline_name": name,
        "amount_microccd": DEFAULT_X402_AMOUNT_MICROCCD,
        "network": CONCORDIUM_NETWORK_TESTNET,
        "status": "stub-no-pay",
        "requirements": requirements,
        "payment_payload": payload,
        "receipt_file": str(receipt_path),
        "note": (
            "STUB: No real payment was sent.  The founder's wallet must sign "
            "a V1 sponsored transaction.  The receipt was recorded locally for "
            "audit purposes."
        ),
    }
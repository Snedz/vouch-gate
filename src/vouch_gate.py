"""Vouch Gate — a pre-deal trust gate for agents, on the Concordium Agent Registry.

Before one of our agents pays, signs or shares data with another agent, Vouch Gate:
 1. resolves the counterparty in the CIS-8004 Agent Registry (testnet indexer, read-only),
 2. checks its Verified-by-Concordium badge, status, and card SHA-256 vs the on-chain hash
    (hosted Agent Registry MCP),
 3. applies the action's risk tier (read < share_data < pay < sign/submit),
 4. applies our own side's rule (Deadline Guard classifier: money/signing need a verified human),
 5. writes a hash-chained decision log, and only on ALLOW for `pay` builds an UNSIGNED
    sponsored-fee x402 payment requirement addressed to the counterparty's on-chain agentWallet.
`watch` re-checks trusted counterparties and revokes trust on card drift or revocation.
`census` measures registry health across real testnet agents.
Nothing here holds keys, signs or submits a transaction.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from concordium_api import Registry, TESTNET_CAIP2
from deadline_guard import classify_deadline, build_vp_request
from x402_stub import build_x402_requirements

TIERS = {"read": 0, "share_data": 1, "pay": 2, "sign": 3, "submit": 3}
DEFAULT_PAY_CAP_CCD = 5.0
MICRO = 1_000_000
RECENT_HOURS = 24
CHANGE_EVENTS = {"URIUpdated", "Transfer", "AgentWalletSet", "ExternalReferenceSet", "Revoked"}
# Reason codes (stable, machine-readable)
NOT_REGISTERED, NOT_ACTIVE, CARD_HASH_MISMATCH, BADGE_INVALID = "NOT_REGISTERED", "NOT_ACTIVE", "CARD_HASH_MISMATCH", "BADGE_INVALID"
NO_AGENT_WALLET, CAP_EXCEEDED, RECENT_CHANGE, HUMAN_REQUIRED, UNKNOWN_ACTION = "NO_AGENT_WALLET", "CAP_EXCEEDED", "RECENT_CHANGE", "HUMAN_REQUIRED", "UNKNOWN_ACTION"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _ts(iso: Optional[str]) -> float:
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def resolve(reg: Registry, ref: str) -> Dict[str, Any]:
    """ref: numeric token id or a base58 badge token address."""
    if ref.isdigit():
        tid = int(ref)
        return {"token_id": tid, "badge": reg.token_address(tid), "agent": reg.agent(tid)}
    badge = ref
    chk = reg.check_badge(badge)
    tid = int(chk["token_id"])
    return {"token_id": tid, "badge": badge, "agent": reg.agent(tid), "badge_check": chk}


def evidence(reg: Registry, ref: str) -> Dict[str, Any]:
    r = resolve(reg, ref)
    chk = r.get("badge_check") or reg.check_badge(r["badge"])
    a = r["agent"]
    c = chk.get("checks", {})
    try:
        hist = reg.history(r["token_id"])
    except Exception:
        hist = []
    cutoff = datetime.now(timezone.utc).timestamp() - RECENT_HOURS * 3600
    recent = [{"event": e["event_name"], "at": e["timestamp"], "tx": e.get("tx_hash")} for e in hist
              if e.get("event_name") in CHANGE_EVENTS and _ts(e.get("timestamp")) > cutoff]
    return {
        "token_id": r["token_id"],
        "badge": r["badge"],
        "owner": a.get("owner_account"),
        "agent_wallet": a.get("agent_wallet"),
        "agent_uri": a.get("agent_uri"),
        "status": a.get("status"),
        "on_chain_hash": a.get("metadata_hash_hex"),
        "card_sha256": chk.get("card_sha256"),
        "registry_found": bool(c.get("on_chain_agent_found", a is not None)),
        "active": a.get("status") == "Active",
        "card_fetched": bool(c.get("card_fetched")),
        "hash_matches": bool(c.get("hash_matches_on_chain")),
        "badge_valid": bool(chk.get("badge_valid")),
        "issues": chk.get("issues", []),
        "events": len(hist),
        "recent_changes": recent,
        "network": chk.get("network", reg.network),
        "checked_at": _now(),
    }


def decide(ev: Dict[str, Any], action: str, amount_ccd: float = 0.0,
           cap_ccd: float = DEFAULT_PAY_CAP_CCD, own_badge: str = "unverified") -> Dict[str, Any]:
    if action not in TIERS:
        return {"verdict": "DENY", "codes": [UNKNOWN_ACTION], "reasons": [f"unknown action '{action}'"], "tier": None}
    tier = TIERS[action]
    fails: List[tuple] = []
    if not ev["registry_found"]:
        fails.append((NOT_REGISTERED, "counterparty not in CIS-8004 registry"))
    if not ev["active"]:
        fails.append((NOT_ACTIVE, f"counterparty status is {ev['status']}"))
    if tier >= 1 and not ev["hash_matches"]:
        fails.append((CARD_HASH_MISMATCH, "agent card does not match on-chain SHA-256 (drift or tamper)"))
    if tier >= 2 and not ev["badge_valid"]:
        fails.append((BADGE_INVALID, "no valid Verified-by-Concordium badge: no accountable human behind it"))
    if tier >= 2 and action == "pay" and not ev.get("agent_wallet"):
        fails.append((NO_AGENT_WALLET, "counterparty has no on-chain agentWallet"))
    if fails:
        return {"verdict": "DENY", "codes": [c for c, _ in fails], "reasons": [r for _, r in fails], "tier": tier}
    codes: List[str] = []
    reasons = [f"tier {tier} checks passed ({action})"]
    if tier >= 2 and ev.get("recent_changes"):
        codes.append(RECENT_CHANGE)
        reasons.append(f"card/owner/wallet changed on chain in the last {RECENT_HOURS}h: " +
                       ", ".join(f"{c['event']} {c['at'][:16]}" for c in ev["recent_changes"][:3]))
    if action == "pay":
        if amount_ccd > cap_ccd:
            codes.append(CAP_EXCEEDED)
            reasons.append(f"{amount_ccd} CCD is over the {cap_ccd} CCD agent cap: a verified human approves")
        else:
            reasons.append(f"{amount_ccd} CCD within {cap_ccd} CCD cap")
    if tier == 3:
        own = classify_deadline({"name": "counterparty action", "close_et": "", "action": "submit"}, badge=own_badge)
        if own["status"] != "agent-ok":
            codes.append(HUMAN_REQUIRED)
            reasons.append(f"our side: {own['reason']}")
    if codes:
        return {"verdict": "NEEDS_HUMAN", "codes": codes, "reasons": reasons, "tier": tier,
                "human_proof_request": build_vp_request()}
    return {"verdict": "ALLOW", "codes": [], "reasons": reasons, "tier": tier}


class DecisionLog:
    """Append-only, hash-chained JSONL. Editing any line breaks every later hash."""

    def __init__(self, path: Path):
        self.path = Path(path)

    def _last(self) -> str:
        if not self.path.exists() or self.path.stat().st_size == 0:
            return "0" * 64
        return json.loads(self.path.read_text().strip().splitlines()[-1])["hash"]

    def append(self, entry: Dict[str, Any]) -> Dict[str, Any]:
        e = {"prev": self._last(), **entry}
        e["hash"] = hashlib.sha256(json.dumps(e, sort_keys=True).encode()).hexdigest()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as f:
            f.write(json.dumps(e, sort_keys=True) + "\n")
        return e

    def verify(self) -> Dict[str, Any]:
        prev = "0" * 64
        lines = self.path.read_text().strip().splitlines() if self.path.exists() else []
        for i, line in enumerate(lines):
            e = json.loads(line)
            h = e.pop("hash")
            if e["prev"] != prev or hashlib.sha256(json.dumps(e, sort_keys=True).encode()).hexdigest() != h:
                return {"ok": False, "broken_at": i, "entries": len(lines)}
            prev = h
        return {"ok": True, "entries": len(lines), "head": prev}


def gate(reg: Registry, ref: str, action: str, amount_ccd: float = 0.0, log: Optional[DecisionLog] = None,
         cap_ccd: float = DEFAULT_PAY_CAP_CCD, own_badge: str = "unverified") -> Dict[str, Any]:
    ev = evidence(reg, ref)
    d = decide(ev, action, amount_ccd, cap_ccd, own_badge)
    out: Dict[str, Any] = {"action": action, "counterparty": ref, **d, "evidence": ev}
    if action == "pay" and d["verdict"] == "ALLOW":
        out["x402_unsigned"] = build_x402_requirements(
            amount=str(int(round(amount_ccd * MICRO))), network=TESTNET_CAIP2, pay_to=ev["agent_wallet"],
            fee_payer="sponsor (facilitator co-signs; Protocol 10 sponsored transaction)")
        out["x402_unsigned"]["note"] = "UNSIGNED. Vouch Gate never signs; the owner's wallet or a facilitator does."
        # replay protection + time-of-check binding: the requirement is only good for this decision
        out["x402_unsigned"]["extra"].update({
            "nonce": hashlib.sha256(f"{ev['badge']}|{ev['on_chain_hash']}|{ev['checked_at']}|{amount_ccd}".encode()).hexdigest()[:32],
            "validBefore": int(time.time()) + 60,
            "boundToCardHash": ev["on_chain_hash"]})
    if log is not None:
        out["log"] = log.append({"at": _now(), "action": action, "counterparty": ref, "verdict": d["verdict"],
                                 "codes": d.get("codes", []), "reasons": d["reasons"], "badge": ev["badge"], "card_sha256": ev["card_sha256"],
                                 "on_chain_hash": ev["on_chain_hash"]})["hash"]
    return out


def watch(reg: Registry, trust_file: Path, log: Optional[DecisionLog] = None) -> List[Dict[str, Any]]:
    """Re-check every trusted counterparty; flag hash drift, revocation, or lost badge."""
    trust = json.loads(Path(trust_file).read_text()) if Path(trust_file).exists() else {}
    changes = []
    for ref, pinned in trust.items():
        ev = evidence(reg, ref)
        problems = []
        if pinned.get("on_chain_hash") and ev["on_chain_hash"] != pinned["on_chain_hash"]:
            problems.append("on-chain card hash changed since we trusted it")
        if not ev["hash_matches"]:
            problems.append("hosted card no longer matches on-chain hash")
        if not ev["active"]:
            problems.append(f"status {ev['status']}")
        if pinned.get("badge_valid") and not ev["badge_valid"]:
            problems.append("badge no longer valid")
        state = "REVOKE_TRUST" if problems else "OK"
        changes.append({"counterparty": ref, "state": state, "problems": problems})
        if log is not None:
            log.append({"at": _now(), "action": "watch", "counterparty": ref, "verdict": state, "reasons": problems or ["unchanged"]})
    return changes


def pin(reg: Registry, ref: str, trust_file: Path) -> Dict[str, Any]:
    ev = evidence(reg, ref)
    trust = json.loads(Path(trust_file).read_text()) if Path(trust_file).exists() else {}
    trust[ref] = {k: ev[k] for k in ("on_chain_hash", "badge_valid", "agent_wallet", "checked_at")}
    Path(trust_file).write_text(json.dumps(trust, indent=2))
    return trust[ref]


def census(reg: Registry, limit: int = 40, offset: int = 0, sleep: float = 0.3) -> Dict[str, Any]:
    """Real registry health across `limit` testnet agents (newest first by default)."""
    total = reg.agents(limit=1)["total"]
    if offset < 0:
        offset = max(0, total - limit)
    rows = reg.agents(limit=limit, offset=offset)["agents"]
    stats = {"sampled": 0, "active": 0, "has_uri": 0, "card_fetched": 0, "hash_match": 0, "badge_valid": 0}
    per = []
    for a in rows:
        badge = reg.token_address(a["token_id"])
        try:
            chk = reg.check_badge(badge)
        except Exception as e:  # rate limit / network: count as unchecked, never invent
            per.append({"token_id": a["token_id"], "error": str(e)[:80]})
            continue
        c = chk.get("checks", {})
        stats["sampled"] += 1
        stats["active"] += a.get("status") == "Active"
        stats["has_uri"] += bool(a.get("agent_uri"))
        stats["card_fetched"] += bool(c.get("card_fetched"))
        stats["hash_match"] += bool(c.get("hash_matches_on_chain"))
        stats["badge_valid"] += bool(chk.get("badge_valid"))
        per.append({"token_id": a["token_id"], "badge": badge, "badge_valid": bool(chk.get("badge_valid")),
                    "hash_match": bool(c.get("hash_matches_on_chain")), "issues": chk.get("issues", [])[:2]})
        time.sleep(sleep)
    return {"network": reg.network, "registry_total": total, "offset": offset, "at": _now(), "stats": stats, "agents": per}


def selfcheck(reg: Registry, log_path: Path) -> Dict[str, Any]:
    """No-key, no-wallet reproduction: live read-only smoke + log chain verify."""
    checks = {}
    st = reg.node_status(); checks["testnet_node_live"] = st.get("network") == "testnet" and st.get("latest_block_height", 0) > 0
    good, bad = gate(reg, "1726", "pay", 0.5), gate(reg, "0", "pay", 0.5)
    checks["badged_agent_pay_allowed"] = good["verdict"] == "ALLOW" and good["x402_unsigned"]["payTo"] == good["evidence"]["agent_wallet"]
    checks["unbadged_agent_pay_denied"] = bad["verdict"] == "DENY" and BADGE_INVALID in bad["codes"]
    checks["sign_needs_human"] = gate(reg, "1726", "sign")["verdict"] == "NEEDS_HUMAN"
    lv = DecisionLog(log_path).verify(); checks["decision_log_chain_ok"] = lv["ok"]
    return {"at": _now(), "block_height": st.get("latest_block_height"), "all_pass": all(checks.values()), "checks": checks, "log": lv}


def serve(port: int = 8402, log_path: Path = Path("logs/decisions.jsonl")) -> None:
    """Local HTTP API so other agents can call the gate: GET /v1/vouch/<ref>?action=pay&amount=0.5"""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import urlparse, parse_qs
    reg, log = Registry(), DecisionLog(log_path)

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
            if u.path == "/healthz":
                code, body = 200, {"ok": True}
            elif u.path.startswith("/v1/vouch/"):
                try:
                    body = gate(reg, u.path.rsplit("/", 1)[1], q.get("action", "pay"), float(q.get("amount", 0)), log)
                    code = 200
                except Exception as e:
                    code, body = 502, {"error": str(e)[:200]}
            else:
                code, body = 404, {"routes": ["/healthz", "/v1/vouch/<token_id|badge>?action=read|share_data|pay|sign&amount=CCD"]}
            data = json.dumps(body, indent=2).encode()
            self.send_response(code); self.send_header("content-type", "application/json"); self.end_headers(); self.wfile.write(data)

        def log_message(self, *a):
            pass
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="vouch-gate", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status", help="live testnet node + indexer status")
    c = sub.add_parser("check", help="gate one action against a counterparty")
    c.add_argument("ref", help="token id or badge token address")
    c.add_argument("--action", default="pay", choices=list(TIERS))
    c.add_argument("--amount", type=float, default=0.0, help="CCD")
    c.add_argument("--cap", type=float, default=DEFAULT_PAY_CAP_CCD)
    c.add_argument("--log", default="logs/decisions.jsonl")
    pn = sub.add_parser("pin", help="trust a counterparty: pin its current on-chain hash")
    pn.add_argument("ref"); pn.add_argument("--trust", default="logs/trust.json")
    w = sub.add_parser("watch", help="re-check pinned counterparties for drift/revocation")
    w.add_argument("--trust", default="logs/trust.json"); w.add_argument("--log", default="logs/decisions.jsonl")
    v = sub.add_parser("verify-log", help="verify the hash chain of the decision log")
    v.add_argument("--log", default="logs/decisions.jsonl")
    sc = sub.add_parser("selfcheck", help="reproduce the demo claims live, read-only, no keys")
    sc.add_argument("--log", default="logs/decisions.jsonl")
    sv = sub.add_parser("serve", help="local HTTP API for other agents")
    sv.add_argument("--port", type=int, default=8402); sv.add_argument("--log", default="logs/decisions.jsonl")
    cs = sub.add_parser("census", help="registry health over real testnet agents")
    cs.add_argument("--limit", type=int, default=40); cs.add_argument("--offset", type=int, default=-1)
    a = p.parse_args(argv)
    reg = Registry()
    if a.cmd == "status":
        out: Any = {"node": reg.node_status(), "indexer": reg.status()}
    elif a.cmd == "check":
        out = gate(reg, a.ref, a.action, a.amount, DecisionLog(Path(a.log)), a.cap)
    elif a.cmd == "pin":
        out = pin(reg, a.ref, Path(a.trust))
    elif a.cmd == "watch":
        out = watch(reg, Path(a.trust), DecisionLog(Path(a.log)))
    elif a.cmd == "verify-log":
        out = DecisionLog(Path(a.log)).verify()
    elif a.cmd == "serve":
        serve(a.port, Path(a.log)); return 0
    elif a.cmd == "selfcheck":
        out = selfcheck(reg, Path(a.log))
    else:
        out = census(reg, a.limit, a.offset)
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

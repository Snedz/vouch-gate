"""Read-only client for Concordium's public Agent Registry services (testnet).

Uses only the standard library. Nothing here signs, pays or writes on chain.
- Indexer:  https://agent-registry-indexer.concordium.com  (list agents, history, events)
- MCP host: https://agent-registry-mcp.concordium.com      (badge check, card verify, JSON-RPC MCP tools)
The transport is injectable so tests run offline against recorded fixtures.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, Optional

INDEXER = "https://agent-registry-indexer.concordium.com"
MCP = "https://agent-registry-mcp.concordium.com"
TESTNET = "testnet"
TESTNET_CAIP2 = "ccd:4221332d34e1694168c2a0c0b3fd0f27"
TESTNET_REGISTRY = "12802,0"  # CIS-8004 contract on testnet (from the hosted MCP's badge check)
UA = "vouch-gate/0.2 (+read-only; Concordium Trusted Agents hackathon)"

Transport = Callable[[str, str, Optional[bytes]], Any]


def http_transport(method: str, url: str, body: Optional[bytes] = None, timeout: int = 20) -> Any:
    headers = {"user-agent": UA, "accept": "application/json, text/event-stream"}
    if body is not None:
        headers["content-type"] = "application/json"
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


class Registry:
    def __init__(self, transport: Transport = http_transport, network: str = TESTNET):
        self.t = transport
        self.network = network

    def _get(self, base: str, path: str, **q: Any) -> Any:
        q = {k: v for k, v in q.items() if v is not None}
        q.setdefault("network", self.network)
        return self.t("GET", f"{base}{path}?{urllib.parse.urlencode(q)}", None)

    # --- indexer -------------------------------------------------------
    def status(self) -> Dict[str, Any]:
        return self._get(INDEXER, "/status")["networks"][self.network]

    def agent(self, token_id: int) -> Dict[str, Any]:
        return self._get(INDEXER, f"/agents/{int(token_id)}")["agent"]

    def agents(self, limit: int = 50, offset: int = 0) -> Dict[str, Any]:
        return self._get(INDEXER, "/agents", limit=limit, offset=offset)

    def history(self, token_id: int, limit: int = 200) -> list:
        return self._get(INDEXER, f"/agents/{int(token_id)}/history", limit=limit)["events"]

    def recent_events(self, limit: int = 20) -> list:
        return self._get(INDEXER, "/events/recent", limit=limit)["events"]

    # --- hosted MCP REST ------------------------------------------------
    def check_badge(self, badge_or_account: str) -> Dict[str, Any]:
        return self._get(MCP, f"/v1/check-badge/{urllib.parse.quote(badge_or_account)}")

    def verify_card(self, badge: str) -> Dict[str, Any]:
        return self._get(MCP, f"/v1/verify-agent-card/{urllib.parse.quote(badge)}")

    # --- hosted MCP JSON-RPC (tools/call) --------------------------------
    def mcp(self, tool: str, **args: Any) -> Any:
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                           "params": {"name": tool, "arguments": args}}).encode()
        res = self.t("POST", f"{MCP}/mcp", body)
        if "error" in res:
            raise RuntimeError(f"MCP {tool} error: {res['error']}")
        txt = res["result"]["content"][0]["text"]
        if res["result"].get("isError"):
            raise RuntimeError(f"MCP {tool} failed: {txt[:200]}")
        try:
            return json.loads(txt)
        except ValueError:
            return txt

    def token_address(self, token_id: int, contract_index: int = 12802) -> str:
        r = self.mcp("token_address", contract_index=contract_index, contract_subindex=0, token_id=int(token_id))
        return r["token_address"] if isinstance(r, dict) else str(r).strip()

    def node_status(self) -> Dict[str, Any]:
        return self.mcp("network_status", network=self.network)

    def build_register(self, sender: str, agent_uri: str, metadata_hash_hex: str) -> Any:
        """Sign-ready (UNSIGNED) register payload. The owner signs it in their own wallet."""
        return self.mcp("build_register", network=self.network, sender=sender,
                        agent_uri=agent_uri, metadata_hash_hex=metadata_hash_hex)

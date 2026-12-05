# Vouch Gate

**Before your agent pays, signs or shares data with another agent, it checks that a verified human stands behind that agent.**

Built for the Concordium × Encode Club Trusted Agents Hackathon (testnet only, $0).

Agents now pay for APIs and deal with other agents. A payment request alone does not say whether anyone is accountable for the agent asking. Vouch Gate puts Concordium's Agent Registry and the Verified by Concordium badge in front of every agent-to-agent action, and keeps a tamper-evident record of what it decided.

## What it does

| Action | Checks on the counterparty (live, Concordium testnet) | Our side |
|---|---|---|
| `read` | in the CIS-8004 registry, status `Active` | — |
| `share_data` | + hosted Agent Card SHA-256 equals the on-chain `metadata_hash` | — |
| `pay` | + valid Verified-by-Concordium badge, on-chain `agentWallet` | amount over the cap → `NEEDS_HUMAN` |
| `sign` / `submit` | same as pay | always `NEEDS_HUMAN` (Deadline Guard rule: money, ID and signatures need a verified human) |

- On `ALLOW` for `pay`, it builds an **unsigned** x402 `exact` payment requirement on testnet, `payTo` = the counterparty's on-chain `agentWallet`, fee sponsored, with a nonce, a 60 s `validBefore` and the card hash it was checked against (replay and time-of-check protection). Vouch Gate never holds keys and never signs.
- Every decision goes into a **hash-chained log** (`verify-log` finds the exact line that was edited).
- `pin` + `watch` keep a trust list: if a trusted agent's on-chain card hash changes, its hosted card drifts, its badge stops verifying, or it is revoked, trust is revoked.
- It reads the agent's on-chain event history: a card, owner or wallet change in the last 24 h means a human approves before any pay or sign.
- `NEEDS_HUMAN` comes with a Concordium `VerificationRequestV1` proof request (unanchored) for the accountable human.
- Stable reason codes: `NOT_REGISTERED`, `NOT_ACTIVE`, `CARD_HASH_MISMATCH`, `BADGE_INVALID`, `NO_AGENT_WALLET`, `CAP_EXCEEDED`, `RECENT_CHANGE`, `HUMAN_REQUIRED`.
- `census` measures registry health on real testnet agents.
- `selfcheck` re-runs the demo claims live (read-only, no keys) and verifies the log chain.

Live census (Dec 5 2026, 08:51 UTC, newest 40 of 1,766 testnet agents): 24 valid badges, 4 cards that do not match their on-chain hash, 10 not Active. 16 of 40 would fail a payment check.

## Run it

```bash
cd src
python3 vouch_gate.py status                         # live testnet node + indexer
python3 vouch_gate.py check 1726 --action pay --amount 0.5
python3 vouch_gate.py check 0 --action pay --amount 0.5
python3 vouch_gate.py pin 1726 && python3 vouch_gate.py watch
python3 vouch_gate.py verify-log
python3 vouch_gate.py census --limit 40
python3 vouch_gate.py serve --port 8402               # local HTTP API: GET /v1/vouch/1726?action=pay&amount=0.5
python3 vouch_gate.py selfcheck                      # reproduce every demo claim, live, read-only
python3 -m pytest -q .                               # offline tests
LIVE=1 python3 -m pytest -q test_vouch_gate.py -k live   # real read-only testnet call
```

Python 3.10+, standard library only (pytest for tests). Token 1726 is a public testnet agent from another team, used read-only as an example of a badged counterparty; token 0 is a public agent whose card no longer resolves.

## Concordium components used

- **CIS-8004 Agent Registry** (testnet contract `<12802,0>`) through the public registry indexer: agent record, owner, `agentWallet`, status, events.
- **Hosted Agent Registry MCP server**: `check_badge`, `verify_agent_card`, `token_address`, `network_status`; `build_register` is wired for the owner-signed registration.
- **Registry event history** (Registered, URIUpdated, Transfer, AgentWalletSet, Revoked) for recent-change checks.
- **Verified by Concordium badge** as the gate for pay / sign / submit.
- **x402** exact scheme with a sponsored fee (unsigned until a wallet or facilitator signs).

## Honest status

- All chain access is read-only. Vouch Gate's own agent is not registered yet: that needs its owner's own testnet account to sign `build_register`.
- No x402 payment has settled; the payment requirement is built, not paid.
- Badges on testnet come from Concordium's test identity provider, so they are not real KYC.

## Path to mainnet

1. Owner registers Vouch Gate's own agent (card + badge) on testnet, then mainnet registry `<10082,0>`.
2. Ship the gate as an MCP tool and A2A extension that any agent calls before paying.
3. Facilitator-sponsored x402 so end users never hold CCD.
4. Anchor the decision-log head with `RegisterData` for audit (EU AI Act record keeping).

## Layout

- `src/concordium_api.py` — read-only client (indexer + hosted MCP), injectable transport
- `src/vouch_gate.py` — gate, tiers, log, watch, census, CLI
- `src/deadline_guard.py`, `src/x402_stub.py` — the existing Deadline Guard agent this extends
- `demo/live/` — raw JSON captured from the live testnet run shown in the video
- `media/` — demo video (+ .srt captions), slides PDF, and the script that builds both from `demo/live/`

MIT licence.

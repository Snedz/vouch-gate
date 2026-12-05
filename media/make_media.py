"""Builds the captioned demo video and slides from the REAL captured outputs in demo/live/.
No voice, no face. Run: python3 media/make_media.py"""
import json, subprocess, textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
R = Path(__file__).resolve().parent.parent; LIVE = R / "demo/live"; OUT = R / "media"; FR = OUT / "frames"; FR.mkdir(parents=True, exist_ok=True)
F = "/usr/share/fonts/truetype/dejavu/"
mono = ImageFont.truetype(F + "DejaVuSansMono.ttf", 22); sans = ImageFont.truetype(F + "DejaVuSans.ttf", 34)
bold = ImageFont.truetype(F + "DejaVuSans-Bold.ttf", 54); cap = ImageFont.truetype(F + "DejaVuSans-Bold.ttf", 30)
W, H = 1920, 1080
j = lambda n: json.loads((LIVE / n).read_text())
st, allow, deny, cap20, sign, watch, ver, cen, tam = (j(n) for n in ["01-status.json", "02-pay-allow.json", "03-pay-deny.json", "04-over-cap.json", "05-sign.json", "07-watch.json", "08-verify.json", "09-census.json", "10-tamper.json"])
sc = j("11-selfcheck.json")
s = cen["stats"]
def ev(d, keys): return json.dumps({k: d["evidence"][k] for k in keys}, indent=1)
def short(d): return json.dumps({"verdict": d["verdict"], "codes": d.get("codes", []), "reasons": d["reasons"]}, indent=1)
scenes = [
 ("Vouch Gate", "Before your agent pays or signs for another agent,\nit checks that a verified human stands behind it.", None,
  "Problem: agents now pay and sign for each other. Most can't show that an accountable human is behind them.", 9),
 ("Real testnet registry, right now", f"Newest {s['sampled']} of {cen['registry_total']} CIS-8004 agents on Concordium testnet:\n"
  f"  {s['badge_valid']} carry a valid Verified-by-Concordium badge\n  {s['has_uri']-s['hash_match']} have a card that does not match its on-chain SHA-256\n"
  f"  {s['sampled']-s['active']} are not Active", None,
  f"Live read-only census ({cen['at'][:16]} UTC). {s['sampled']-s['badge_valid']} of {s['sampled']} would fail a payment check.", 13),
 ("1. Live Concordium testnet", None, f"$ vouch-gate status\n" + json.dumps({k: st['node'][k] for k in ('network', 'node_url', 'latest_block_height', 'latest_block_hash')}, indent=1),
  "Real read-only call: testnet node via Concordium's hosted Agent Registry MCP server.", 11),
 ("2. Pay 0.5 CCD to a badged agent", None, "$ vouch-gate check 1726 --action pay --amount 0.5\n" + ev(allow, ["token_id", "badge", "status", "badge_valid", "hash_matches", "agent_wallet", "events", "recent_changes"]) + "\n" + short(allow),
  "Registry found, Active, card hash matches, badge valid. ALLOW.", 14),
 ("   ...and an UNSIGNED sponsored x402 payment", None, json.dumps(allow["x402_unsigned"], indent=1),
  "payTo is the counterparty's on-chain agentWallet. Vouch Gate never holds keys or signs.", 12),
 ("3. Same payment, unbadged agent", None, "$ vouch-gate check 0 --action pay --amount 0.5\n" + ev(deny, ["token_id", "badge", "badge_valid", "hash_matches"]) + "\n" + short(deny),
  "Card 404s, hash mismatch, no badge. DENY before a single CCD moves.", 13),
 ("4. Over the agent's cap", None, "$ vouch-gate check 1726 --action pay --amount 20\n" + short(cap20),
  "Trusted counterparty, but 20 CCD is over our 5 CCD cap: a verified human approves via a Concordium proof request.", 11),
 ("5. Signing is always a human step", None, "$ vouch-gate check 1726 --action sign\n" + short(sign),
  "Our own rule (Deadline Guard classifier): money, ID and signatures need a verified human.", 11),
 ("6. Watch trusted agents for drift", None, "$ vouch-gate pin 1726 && vouch-gate watch\n" + json.dumps(watch, indent=1),
  "Pins the on-chain card hash; revokes trust if it changes, the card drifts, or the agent is revoked. Card changes in the last 24h also need a human.", 11),
 ("7. Tamper-evident decision log", None, "$ vouch-gate verify-log\n" + json.dumps(ver, indent=1) + "\n\n# after editing entry 1 by hand:\n" + json.dumps(tam, indent=1),
  "Every decision is hash-chained. Edit one line and verify-log shows where it broke.", 12),
 ("8. Anyone can re-check these claims", None, "$ vouch-gate selfcheck\n" + json.dumps({k: sc[k] for k in ("at", "block_height", "all_pass", "checks")}, indent=1),
  "One command, no keys, no wallet: re-runs the live testnet checks and verifies the log chain.", 10),
 ("Concordium components used", "CIS-8004 Agent Registry (testnet <12802,0>) via indexer\nHosted Agent Registry MCP: check_badge, verify_agent_card, token_address, network_status\nRegistry event history: recent card/owner/wallet change -> human approves\nVerified-by-Concordium badge as the pay/sign gate\nx402 exact scheme, sponsored fee, unsigned until a wallet signs", None,
  "Read-only today. Registering Vouch Gate's own agent needs its owner's testnet account to sign.", 13),
 ("Path to mainnet", "1. Owner signs build_register on testnet; card + badge on our own agent\n2. Gate becomes an MCP tool other agents call before paying\n3. Point at mainnet registry <10082,0>; real Identity Providers\n4. Facilitator-sponsored x402 so users never hold CCD", None,
  "Honest status: no live payment yet; the badges seen on testnet come from its test identity provider.", 13),
]
def frame(i, title, body, code, caption):
    im = Image.new("RGB", (W, H), (14, 18, 28)); d = ImageDraw.Draw(im)
    d.text((80, 60), title, font=bold, fill=(255, 255, 255)); y = 170
    if body:
        for line in body.split("\n"): d.text((90, y), line, font=sans, fill=(205, 215, 235)); y += 56
    if code:
        d.rounded_rectangle((70, 160, W - 70, 900), 18, fill=(6, 8, 12))
        lines = []
        for l in code.split("\n"): lines += textwrap.wrap(l, 128, subsequent_indent="    ") or [""]
        for k, l in enumerate(lines[:29]): d.text((100, 185 + k * 24), l, font=mono, fill=(120, 230, 160) if l.startswith("$") else (215, 225, 235))
    d.rectangle((0, 930, W, H), fill=(0, 0, 0))
    for k, l in enumerate(textwrap.wrap(caption, 100)[:2]): d.text((80, 950 + k * 44), l, font=cap, fill=(255, 220, 90))
    p = FR / f"{i:02d}.png"; im.save(p); return p
lst = []
for i, (t, b, c, cp, dur) in enumerate(scenes): lst.append((frame(i, t, b, c, cp), dur))
(FR / "list.txt").write_text("".join(f"file '{p}'\nduration {dur}\n" for p, dur in lst) + f"file '{lst[-1][0]}'\nduration 1\n")
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(FR / "list.txt"), "-vf", "fps=24,format=yuv420p", "-c:v", "libx264", "-crf", "28", str(OUT / "vouch-gate-demo.mp4")], check=True)
srt, t0 = [], 0
fmt = lambda s: f"{int(s//3600):02d}:{int(s%3600//60):02d}:{int(s%60):02d},000"
for i, (_, _, _, cp, dur) in enumerate(scenes): srt.append(f"{i+1}\n{fmt(t0)} --> {fmt(t0+dur)}\n{cp}\n"); t0 += dur
(OUT / "vouch-gate-demo.srt").write_text("\n".join(srt))
imgs = [Image.open(p).convert("RGB") for p, _ in lst]
imgs[0].save(OUT / "vouch-gate-slides.pdf", save_all=True, append_images=imgs[1:])
print("total seconds", t0)

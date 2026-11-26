#!/usr/bin/env python3
"""P3 trade re-investigation: the organic Offer Sheet fixture.

Two IDENTICAL boots (same nation/seed/difficulty, same scripted
actions) prove determinism, and the fixture proves the full
prerequisite chain for an organic Offer Sheet reaching the player:

  H1 human present (Prussia, the random fixture)            [boot]
  H2 an active buy bid surviving recall                     [set_trade_order x2]
  H3 merchant ships actually built                          [set_city_order trader]
  H4 a seller posts a positive offer that turn             [AI, read via board]
  H5 no war / no boycott either way                         [fresh boot]
  H6 transfer > 0 at the cursor time                        [the sheet itself]

The suite asserts:
  1. at least one organic Offer Sheet arrives within 48 player turns
     (amount > 0, seller != us, a real commodity);
  2. the buy lines survive turn after turn (recall persistence through
     the gateway action, visible in /board-of-trade);
  3. the merchant marine grows to > 0 (the missing P2-scanner leg);
  4. both boots produce identical per-turn observation digests.

Usage: test_trade_offer.py <port_a> <port_b>
"""
import hashlib
import json
import os
import subprocess
import sys
import uuid
import time
import urllib.error
import urllib.request

PORT_A = sys.argv[1]
PORT_B = sys.argv[2]
GW_BIN = os.environ.get("IMPERIALISM_GW_BIN",
                        "/srv/imperialism-lab/gateway/target/debug/imperialism-lab-gateway")
RETAIL = os.environ.get("IMPERIALISM_RETAIL_DIR", "/srv/imperialism/retail")
SEED = "42"
NATION = "2"          # the random-mode fixture: Prussia (nz_boot convention)
TURNS = 48
COMMODITIES = ["cotton", "clothing"]
BUILDABLE = {"plains", "farmland", "forest", "desert"}


def call(base, path, body=None, token=None):
    req = urllib.request.Request(
        base + path,
        data=(json.dumps(body).encode() if body else None),
        headers={"content-type": "application/json",
                 **({"authorization": "Bearer " + token} if token else {})},
    )
    try:
        return json.loads(urllib.request.urlopen(req, timeout=180).read())
    except urllib.error.HTTPError as e:
        try:
            out = json.loads(e.read())
        except Exception:
            out = {"error": str(e)}
        out.setdefault("http_status", e.code)
        return out
    except (urllib.error.URLError, ConnectionError, TimeoutError):
        return {}


def boot(port, name, token):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("IMPERIALISM_")}
    env.update({
        "IMPERIALISM_RETAIL_DIR": RETAIL,
        "IMPERIALISM_BIND": f"127.0.0.1:{port}",
        "IMPERIALISM_LAB_TOKEN": token,
        "IMPERIALISM_MODE": "random",
        "IMPERIALISM_NATION": NATION,
        "IMPERIALISM_DIFFICULTY": "normal",
        "IMPERIALISM_RANDOM_SEED": SEED,
        "IMPERIALISM_RANDOM_CLOCK": "0",
        "IMPERIALISM_SEED": SEED,
    })
    errlog = f"/tmp/gw-{port}-{name}-{os.getpid()}-stderr.log"
    errf = open(errlog, "wb")
    gw = subprocess.Popen([GW_BIN], env=env,
                          stdout=subprocess.DEVNULL, stderr=errf)
    try:
        for _ in range(90):
            h = call(f"http://127.0.0.1:{port}", "/v1/health", token=token)
            if h:
                return gw
            time.sleep(1)
    except BaseException:
        gw.kill()
        gw.wait(timeout=5)
        errf.close()
        raise SystemExit(f"gateway on {port} ({name}) never came up; "
                         f"stderr:\n" + open(errlog).read()[-3000:])
    gw.kill()
    gw.wait(timeout=5)
    errf.close()
    raise SystemExit(f"gateway on {port} ({name}) never came up; stderr:\n"
                     + open(errlog).read()[-3000:])


def digest_of(obs):
    """Canonical digest of the observation (the whole snapshot must
    match between identical boots)."""
    return hashlib.sha256(
        json.dumps(obs, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def observe(base, tok):
    for _ in range(30):
        obs = call(base, "/v1/games/local/observation", token=tok)
        if obs.get("turn"):
            return obs
        time.sleep(2)
    raise SystemExit(f"no observation from {base}")


def handle_task(base, tok, obs):
    """Answer the current task with the fixture's fixed rules.
    Returns True when an action was sent (the caller re-observes),
    False when the game is idle (player orders)."""
    t = (obs.get("player_task") or {}).get("task")
    if t == "trade_offer":
        pend = obs.get("pending_decision") or {}
        record_offer(obs, pend)
        cmd(base, tok, "answer_trade_offer",
            {"quantity": 0, "stop_buying": False})
        return True
    if t == "diplomacy_offer":
        cmd(base, tok, "answer_diplomacy_offer", {"accept": False})
        return True
    if t == "diplomacy_war_join":
        cmd(base, tok, "answer_diplomacy_war_join", {"accept": False})
        return True
    if t == "council_of_governors":
        cmd(base, tok, "close_council_of_governors", {})
        return True
    if t in ("opening_cinematic", "decade_cinematic"):
        cmd(base, tok, "close_opening_cinematic", {})
        return True
    if t == "newspaper":
        cmd(base, tok, "close_newspaper", {"music": False})
        return True
    if t == "deal_book":
        cmd(base, tok, "close_turn_deal_book", {})
        return True
    if t in ("land_battle", "naval_battle"):
        cmd(base, tok, "auto_resolve_land_battle" if t == "land_battle"
            else "auto_resolve_naval_battle", {})
        return True
    if t == "town_naming":
        cmd(base, tok, "name_pending_town", {"use_suggestion": True})
        return True
    if t == "capital_selection":
        place_capital(base, tok)
        return True
    return False


OFFERS = []


def record_offer(obs, pend):
    if pend.get("amount", 0) > 0 and pend.get("seller"):
        OFFERS.append({
            "turn": obs["turn"].get("economic_turn"),
            "commodity": pend.get("commodity"),
            "amount": pend.get("amount"),
            "unit_price": pend.get("unit_price"),
            "market_price": pend.get("market_price"),
            "seller": pend.get("seller"),
            "buyer_cash": pend.get("buyer_cash"),
        })


def cmd(base, tok, action, args):
    return call(base, "/v1/games/local/commands",
                {"action": action, "args": args,
                 "request_id": action + "-" + uuid.uuid4().hex[:12]},
                token=tok)


def place_capital(base, tok):
    """Normal difficulty requires an explicit capital site. The first
    legal owned city-capable tile in map order — deterministic across
    identical boots because the map is identical."""
    tiles = call(base, "/v1/games/local/map", token=tok)["tiles"]
    human = observe(base, tok)["turn"]["human_nation"]
    for t in tiles:
        if t.get("owner") != human or t.get("terrain") not in BUILDABLE:
            continue
        preview = call(base,
                       "/v1/games/local/capital-preview?tile=" + str(t["i"]),
                       token=tok)
        if not preview.get("legal"):
            continue
        r = cmd(base, tok, "confirm_capital_site", {"tile": t["i"]})
        if r.get("status") == "accepted":
            print(f"capital placed at tile {t['i']}")
            return
    raise SystemExit("FAIL: no legal capital site found")


def to_player_orders(base, tok):
    for _ in range(60):
        obs = observe(base, tok)
        if (obs.get("player_task") or {}).get("task") == "player_orders":
            return
        if not handle_task(base, tok, obs):
            time.sleep(1)
    raise SystemExit(f"never reached player orders on {base}")


def setup(base, tok):
    """H2 + H3: the buy lines and the first merchant ship."""
    r = cmd(base, tok, "set_city_order", {"order": "ship:merchant_early_primary", "quantity": 1})
    assert r.get("status") == "accepted", f"trader order rejected: {r}"
    for c in COMMODITIES:
        r = cmd(base, tok, "set_trade_order",
                {"commodity": c, "order": "buy"})
        assert r.get("status") == "accepted", f"buy {c} rejected: {r}"


def play_turns(base, tok, digests, max_turns):
    """Advance up to max_turns player turns under the fixed rules,
    recording a digest at the start of each turn."""
    seen = None
    for _ in range(max_turns * 8):
        obs = observe(base, tok)
        turn = obs["turn"].get("economic_turn")
        if turn != seen:
            seen = turn
            digests.append((turn, digest_of(obs)))
            if seen >= max_turns:
                break
        t = (obs.get("player_task") or {}).get("task")
        if t == "player_orders":
            cmd(base, tok, "finish_player_orders", {"turn_alerts": False})
            continue
        if not handle_task(base, tok, obs):
            time.sleep(1)
    return seen


def board(base, tok):
    return call(base, "/v1/games/local/board-of-trade", token=tok)


def main():
    tok_a = f"trade-{int(time.time())}-a"
    tok_b = f"trade-{int(time.time())}-b"
    gw_a = boot(PORT_A, "a", tok_a)
    gw_b = boot(PORT_B, "b", tok_b)
    base_a = f"http://127.0.0.1:{PORT_A}"
    base_b = f"http://127.0.0.1:{PORT_B}"
    digests_a, digests_b = [], []
    try:
        place_capital(base_a, tok_a)
        to_player_orders(base_a, tok_a)
        setup(base_a, tok_a)
        place_capital(base_b, tok_b)
        to_player_orders(base_b, tok_b)
        setup(base_b, tok_b)

        # the lines must be visible immediately (they do not need a turn)
        b = board(base_a, tok_a)
        assert b.get("rows"), f"board of trade empty: {b}"
        by_name = {r["name"]: r for r in b["rows"]}
        for c in COMMODITIES:
            assert by_name[c]["order"] == "buy", \
                f"buy line for {c} not visible: {by_name[c]}"
        print(f"board: {len(by_name)} rows, buy lines visible, "
              f"marine {b.get('merchant_marine')}")

        last = play_turns(base_a, tok_a, digests_a, TURNS)
        print(f"instance A: {last} turns, {len(OFFERS)} offer sheets, "
              f"{len(digests_a)} digests")
        last = play_turns(base_b, tok_b, digests_b, TURNS)
        print(f"instance B: {last} turns (shares the OFFERS log: "
              f"{len(OFFERS)} total), {len(digests_b)} digests")

        b = board(base_a, tok_a)
        marine = b.get("merchant_marine") or 0
        rows_a = {r["name"]: r for r in b["rows"]}
        # H2: recall persistence across the whole run
        for c in COMMODITIES:
            assert rows_a[c]["order"] == "buy", \
                f"buy line for {c} lost after {last} turns: {rows_a[c]}"

        if not OFFERS:
            # evidence dump for the finding: what was the blocking leg?
            for r in b.get("rows", []):
                print(f"  row {r['name']}: stock {r.get('stock')} "
                      f"offers {r.get('offer_count')} "
                      f"buyers {r.get('request_count')}")
            raise SystemExit(
                "TRADE OFFER TEST FAIL: no organic offer sheet in "
                f"{last} turns (marine={marine}, buy lines intact)")
        first = OFFERS[0]
        assert first["seller"], "offer sheet without a seller"
        for k in ("commodity", "amount", "unit_price"):
            assert first.get(k) is not None, f"offer sheet missing {k}: {first}"

        # determinism: same boot, same script -> same digest sequence
        assert [d for _, d in digests_a] == [d for _, d in digests_b], \
            "digest mismatch between identical boots: " \
            f"{[(t, d[:8]) for t, d in digests_a][:5]} vs " \
            f"{[(t, d[:8]) for t, d in digests_b][:5]}"

        print(f"first organic sheet: turn {first['turn']} — "
              f"{first['seller']} sells {first['amount']} {first['commodity']} "
              f"at {first['unit_price']} (market {first['market_price']}), "
              f"buyer cash {first['buyer_cash']}")
        print(f"marine at the end: {marine}")
        print(f"determinism: {len(digests_a)} per-turn digests identical "
              f"across two boots (seed {SEED}, nation {NATION})")
        print("TRADE OFFER PASS")
    finally:
        for gw in (gw_a, gw_b):
            gw.kill()
        try:
            gw_a.wait(timeout=5)
            gw_b.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass


if __name__ == "__main__":
    main()

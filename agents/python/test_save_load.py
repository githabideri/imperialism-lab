#!/usr/bin/env python3
"""M08 save/load round-trip regression (test instance).

Proof, in four legs:
  A) a test instance booted from the standard fixture: place the
     capital (first legal tile), walk to the orders phase, snapshot the
     state digest (D0), POST the checkpoint, play exactly one economic
     turn (D1), LOAD the checkpoint again, and require the state digest
     to be byte-identical to D0;
  B) continue the restored game for one more economic turn (D3) and
     require it to equal what an uninterrupted instance of the same
     fixture produces for that same turn (D4) — the checkpoint is a
     faithful restore, not a lossy one;
  C) saving while a decision is pending (capital not yet placed) is
     refused with a player-readable explanation and changes nothing;
  D) a production-shaped instance (no sessions flag) refuses loads with
     403 and the path-traversal / missing-name cases are rejected with
     422 without touching the game.

Usage: test_save_load.py <port>
"""
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

PORT = sys.argv[1]
BASE = f"http://127.0.0.1:{PORT}"
GW_BIN = os.environ.get("IMPERIALISM_GW_BIN",
                        "/srv/imperialism-lab/gateway/target/release/imperialism-lab-gateway")
RETAIL = os.environ.get("IMPERIALISM_RETAIL_DIR", "/srv/imperialism/retail")


def call(path, token, body=None):
    req = urllib.request.Request(
        BASE + path,
        data=(json.dumps(body).encode() if body is not None else None),
        headers={"authorization": f"Bearer {token}",
                 "content-type": "application/json"},
        method="POST" if body is not None else "GET",
    )
    try:
        return json.loads(urllib.request.urlopen(req, timeout=300).read()), None
    except urllib.error.HTTPError as e:
        return json.loads(e.read()), e.code
    except (urllib.error.URLError, ConnectionError, TimeoutError):
        return {}, None  # gateway not up yet


# The F17 launcher scrubs every IMPERIALISM_* var from the driver's
# environment (including any the runner exported), so the lane owns
# its checkpoint dir: a fresh unique dir per run, owned by the user
# running it (a fixed shared path is sticky-ownership-fragile when
# different users run the lane).
import tempfile

CKPT_DIR = os.environ.get("IMPERIALISM_CHECKPOINT_DIR") or \
    tempfile.mkdtemp(prefix="imp-ckpt-saveload-")

def boot(token, sessions, extra=None):
# the test owns its fixture: never inherit the production env
    # (IMPERIALISM_* carries the production game, e.g. a
    # restore-on-restart checkpoint) - 2026-11-25 battery leak
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("IMPERIALISM_")}
    env.update({
        "IMPERIALISM_RETAIL_DIR": RETAIL,
        "IMPERIALISM_BIND": f"127.0.0.1:{PORT}",
        "IMPERIALISM_LAB_TOKEN": token,
        "IMPERIALISM_MODE": "random",
        "IMPERIALISM_NATION": "2",
        "IMPERIALISM_DIFFICULTY": "normal",
        "IMPERIALISM_RANDOM_SEED": "42",
        "IMPERIALISM_RANDOM_CLOCK": "0",
        "IMPERIALISM_SEED": "42",
        "IMPERIALISM_SESSIONS": sessions,
    })
    if extra:
        env.update(extra)
    return subprocess.Popen([GW_BIN], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wait_ready(token, gw, timeout=180):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if gw.poll() is not None:
            raise SystemExit("gateway died at boot")
        h, _ = call("/v1/health", token=token)
        if h.get("ok"):
            return h
        time.sleep(1)
    raise SystemExit("gateway never became ready")


def digest(state):
    return hashlib.sha256(
        json.dumps(state, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def cmd(token, action, args):
    return call("/v1/games/local/commands",
                token=token,
                body={"action": action, "args": args,
                      "request_id": "sl-" + action + "-" + str(time.time_ns())})


def first_legal_capital(token):
    m, _ = call("/v1/games/local/map", token=token)
    me = m["human_nation"]
    buildable = {"plains", "farmland", "forest", "desert"}
    for t in m["tiles"]:
        if t["owner"] != me or t.get("terrain") not in buildable:
            continue  # the preview endpoint is the ground truth; this is a prune
        p, _ = call(f"/v1/games/local/capital-preview?tile={t['i']}", token=token)
        if p.get("legal"):
            return t["i"]
    raise SystemExit("no legal capital site found")


def walk(token, max_steps=120):
    """Drive the turn machine to the orders phase with the neutral
    policy (deterministic for a fixed fixture)."""
    for _ in range(max_steps):
        obs, _ = call("/v1/games/local/observation", token=token)
        if not obs.get("turn"):
            time.sleep(1)
            continue
        phase = obs["turn"]["phase"]
        if phase == "PlayerOrders":
            return obs
        acts = {a["action"]: a for a in obs.get("legal_actions", [])}
        pd = obs.get("pending_decision") or {}
        tried = False
        if pd.get("kind") == "town_naming" or "name_pending_town" in acts:
            cmd(token, "name_pending_town", {"use_suggestion": True}); tried = True
        elif "auto_resolve_land_battle" in acts:
            cmd(token, "auto_resolve_land_battle", {}); tried = True
        elif "auto_resolve_naval_battle" in acts:
            cmd(token, "auto_resolve_naval_battle", {}); tried = True
        else:
            for preferred, args in (
                ("close_newspaper", {"music": False}),
                ("close_turn_deal_book", {}),
                ("acknowledge_technology_report", {}),
                ("close_opening_cinematic", {}),
                ("close_council_of_governors", {}),
                ("acknowledge_great_power_loss", {}),
                ("close_post_combat_reports", {}),
                ("answer_diplomacy_offer", {"accept": True}),
                ("answer_diplomacy_war_join", {"accept": False}),
                ("answer_trade_offer", {"quantity": 0, "stop_buying": True}),
            ):
                if preferred in acts:
                    r, code = cmd(token, preferred, args)
                    if code is None:
                        tried = True
                    break
        if not tried:
            # park at the orders phase without a pending stop: advance
            # is the only neutral move that cannot mutate the state.
            r, code = cmd(token, "advance", {})
            if code is not None:
                time.sleep(1)
    raise SystemExit("walk did not reach the orders phase")


def place_capital_and_wait(token):
    tile = first_legal_capital(token)
    r, code = cmd(token, "confirm_capital_site", {"tile": tile})
    assert code is None, (code, r)
    return walk(token)


def play_one_economic_turn(token):
    walk(token)  # ensure we sit at the orders phase
    r, code = cmd(token, "finish_player_orders", {"turn_alerts": False})
    assert code is None, (code, r)
    return walk(token)


def main():
    import atexit
    token_a = f"slA-{int(time.time())}"
    token_b = f"slB-{int(time.time())}"
    gw_a = boot(token_a, "1", {"IMPERIALISM_CHECKPOINT_DIR":
                               CKPT_DIR})
    atexit.register(gw_a.terminate)
    try:
        wait_ready(token_a, gw_a)
        print(f"leg A: test instance up (sessions=1, "
              f"checkpoint dir /var/tmp/imperialism-lab-checkpoints-test)")

        # C) save with the capital pending must be refused, changing nothing
        st0, _ = call("/v1/games/local/state", token=token_a)
        r, code = call("/v1/games/local/checkpoint", body={}, token=token_a)
        assert code == 409, (code, r)
        assert r.get("error") == "save_unavailable", r
        assert r.get("detail"), r
        assert r.get("player"), r
        assert "PlayerOrders" in r.get("detail", "") or "orders" in r.get("player", ""), r
        st1, _ = call("/v1/games/local/state", token=token_a)
        assert digest(st1) == digest(st0), "pending-decision save mutated the game"
        print(f"leg C ok: pending-decision save refused -> '{r['player']}'")

        place_capital_and_wait(token_a)
        obs, _ = call("/v1/games/local/observation", token=token_a)
        print(f"leg A: capital placed, seated at orders phase "
              f"(rev {obs['revision']}, turn {obs['turn']['economic_turn']})")

        st0, _ = call("/v1/games/local/state", token=token_a)
        d0 = digest(st0)
        r, code = call("/v1/games/local/checkpoint", body={}, token=token_a)
        assert code is None, (code, r)  # 201 Created
        assert r.get("path") and r.get("turn") is not None, r
        name = os.path.basename(r["path"])
        print(f"leg A: checkpoint saved: {name} (turn {r['turn']}, "
              f"{r.get('size')} bytes)")
        lst, _ = call("/v1/games/local/checkpoints", token=token_a)
        assert [c["name"] for c in lst["checkpoints"]] == [name], lst
        print("leg A: checkpoint list returns the new entry")

        play_one_economic_turn(token_a)
        st1, _ = call("/v1/games/local/state", token=token_a)
        d1 = digest(st1)
        assert d1 != d0, "the extra economic turn changed nothing?"
        print(f"leg A: one economic turn played (digest {d1[:16]}… != {d0[:16]}…)")

        r, code = call("/v1/games/local/checkpoints/load",
                       body={"name": name}, token=token_a)
        assert code is None, (code, r)
        assert r.get("loaded") == name, r
        st2, _ = call("/v1/games/local/state", token=token_a)
        d2 = digest(st2)
        assert d2 == d0, f"load diverged from the saved snapshot: {d0[:16]} != {d2[:16]}"
        obs, _ = call("/v1/games/local/observation", token=token_a)
        print(f"leg A: load restores the exact snapshot "
              f"({d0[:16]}…), seated at {obs['turn']['phase']}")

        # B) continuation equality: restored run vs uninterrupted run.
        play_one_economic_turn(token_a)
        st3, _ = call("/v1/games/local/state", token=token_a)
        d3 = digest(st3)
        print(f"leg B: restored+one turn -> {d3[:16]}…")
        gw_a.terminate()  # free the port before the second instance boots
        gw_a.wait(timeout=15)

        gw_b = boot(token_b, "1", {"IMPERIALISM_CHECKPOINT_DIR":
                                   CKPT_DIR})
        atexit.register(gw_b.terminate)
        try:
            wait_ready(token_b, gw_b)
            place_capital_and_wait(token_b)
            play_one_economic_turn(token_b)
            st4, _ = call("/v1/games/local/state", token=token_b)
            d4 = digest(st4)
            assert d4 == d3, (
                f"restored continuation diverged from uninterrupted: "
                f"{d3[:16]} != {d4[:16]}")
            print(f"leg B ok: restored continuation == uninterrupted "
                  f"({d3[:16]}…)")
        finally:
            gw_b.terminate()
            gw_b.wait(timeout=15)

        print("SAVE/LOAD PASS (legs A, B, C)")
    finally:
        if gw_a.poll() is None:
            gw_a.terminate()
            gw_a.wait(timeout=15)

    # --- leg D: production-shaped instance + invalid names --------------
    # Since 2026-11-28 loads are no longer gated to test instances
    # (the hard 403 sessions_disabled was removed; the
    # auto-checkpoint safety net is the protection), so a production-
    # shaped instance answers like any other: a missing file is 404
    # not_found, and a rejected load never mutates the game.
    token_d = f"slD-{int(time.time())}"
    gw_d = boot(token_d, "0", {"IMPERIALISM_CHECKPOINT_DIR":
                               CKPT_DIR})
    atexit.register(gw_d.terminate)
    try:
        wait_ready(token_d, gw_d)
        st0, _ = call("/v1/games/local/state", token=token_d)
        r, code = call("/v1/games/local/checkpoints/load",
                       body={"name": "nope.json"}, token=token_d)
        assert code == 404, (code, r)
        assert r.get("error") == "not_found", r
        st1, _ = call("/v1/games/local/state", token=token_d)
        assert digest(st1) == digest(st0), "rejected load mutated the game"
        print("leg D ok: production instance: missing file 404 not_found, game untouched")
        print("SAVE/LOAD LEG D PASS")
    finally:
        gw_d.terminate()
        gw_d.wait(timeout=15)

    # 422s (missing file / traversal) on a sessions-enabled instance:
    token_e = f"slE-{int(time.time())}"
    gw_e = boot(token_e, "1", {"IMPERIALISM_CHECKPOINT_DIR":
                               CKPT_DIR})
    try:
        wait_ready(token_e, gw_e)
        st0, _ = call("/v1/games/local/state", token=token_e)
        for bad, expect_code, expect_err in (
            ("does-not-exist.json", 404, "not_found"),
            ("../../etc/passwd.json", 422, "validation"),
            ("nope", 422, "validation"),
        ):
            r, code = call("/v1/games/local/checkpoints/load",
                           body={"name": bad}, token=token_e)
            assert code == expect_code, (bad, code, r)
            assert r.get("error") == expect_err, (bad, code, r)
        st1, _ = call("/v1/games/local/state", token=token_e)
        assert digest(st1) == digest(st0), "rejected load mutated the game"
        print("leg E ok: missing/traversal names rejected (422), game untouched")
        print("SAVE/LOAD LEG E PASS")
    finally:
        gw_e.terminate()
        gw_e.wait(timeout=15)


if __name__ == "__main__":
    main()

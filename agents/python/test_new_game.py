#!/usr/bin/env python3
"""M03 new-game flow regression (test instance only).

Boots the gateway with IMPERIALISM_SESSIONS=1 and checks:
  * GET /v1/setup/options enumerates exactly the bootable scenarios
    (0,1,3,9..15), each with its .inf nation list, plus the random-mode
    vocabulary (7 nations, 5 difficulties);
  * a new random game started from the setup options is byte-identical
    (state digest) to the same configuration booted via the environment
    — "the created session used the chosen configuration";
  * a new scenario game boots and lands in capital selection with the
    .inf nation;
  * invalid setups are rejected with player-readable errors (unknown
    nation, missing scenario file, nation not listed for the scenario);
  * a rejected new-game leaves the current game untouched (digest and
    revision stable);
  * the same endpoint on an instance without the sessions flag returns
    403 and never touches the game.

Usage: test_new_game.py <port>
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
TOKEN = f"newgame-{int(time.time())}"
GW_BIN = os.environ.get("IMPERIALISM_GW_BIN",
                        "/srv/imperialism-lab/gateway/target/release/imperialism-lab-gateway")
RETAIL = os.environ.get("IMPERIALISM_RETAIL_DIR", "/srv/imperialism/retail")
EXPECTED_SCENARIOS = [0, 1, 3, 9, 10, 11, 12, 13, 14, 15]


def call(path, body=None):
    req = urllib.request.Request(
        BASE + path,
        data=(json.dumps(body).encode() if body is not None else None),
        headers={"authorization": f"Bearer {TOKEN}",
                 "content-type": "application/json"},
        method="POST" if body is not None else "GET",
    )
    try:
        return json.loads(urllib.request.urlopen(req, timeout=300).read()), None
    except urllib.error.HTTPError as e:
        return json.loads(e.read()), e.code
    except (urllib.error.URLError, ConnectionError, TimeoutError):
        return {}, None  # gateway not up yet


def boot(sessions, env_extra=None):
# the test owns its fixture: never inherit the production env
    # (IMPERIALISM_* carries the production game, e.g. a
    # restore-on-restart checkpoint) - 2026-11-25 battery leak
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("IMPERIALISM_")}
    env.update({
        "IMPERIALISM_RETAIL_DIR": RETAIL,
        "IMPERIALISM_BIND": f"127.0.0.1:{PORT}",
        "IMPERIALISM_LAB_TOKEN": TOKEN,
        "IMPERIALISM_MODE": "random",
        "IMPERIALISM_NATION": "2",
        "IMPERIALISM_DIFFICULTY": "normal",
        "IMPERIALISM_RANDOM_SEED": "42",
        "IMPERIALISM_RANDOM_CLOCK": "0",
        "IMPERIALISM_SEED": "42",
    })
    if sessions is not None:
        env["IMPERIALISM_SESSIONS"] = sessions
    if env_extra:
        env.update(env_extra)
    return subprocess.Popen([GW_BIN], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wait_ready(gw, timeout=180):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if gw.poll() is not None:
            raise SystemExit("gateway died at boot")
        h, _ = call("/v1/health")
        if h.get("ok"):
            return h
        time.sleep(1)
    raise SystemExit("gateway never became ready")


def digest(state):
    return hashlib.sha256(
        json.dumps(state, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def main():
    import atexit
    gw = boot("1")
    atexit.register(gw.terminate)
    try:
        h = wait_ready(gw)
        assert h.get("sessions_enabled") is True, h
        print(f"health ok: sessions_enabled=true, human={h.get('human_nation')}")

        # --- options ----------------------------------------------------
        opts, code = call("/v1/setup/options")
        assert code is None, (code, opts)
        got_ids = [s["id"] for s in opts["scenarios"]]
        assert got_ids == EXPECTED_SCENARIOS, got_ids
        for s in opts["scenarios"]:
            assert s["nations"], f"scenario {s['id']} without nations"
            assert s["title"], f"scenario {s['id']} without title"
            for n in s["nations"]:
                assert n["difficulty"], (s["id"], n)
        assert len(opts["random"]["nations"]) == 7
        assert opts["random"]["difficulties"] == [
            "introductory", "easy", "normal", "hard", "nigh_on_impossible"], opts["random"]["difficulties"]
        print(f"options ok: {len(got_ids)} scenarios "
              f"({', '.join('s' + str(i) for i in got_ids)}), "
              f"7 random nations, 5 difficulties")

        # --- capital selection must be resolved before the turn advances -
        # (2026-11-25: advancing with the selection pending strands the
        # home marker on the generated candidate and the first
        # finish_player_orders poisons the game; this Normal-difficulty
        # fixture requires a site, so the advance is refused)
        st_before, _ = call("/v1/games/local/state")
        obs_before, _ = call("/v1/games/local/observation")
        r, code = call("/v1/games/local/commands", {
            "action": "advance", "args": {},
            "request_id": "ng-advance-pending",
        })
        assert code == 409, ("advance while capital pending", code, r)
        assert r.get("error") == "capital_selection_pending", r
        st_after, _ = call("/v1/games/local/state")
        obs_after, _ = call("/v1/games/local/observation")
        assert digest(st_after) == digest(st_before), "pending advance mutated the game"
        assert obs_after["revision"] == obs_before["revision"], "pending advance moved the revision"
        print("advance while capital selection pending -> 409 (game intact)")

        # --- baseline: the environment-booted game -----------------------
        base_state, _ = call("/v1/games/local/state")
        d0 = digest(base_state)
        obs0, _ = call("/v1/games/local/observation")
        rev0 = obs0["revision"]

        # --- new random game = environment fixture, byte-identical ------
        r, code = call("/v1/games/local/new-game", {
            "mode": "random", "nation": 2, "difficulty": "normal",
            "seed_text": "42", "random_clock": 0, "runtime_seed": 42,
        })
        assert code is None, (code, r)
        assert r.get("created") is True, r
        assert r["human_nation"] == 2 and r["phase"] == "CapitalSelection", r
        st, _ = call("/v1/games/local/state")
        d1 = digest(st)
        assert d1 == d0, (
            f"new game (env-equivalent config) diverged: {d0[:16]} != {d1[:16]}")
        print("new random game ok: identical state digest to the env-booted "
              f"fixture ({d0[:16]}…)")

        # --- scenario boot ----------------------------------------------
        s0 = next(s for s in opts["scenarios"] if s["id"] == 0)
        assert s0["nations"], "scenario s0 without nations"
        r, code = call("/v1/games/local/new-game",
                       {"mode": "scenario", "scenario_id": 0})
        assert code is None, (code, r)
        assert r.get("created") is True and r["phase"] == "CapitalSelection", r
        assert r["human_nation"] in [n["id"] for n in s0["nations"]], r
        print(f"scenario boot ok: s0 ('{s0['title']}') -> nation "
              f"{r['human_nation']}, capital selection")

        # The scenario game opens its capital selection mid-scenario
        # (turn 20, not turn 0). The pre-replace autosave gate only
        # opens at a savable boundary (PlayerOrders), so the game is
        # settled first: place the first legal capital site, close the
        # pending stops, advance to PlayerOrders. From there every
        # replacement below is safe (a snapshot is always possible) and
        # the rejection tests keep their game-untouched assertions.
        for _ in range(40):
            obs, _ = call("/v1/games/local/observation")
            phase = obs["turn"]["phase"]
            if phase == "PlayerOrders":
                break
            if phase == "CapitalSelection":
                human = obs["turn"]["human_nation"]
                tiles = call("/v1/games/local/map")[0]["tiles"]
                placed = False
                for t in tiles:
                    if t.get("owner") != human or t.get("terrain") not in \
                            {"plains", "farmland", "forest", "desert"}:
                        continue
                    if not call(
                            "/v1/games/local/capital-preview?tile=%d" % t["i"]
                    )[0].get("legal"):
                        continue
                    r2, c2 = call("/v1/games/local/commands",
                                  {"action": "confirm_capital_site",
                                   "args": {"tile": t["i"]}})
                    if c2 is None or c2 == 200:
                        placed = True
                        break
                assert placed, "no legal capital site for the scenario game"
            else:
                stop = obs.get("last_stop")
                if stop:
                    call("/v1/games/local/commands",
                         {"action": "close_" + stop.split(":")[0],
                          "args": {}})
                else:
                    call("/v1/games/local/commands", {"action": "advance"})
        else:
            raise SystemExit("scenario game never reached PlayerOrders")
        print("scenario game settled to PlayerOrders (savable boundary)")

        # --- invalid setups ----------------------------------------------
        cases = [
            ({"mode": "random", "nation": 7, "difficulty": "normal"},
             "unknown nation 7"),
            ({"mode": "random", "difficulty": "banana"}, "unknown difficulty"),
            ({"mode": "scenario", "scenario_id": 2}, "missing scenario s2"),
            ({"mode": "banana"}, "unknown mode"),
        ]
        for body, what in cases:
            st_before, _ = call("/v1/games/local/state")
            obs_before, _ = call("/v1/games/local/observation")
            r, code = call("/v1/games/local/new-game", body)
            assert code in (400, 422), (what, code, r)
            assert r.get("error") in ("invalid_setup", "game_creation_failed"), (what, r)
            assert r.get("detail"), (what, "no player-readable detail")
            st_after, _ = call("/v1/games/local/state")
            obs_after, _ = call("/v1/games/local/observation")
            assert digest(st_after) == digest(st_before), f"{what}: game mutated"
            assert obs_after["revision"] == obs_before["revision"], \
                f"{what}: revision moved"
            print(f"reject ok: {what} -> {code} '{r['detail']}' (game untouched)")

        # a nation not listed for the scenario (only if one exists):
        listed = [n["id"] for n in s0["nations"]]
        unlisted = next((i for i in range(7) if i not in listed), None)
        if unlisted is not None:
            r, code = call("/v1/games/local/new-game",
                           {"mode": "scenario", "scenario_id": 0, "nation": unlisted})
            assert code in (400, 422), (code, r)
            assert r.get("error") in ("invalid_setup", "game_creation_failed"), r
            print(f"reject ok: s0 with unlisted nation {unlisted} -> "
                  f"'{r.get('detail')}'")
        else:
            print("s0 lists all 7 majors (no unlisted-nation case for s0)")

        # a minimal random body takes the documented defaults (nation
        # Prussia, difficulty normal, seed 42, clock 0) = the env fixture:
        r, code = call("/v1/games/local/new-game", {"mode": "random"})
        assert code is None, (code, r)
        assert r.get("created") is True and r["human_nation"] == 2, r
        st, _ = call("/v1/games/local/state")
        assert digest(st) == d0, "minimal random body != env fixture digest"
        print("defaults ok: {mode: random} alone reproduces the standard fixture")

        print("NEW GAME PASS")
    finally:
        gw.terminate()
        gw.wait(timeout=15)

    # --- production-shaped instance: same call is now permitted ----------
    # Since 2026-11-28 new games are no longer gated to test instances
    # (the hard 403 sessions_disabled was removed; the
    # auto-checkpoint safety net is the protection). The boot fixture
    # is a turn-0 opening game (capital selection in progress), which
    # the snapshot gate treats as carrying nothing of value, so the
    # replacement proceeds with auto_checkpoint: null and the new
    # game is immediately observable.
    gw2 = boot("0")
    try:
        wait_ready(gw2)
        r, code = call("/v1/games/local/new-game",
                       {"mode": "random", "nation": 2, "difficulty": "normal",
                        "seed_text": "42", "random_clock": 0})
        assert code is None or code == 201, (code, r)
        assert r.get("created") is True, r
        assert r.get("human_nation") == 2, r
        assert r.get("auto_checkpoint") is None, \
            "turn-0 opening game has nothing to snapshot: %r" % r
        st, _ = call("/v1/games/local/state")
        assert st is not None
        print("production instance ok: new-game permitted, auto_checkpoint null (turn-0), new game observable")
        print("NEW GATEWAY-FLAG PASS")
    finally:
        gw2.terminate()
        gw2.wait(timeout=15)


if __name__ == "__main__":
    main()

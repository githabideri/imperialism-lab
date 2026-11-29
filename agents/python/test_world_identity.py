#!/usr/bin/env python3
"""World-identity browser lane (P3 / R04 follow-up to the F12 session
identity). F12 proved the page learns and adopts the session id and that a
stale-id command is refused. This lane proves the other half of R04: after
a REPLACEMENT the page does not serve stale world state — it re-reads the
world that the new (session_id, revision) identity actually points at.

  W (old world) : a game booted and walked to PlayerOrders (turn N, a
                  capital already placed); the page is showing that world.
  a new game     : issued through the page's OWN route, carrying the
                  session id the page holds (the same call the New-game
                  form makes), with a DIFFERENT seed so the replacement
                  is a genuinely different world.
  W' (new world) : the replacement resets the revision to 0 and lands at
                   CapitalSelection. The page's poller must (a) adopt the
                   new session id and (b) re-read the world: the phase and
                   turn it displays must become the new world's, not the
                   stale old world's.
  stale command  : a command the page issues while still holding the OLD
                   id is refused 409 stale_session; the page says nothing
                   was executed and re-adopts the live id.

The assertions read the page's own state object (state.phase, state.turn,
lastSessionId) plus the gateway's observation, so a page that kept the old
world after a rotation cannot pass.

Usage: test_world_identity.py <port>
Env:   IMP_CDP_PORT (chromium debug port; default 9335)
"""
import atexit
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.error

PORT = int(sys.argv[1])
TOKEN = "wid-%d" % PORT
CDP = int(os.environ.get("IMP_CDP_PORT", "9335"))
ROOT = "/srv/imperialism-lab"
SHOTS = sys.argv[2] if len(sys.argv) > 2 else "/var/tmp/wid-shots"
os.makedirs(SHOTS, exist_ok=True)


def call(path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (PORT, path), data=data,
        headers={"authorization": "Bearer " + TOKEN,
                 "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}")


def observation():
    st, o = call("/v1/games/local/observation")
    assert st == 200, (st, o)
    return o


def cmd(action, args=None, **extra):
    body = {"action": action}
    if args is not None:
        body["args"] = args
    body.update(extra)
    return call("/v1/games/local/commands", body)


def boot():
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("IMPERIALISM_")}
    env.update({
        "IMPERIALISM_RETAIL_DIR": "/srv/imperialism/retail",
        "IMPERIALISM_BIND": "127.0.0.1:%d" % PORT,
        "IMPERIALISM_LAB_TOKEN": TOKEN,
        "IMPERIALISM_MODE": "random",
        "IMPERIALISM_NATION": "2",
        "IMPERIALISM_DIFFICULTY": "normal",
        "IMPERIALISM_RANDOM_SEED": "42",
        "IMPERIALISM_RANDOM_CLOCK": "0",
        "IMPERIALISM_SEED": "42",
        "IMPERIALISM_CHECKPOINT_DIR": tempfile.mkdtemp(prefix="imp-ckpt-wid-"),
    })
    p = subprocess.Popen(
        [ROOT + "/gateway/target/release/imperialism-lab-gateway"],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    atexit.register(p.terminate)
    for _ in range(180):
        try:
            st, _ = call("/v1/health")
        except Exception:
            st = 0
        if st == 200:
            return p
        if p.poll() is not None:
            raise SystemExit("gateway died during boot (exit %r)" % p.returncode)
        time.sleep(1)
    raise SystemExit("gateway never came up on %d" % PORT)


def place_capital():
    """Walk the opening into PlayerOrders (capital + newspaper)."""
    for _ in range(40):
        o = observation()
        if o["turn"]["phase"] == "PlayerOrders":
            return
        if o["turn"]["phase"] == "CapitalSelection":
            st, tiles = call("/v1/games/local/map")
            tile = next(t["i"] for t in tiles["tiles"]
                        if t["owner"] == 2
                        and t["terrain"] in ("plains", "farmland",
                                             "forest", "desert"))
            r, b = cmd("confirm_capital_site", {"tile": tile})
            assert r == 200, (r, b)
        else:
            stop = o.get("last_stop")
            if stop:
                r, b = cmd("close_" + stop.split(":")[0], {})
                if r not in (200, 409):
                    r, b = cmd("advance", {})
            else:
                r, b = cmd("advance", {})
            assert r in (200, 409), (r, b)
    raise SystemExit("could not reach PlayerOrders")


def main():
    import batchdcdp as C
    boot()
    place_capital()
    o0 = observation()
    S1 = o0["session_id"]
    R1 = o0["revision"]
    N = o0["turn"]["economic_turn"]
    PH0 = o0["turn"]["phase"]
    print("old world: session=%d rev=%d phase=%s econ_turn=%d"
          % (S1, R1, PH0, N))

    proc, cdp = C.launch_chromium(CDP, 1440, 900)
    try:
        cdp.set_metrics(1440, 900, mobile=False)
        cdp.navigate("http://127.0.0.1:%d/?token=%s" % (PORT, TOKEN))
        C.wait_for(cdp, "document.querySelector('#status') && "
                   "document.querySelector('#status').textContent.indexOf('ok')===0",
                   timeout=150, name="page ok")
        # the page is showing the OLD world
        C.wait_for(cdp, "state && state.phase === %r" % PH0,
                   timeout=30, name="page shows the old world's phase")
        pS1 = cdp.evaluate("lastSessionId")
        pN = cdp.evaluate("state.turn")
        assert pS1 == S1, "page session %r vs gateway %r" % (pS1, S1)
        assert pN == N, "page turn %r vs gateway %r" % (pN, N)
        print("page is showing the old world: phase=%s turn=%d session=%d"
              % (PH0, N, S1))
        cdp.screenshot(os.path.join(SHOTS, "wid-01-old-world.png"))

        # issue the replacement through the page's own route, carrying the
        # id the page holds (what the New-game form does), a different seed
        # so the replacement is a genuinely different world.
        body = json.dumps({
            "mode": "random", "nation": 2, "difficulty": "normal",
            "seed_text": "77", "random_clock": 0,
            "expected_session_id": S1})
        res = cdp.eval_await(
            "(async()=>{try{"
            "const j=await api('/v1/games/local/new-game', %s);"
            "return {ok:true, j:j};"
            "}catch(e){return {ok:false, status:e.status, j:e.j};}})()" % body)
        assert res["ok"], "new-game through the page was refused: %r" % res
        print("replacement issued through the page (session carried): %r"
              % {k: res["j"].get(k) for k in
                 ("session_id", "phase", "human_nation") if res["j"].get(k) is not None})
        o1 = observation()
        S2 = o1["session_id"]
        assert S2 == S1 + 1, "gateway did not rotate the session (%d -> %d)" % (S1, S2)
        PH1 = o1["turn"]["phase"]
        N1 = o1["turn"]["economic_turn"]
        print("gateway now: session=%d rev=%d phase=%s econ_turn=%d"
              % (S2, o1["revision"], PH1, N1))

        # R04 core: the page's poller adopts the new session AND re-reads
        # the world (phase + turn become the new world's, not the stale
        # old world's).
        C.wait_for(cdp, "lastSessionId === %d && state.phase === %r && "
                   "state.turn !== %d" % (S2, PH1, N),
                   timeout=30, name="page adopted the new session and re-read the world")
        pS2 = cdp.evaluate("lastSessionId")
        pPH = cdp.evaluate("state.phase")
        pN1 = cdp.evaluate("state.turn")
        assert pS2 == S2, "page did not adopt the new session (%r vs %r)" % (pS2, S2)
        assert pPH == PH1, "page still shows the stale phase %r (expected %r)" % (pPH, PH1)
        assert pN1 != N, "page still shows the stale turn %r" % pN1
        print("page re-read the new world: phase=%s turn=%d session=%d "
              "(was %s/%d/%d)" % (pPH, pN1, pS2, PH0, N, S1))
        cdp.screenshot(os.path.join(SHOTS, "wid-02-new-world.png"))

        # the stale case: the page still holds the old id and a human
        # issues a command through the real sendCommand path.
        cdp.evaluate("lastSessionId = %d" % S1)
        res = cdp.eval_await(
            "(async()=>{try{const j=await sendCommand('advance', {});"
            "return {sent:true, j:j};}catch(e){return {sent:false,"
            " status:e.status, j:e.j}};})()")
        assert not res["sent"], "a stale command must not be accepted"
        assert res["status"] == 409 and res["j"].get("error") == "stale_session", res
        # recovery: the page re-adopts the live id, then re-reads the
        # CURRENT world (its own poll). The "not executed" hint in the
        # status is transient and is cleared the moment that re-read lands,
        # so the durable proof is that the status settles back to "ok" at
        # the NEW world's revision (not the old one's).
        C.wait_for(cdp, "lastSessionId === %d" % S2,
                   timeout=20, name="page re-adopted the live id after the 409")
        C.wait_for(cdp,
                   "document.querySelector('#status').textContent.indexOf('ok')===0",
                   timeout=20, name="page re-read the current world (status back to ok)")
        status = cdp.evaluate("document.querySelector('#status').textContent")
        assert status.startswith("ok"), status
        import re as _re
        m = _re.search(r"rev (\d+)", status)
        if m:
            assert int(m.group(1)) == o1["revision"], \
                "page re-read revision %s, expected the new world's %s" % (
                    m.group(1), o1["revision"])
        print("stale command refused (409); the page recovered and is showing "
              "the current world: %r" % status[:60])
        cdp.screenshot(os.path.join(SHOTS, "wid-03-stale-refused.png"))
    finally:
        try:
            cdp.close()
        except Exception:
            pass
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            pass

    print("WORLD IDENTITY PASS")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""F12 session (generation) identity lane.

A revision is only meaningful inside one session: a replacement (new
game / checkpoint load) resets it to 0, so a fresh session sits at
exactly the revision a client already observed of the old one. The
session id rotates on every replacement and disambiguates the two.
This lane proves, on one booted fixture:

  S1  the observation carries (session_id, revision)
  S2  a command carrying the CURRENT (session, revision) is accepted
  S3  a command carrying a STALE revision is refused 409 stale_revision
  S4  a new game rotates the session id and resets the revision
  S5  a command carrying the OLD session id but the (now matching)
      revision is refused 409 stale_session — the case a revision
      check alone cannot see
  S6  a replacement carrying a stale expected_session_id is refused
      409 (no silent replacement of a game the client has not seen)
  S7  a replacement carrying the CURRENT session id is permitted
  S8  a command carrying no identity fields at all is still accepted
      (backwards compatibility: the checks are optional)
  S9  the browser half (F12): the page learns the session id from the
      observation; a replacement made through the page's own route
      (carrying the id it holds) rotates it and the page's poller
      adopts the new id on the next pass; a command issued while the
      page still holds the OLD id is refused 409 stale_session, the
      page explains that nothing was executed, and it re-adopts the
      live id from the answer — never re-issuing the command.

Usage: test_session_identity.py <port>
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
TOKEN = "sid-%d" % PORT
# P3 lanes: the CDP debug port is configurable (IMP_CDP_PORT) so the
# runner can reserve a per-lane chromium port.
CDP = int(os.environ.get("IMP_CDP_PORT", "9335"))
ROOT = "/srv/imperialism-lab"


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
        "IMPERIALISM_CHECKPOINT_DIR": tempfile.mkdtemp(
            prefix="imp-ckpt-sid-"),
    })
    p = subprocess.Popen(
        [ROOT + "/gateway/target/release/imperialism-lab-gateway"],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    atexit.register(p.terminate)
    for _ in range(120):
        try:
            st, _ = call("/v1/health")
        except Exception:
            st = 0  # connection refused while the map is generating
        if st == 200:
            return p
        if p.poll() is not None:
            raise SystemExit("gateway died during boot (exit %r)"
                             % p.returncode)
        time.sleep(1)
    raise SystemExit("gateway never came up on %d" % PORT)


def place_capital():
    """Walk the opening into PlayerOrders (capital + newspaper)."""
    for _ in range(30):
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


def new_game_body(**extra):
    body = {"mode": "random", "nation": 2, "difficulty": "normal",
            "seed_text": "42", "random_clock": 0}
    body.update(extra)
    return body


def main():
    boot()
    place_capital()

    # S1: the observation carries the session identity
    o = observation()
    s0 = o["session_id"]
    r0 = o["revision"]
    assert isinstance(s0, int) and isinstance(r0, int), (s0, r0)
    print("S1 observation carries session_id=%d revision=%d" % (s0, r0))

    # S2: current identity is accepted
    st, b = cmd("advance", None, expected_session_id=s0,
                expected_revision=r0)
    assert st == 200, (st, b)
    print("S2 command with current (session, revision): 200")

    # S3: stale revision refused (pre-existing behavior)
    st, b = cmd("advance", None, expected_session_id=s0,
                expected_revision=r0)
    assert st == 409 and b.get("error") == "stale_revision", (st, b)
    print("S3 stale revision: 409 stale_revision")

    # S4: a new game rotates the session and resets the revision
    st, b = call("/v1/games/local/new-game", new_game_body())
    assert st == 201, (st, b)
    o = observation()
    s1 = o["session_id"]
    assert s1 == s0 + 1, (s0, s1)
    assert o["revision"] == 0, o["revision"]
    print("S4 new game rotated session %d -> %d, revision 0" % (s0, s1))

    # S5: the case the revision check alone cannot see
    st, b = cmd("advance", None, expected_session_id=s0,
                expected_revision=0)
    assert st == 409 and b.get("error") == "stale_session", (st, b)
    print("S5 old session id at matching revision: 409 stale_session")

    # S6: a replacement proving a session it no longer has is refused
    st, b = call("/v1/games/local/new-game",
                 new_game_body(expected_session_id=s0))
    assert st == 409 and b.get("error") == "stale_session", (st, b)
    print("S6 replacement with stale expected_session_id: 409")

    # S7: a replacement proving the CURRENT session is permitted
    st, b = call("/v1/games/local/new-game",
                 new_game_body(expected_session_id=s1))
    assert st == 201, (st, b)
    o = observation()
    assert o["session_id"] == s1 + 1, (s1, o["session_id"])
    print("S7 replacement with current session: 201, now session %d"
          % o["session_id"])

    # S8: no identity fields at all — old clients keep working. The
    # game is a fresh turn-0 capital-selection game, so advance is
    # refused by the phase gate; what must NOT appear is a
    # stale_session error (no identity was offered to check).
    st, b = cmd("advance", None)
    assert st in (200, 409), (st, b)
    if st == 409:
        assert b.get("error") != "stale_session", b
    print("S8 identity-less command passes the identity gates (%d)" % st)

    s9_browser()
    print("SESSION IDENTITY PASS")


def s9_browser():
    """S9: the page-side session identity, in a real browser."""
    import batchdcdp as C
    proc, cdp = C.launch_chromium(CDP, 1440, 900)
    try:
        cdp.navigate("http://127.0.0.1:%d/?token=%s" % (PORT, TOKEN))
        C.wait_for(cdp, "typeof lastSessionId !== 'undefined' && "
                       "lastSessionId !== null",
                   timeout=60, name="page learned the session id")
        ps0 = cdp.evaluate("lastSessionId")
        s_api = observation()["session_id"]
        assert ps0 == s_api, ("page %r vs api %r" % (ps0, s_api))
        print("S9 page holds session %d (matches the gateway)" % ps0)

        # a replacement through the page's own route, carrying the id
        # the page holds (what the checkpoint/new-game buttons do)
        body = json.dumps(new_game_body(expected_session_id=ps0))
        res = cdp.eval_await(
            "(async()=>{try{"
            "const j=await api('/v1/games/local/new-game', %s);"
            "return {ok:true, j:j};"
            "}catch(e){return {ok:false, status:e.status, j:e.j};}})()"
            % body)
        assert res["ok"], ("page new-game refused", res)
        # the page's 3s poller must adopt the new session (a session
        # change forces a refresh even if the revision matches)
        C.wait_for(cdp, "lastSessionId === %d" % (ps0 + 1),
                   timeout=15, name="page adopted the new session")
        print("S9 page adopted session %d after the replacement" % (ps0 + 1))

        # now the stale case: the page still holds the old id (it had
        # not polled yet) and a human issues a command through the
        # real sendCommand path
        cdp.evaluate("lastSessionId = %d" % ps0)
        res = cdp.eval_await(
            "(async()=>{try{const j=await sendCommand('advance', {});"
            "return {sent:true, j:j};}catch(e){return {sent:false,"
            " status:e.status, j:e.j}};})()")
        assert not res["sent"], "a stale command must not be accepted"
        assert res["status"] == 409 and res["j"].get("error") == "stale_session", res
        # recovery: the page adopted the live id from the answer and
        # told the human nothing was executed
        assert cdp.evaluate("lastSessionId") == ps0 + 1, "recovery did not re-adopt"
        status = cdp.evaluate("document.querySelector('#status').textContent")
        assert "not executed" in status, status
        print("S9 stale command 409'd, page explained and re-adopted (%r)"
              % status[:60])
    finally:
        cdp.close()
        try:
            proc.terminate()
            proc.wait(timeout=10)
        except Exception:
            pass


if __name__ == "__main__":
    main()

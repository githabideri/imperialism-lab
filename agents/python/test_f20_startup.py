#!/usr/bin/env python3
"""F20 startup-hardening lane.

T1 an empty IMPERIALISM_LAB_TOKEN must refuse to start (before F20 an
    empty token booted and `authorize` self-matched the absent header).
T2 a non-loopback IMPERIALISM_BIND must refuse to start (the security
    model is loopback + Tailscale Serve; nothing else fronts this).
T3 a valid fixture boots; /v1/health carries no live game state
    (turn/phase/revision/human_nation/scenario_map are gone; the config
    identity the browser badge reads stays), and the live state is still
    available behind the bearer gate.
T4 the served app.js escapes the player-chosen town name in the
    city-economy infrastructure list (the one raw user-name surface).

Ports: 8596 (valid fixture), 8597 (refused boots; the process must die
and never open a listener).
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import p4common as P


def check(label, cond, info=""):
    print(("  ok  " if cond else "  FAIL") + " " + label
          + ("" if cond else "  -- " + str(info)[:400]))
    if not cond:
        raise SystemExit(1)


def boot_refused(port, token, bind, timeout=60):
    """Boot the gateway with the given env; expect refusal: nonzero exit,
    a panic in stderr, and never a live listener on the port."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("IMPERIALISM_")}
    env.update({
        "IMPERIALISM_RETAIL_DIR": P.RETAIL,
        "IMPERIALISM_BIND": bind,
        "IMPERIALISM_LAB_TOKEN": token,
        "IMPERIALISM_MODE": "random",
        "IMPERIALISM_NATION": "2",
        "IMPERIALISM_DIFFICULTY": "normal",
        "IMPERIALISM_SEED": "42",
        "IMPERIALISM_RANDOM_SEED": "42",
        "IMPERIALISM_RANDOM_CLOCK": "0",
        "IMPERIALISM_CHECKPOINT_DIR": os.environ.get(
            "IMPERIALISM_CHECKPOINT_DIR", "/var/tmp/imp-ckpt-f20"),
    })
    errlog = "/tmp/f20gw-%s-%d-stderr.log" % (port, os.getpid())
    errf = open(errlog, "wb")
    p = subprocess.Popen([P.GW_BIN], env=env,
                         stdout=subprocess.DEVNULL, stderr=errf)
    opened = False
    deadline = time.time() + timeout
    while time.time() < deadline:
        if P.call(port, "/v1/health").get("ok"):
            opened = True
            break
        if p.poll() is not None:
            break
        time.sleep(0.5)
    if opened and p.poll() is None:
        p.kill()
    rc = p.wait()
    errf.close()
    return rc, open(errlog).read(), opened


def main():
    main_port = int(sys.argv[1])
    fail_port = int(sys.argv[2])

    print("T1 empty token: must refuse to start")
    rc, err, opened = boot_refused(fail_port, "", "127.0.0.1:%d" % fail_port)
    check("T1 empty token refused (exit %d)" % rc, rc != 0, rc)
    check("T1 stderr names the token requirement",
          "IMPERIALISM_LAB_TOKEN" in err and "non-empty" in err, err[-300:])
    check("T1 no listener ever opened", not opened)

    print("T2 non-loopback bind: must refuse to start")
    rc, err, opened = boot_refused(
        fail_port, "f20-valid-token", "0.0.0.0:%d" % fail_port)
    check("T2 non-loopback bind refused (exit %d)" % rc, rc != 0, rc)
    check("T2 stderr names the loopback requirement",
          "IMPERIALISM_BIND" in err and "loopback" in err, err[-300:])
    check("T2 no listener ever opened", not opened)

    print("T3 valid fixture: minimal /health, live state behind the gate")
    g = P.Game(main_port)
    try:
        h = P.call(main_port, "/v1/health")
        check("T3 /health ok", h.get("ok") is True, h)
        keys = set(h.keys())
        live = keys & {"turn", "economic_turn", "phase", "phase_code",
                       "revision", "human_nation", "scenario_map"}
        check("T3 /health carries no live game state",
              not live, sorted(live))
        check("T3 /health keeps the config identity (upstream_commit, "
              "sessions_enabled, checkpoint_dir)",
              {"upstream_commit", "sessions_enabled", "checkpoint_dir"}
              <= keys, sorted(keys))
        obs = P.call(main_port, "/v1/games/local/observation", token=g.token)
        check("T3 live state still served behind the bearer gate",
              obs.get("turn") is not None
              and obs["turn"].get("phase_code") is not None, obs)
        obs401 = P.call(main_port, "/v1/games/local/observation")
        check("T3 live state refused without the token (401)",
              obs401.get("http_status") == 401, obs401)

        print("T4 served app.js escapes the town name in the infra list")
        req = urllib.request.Request(
            "http://127.0.0.1:%d/app.js" % main_port)
        text = urllib.request.urlopen(req, timeout=30).read().decode()
        check("T4 the served infra line uses esc(town)",
              '" (" + esc(town) + ")"' in text)
        check("T4 no raw town interpolation remains in the infra line",
              '" (" + town + ")"' not in text)
    finally:
        g.kill()

    print("F20 STARTUP PASS (ports %d, %d)" % (main_port, fail_port))


if __name__ == "__main__":
    main()

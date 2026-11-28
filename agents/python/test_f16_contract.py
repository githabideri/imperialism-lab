#!/usr/bin/env python3
"""F16 contract lane: the typed command surface, exactly as documented
in docs/AGENT_API.md (section 4 and 8) and the idempotent-replay
semantics.

A. typed args — unknown key, non-bool, out-of-range numbers (no wrap),
   unknown action, unknown top-level key.
B. idempotent replay — the same id + payload returns the ORIGINAL
   outcome (body and revision), marked replayed; same id + different
   payload is a 409; the original stays retrievable after later
   commands move the revision on.
C. positive controls — correctly-typed args parse (any failure is the
   gate's or the core's, never the typed contract's).
D. the accepted envelope's exact key set.

Port: 8595 (batch C range 8592-8596).
"""
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import p4common as P


def check(label, cond, info=""):
    print(("  ok  " if cond else "  FAIL") + " " + label
          + ("" if cond else "  -- " + str(info)[:400]))
    if not cond:
        raise SystemExit(1)


def main():
    port = int(sys.argv[1])
    g = P.Game(port)
    try:
        g.place_capital()

        print("A. typed arguments")
        r = g._cmd("close_newspaper", {"music": False, "bogus": 1})
        check("A1 unknown arg key is a 422 naming the key",
              r.get("http_status") == 422
              and r.get("error") == "invalid_command"
              and "bogus" in str(r.get("detail", "")), r)
        r = g._cmd("close_newspaper", {"music": "true"})
        check("A2 string-bool for a bool arg is a 422 (not a default)",
              r.get("http_status") == 422
              and r.get("error") == "invalid_command", r)
        r = g._cmd("move_army", {"from": 1, "to": 2, "hostile": "true"})
        check("A3 string-bool hostile is a 422",
              r.get("http_status") == 422
              and r.get("error") == "invalid_command", r)
        r = g._cmd("set_trade_order",
                   {"commodity": "cotton", "order": "sell",
                    "quantity": 70000})
        check("A4 out-of-i16 quantity is a 422 (no wrap)",
              r.get("http_status") == 422
              and r.get("error") == "invalid_command", r)
        r = g._cmd("set_trade_order",
                   {"commodity": "cotton", "order": "sell",
                    "quantity": 0})
        check("A5 zero quantity is a 422 (no silent clamp)",
              r.get("http_status") == 422
              and r.get("error") == "invalid_command", r)
        r = g._cmd("diplomacy_order", {"target": 256, "kind": "boycott"})
        check("A6 nation id 256 is a 422 (no u8 wrap to 0)",
              r.get("http_status") == 422
              and r.get("error") == "invalid_command", r)
        r = g._cmd("diplomacy_order", {"target": "x", "kind": "boycott"})
        check("A7 non-numeric target is a 422",
              r.get("http_status") == 422
              and r.get("error") == "invalid_command", r)
        r = g._cmd("diplomacy_order",
                   {"target": 0, "kind": "grant",
                    "grant_amount": "1000"})
        check("A8 string grant_amount is a 422 (no cast)",
              r.get("http_status") == 422
              and r.get("error") == "invalid_command", r)
        body9 = json.dumps({"action": "advance", "args": {},
                            "request_id": "f16-a9", "bogus": 1}).encode()
        req = urllib.request.Request(
            "http://127.0.0.1:%d/v1/games/local/commands" % port,
            data=body9, method="POST",
            headers={"content-type": "application/json",
                     "authorization": "Bearer " + g.token})
        try:
            code, text = 200, urllib.request.urlopen(req, timeout=30).read().decode()
        except urllib.error.HTTPError as e:
            code, text = e.code, e.read().decode()
        check("A9 unknown top-level key is refused (closed envelope; "
              "the framework's 422 names the field)",
              code == 422 and "bogus" in text,
              {"code": code, "text": text[:200]})
        req = urllib.request.Request(
            "http://127.0.0.1:%d/v1/games/local/commands" % port,
            data=b"not json", method="POST",
            headers={"content-type": "application/json",
                     "authorization": "Bearer " + g.token})
        try:
            urllib.request.urlopen(req, timeout=30)
            code = 200
        except urllib.error.HTTPError as e:
            code = e.code
        check("A9b invalid JSON is a 400", code == 400, code)
        r = g._cmd("close_decade_cinematic", {})
        check("A10 close_decade_cinematic is not an action (422 "
              "unknown action; the opening action closes the decade "
              "cinematic too)",
              r.get("http_status") == 422
              and r.get("error") == "invalid_command"
              and "close_decade_cinematic" in str(r.get("detail", "")), r)
        r = g._cmd("advance", {"x": 1})
        check("A11 a no-arg action with args is a 422",
              r.get("http_status") == 422
              and r.get("error") == "invalid_command", r)

        print("B. idempotent replay")
        rid = "f16-replay-001"
        r1 = P.call(port, "/v1/games/local/commands",
                    {"action": "advance", "args": {},
                     "request_id": rid},
                    token=g.token)
        check("B1 first run accepted", r1.get("status") == "accepted", r1)
        check("B1 first run has no replayed marker",
              "replayed" not in r1, r1)
        rev1, body1 = r1.get("revision"), r1.get("body")
        r1b = P.call(port, "/v1/games/local/commands",
                     {"action": "advance", "args": {},
                      "request_id": rid},
                     token=g.token)
        check("B2 same id + payload returns the original outcome "
              "(same revision and body, replayed marker)",
              r1b.get("status") == "accepted"
              and r1b.get("replayed") is True
              and r1b.get("revision") == rev1
              and r1b.get("body") == body1, r1b)
        # move the revision on, then replay again
        g._cmd("advance")
        rev_now = P.call(port, "/v1/games/local/events",
                         token=g.token).get("revision")
        check("B3 the session moved on (revision advanced)",
              isinstance(rev_now, int) and rev_now > rev1,
              (rev_now, rev1))
        r2 = P.call(port, "/v1/games/local/commands",
                    {"action": "advance", "args": {},
                     "request_id": rid},
                    token=g.token)
        check("B4 replay after later commands still returns the "
              "original revision (not the current one)",
              r2.get("replayed") is True
              and r2.get("revision") == rev1
              and r2.get("body") == body1,
              {"replayed_rev": r2.get("revision"), "orig": rev1,
               "now": rev_now})
        r3 = P.call(port, "/v1/games/local/commands",
                    {"action": "advance", "args": {},
                     "request_id": rid,
                     "expected_revision": rev1},
                    token=g.token)
        check("B5 same id + different payload is a 409",
              r3.get("http_status") == 409
              and r3.get("error") == "request_id_reused_with_different_payload",
              r3)

        print("C. positive controls (typed args parse)")
        r = g._cmd("set_trade_order",
                   {"commodity": "cotton", "order": "sell",
                    "quantity": 5})
        check("C1 integer quantity + string commodity parse (any "
              "failure is the gate's or the core's, not the typed "
              "contract's)",
              r.get("error") != "invalid_command", r)
        r = g._cmd("diplomacy_order",
                   {"target": 0, "kind": "declare_war",
                    "grant_amount": 1000, "recurring": True,
                    "policy_score": 95, "confirm": False})
        check("C2 all-typed diplomacy args parse",
              r.get("error") != "invalid_command", r)
        r = g._cmd("move_army", {"from": 0, "to": 1, "hostile": False})
        check("C3 real-bool hostile parses",
              r.get("error") != "invalid_command", r)

        print("D. envelope shape")
        r = g._cmd("advance")
        check("D1 accepted envelope carries exactly the documented "
              "keys",
              r.get("status") == "accepted"
              and set(r.keys()) == {"status", "revision",
                                    "previous_revision", "request_id",
                                    "body"}
              and set(r["body"].keys()) == {"stop_after"}, r)
    finally:
        g.kill()

    print("F16 CONTRACT PASS (port %d)" % port)


if __name__ == "__main__":
    main()

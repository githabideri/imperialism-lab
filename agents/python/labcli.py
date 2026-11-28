#!/usr/bin/env python3
"""labcli — minimal stdlib client for the imperialism-lab gateway.

Usage:
  labcli.py health
  labcli.py observe
  labcli.py map [--compact]
  labcli.py events
  labcli.py command <action> [--arg k=v ...] [--expect-rev N]
  labcli.py play-turns N        # advance the game through N player turns

Env: IMPERIALISM_LAB_BASE (default http://127.0.0.1:8587),
     IMPERIALISM_LAB_TOKEN (required for state routes).
"""
import json, os, sys, uuid, urllib.request

BASE = os.environ.get("IMPERIALISM_LAB_BASE", "http://127.0.0.1:8587")
TOKEN = os.environ.get("IMPERIALISM_LAB_TOKEN", "")

WALKABLE = ("Diplomacy", "Trade", "SeasonAdvance", "Civilians", "Military",
            "PreMap", "HomePlacement", "GreatPowerPressure", "CombatMoves",
            "MilitaryCleanup", "ReturnToMap", "CityAndTransport")


def call(path, body=None, method=None):
    m = method or ("POST" if body is not None else "GET")
    req = urllib.request.Request(BASE + path, method=m)
    req.add_header("content-type", "application/json")
    if TOKEN:
        req.add_header("authorization", "Bearer " + TOKEN)
    data = json.dumps(body).encode() if isinstance(body, (dict, list)) else body
    # F16: every request has a timeout (the old bare urlopen could hang
    # forever on a wedged gateway) and every refusal exits non-zero:
    # 4xx/5xx protocol answers come back as JSON dicts with an
    # http_status field (400/409/422 are the documented contract
    # answers); anything else (500, 401...) is an error to the caller.
    try:
        with urllib.request.urlopen(req, data, timeout=300) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        text = e.read().decode()
        if e.code in (400, 409, 422):
            # protocol answers, not crashes
            try:
                out = json.loads(text)
                out.setdefault("http_status", e.code)
                return out
            except ValueError:
                return {"status": "rejected", "http_status": e.code, "error": text}
        print(f"HTTP {e.code} from {path}: {text}", file=sys.stderr)
        raise SystemExit(1)


def observe():
    return call("/v1/games/local/observation")


def stop_after(resp):
    body = resp.get("body")
    return body.get("stop_after") if isinstance(body, dict) else None


def next_action(obs, town_counter):
    """Legal-action-driven decision: names the pending town first (the turn
    driver checks it before anything else), then picks the phase's typed
    action. Returns (action_body_or_None, new_counter)."""
    pd = obs.get("pending_decision")
    if isinstance(pd, dict) and pd.get("kind") == "town_naming":
        town_counter += 1
        return ({"action": "name_pending_town",
                 "args": {"name": f"Labetown{town_counter}"}}, town_counter)
    acts = {a["action"] for a in obs.get("legal_actions", [])}
    for preferred in ("confirm_capital_site", "skip_capital_selection",
                      "auto_resolve_land_battle", "auto_resolve_naval_battle",
                      "finish_player_orders", "close_newspaper",
                      "acknowledge_technology_report", "close_turn_deal_book",
                      "answer_trade_offer", "advance"):
        if preferred in acts:
            args = {}
            if preferred == "confirm_capital_site":
                me = obs["turn"]["active_nation"]
                tiles = call("/v1/games/local/map")["tiles"]
                args = {"tile": next(t["i"] for t in tiles if t["owner"] == me)}
            elif preferred == "close_newspaper":
                args = {"music": False}
            elif preferred == "answer_trade_offer":
                args = {"quantity": 0, "stop_buying": True}
            return ({"action": preferred, "args": args}, town_counter)
    return (None, town_counter)


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        sys.exit(2)
    cmd, rest = args[0], args[1:]
    if cmd == "health":
        print(json.dumps(call("/v1/health"), indent=2))
    elif cmd == "observe":
        print(json.dumps(observe(), indent=2))
    elif cmd == "map":
        m = call("/v1/games/local/map")
        if "--compact" in rest:
            from collections import Counter
            print(json.dumps({"width": m["width"], "height": m["height"],
                              "owner_counts": dict(Counter(t["owner"] for t in m["tiles"]))}))
        else:
            print(json.dumps(m))
    elif cmd == "checkpoint":
        r = call("/v1/games/local/checkpoint", method="POST")
        print(json.dumps(r, indent=2))
    elif cmd == "events":
        print(json.dumps(call("/v1/games/local/events"), indent=2))
    elif cmd == "command":
        if not rest:
            print("usage: command <action> [--arg k=v ...] [--expect-rev N] [--request-id ID]")
            sys.exit(2)
        action = rest[0]
        kv = {}
        rid = None
        i = 1
        while i < len(rest):
            if rest[i] == "--arg":
                k, v = rest[i + 1].split("=", 1)
                # F16: typed values. The gateway parses JSON types
                # strictly (a string "true" for a bool arg is a 422),
                # so the CLI must send the real type: true/false are
                # booleans, digit strings are integers, the rest are
                # strings.
                if v.lower() in ("true", "false"):
                    kv[k] = (v.lower() == "true")
                elif v.lstrip("-").isdigit():
                    kv[k] = int(v)
                else:
                    kv[k] = v
                i += 2
            elif rest[i] == "--expect-rev":
                kv["__rev__"] = int(rest[i + 1])
                i += 2
            elif rest[i] == "--request-id":
                # F16: an explicit id makes the call idempotently
                # replayable (same id + same payload returns the
                # original outcome).
                rid = rest[i + 1]
                i += 2
            else:
                i += 1
        body = {"action": action, "args": kv,
                "request_id": rid or str(uuid.uuid4())}
        if "__rev__" in kv:
            body["expected_revision"] = kv.pop("__rev__")
        r = call("/v1/games/local/commands", body)
        print(json.dumps(r, indent=2))
        # F16: a refusal is a non-zero exit, so scripts can branch.
        if r.get("error") or (r.get("http_status") or 200) >= 400:
            sys.exit(1)
    elif cmd == "civilians":
        c = call("/v1/games/local/civilians")
        print(json.dumps(c, indent=2))
    elif cmd == "civilian-action":
        if len(rest) < 2:
            print("usage: civilian-action <unit> <tile>")
            sys.exit(2)
        a = call(f"/v1/games/local/civilians/{rest[0]}/action/{rest[1]}")
        print(json.dumps(a, indent=2))
    elif cmd == "move-civilian":
        if len(rest) < 2:
            print("usage: move-civilian <unit> <tile>")
            sys.exit(2)
        r = call("/v1/games/local/commands",
                 {"action": "move_civilian",
                  "args": {"unit": int(rest[0]), "tile": int(rest[1])},
                  "request_id": str(uuid.uuid4())})
        print(json.dumps(r, indent=2))
        if r.get("error") or (r.get("http_status") or 200) >= 400:
            sys.exit(1)
    elif cmd == "city-orders":
        c = call("/v1/games/local/city-orders")
        for o in c["orders"]:
            flag = f" (max {o['limit']}, {o['constraint']})" if o["limit"] == 0 else f" / {o['limit']}"
            print(f"{o['order']}: {o['quantity']}{flag}")
    elif cmd == "set-city-order":
        if len(rest) < 2:
            print("usage: set-city-order <order> <quantity>")
            sys.exit(2)
        r = call("/v1/games/local/commands",
                 {"action": "set_city_order",
                  "args": {"order": rest[0], "quantity": int(rest[1])},
                  "request_id": str(uuid.uuid4())})
        print(json.dumps(r, indent=2))
        if r.get("error") or (r.get("http_status") or 200) >= 400:
            sys.exit(1)
    elif cmd == "roster":
        print(json.dumps(call("/v1/games/local/roster"), indent=2))
    elif cmd == "play-turns":
        n = int(rest[0]) if rest else 1
        town_counter = 0
        for turn in range(n):
            # 1) answer pending stops until we sit on PlayerOrders (or park)
            guard = 0
            while guard < 60:
                guard += 1
                obs = observe()
                phase = obs["turn"]["phase"]
                if phase == "PlayerOrders":
                    break
                act, town_counter = next_action(obs, town_counter)
                if act is None:
                    print(f"[turn {turn}] stuck in phase {phase} with no legal action")
                    return
                act["request_id"] = str(uuid.uuid4())
                r = call("/v1/games/local/commands", act)
                if r.get("status") != "accepted":
                    print(f"[turn {turn}] {act['action']} rejected: {r}")
                    return
                print(f"[turn {turn}] {phase} -> {act['action']} "
                      f"-> stop_after={stop_after(r)} (rev {r.get('revision')})")
                p2 = observe()["turn"]["phase"]
                if (p2 not in WALKABLE and p2 != "PlayerOrders"
                        and not isinstance(observe().get("pending_decision"), dict)):
                    print(f"    parked at {p2}; awaiting a decision")
                    return
            # 2) finish the player turn
            obs = observe()
            if obs["turn"]["phase"] != "PlayerOrders":
                print(f"[turn {turn}] not on PlayerOrders (phase {obs['turn']['phase']}); stopping")
                return
            r = call("/v1/games/local/commands",
                    {"action": "finish_player_orders", "args": {"turn_alerts": False},
                     "request_id": str(uuid.uuid4())})
            stop = stop_after(r)
            et = observe()["turn"]["economic_turn"]
            print(f"[turn {turn}] finish_player_orders -> stop_after={stop} "
                  f"(rev {r.get('revision')}, economic_turn={et})")
    else:
        print(f"unknown command {cmd}")
        sys.exit(2)


if __name__ == "__main__":
    main()

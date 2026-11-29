#!/usr/bin/env python3
"""P2 boundary lane: the phase-2 repairs, exercised end to end over HTTP.

One file, four modes (the runner assigns one lane port per mode):

  A  replacement atomicity — the (session_id, revision) capture-and-check
     happens under the mutation lock: a stale expected_session_id is a
     409 with the game untouched; N concurrent replacements yield
     exactly one commit; boot-unique session identity across processes.

  B  checkpoint v2 exactness — the single validating decoder accepts a
     clean v2 round-trip byte-for-byte and refuses (422/409) every
     corrupted variant: missing metadata, duplicate / missing /
     out-of-domain interior_planning entries, non-i32 region marker,
     wrong phase tag, wrong version; and a boot from a corrupt file is
     a startup failure (same code path).

  C  numeric narrowing — every oversized numeric id in the request
     surface (nation, random_clock, zone, province, target id) is a
     422 at the boundary with the state untouched (the pre-phase-2
     `as u8` / `as u16` / `as u32` casts wrapped silently).

  E  naval-order validation — the original's order/target pairing rules
     (patrol at own port, sail on a speed-hop-reachable zone, blockade
     on a hostile port with an ESTABLISHED war — a war declared in the
     current turn is not yet established — marines landing only on an
     established-war province in the LightUp reach set; repair/evade
     take no target), each refusal leaving the state untouched.

Usage: test_p2_boundaries.py <port> <mode>
"""
import json
import os
import subprocess
import sys
import threading

import p5common as P
from p5common import LabGame, call

MERCHANT_TYPES = {"no_ship", "trader", "indiaman", "freighter"}

PASS = []
FAIL = []


def ok(label, detail=""):
    PASS.append(label)
    print("PASS %s %s" % (label, detail))


def bad(label, detail):
    FAIL.append(label)
    print("FAIL %s %s" % (label, detail))


def check(label, cond, detail=""):
    if cond:
        ok(label, detail)
    else:
        bad(label, detail)


def new_game_body(**kw):
    body = {
        "mode": "random",
        "nation": 2,
        "seed_text": "42",
        "random_clock": 0,
        "difficulty": "normal",
    }
    body.update(kw)
    return body


def post(port, token, path, body):
    return call(port, path, body=body, method="POST", token=token)


def cmd(g, action, args):
    return call(g.port, "/v1/games/local/commands",
                {"action": action, "args": args},
                method="POST", token=g.token)


def digest_rev(g):
    return (g.state_digest(), g.observation().get("revision"))


def get_state(g):
    return call(g.port, "/v1/games/local/state", token=g.token)


def get(path, g, extra=None):
    p = path
    if extra:
        from urllib.parse import urlencode
        p = "%s?%s" % (path, urlencode(extra))
    return call(g.port, p, token=g.token)


def loose_warship_zones(gw):
    out = {}
    for s in gw.navy().get("ships", []):
        if s.get("type") in MERCHANT_TYPES or s.get("force") is not None:
            continue
        out.setdefault(s.get("zone"), []).append(s)
    return out


def form_a_force(g):
    """p4_navy's fixture path: organize one zone's loose warships."""
    zones = loose_warship_zones(g)
    if not zones:
        return None, None
    zone = next(iter(zones))
    r = cmd(g, "form_navy_force", {"zone": zone})
    if r.get("status") != "accepted":
        print("  (form_navy_force rejected: %r)" % (r,), file=sys.stderr)
        return zone, None
    forces = [f for f in g.navy().get("forces", [])
              if f.get("zone") == zone]
    if not forces:
        return zone, None
    return zone, forces[0].get("force")


# ---------------------------------------------------------------- A
def mode_A(port):
    g = LabGame(port, nation=2, seed=42, clock=0)
    try:
        g.drain_to_player_orders()
        before = digest_rev(g)

        # A1: a stale expected_session_id is a 409, game untouched.
        r = post(port, g.token, "/v1/games/local/new-game",
                 new_game_body(expected_session_id=999999999))
        check("A1-stale-409", r.get("http_status") == 409,
              "status %r body %r" % (r.get("http_status"), r))
        check("A1-unchanged", digest_rev(g) == before)
        sid0 = r.get("session_id")
        check("A1-actual-session-reported",
              isinstance(sid0, int) and sid0 != 999999999,
              "session_id %r" % (sid0,))

        # A2: 8 concurrent replacements -> exactly one commit.
        results = []
        barrier = threading.Barrier(8)

        def worker():
            barrier.wait()
            results.append(
                post(port, g.token, "/v1/games/local/new-game",
                     new_game_body()))

        ts = [threading.Thread(target=worker) for _ in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        oks = [x for x in results if x.get("http_status", 200) == 200]
        confs = [x for x in results if x.get("http_status") == 409]
        check("A2-concurrent-replace-exactly-one",
              len(oks) == 1 and len(confs) == 7,
              "%d committed, %d conflicts (want 1/7)" % (len(oks), len(confs)))
        sid_a2 = oks[0].get("session_id") if oks else None
        check("A2-session-rotated",
              isinstance(sid_a2, int) and isinstance(sid0, int)
              and sid_a2 != sid0,
              "old %r new %r" % (sid0, sid_a2))

        # A3: concurrent load + new-game -> exactly one commit total.
        # (The committed game is a fresh one at capital selection;
        # drain it back to a savable player-orders boundary first.)
        g.drain_to_player_orders()
        save = post(port, g.token, "/v1/games/local/checkpoint", {})
        name = os.path.basename(save.get("path", ""))
        check("A3-save", "path" in save, "save -> %r" % (save,))
        # All eight requests PIN THE SAME generation (the id observed
        # now): whichever commits first rotates the session, and every
        # other request must 409 on the generation check — at capture
        # time (it pinned a generation that no longer exists) or at
        # commit time (the session moved while it prepared). Exactly
        # one may commit.
        probe = post(port, g.token, "/v1/games/local/new-game",
                     new_game_body(expected_session_id=0))
        check("A3-probe-409", probe.get("http_status") == 409)
        sid_pin = probe.get("session_id")
        results = []
        barrier = threading.Barrier(8)

        def worker2(i):
            barrier.wait()
            if i < 4:
                results.append(
                    post(port, g.token, "/v1/games/local/checkpoints/load",
                         {"name": name,
                          "expected_session_id": sid_pin}))
            else:
                results.append(
                    post(port, g.token, "/v1/games/local/new-game",
                         new_game_body(expected_session_id=sid_pin)))

        ts = [threading.Thread(target=worker2, args=(i,)) for i in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        oks = [x for x in results if x.get("http_status", 200) == 200]
        check("A3-mixed-pinned-exactly-one",
              len(oks) == 1,
              "%d committed (want 1): %r"
              % (len(oks),
                 [(x.get("loaded", x.get("error", "?")))
                  for x in results]))

        # A4: a matching expected_session_id commits; the same id one
        # generation later is stale again.
        sid_now = oks[0].get("session_id") if oks else None
        r = post(port, g.token, "/v1/games/local/new-game",
                 new_game_body(expected_session_id=sid_now))
        check("A4-match-commits", r.get("http_status", 200) == 200,
              "status %r body %r" % (r.get("http_status"), r))
        sid_new = r.get("session_id")
        r2 = post(port, g.token, "/v1/games/local/new-game",
                  new_game_body(expected_session_id=sid_now))
        check("A4-now-stale-409", r2.get("http_status") == 409,
              "reusing a one-generation-old session id -> %r"
              % (r2.get("http_status"),))

        # A5: boot-unique session identity — two independent processes
        # booted from the same fixture carry different session ids.
        g.kill()
        g2 = LabGame(port, nation=2, seed=42, clock=0)
        try:
            r = post(port, g2.token, "/v1/games/local/new-game",
                     new_game_body())
            sid_boot2 = r.get("session_id")
            check("A5-boot-unique-session",
                  isinstance(sid_boot2, int) and isinstance(sid_new, int)
                  and sid_boot2 != sid_new,
                  "process1 %r process2 %r" % (sid_new, sid_boot2))
        finally:
            g2.kill()
    finally:
        g.kill()


# ---------------------------------------------------------------- B
def load_doc(g, name):
    return call(g.port, "/v1/games/local/checkpoints/load",
                body={"name": name}, method="POST", token=g.token)


def mode_B(port):
    g = LabGame(port, nation=2, seed=42, clock=0)
    try:
        g.place_capital()
        g.advance_one_turn()
        before = digest_rev(g)

        # B0: a clean v2 save carries the continuation metadata and
        # the build provenance.
        save = post(port, g.token, "/v1/games/local/checkpoint", {})
        path = save.get("path")
        check("B0-save", bool(path), "save -> %r" % (save,))
        doc = json.load(open(path))
        check("B0-v2", doc.get("version") == 2 and doc.get("phase") == 5,
              "version %r phase %r" % (doc.get("version"), doc.get("phase")))
        check("B0-metadata",
              "region_marker_id" in doc
              and doc.get("interior_planning") is not None,
              "region_marker_id %r interior entries %s"
              % (doc.get("region_marker_id"),
                 len(doc.get("interior_planning") or [])))
        prov = doc.get("provenance") or {}
        prov_tree = (prov.get("tree")
                     or (prov.get("build") or {}).get("tree") or "")
        check("B0-provenance", bool(prov_tree),
              "provenance %r" % (prov,))

        # B1: the clean round-trip restores the EXACT state.
        r = load_doc(g, os.path.basename(path))
        check("B1-load-clean", r.get("http_status", 200) == 200,
              "load -> %r" % (r,))
        check("B1-roundtrip-exact", g.state_digest() == before[0],
              "digest before-save %s vs after-load %s"
              % (before[0], g.state_digest()))

        # Fresh clean base for the mutation suite.
        save2 = post(port, g.token, "/v1/games/local/checkpoint", {})
        base = json.load(open(save2["path"]))

        def case(label, mutate, want_status):
            d = json.loads(json.dumps(base))
            mutate(d)
            fname = "p2-%s.json" % label.lower()
            with open(os.path.join(g.ckdir, fname), "w") as f:
                json.dump(d, f)
            pre = digest_rev(g)
            r = load_doc(g, fname)
            # p4common.call only attaches http_status on error responses;
            # a clean 200 has no key.
            st = r.get("http_status", 200)
            check("B-%s-want-%d" % (label, want_status), st == want_status,
                  "%s: status %r body %r" % (label, st, r))
            if want_status != 200:
                check("B-%s-unchanged" % label, digest_rev(g) == pre,
                      "state/revision before %r after %r" % (pre, digest_rev(g)))

        def strip_meta(d):
            d.pop("region_marker_id", None)
            d["interior_planning"] = None

        def dup_interior(d):
            ip = d["interior_planning"]
            if isinstance(ip, list) and ip:
                ip.append(json.loads(json.dumps(ip[0])))

        def empty_interior(d):
            d["interior_planning"] = []

        def drop_one_interior(d):
            ip = d["interior_planning"]
            if isinstance(ip, list) and len(ip) > 1:
                d["interior_planning"] = ip[1:]

        def oob_interior(d):
            # 300 fits i32 but not the u8 nation domain.
            d["interior_planning"] = [[300, 0, None]]

        def nonmajor_interior(d):
            # 7 fits u8 but is a minor, not a major nation.
            d["interior_planning"] = [[7, 0, None]]

        def bad_region(d):
            d["region_marker_id"] = 2 ** 40

        def wrong_phase(d):
            d["phase"] = 4

        def v3(d):
            d["version"] = 3

        def v1(d):
            d["version"] = 1
            d.pop("region_marker_id", None)
            d["interior_planning"] = None

        case("B2-dup-interior", dup_interior, 422)
        case("B3-empty-interior", empty_interior, 422)
        case("B4-missing-interior", drop_one_interior, 422)
        case("B5-oob-interior", oob_interior, 422)
        case("B6-nonmajor-interior", nonmajor_interior, 422)
        case("B7-strip-metadata", strip_meta, 422)
        case("B8-bad-region-id", bad_region, 422)
        case("B9-wrong-phase", wrong_phase, 409)
        case("B10-version3", v3, 422)
        # The labelled-lossy v1 path still loads.
        case("B11-v1-lossy", v1, 200)

        # B12: a boot from a corrupt checkpoint is a startup failure
        # (the SAME decoder runs at boot).
        d = json.loads(json.dumps(base))
        d["interior_planning"] = [[300, 0, None]]
        boot_path = os.path.join(g.ckdir, "p2-boot-corrupt.json")
        with open(boot_path, "w") as f:
            json.dump(d, f)
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("IMPERIALISM_")}
        env.update({
            "IMPERIALISM_RETAIL_DIR": P.RETAIL,
            "IMPERIALISM_BIND": "127.0.0.1:%s" % (int(port) + 100),
            "IMPERIALISM_LAB_TOKEN": g.token,
            "IMPERIALISM_CHECKPOINT": boot_path,
            "IMPERIALISM_CHECKPOINT_DIR": g.ckdir,
        })
        p = subprocess.Popen(
            [P.GW_BIN], env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        rc = p.wait(timeout=120)
        err = p.stderr.read().decode(errors="replace")
        check("B12-boot-corrupt-fails", rc != 0 and "checkpoint" in err,
              "rc %r stderr-tail %r" % (rc, err[-300:]))
    finally:
        g.kill()


# ---------------------------------------------------------------- C
def mode_C(port):
    g = LabGame(port, nation=2, scenario_id=1)
    try:
        g.place_capital()
        for _ in range(2):
            g.advance_one_turn()
        zone0, force = form_a_force(g)
        check("C-setup-force", force is not None,
              "zone %r force %r" % (zone0, force))

        ocean = get("/v1/games/local/ocean", g).get("zones") or []
        zone_count = len(ocean)
        before = digest_rev(g)

        def expect422(label, r, cond=True):
            st = r.get("http_status")
            check(label, cond and st == 422,
                  "status %r body %r" % (st, r))
            if cond and st == 422:
                check(label + "-unchanged", digest_rev(g) == before)

        # C1/C2: zone ids above the u16 space.
        for label, tid in (("C1-zone-70000", 70000),
                           ("C2-zone-65536", 65536)):
            if force is None:
                check(label, False, "skipped: no force")
                continue
            r = cmd(g, "navy_order",
                    {"force": force, "order": "sail",
                     "target": "zone", "target_id": tid})
            expect422(label, r)

        # C3: a zone id in the u16 space but beyond the ocean's count.
        if force is not None and zone_count and zone_count < 65536:
            r = cmd(g, "navy_order",
                    {"force": force, "order": "sail",
                     "target": "zone", "target_id": zone_count})
            expect422("C3-zone-beyond-count", r)
        else:
            check("C3-zone-beyond-count", False,
                  "skipped: no ocean zones")

        # C4: province target above the u16 space.
        if force is not None:
            r = cmd(g, "navy_order",
                    {"force": force, "order": "marines",
                     "target": "province", "target_id": 70000})
            expect422("C4-marines-province-70000", r)
        else:
            check("C4-marines-province-70000", False, "skipped: no force")

        # C5: form_navy_force with a zone above the u16 space.
        r = cmd(g, "form_navy_force", {"zone": 70000})
        expect422("C5-form-force-70000", r)

        # C6: move_army destination above the u16 space.
        r = cmd(g, "move_army",
                {"from": 0, "to": 70000, "hostile": False})
        check("C6-move-army-70000", r.get("http_status") == 422,
              "status %r body %r" % (r.get("http_status"), r))
        check("C6-unchanged", digest_rev(g) == before)

        # C7: set_army_orders province above the u16 space.
        r = cmd(g, "set_army_orders", {"province": 70000, "mode": "sleep"})
        check("C7-set-orders-70000", r.get("http_status") == 422,
              "status %r body %r" % (r.get("http_status"), r))
        check("C7-unchanged", digest_rev(g) == before)

        # C8: new-game with a nation above the u8 space (the pre-P2
        # `as u8` wrap would have booted the game as nation 2).
        r = post(port, g.token, "/v1/games/local/new-game",
                 new_game_body(nation=258))
        check("C8-newgame-nation-258", r.get("http_status") == 422,
              "status %r body %r" % (r.get("http_status"), r))
        check("C8-unchanged", digest_rev(g) == before)

        # C9: new-game with a random_clock above the u32 space.
        r = post(port, g.token, "/v1/games/local/new-game",
                 new_game_body(random_clock=4294967297))
        check("C9-newgame-clock-u32oob", r.get("http_status") == 422,
              "status %r body %r" % (r.get("http_status"), r))
        check("C9-unchanged", digest_rev(g) == before)

        # C10: scenario new-game with an out-of-u8 nation.
        r = post(port, g.token, "/v1/games/local/new-game",
                 {"mode": "scenario", "scenario_id": 1, "nation": 258})
        check("C10-scenario-nation-258", r.get("http_status") == 422,
              "status %r body %r" % (r.get("http_status"), r))
        check("C10-unchanged", digest_rev(g) == before)
    finally:
        g.kill()


# ---------------------------------------------------------------- E
def mode_E(port):
    g = LabGame(port, nation=2, scenario_id=1)
    try:
        g.place_capital()
        for _ in range(2):
            g.advance_one_turn()

        zone0, force = form_a_force(g)
        check("E-setup-force", force is not None,
              "zone %r force %r" % (zone0, force))
        if force is None:
            return

        ocean = get("/v1/games/local/ocean", g).get("zones") or []
        zone_ids = [z.get("i") for z in ocean if z.get("i") is not None]
        port_zone = next((z.get("i") for z in ocean
                          if z.get("port_tile") is not None), None)

        def do422(label, action, args):
            pre = digest_rev(g)
            r = cmd(g, action, args)
            st = r.get("http_status")
            check(label, st == 422,
                  "status %r body %r" % (st, r))
            if st == 422:
                check(label + "-unchanged", digest_rev(g) == pre)
            return r

        def do200(label, action, args):
            r = cmd(g, action, args)
            st = r.get("http_status", 200)
            check(label, st == 200,
                  "status %r body %r" % (st, r))
            return r

        # E1: patrol takes NO map target.
        do422("E1-patrol-with-zone", "navy_order",
              {"force": force, "order": "patrol",
               "target": "zone", "target_id": zone0})
        # E2: sail takes a ZONE target, not "none".
        do422("E2-sail-none", "navy_order",
              {"force": force, "order": "sail",
               "target": "none", "target_id": 0})
        # E3: patrol at the force's own zone is offered only while
        # that zone is a port (the 0x0c cursor).
        pre = digest_rev(g)
        r = cmd(g, "navy_order",
                {"force": force, "order": "patrol",
                 "target": "none", "target_id": 0})
        st = r.get("http_status", 200)
        own_is_port = port_zone == zone0
        check("E3-patrol-own", (st == 200) == own_is_port,
              "own zone %r port %r -> %r %r"
              % (zone0, own_is_port, st, r.get("detail", "")))

        # E4: the sail sweep — every existing zone is either accepted
        # (reachable within the force's ship-hop limit, offered code
        # 0x0d/0x0f) or refused 422 (beyond the reach set). The 422s
        # never move state; each 200 queues the order.
        acc, rej = [], []
        for z in zone_ids:
            pre = digest_rev(g)
            r = cmd(g, "navy_order",
                    {"force": force, "order": "sail",
                     "target": "zone", "target_id": z})
            st = r.get("http_status", 200)
            if st == 422:
                rej.append(z)
                if digest_rev(g) != pre:
                    check("E4-refused-unchanged-%s" % z, False,
                          "state moved on a 422: %r" % (r,))
            else:
                acc.append(z)
        check("E4-sail-sweep-mixed",
              len(zone_ids) > 1 and len(acc) >= 1 and len(rej) >= 1,
              "zones %d: %d accepted, %d refused (refused sample %r)"
              % (len(zone_ids), len(acc), len(rej), rej[:5]))

        # E5: blockade needs an established war — with no war at all,
        # a blockade is refused.
        if port_zone is not None:
            do422("E5-blockade-no-war", "navy_order",
                  {"force": force, "order": "blockade",
                   "target": "zone", "target_id": port_zone})
        else:
            check("E5-blockade-no-war", False, "skipped: no port zone")

        # E6: marines on your OWN province — no war with yourself.
        provs = get("/v1/games/local/provinces", g).get("provinces") or []
        own = next((p["province"] for p in provs if p.get("owner") == 2),
                   None)
        if own is not None:
            do422("E6-marines-own-province", "navy_order",
                  {"force": force, "order": "marines",
                   "target": "province", "target_id": own})
        else:
            check("E6-marines-own-province", False,
                  "skipped: no own province")

        # E7: the established-war gate, proven by CONTRAST across a
        # turn. Handler order for a marines probe: (1) R10
        # narrowing, (2) the recomputed LightUp reach (patch 0009:
        # the province is in the SECONDARY neighbours of the force's
        # zone, with a selected ship of positive speed), (3) the
        # original's offered code — 0x10 iff the province's owner is
        # at an ESTABLISHED war with the force's nation (a war
        # stamped on the current economic turn is NOT established).
        # Each probe's refusal class names the predicate that fired:
        #   unreachable  = reach shadowed
        #   not_offered  = the war gate refused
        #   200          = the gate opened
        #
        # The navy-targets view is NOT a valid reach oracle: its
        # provinces read the STORED navy_order_reachable flag (set
        # only for the selected force during the navy phase). So the
        # test recomputes reach from the state snapshot: the
        # serialized zone graph (primary/secondary neighbours) IS
        # available, and the reach set of a zone is exactly its
        # secondary_neighbours (plus a selected ship that moves).
        #
        # Sequence:
        #  R0  no war: every reachable non-Prussian province is
        #      not_offered (the closed gate), none commits.
        #  declare war on the owner of one such province.
        #  R1  immediately: the same provinces are STILL
        #      not_offered (current-turn declaration not yet
        #      established), none commits.
        #  steer: sail the force (one turn ahead) to a zone whose
        #      secondary neighbours hold enemy provinces, so the
        #      post-turn position can actually reach them.
        #  turn.
        #  R2  enemy provinces in reach: 200 (the gate opened);
        #      reachable provinces of NON-war nations: still
        #      not_offered (the contrast: the predicate keys on the
        #      war, not on geography).
        non_prus = [p for p in provs
                    if p.get("owner") is not None and p["owner"] != 2]
        if not non_prus:
            check("E7a-current-turn-not-established", False,
                  "skipped: no non-Prussian province")
            check("E7b-after-turn-war-established", False,
                  "skipped: no non-Prussian province")
            return

        def zone_tables(snap):
            out = []
            for i, z in enumerate(snap["ocean"]["zones"]):
                if "Zone" in z:
                    zz = z["Zone"]
                    out.append((i, "zone",
                                [int(x) for x in zz.get("primary_neighbors") or []],
                                [int(x) for x in zz.get("secondary_neighbors") or []]))
                elif "PortZone" in z:
                    zz = z["PortZone"]["zone"]
                    out.append((i, "port",
                                [int(x) for x in zz.get("primary_neighbors") or []],
                                [int(x) for x in zz.get("secondary_neighbors") or []]))
            return out

        def hops_from(zones, origin, limit):
            """zones within `limit` primary-neighbour hops of origin."""
            adj = {i: set(prim) for i, _, prim, _ in zones}
            seen = {origin: 0}
            frontier = [origin]
            while frontier:
                nxt = []
                for z in frontier:
                    for n in adj.get(z, ()):
                        if n not in seen and seen[z] + 1 <= limit:
                            seen[n] = seen[z] + 1
                            nxt.append(n)
                frontier = nxt
            return seen

        # R0: the closed gate (no war at all).
        pre0 = digest_rev(g)
        r0 = {}
        for p in non_prus:
            r = cmd(g, "navy_order",
                    {"force": force, "order": "marines",
                     "target": "province", "target_id": p["province"]})
            r0[p["province"]] = (r.get("http_status", 200),
                                 r.get("error"), p.get("owner"))
        reachable = [q for q, (st, err, o) in r0.items()
                     if err == "navy_order_not_offered"]
        check("E7a-unchanged", digest_rev(g) == pre0,
              "R0 moved the state: %r -> %r" % (pre0, digest_rev(g)))
        check("E7-R0-no-war-gate-closed",
              bool(reachable) and
              all(st != 200 for st, err, o in r0.values()
                  if err != "navy_target_unreachable"),
              "reachable (gate-refused) provinces: %r" % (reachable,))
        if not reachable:
            check("E7a-current-turn-not-established", False,
                  "geography-limited: no non-Prussian province in "
                  "the recomputed LightUp reach set; the gate is "
                  "shadowed by reach (classes: %r)"
                  % {k: v[1] for k, v in list(r0.items())[:8]})
            check("E7b-after-turn-war-established", False,
                  "geography-limited (see E7a)")
            return

        # Declare war on the owner with the most gate-refused
        # provinces.
        from collections import Counter
        own_count = Counter(r0[q][2] for q in reachable)
        enemy = own_count.most_common(1)[0][0]
        r = cmd(g, "diplomacy_order",
                {"target": enemy, "kind": "declare_war",
                 "confirm": True})
        if r.get("status") != "accepted":
            check("E7a-current-turn-not-established", False,
                  "declare_war not accepted (%r)" % (r,))
            return
        pre1 = digest_rev(g)
        # R1: a current-turn declaration is NOT established.
        r1 = {}
        for q in reachable:
            r = cmd(g, "navy_order",
                    {"force": force, "order": "marines",
                     "target": "province", "target_id": q})
            r1[q] = (r.get("http_status", 200), r.get("error"))
        e1 = [q for q, (st, err) in r1.items()
              if err == "navy_order_not_offered"]
        committed1 = [q for q, (st, err) in r1.items() if st == 200]
        check("E7a-current-turn-not-established",
              bool(e1) and not committed1,
              "R1 classes %r (zero commits; a current-turn "
              "declaration must not open the gate)" % (r1,))
        check("E7a-unchanged", digest_rev(g) == pre1,
              "R1 moved the state: %r -> %r" % (pre1, digest_rev(g)))

        # Steer: find a zone the force can sail to this turn whose
        # secondary neighbours hold enemy provinces.
        nav = g.navy().get("forces", [])
        z0 = next((f["zone"] for f in nav if f.get("force") == force),
                  None)
        steered = False
        if z0 is not None:
            snap = get_state(g)
            zones = zone_tables(snap)
            prov_owner = {p["province"]: p.get("owner") for p in provs}
            for limit in (2, 3):
                cand = None
                for z in hops_from(zones, z0, limit):
                    if z == z0:
                        continue
                    idx, kind, _, second = next(
                        (t for t in zones if t[0] == z), None)
                    if kind == "port":
                        continue  # sail offers only on non-port zones
                    enemy_second = [q for q in second
                                    if prov_owner.get(q) == enemy]
                    if enemy_second:
                        cand = (z, enemy_second)
                        break
                if cand:
                    z_target = cand[0]
                    r = cmd(g, "navy_order",
                            {"force": force, "order": "sail",
                             "target": "zone", "target_id": z_target})
                    steered = r.get("http_status", 200) == 200
                    check("E7-steer-sail",
                          steered,
                          "sail to %d (holds enemy provinces %r in "
                          "reach): %r"
                          % (z_target, cand[1][:5],
                             r.get("http_status", 200)))
                    break
        g.advance_one_turn()

        def my_force_ids():
            out = [f["force"] for f in g.navy().get("forces", [])
                   if f.get("force") is not None]
            if not out:
                z, fid = form_a_force(g)
                if fid is not None:
                    out = [fid]
            return out

        my = my_force_ids()
        if not my:
            check("E7b-after-turn-war-established", False,
                  "skipped: no force after the turn")
            return
        # R2: the contrast.
        enemy_provs = [p for p in non_prus if p.get("owner") == enemy]
        other_provs = [p for p in non_prus if p.get("owner") != enemy]
        r2e, r2o = {}, {}
        for p in enemy_provs:
            best = None
            for fid in my:
                r = cmd(g, "navy_order",
                        {"force": fid, "order": "marines",
                         "target": "province",
                         "target_id": p["province"]})
                st = r.get("http_status", 200)
                if st == 200:
                    best = (st, None)
                    break
                if r.get("error") == "navy_order_not_offered":
                    best = (st, r.get("error"))
                    break
                if best is None or r.get("error") == "navy_target_unreachable":
                    best = (st, r.get("error"))
            r2e[p["province"]] = best
        for p in other_provs[:40]:
            best = None
            for fid in my:
                r = cmd(g, "navy_order",
                        {"force": fid, "order": "marines",
                         "target": "province",
                         "target_id": p["province"]})
                st = r.get("http_status", 200)
                if st == 200:
                    best = (st, None)
                    break
                if r.get("error") == "navy_order_not_offered":
                    best = (st, r.get("error"))
                    break
                if best is None or r.get("error") == "navy_target_unreachable":
                    best = (st, r.get("error"))
            r2o[p["province"]] = best
        opened = [q for q, (st, err) in r2e.items() if st == 200]
        enemy_gated = [q for q, (st, err) in r2e.items()
                       if err == "navy_order_not_offered"]
        other_reach = {q: v for q, v in r2o.items()
                       if v[1] == "navy_order_not_offered"}
        other_open = [q for q, (st, err) in r2o.items() if st == 200]
        if opened and not other_open:
            verdict = True
            how = ("gate opened for %d reachable enemy province(s) %r; "
                   "%d reachable non-war province(s) %r stayed "
                   "refused (the contrast proves the predicate keys "
                   "on the war)"
                   % (len(opened), opened[:5], len(other_reach),
                      list(other_reach)[:5]))
        elif steered and enemy_gated and not opened:
            verdict = False
            how = ("steered into reach but the gate stayed closed "
                   "after the turn (not_offered): %r — the war is "
                   "not established?" % (enemy_gated,))
        else:
            verdict = False
            how = ("no reachable enemy province after the turn "
                   "(geography): enemy=%r other=%r"
                   % ({k: v[1] for k, v in list(r2e.items())[:6]},
                      {k: v[1] for k, v in list(r2o.items())[:6]}))
        check("E7b-after-turn-war-established", verdict, how)
        # E8: repair/evade take no map target (on a live force).
        live = [f["force"] for f in g.navy().get("forces", [])
                if f.get("force") is not None]
        if not live:
            z, fid = form_a_force(g)
            live = [fid] if fid is not None else []
        if live:
            fid = live[0]
            do422("E8a-repair-with-zone", "navy_order",
                  {"force": fid, "order": "repair",
                   "target": "zone", "target_id": zone0})
            do200("E8b-repair-none", "navy_order",
                  {"force": fid, "order": "repair",
                   "target": "none", "target_id": 0})
            do422("E8c-evade-with-zone", "navy_order",
                  {"force": fid, "order": "evade",
                   "target": "zone", "target_id": zone0})
            do200("E8d-evade-none", "navy_order",
                  {"force": fid, "order": "evade",
                   "target": "none", "target_id": 0})
        else:
            for lbl in ("E8a-repair-with-zone", "E8b-repair-none",
                        "E8c-evade-with-zone", "E8d-evade-none"):
                check(lbl, False, "skipped: no live force")

    finally:
        g.kill()


# ---------------------------------------------------------------- main
def main():
    port = sys.argv[1]
    mode = sys.argv[2].upper()
    port = int(port)
    if mode == "A":
        mode_A(port)
    elif mode == "B":
        mode_B(port)
    elif mode == "C":
        mode_C(port)
    elif mode == "E":
        mode_E(port)
    else:
        raise SystemExit("mode must be A|B|C|E")
    print("== %s: %d passed, %d failed ==" % (mode, len(PASS), len(FAIL)))
    for f in FAIL:
        print("  FAILED: %s" % f)
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()

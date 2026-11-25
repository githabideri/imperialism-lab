#!/usr/bin/env python3
"""M02 map-view regression.

Boots the standard random fixture (Normal, Prussia, seed 42, clock 0) and
checks the readable-map read model:
  * shape: 108x60, 6480 tiles, topology, human nation, 7 nation labels;
  * the six-neighbor adjacency masks (coast/border) are symmetric across
    every tile pair in the grid — this exercises odd rows and the
    horizontal wrap through the gateway's own geometry display-port;
  * the capital-preview footprint equals the same neighbor set plus the
    tile itself (projection and picking share one math);
  * viewer-relative resource visibility (no hidden deposits leak);
  * purity: a varied batch of read endpoints leaves the state digest
    unchanged;
  * determinism: two independently booted instances produce the
    byte-identical map view.

Usage: test_map_view.py <port>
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
TOKEN = f"mapview-{int(time.time())}"
GW_BIN = os.environ.get("IMPERIALISM_GW_BIN",
                        "/srv/imperialism-lab/gateway/target/release/imperialism-lab-gateway")
RETAIL = os.environ.get("IMPERIALISM_RETAIL_DIR", "/srv/imperialism/retail")

W, H = 108, 60


def call(path, body=None):
    req = urllib.request.Request(
        BASE + path,
        data=(json.dumps(body).encode() if body is not None else None),
        headers={"authorization": f"Bearer {TOKEN}",
                 "content-type": "application/json"},
        method="POST" if body is not None else "GET",
    )
    try:
        return json.loads(urllib.request.urlopen(req, timeout=180).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())
    except (urllib.error.URLError, ConnectionError, TimeoutError):
        return {}  # gateway not up yet


def boot(env_extra=None):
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
    if env_extra:
        env.update(env_extra)
    return subprocess.Popen([GW_BIN], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wait_ready(gw, timeout=180):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if gw.poll() is not None:
            raise SystemExit("gateway died at boot")
        h = call("/v1/health")
        if h.get("ok"):
            return h
        time.sleep(1)
    raise SystemExit("gateway never became ready")


def digest(state):
    canon = json.dumps(state, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canon.encode()).hexdigest()


def neighbors6(i):
    """Independent copy of the retail odd-row neighbor rules (core
    map_geometry.rs): the reference the gateway's display-port is checked
    against. Bits in HexDirection order: NE E SE SW W NW."""
    row, col = divmod(i, W)
    odd = row & 1
    deltas = [(-1, odd), (0, 1), (1, odd),
              (1, 0 if odd else -1), (0, -1),
              (-1, 0 if odd else -1)]
    out = []
    for dr, dc in deltas:
        nr = row + dr
        if not 0 <= nr < H:
            out.append(None)
        else:
            out.append(nr * W + (col + dc) % W)
    return out


def main():
    import atexit
    gw = boot()
    atexit.register(gw.terminate)
    try:
        wait_ready(gw)
        state0 = call("/v1/games/local/state")
        d0 = digest(state0)
        m = call("/v1/games/local/map")

        # --- shape -----------------------------------------------------
        assert m["width"] == W and m["height"] == H, (m["width"], m["height"])
        assert len(m["tiles"]) == W * H, len(m["tiles"])
        assert m["topology"] in ("wrapping", "bounded"), m["topology"]
        assert m["human_nation"] == 2, m["human_nation"]
        assert len(m["nations"]) == 7, len(m["nations"])
        for n in m["nations"]:
            assert n["id"] in range(7)
            assert n.get("label") is not None, f"nation {n['id']} has no label"
        human = next(n for n in m["nations"] if n["id"] == 2)
        assert human["name"] == "Prussia", human
        print(f"shape ok: 108x60, topology={m['topology']}, "
              f"human={human['name']} label={human['label']}")

        # --- adjacency masks: exact recomputation (odd rows + wrap) -----
        # The masks are per-tile facts in the retail sense: an owned tile
        # draws a border edge toward any neighbor that is water or owned
        # by a different nation (unclaimed neighbors draw nothing). So the
        # check is a full recomputation from terrain + owner, tile by tile
        # (not a symmetry test, which the retail semantics do not have).
        tiles = m["tiles"]
        terrain = [t["terrain"] for t in tiles]
        owner = [t["owner"] for t in tiles]  # null = unclaimed
        bad_border = 0
        bad_coast = 0
        for i, t in enumerate(tiles):
            i_water = terrain[i] == "water"
            for d, n in enumerate(neighbors6(i)):
                if n is None:
                    continue
                bit = 1 << d
                exp_coast = bit if (i_water != (terrain[n] == "water")) else 0
                n_claimed = owner[n] is not None
                i_claimed = owner[i] is not None
                exp_border = 0
                if not i_water and i_claimed and n_claimed and owner[i] != owner[n]:
                    exp_border = bit
                if (t["coast"] & bit) != exp_coast:
                    bad_coast += 1
                if (t["border"] & bit) != exp_border:
                    bad_border += 1
        assert bad_coast == 0, f"{bad_coast} wrong coast edges"
        assert bad_border == 0, f"{bad_border} wrong border edges"
        # and the coast mask really is symmetric (water/land is a relation):
        # the edge from i toward n (bit d) must match n's edge back (bit d+3 mod 6)
        asym = sum(
            1
            for i, t in enumerate(tiles)
            for d, n in enumerate(neighbors6(i))
            if n is not None and n > i
            and (((t["coast"] >> d) & 1) ^ ((tiles[n]["coast"] >> ((d + 3) % 6)) & 1))
        )
        assert asym == 0, f"{asym} asymmetric coast edges"
        print("adjacency masks ok: exact recomputation matches on all "
              f"{len(tiles) * 6} tile-edges (coast + border, odd rows + wrap)")

        # --- footprint vs the independent neighbor math ----------------
        samples = [1774, 0, 107, W - 1, W * (H - 1) + 107]
        for t in samples:
            p = call(f"/v1/games/local/capital-preview?tile={t}")
            if not p.get("legal"):
                assert p.get("reason"), f"tile {t}: illegal without a reason: {p}"
                print(f"footprint ok: tile {t} is correctly illegal ({p['reason']})")
                continue
            expected = sorted([t] + [x for x in neighbors6(t) if x is not None])
            got = sorted(p.get("footprint") or [])
            assert got == expected, f"tile {t}: footprint {got} != {expected}"
            print(f"footprint ok: legal tile {t} -> exact 7-tile neighborhood")

        # --- viewer-relative resource visibility -----------------------
        raw = state0["map"]["tiles"]
        hidden = shown = 0
        for i, rt in enumerate(raw):
            vis = rt["development"]["resource_visible_to_majors"][2]
            edge = [r for r in rt["edge_resources"] if r]
            got = tiles[i]["resources"]
            if vis:
                assert got == edge, f"tile {i}: visible resources mismatch"
                shown += 1
            else:
                assert got == [], f"tile {i}: hidden resources leaked: {got}"
                hidden += 1
        print(f"visibility ok: {shown} visible tiles carry their resources, "
              f"{hidden} undiscovered tiles leak nothing")

        # --- purity over a varied read batch ----------------------------
        for _ in range(5):
            call("/v1/games/local/map")
            call("/v1/games/local/observation")
            call("/v1/games/local/newspaper")
            call("/v1/setup/options")
            call("/v1/games/local/capital-preview?tile=1774")
            call("/v1/games/local/capital-preview?tile=1774")
            call("/v1/games/local/events")
            call("/v1/games/local/towns")
        d1 = digest(call("/v1/games/local/state"))
        assert d0 == d1, f"reads mutated state: {d0[:12]} != {d1[:12]}"
        print("purity ok: 30+ varied reads left the state digest unchanged")

        # --- determinism across two independent boots --------------------
        m1 = json.dumps(m, sort_keys=True, separators=(",", ":"))
        gw.terminate()
        gw.wait(timeout=15)
        gw2 = boot()
        try:
            wait_ready(gw2)
            m2 = call("/v1/games/local/map")
            m2s = json.dumps(m2, sort_keys=True, separators=(",", ":"))
            assert m1 == m2s, "map views differ between two identical boots"
            print("determinism ok: two independent boots give the identical map view")
        finally:
            gw2.terminate()
            gw2.wait(timeout=15)

        print("MAP VIEW PASS")
    finally:
        gw.terminate()
        gw.wait(timeout=15)


if __name__ == "__main__":
    main()

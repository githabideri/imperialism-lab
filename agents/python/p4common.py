#!/usr/bin/env python3
"""Shared plumbing for the P4 military lanes (recruit / land / battle / navy).

Boots a fresh gateway on a declared port, drives the Prussia random fixture
(seed 42, normal, clock 0), and exposes the read helpers the lanes assert on.
The military surface (armies / navy / battle views, the move/army and navy
commands, the named combat resolvers) is the P4 addition on top of the P3
diplomacy/drive infrastructure.

Determinism contract: the gateway sanitizes the IMPERIALISM_* environment
it inherits; every fixture knob is set explicitly here, and per-run log files
are pid-suffixed. Two independent boots of the same fixture with the same
player action sequence must produce byte-identical view digests.
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

GW_BIN = os.environ.get(
    "IMPERIALISM_GW_BIN",
    "/srv/imperialism-lab/gateway/target/release/imperialism-lab-gateway",
)
RETAIL = os.environ.get("IMPERIALISM_RETAIL_DIR", "/srv/imperialism/retail")
# The map is 108 x 60 tiles (mapview.rs).
WIDTH = 108
HEIGHT = 60


def call(port, path, body=None, method=None, token=None):
    m = method or ("POST" if body is not None else "GET")
    headers = {"content-type": "application/json"}
    if token:
        headers["authorization"] = "Bearer " + token
    req = urllib.request.Request(
        "http://127.0.0.1:%s%s" % (port, path),
        method=m,
        data=(json.dumps(body).encode() if body else None),
        headers=headers,
    )
    try:
        return json.loads(urllib.request.urlopen(req, timeout=300).read())
    except urllib.error.HTTPError as e:
        try:
            out = json.loads(e.read())
        except Exception:
            out = {"error": str(e)}
        out.setdefault("http_status", e.code)
        return out
    except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
        return {"http_status": 0, "error": str(e)}


class Game:
    """A booted gateway with its token; the lanes drive one of these."""

    def __init__(self, port, nation=2, seed=42, clock=0, difficulty="normal",
                 mode="random", scenario_id=None, bin=None):
        # A scenario_id implies the scenario boot path (the env parser only
        # reads IMPERIALISM_SCENARIO_ID when mode != random).
        if scenario_id is not None and mode in (None, "random"):
            mode = "scenario"
        self.port = port
        self.token = "p4-%s-%d" % (mode, int(time.time()))
        self.proc = None
        self._boot(nation, seed, clock, difficulty, mode, scenario_id, bin or GW_BIN)

    def _boot(self, nation, seed, clock, difficulty, mode, scenario_id, gwbin):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("IMPERIALISM_")}
        env.update({
            "IMPERIALISM_RETAIL_DIR": RETAIL,
            "IMPERIALISM_BIND": "127.0.0.1:%s" % self.port,
            "IMPERIALISM_LAB_TOKEN": self.token,
            "IMPERIALISM_MODE": mode,
            "IMPERIALISM_NATION": str(nation),
            "IMPERIALISM_DIFFICULTY": difficulty,
            "IMPERIALISM_SEED": str(seed),
        })
        if scenario_id is not None:
            env["IMPERIALISM_SCENARIO_ID"] = str(scenario_id)
        else:
            env.update({
                "IMPERIALISM_RANDOM_SEED": str(seed),
                "IMPERIALISM_RANDOM_CLOCK": str(clock),
            })
        errlog = "/tmp/p4gw-%s-%d-stderr.log" % (self.port, os.getpid())
        errf = open(errlog, "wb")
        self.proc = subprocess.Popen([gwbin], env=env,
                                     stdout=subprocess.DEVNULL,
                                     stderr=errf)
        self._errf = errf
        up = False
        for _ in range(90):
            if call(self.port, "/v1/health", token=self.token).get("ok"):
                up = True
                break
            time.sleep(1)
        if not up:
            self.kill()
            raise SystemExit(
                "gateway on %s never came up; stderr:\n%s"
                % (self.port, open(errlog).read()[-3000:]))

    # ---- drive --------------------------------------------------------
    def _cmd(self, action, args=None):
        return call(
            self.port, "/v1/games/local/commands",
            {"action": action, "args": args or {},
             "request_id": action + "-" + uuid.uuid4().hex[:12]},
            token=self.token)

    def observation(self):
        for _ in range(30):
            obs = call(self.port, "/v1/games/local/observation",
                       token=self.token)
            if obs.get("turn"):
                return obs
            time.sleep(1)
        raise SystemExit("no observation on %s" % self.port)

    def task(self):
        return (self.observation().get("player_task") or {}).get("task")

    def armies(self):
        return call(self.port, "/v1/games/local/armies", token=self.token)

    def navy(self):
        return call(self.port, "/v1/games/local/navy", token=self.token)

    def battle(self):
        return call(self.port, "/v1/games/local/battle", token=self.token)

    def map_tiles(self):
        return call(self.port, "/v1/games/local/map",
                    token=self.token).get("tiles") or []

    def diplomacy(self):
        return call(self.port, "/v1/games/local/diplomacy", token=self.token)

    def full_state(self):
        return call(self.port, "/v1/games/local/state", token=self.token)

    def zone_neighbors(self):
        """zone id -> list of primary-neighbor zone ids, from the core's own
        ocean zone table (the hop-limited reach rule the navy orders use).
        Zones are zero-based ordinals into the ocean's zone vector, so the
        array position is the zone id."""
        st = self.full_state()
        zones = (st.get("ocean") or {}).get("zones") or []
        out = {}
        for i, zk in enumerate(zones):
            # ZoneKind is externally tagged: {"Zone": {...}} or
            # {"PortZone": {"zone": {...}, "port_tile": ...}}.
            inner = None
            if isinstance(zk, dict):
                inner = zk.get("Zone") or zk.get("PortZone", {}).get("zone")
            out[i] = [n for n in ((inner or {}).get("primary_neighbors") or [])
                      if isinstance(n, int)]
        return out

    def place_capital(self):
        buildable = {"plains", "farmland", "forest", "desert"}
        obs = self.observation()
        if obs["turn"]["phase"] != "CapitalSelection":
            return False
        human = obs["turn"]["human_nation"]
        for t in self.map_tiles():
            if t.get("owner") != human or t.get("terrain") not in buildable:
                continue
            if not call(self.port,
                        "/v1/games/local/capital-preview?tile=%d" % t["i"],
                        token=self.token).get("legal"):
                continue
            r = self._cmd("confirm_capital_site", {"tile": t["i"]})
            if r.get("status") == "accepted":
                return True
        raise SystemExit("FAIL: no legal capital site found on %s" % self.port)

    def drain_to_player_orders(self, max_steps=120, on_battle=None):
        """Close/answer every stop until the player orders screen is up.
        Never ends the turn. If on_battle is given, it is called with the
        live /battle document whenever a land_battle/naval_battle stop is
        reached, BEFORE it is resolved (the lanes capture the named-mode
        card there)."""
        for _ in range(max_steps):
            t = self.task()
            if t == "player_orders":
                return True
            if t == "trade_offer":
                self._cmd("answer_trade_offer",
                          {"quantity": 0, "stop_buying": False})
                continue
            if t == "diplomacy_offer":
                self._cmd("answer_diplomacy_offer", {"accept": True})
                continue
            if t == "diplomacy_war_join":
                self._cmd("answer_diplomacy_war_join", {"accept": False})
                continue
            if t == "council_of_governors":
                self._cmd("close_council_of_governors", {})
                continue
            if t in ("opening_cinematic", "decade_cinematic"):
                self._cmd("close_opening_cinematic", {})
                continue
            if t == "newspaper":
                self._cmd("close_newspaper", {"music": False})
                continue
            if t == "deal_book":
                self._cmd("close_turn_deal_book", {})
                continue
            if t == "post_combat_reports":
                self._cmd("close_post_combat_reports", {})
                continue
            if t == "land_battle":
                if on_battle is not None:
                    on_battle(self.battle(), "land")
                self._cmd("resolve_land_battle", {})
                continue
            if t == "naval_battle":
                if on_battle is not None:
                    on_battle(self.battle(), "naval")
                self._cmd("resolve_naval_battle", {})
                continue
            if t == "town_naming":
                self._cmd("name_pending_town", {"use_suggestion": True})
                continue
            if t == "capital_selection":
                self.place_capital()
                continue
            if t is None:
                return True
            print("  (unhandled task %s)" % t, file=sys.stderr)
            return False
        return False

    def advance_one_turn(self, on_battle=None):
        """One full player turn: drain to player orders, end the turn, then
        drain the following stops back to the next player orders screen.
        Returns the player orders that were left at the start (bool)."""
        if not self.drain_to_player_orders(on_battle=on_battle):
            return False
        if self.task() != "player_orders":
            return False
        self._cmd("finish_player_orders", {"turn_alerts": False})
        return self.drain_to_player_orders(on_battle=on_battle)

    # ---- map / province helpers --------------------------------------
    def province_map(self):
        """province id -> {"owner": nation, "name": str, "tiles": [i,...]}
        plus the set of provinces. Computed from the map tiles."""
        provs = {}
        for t in self.map_tiles():
            p = t.get("province")
            if p is None:
                continue
            d = provs.setdefault(p, {"owner": None, "name": None, "tiles": []})
            d["tiles"].append(t["i"])
            if d["owner"] is None:
                d["owner"] = t.get("owner")
            if d["name"] is None:
                d["name"] = t.get("name")
        for d in provs.values():
            d["tiles"].sort()
        return provs

    def province_neighbors(self):
        """province -> set of provinces sharing a tile edge (the core's
        adjacency is tile-edge based; this mirrors it for target choice)."""
        tile_prov = {}
        for t in self.map_tiles():
            if t.get("province") is not None:
                tile_prov[t["i"]] = t["province"]
        adj = {}
        for i, p in tile_prov.items():
            r, c = divmod(i, WIDTH)
            for nr, nc in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
                if 0 <= nr < HEIGHT and 0 <= nc < WIDTH:
                    q = tile_prov.get(nr * WIDTH + nc)
                    if q is not None and q != p:
                        adj.setdefault(p, set()).add(q)
        return adj

    def human_nation(self):
        return self.observation()["turn"]["human_nation"]

    def nations(self):
        return self.diplomacy().get("nations") or []

    def kill(self):
        if self.proc is not None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            self.proc = None
        if getattr(self, "_errf", None):
            self._errf.close()


def unit_ids_of_kind(view, kinds):
    """ids of units in the armies view whose kind is in `kinds`."""
    out = []
    for u in view.get("roster", []):
        if u.get("kind") in kinds:
            out.append(u.get("unit"))
    return out


def non_militia_ids(view):
    """ids of non-militia (movable) units in the armies view."""
    out = []
    for p in view.get("provinces", []):
        for u in p.get("garrison", []):
            if not u.get("militia"):
                out.append(u.get("unit"))
    return out


def idle_non_militia_by_province(view):
    """province -> list of idle, non-militia unit rows."""
    out = {}
    for p in view.get("provinces", []):
        ids = [u for u in p.get("garrison", [])
               if (not u.get("militia")) and u.get("idle")]
        if ids:
            out[p["province"]] = ids
    return out

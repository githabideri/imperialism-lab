#!/usr/bin/env python3
"""Shared plumbing for the P5 lanes (tactical battle, endings, matrix,
reliability, browser).

Extends p4common's Game with: an explicit checkpoint dir per run (pid-
suffixed, so parallel lanes never collide), the synthetic-end flag
(IMPERIALISM_SYNTHETIC_END marks a gateway whose end reports are labeled
as injected fixtures, never legitimate play), the tactical / end-report
read routes, checkpoint save/load helpers, and a canonical state digest
(the sha256 of the /v1/games/local/state document — the determinism
anchor the lanes compare across independent boots).

Determinism contract (inherited from p4common): the gateway sanitizes the
IMPERIALISM_* environment it inherits; every fixture knob is set
explicitly here; per-run files are pid-suffixed. Two independent boots of
the same fixture with the same player action sequence must produce
byte-identical view digests.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

from p4common import Game, call  # noqa: F401

GW_BIN = os.environ.get(
    "IMPERIALISM_GW_BIN",
    "/srv/imperialism-lab/gateway/target/release/imperialism-lab-gateway",
)
RETAIL = os.environ.get("IMPERIALISM_RETAIL_DIR", "/srv/imperialism/retail")

CHUNK = "/tmp/p5gw-%d" % os.getpid()


class LabGame(Game):
    """A booted gateway with a per-run checkpoint dir.

    `synthetic` marks this instance's end reports as injected fixtures
    (the gateway's end-report route carries the label in its JSON; the
    browser shows a loud badge). Legitimate-play suites leave it False.
    """

    def __init__(self, port, nation=2, seed=42, clock=0, difficulty="normal",
                 mode="random", scenario_id=None, bin=None, synthetic=False,
                 shared_ckdir=None, extra_env=None):
        self.synthetic = synthetic
        self.extra_env = dict(extra_env or {})
        if shared_ckdir is None:
            d = os.path.join(CHUNK, "ck%d" % port)
            shutil.rmtree(d, ignore_errors=True)
            os.makedirs(d, exist_ok=True)
            self.ckdir = d
        else:
            self.ckdir = shared_ckdir
            os.makedirs(self.ckdir, exist_ok=True)
        super().__init__(port, nation=nation, seed=seed, clock=clock,
                         difficulty=difficulty, mode=mode,
                         scenario_id=scenario_id, bin=bin or GW_BIN)

    def _boot(self, nation, seed, clock, difficulty, mode, scenario_id, gwbin):
        # p4common's _boot, extended with the per-run checkpoint dir and
        # the synthetic flag (the env parser only reads these if present).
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
            "IMPERIALISM_CHECKPOINT_DIR": self.ckdir,
            "IMPERIALISM_SESSIONS": "1",
        })
        env.update(self.extra_env)
        if scenario_id is not None:
            env["IMPERIALISM_SCENARIO_ID"] = str(scenario_id)
        else:
            env.update({
                "IMPERIALISM_RANDOM_SEED": str(seed),
                "IMPERIALISM_RANDOM_CLOCK": str(clock),
            })
        if self.synthetic:
            env["IMPERIALISM_SYNTHETIC_END"] = "1"
        os.makedirs(CHUNK, exist_ok=True)
        errlog = os.path.join(CHUNK, "gw-%s-%d-stderr.log" % (self.port, os.getpid()))
        self.errlog = errlog
        errf = open(errlog, "wb")
        self.proc = subprocess.Popen([gwbin], env=env,
                                     stdout=subprocess.DEVNULL,
                                     stderr=errf)
        self._errf = errf
        up = False
        for _ in range(120):
            if call(self.port, "/v1/health", token=self.token).get("ok"):
                up = True
                break
            time.sleep(1)
        if not up:
            self.kill()
            raise SystemExit(
                "gateway on %s never came up; stderr:\n%s"
                % (self.port, open(errlog).read()[-3000:]))

    # ---- P5 reads -----------------------------------------------------
    def tactical(self):
        return call(self.port, "/v1/games/local/tactical", token=self.token)

    def end_report(self, expect_synthetic=None):
        j = call(self.port, "/v1/games/local/end-report", token=self.token)
        if expect_synthetic is not None and j.get("synthetic") != expect_synthetic:
            raise SystemExit(
                "FAIL: end-report synthetic flag is %r, expected %r"
                % (j.get("synthetic"), expect_synthetic))
        return j

    # ---- P5 mutations ---------------------------------------------------
    def checkpoint_save(self):
        r = call(self.port, "/v1/games/local/checkpoint",
                 body={}, method="POST", token=self.token)
        if "path" not in r:
            raise SystemExit("FAIL: checkpoint save: %r" % r)
        return r["path"]

    def checkpoint_name(self, path):
        return os.path.basename(path)

    def checkpoint_load(self, name):
        return call(self.port, "/v1/games/local/checkpoints/load",
                    body={"name": name}, method="POST", token=self.token)

    def state_digest(self):
        """F05: the digest is over the document in serialization order.
        The gateway serializes ordered maps in the core's iteration
        order, and that order is continuation-significant; sorting
        keys would erase the very property the P5 work established."""
        st = self.full_state()
        raw = json.dumps(st, sort_keys=False).encode()
        return hashlib.sha256(raw).hexdigest()

    def tactical_fingerprint(self):
        """A digest of everything that should be deterministic across two
        boots of the same fixture given the same action sequence: every
        unit's position/strength/morale/selected state, the per-hex hover
        classification, the stage, and the active side."""
        j = self.tactical()
        if not j.get("pending"):
            return "no-battle"
        def norm(v):
            # None (e.g. a unit not yet placed on the hex grid during
            # deployment) is not sortable; canonicalise it.
            return -1 if v is None else v
        core = {
            "live": j.get("live"),
            "stage": j.get("stage"),
            "active_side": j.get("active_side"),
            "units": sorted(
                (norm(u.get("hex")), u.get("side"), norm(u.get("strength")),
                 norm(u.get("morale")), norm(u.get("selected")),
                 norm(u.get("action_points")))
                for u in (j.get("units") or [])),
            "tiles": sorted((norm(t.get("hex")), t.get("hover"),
                             norm(t.get("threatened")))
                            for t in (j.get("tiles") or [])),
        }
        return hashlib.sha256(
            json.dumps(core, sort_keys=True).encode()).hexdigest()


def _step(g, on_battle=None):
    """One step of the stop walk that NEVER resolves battles: record
    stops are closed, offers answered, then the (possibly battle) stop
    is returned. `advance_one_turn`'s drain resolves battles, which is
    wrong for a lane that wants to sit on a parked one."""
    t = g.task()
    if t in ("land_battle", "naval_battle"):
        if on_battle is not None:
            on_battle(g.battle(), t)
        return t
    if t == "player_orders":
        g._cmd("finish_player_orders", {"turn_alerts": False})
    elif t == "trade_offer":
        g._cmd("answer_trade_offer",
               {"quantity": 0, "stop_buying": False})
    elif t == "diplomacy_offer":
        g._cmd("answer_diplomacy_offer", {"accept": True})
    elif t == "diplomacy_war_join":
        g._cmd("answer_diplomacy_war_join", {"accept": False})
    elif t in ("opening_cinematic", "decade_cinematic"):
        g._cmd("close_opening_cinematic", {})
    elif t == "newspaper":
        g._cmd("close_newspaper", {"music": False})
    elif t == "deal_book":
        g._cmd("close_turn_deal_book", {})
    elif t == "council_of_governors":
        g._cmd("close_council_of_governors", {})
    elif t == "post_combat_reports":
        g._cmd("close_post_combat_reports", {})
    elif t == "town_naming":
        g._cmd("name_pending_town", {"use_suggestion": True})
    elif t == "capital_selection":
        g.place_capital()
    elif t is None:
        g._cmd("advance", {})
    else:
        return t
    return g.task()


def play_to_battle(g, max_turns=150, on_battle=None):
    """Drive the standard fixture until a land_battle stop parks, using
    the P4 battle recipe (proven): warm-up turns, declare war on the
    great power owning a province adjacent to one of our movable
    provinces, let the war resolve one turn, issue the hostile attack
    from that province, and step the turn walk WITHOUT resolving
    battles until the combat phase parks one. Returns the turn number
    where the battle parked, or None. If on_battle is given it is
    called with the /battle document whenever a battle stop is met.
    The battle stays PARKED: the caller opens it (play_tactical_battle
    or an explicit resolve)."""
    import p4common as P
    # warm-up (capital + two turns: the fixture's armies exist; no
    # wars yet, so the drain's auto-resolve is harmless here)
    if g.task() == "capital_selection":
        g.place_capital()
    for _ in range(2):
        if not g.advance_one_turn():
            return None
    provs = g.province_map()
    neighbors = g.province_neighbors()
    idle_by_prov = P.idle_non_militia_by_province(g.armies())
    human = g.human_nation()
    dip = g.diplomacy()
    kind_of = {n.get("nation"): n.get("kind") for n in dip.get("nations", [])}
    candidates = []
    for p, _units in idle_by_prov.items():
        for q in sorted(neighbors.get(p, ())):
            owner = provs.get(q, {}).get("owner")
            if owner is None or owner == human:
                continue
            candidates.append((p, q, owner))
    target = None
    for p, q, owner in candidates:
        if kind_of.get(owner) == "great_power":
            target = (p, q, owner)
            break
    if target is None and candidates:
        target = candidates[0]
    if target is None:
        print("  (no adjacent foreign province; passive fallback)",
              file=sys.stderr)
        for _ in range(max_turns):
            t = _step(g, on_battle)
            if t == "land_battle":
                return g.observation()["turn"]["economic_turn"]
            if t not in (None, "player_orders"):
                break
        return None
    p, q, enemy = target
    r = g._cmd("diplomacy_order", {"target": enemy, "kind": "declare_war"})
    if r.get("status") != "accepted":
        print("  (declare war on %s rejected: %r; passive fallback)"
              % (enemy, r), file=sys.stderr)
        for _ in range(max_turns):
            t = _step(g, on_battle)
            if t == "land_battle":
                return g.observation()["turn"]["economic_turn"]
            if t not in (None, "player_orders"):
                break
        return None
    # Let the war resolve (boycott both sides, missions reset).
    for _ in range(6):
        t = _step(g, on_battle)
        if t == "player_orders":
            break
        if t == "land_battle":
            return g.observation()["turn"]["economic_turn"]
    r = g._cmd("move_army", {"from": p, "to": q, "hostile": True})
    if r.get("status") != "accepted":
        print("  (hostile attack %d -> %d rejected: %r)"
              % (p, q, r), file=sys.stderr)
    for _ in range(max_turns):
        t = _step(g, on_battle)
        if t == "land_battle":
            return g.observation()["turn"]["economic_turn"]
        if t not in (None, "player_orders"):
            print("  (unexpected stop %r during battle drive)" % t,
                  file=sys.stderr)
            break
    return None

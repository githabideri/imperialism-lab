#!/usr/bin/env python3
"""P6 shared plumbing: the agent contract surface.

Three layers, kept separate by the brief's omniscience rule:

- `PlayerView`  -- what a player can see: exactly the routes the browser
  (static/app.js) fetches, plus the command channel. No full-state read.
  Every policy in this lane receives ONLY a PlayerView.
- `LabGame` (p5common) -- the booted gateway; the harness uses it for
  boot control and, in the lab's own measurements, the debug route
  /v1/games/local/state (the omniscient one: the full serialized core
  state, bearer-gated). Policy code never imports these helpers.
- `ReplayRecorder` -- the replay record: fixture env + build identity +
  initial-state digest + the full command sequence with request ids and
  timestamps, plus a final-state digest. `replay()` reboots a fresh
  gateway from the record's fixture and reissues the commands; the
  round-trip proof is that the final-state digest is identical.

Build identity (R08): the phase-1 build-identity receipt as served by
/v1/health — the pinned upstream commit, the expected source-tree hash,
the ordered patch hashes, the build host class — plus the exact gateway
binary's sha256 and the retail asset dir's content hash. The lab git
HEAD is recorded informationally only: it names a PRIVATE commit that is
absent from the public history, so it cannot be the tested binary's
identity.
"""
import hashlib
import json
import os
import subprocess
import time
import uuid

from p5common import LabGame  # noqa: F401

REPO = os.environ.get("IMPERIALISM_REPO", "/srv/imperialism-lab")

# The player-visible read routes: exactly the set the browser fetches
# (gateway/static/app.js), minus the session-management routes
# (new-game, setup options, checkpoint save/list/load). The debug route
# /v1/games/local/state (the full serialized core state) is NOT here:
# it is the omniscient layer the policies must not touch.
PLAYER_ROUTES = [
    "/v1/health",
    "/v1/observation/deal-book",
    "/v1/games/local/observation",
    "/v1/games/local/map",
    "/v1/games/local/capital-preview?tile=0",
    "/v1/games/local/newspaper",
    "/v1/games/local/board-of-trade",
    "/v1/games/local/city-economy",
    "/v1/games/local/city-orders",
    "/v1/games/local/civilians",
    "/v1/games/local/engineers",
    "/v1/games/local/provinces",
    "/v1/games/local/diplomacy",
    "/v1/games/local/council",
    "/v1/games/local/roster",
    "/v1/games/local/armies",
    "/v1/games/local/navy",
    "/v1/games/local/battle",
    "/v1/games/local/tactical",
    "/v1/games/local/end-report",
    "/v1/games/local/towns",
    "/v1/games/local/port-zones",
    "/v1/games/local/events",
]


def digest(value):
    """F05: sha256 over the document in serialization (insertion)
    order, not key-sorted: the gateway serializes ordered maps in the
    core's iteration order, which is continuation-significant, so the
    fingerprint must be order-sensitive to catch what sorting would
    hide."""
    return hashlib.sha256(json.dumps(value, sort_keys=False).encode()).hexdigest()


# ---------------------------------------------------------------------------
# Build identity
# ---------------------------------------------------------------------------

def _git_head():
    try:
        out = subprocess.check_output(
            ["git", "-C", REPO, "rev-parse", "HEAD"],
            stderr=subprocess.DEVNULL)
        return out.decode().strip()
    except Exception:
        return None


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_identity(health=None, gwbin=None, retail=None):
    """The exact build an agent is being run against (R08).

    The identity is the phase-1 build-identity receipt as the booted
    gateway serves it at /v1/health (its `build` object):

      upstream_pin:    the pinned core commit the source was fetched
                       from (the tree the patches apply to)
      tree:            the expected hash of the fetched tree before
                       patching (the receipt's integrity anchor)
      patches:         the ordered patch set with per-file hashes (what
                       was actually applied to that tree)
      build_host_class: which machine class built it
    plus, measured here against what is running:

      binary_sha256:   the exact gateway binary executed
      asset_sha256:    hash over (relpath, file sha256) of the whole
                       retail asset dir, sorted by relpath

    `lab_commit_at_run` is the lab repo HEAD at measurement time:
    informational provenance of the surrounding work, NOT part of the
    tested-binary identity (it names a private commit absent from the
    public history). A replay record that carries this object can be
    checked against the build receipt in receipts/ without ever
    trusting a commit name.
    """
    gwbin = gwbin or os.environ.get(
        "IMPERIALISM_GW_BIN",
        "/srv/imperialism-lab/gateway/target/release/imperialism-lab-gateway")
    retail = retail or os.environ.get("IMPERIALISM_RETAIL_DIR",
                                      "/srv/imperialism/retail")
    health = health or {}
    build = health.get("build") or {}
    file_hashes = []
    for dirpath, _dirs, files in os.walk(retail):
        for f in sorted(files):
            p = os.path.join(dirpath, f)
            file_hashes.append(
                (os.path.relpath(p, retail), _sha256_file(p)))
    file_hashes.sort()
    asset = hashlib.sha256(
        json.dumps(file_hashes, sort_keys=True).encode()).hexdigest()
    return {
        "lab_commit_at_run": _git_head(),
        "upstream_pin": build.get("upstream_pin"),
        "tree": build.get("tree"),
        "patches": build.get("patches"),
        "build_host_class": build.get("build_host_class"),
        "binary_sha256": _sha256_file(gwbin),
        "asset_sha256": asset,
    }


# ---------------------------------------------------------------------------
# The player-visible facade (policies receive only this)
# ---------------------------------------------------------------------------

class PlayerView:
    """The same observable state and legal actions a player in the
    browser has: the browser's read routes plus the command channel.

    It deliberately exposes no full-state read and no session management
    (new game, checkpoints): the policy's input is what a player sees."""

    def __init__(self, game):
        self._g = game

    # -- reads (browser routes) ------------------------------------------
    def get(self, route):
        from p4common import call
        assert route in PLAYER_ROUTES, \
            "omniscient or session route used by a policy: %r" % route
        return call(self._g.port, route, token=self._g.token)

    def health(self):
        return self.get("/v1/health")

    def observation(self):
        return self.get("/v1/games/local/observation")

    def map(self):
        return self.get("/v1/games/local/map")

    def newspaper(self):
        return self.get("/v1/games/local/newspaper")

    def deal_book(self):
        return self.get("/v1/observation/deal-book")

    def board_of_trade(self):
        return self.get("/v1/games/local/board-of-trade")

    def city_economy(self):
        return self.get("/v1/games/local/city-economy")

    def city_orders(self):
        return self.get("/v1/games/local/city-orders")

    def civilians(self):
        return self.get("/v1/games/local/civilians")

    def engineers(self):
        return self.get("/v1/games/local/engineers")

    def provinces(self):
        return self.get("/v1/games/local/provinces")

    def diplomacy(self):
        return self.get("/v1/games/local/diplomacy")

    def council(self):
        return self.get("/v1/games/local/council")

    def roster(self):
        return self.get("/v1/games/local/roster")

    def armies(self):
        return self.get("/v1/games/local/armies")

    def navy(self):
        return self.get("/v1/games/local/navy")

    def battle(self):
        return self.get("/v1/games/local/battle")

    def tactical(self):
        return self.get("/v1/games/local/tactical")

    def end_report(self):
        return self.get("/v1/games/local/end-report")

    def towns(self):
        return self.get("/v1/games/local/towns")

    def port_zones(self):
        return self.get("/v1/games/local/port-zones")

    def events(self):
        return self.get("/v1/games/local/events")

    def task(self):
        return (self.observation().get("player_task") or {}).get("task")

    def turn(self):
        return self.observation().get("turn") or {}

    def legal_actions(self):
        return self.observation().get("legal_actions") or []

    def pending_decision(self):
        return self.observation().get("pending_decision")

    # -- writes (the command channel; the same POST the browser uses) ----
    def cmd(self, action, args=None, request_id=None):
        from p4common import call
        rid = request_id or (action + "-" + uuid.uuid4().hex[:12])
        r = call(self._g.port, "/v1/games/local/commands",
                 {"action": action, "args": args or {},
                  "request_id": rid},
                 token=self._g.token)
        if self.recorder is not None:
            self.recorder.note(action, args, r, rid)
        return r

    # the recorder is attached by the harness (None for plain runs)
    recorder = None

    # convenience wrappers used by several policies
    def treasury(self):
        """The player's money, from the city-economy view (player words)."""
        ce = self.city_economy()
        for key in ("treasury", "money", "cash"):
            if isinstance(ce.get(key), (int, float)):
                return ce[key]
        m = ce.get("money")
        if isinstance(m, dict):
            for key in ("treasury", "cash", "balance"):
                if isinstance(m.get(key), (int, float)):
                    return m[key]
        return None

    def human_nation(self):
        return self.turn().get("human_nation")

    def place_capital(self):
        """Place the capital at the first legal site the core accepts
        (deterministic: fixed tile scan, the core's own preview oracle).
        Boot setup, not policy choice — the same for every policy."""
        g = self._g
        if self.task() != "capital_selection":
            return False
        buildable = {"plains", "farmland", "forest", "desert"}
        human = self.human_nation()
        for t in self.map().get("tiles") or []:
            if t.get("owner") != human or t.get("terrain") not in buildable:
                continue
            from p4common import call
            if not call(g.port,
                        "/v1/games/local/capital-preview?tile=%d" % t["i"],
                        token=g.token).get("legal"):
                continue
            r = self.cmd("confirm_capital_site", {"tile": t["i"]})
            if r.get("status") == "accepted":
                return True
        raise RuntimeError("no legal capital site found")


# ---------------------------------------------------------------------------
# The replay record
# ---------------------------------------------------------------------------

RECORD_FORMAT = "imperialism-lab-replay/v1"


def fixture_env_dict(mode, nation=None, seed_text=None, clock=0,
                     difficulty="normal", scenario_id=None):
    """The exact boot env tuple of a fixture (what a fresh boot must
    reproduce; mode/seed env is ignored when the record restores from a
    checkpoint document, but the tuple is still recorded for provenance)."""
    d = {"mode": mode}
    if mode == "random":
        d.update(nation=nation, seed_text=seed_text, clock=clock,
                 difficulty=difficulty)
    elif mode == "scenario":
        d.update(scenario_id=scenario_id)
        if nation is not None:
            d["nation"] = nation
    return d


class ReplayRecorder:
    """Captures everything a replay needs: the fixture, the build
    identity, the initial state digest (full-state debug read, lab
    layer only), and every command with its request id, timestamp and
    outcome. The record is machine-readable JSON."""

    def __init__(self, fixture, build, initial_digest, initial_revision,
                 initial_turn, initial_phase):
        self.fixture = fixture
        self.build = build
        self.initial = {
            "state_sha256": initial_digest,
            "revision": initial_revision,
            "economic_turn": initial_turn,
            "phase": initial_phase,
        }
        self.commands = []
        self._started = time.time()

    def note(self, action, args, response, request_id):
        body = response.get("body") if isinstance(response, dict) else None
        self.commands.append({
            "seq": len(self.commands) + 1,
            "ts": round(time.time() - self._started, 3),
            "action": action,
            "args": args or {},
            "request_id": request_id,
            "http_status": (response or {}).get("http_status", 200),
            "accepted": (response or {}).get("status") == "accepted",
            "error": (response or {}).get("error"),
            "stop_after": (body or {}).get("stop_after")
            if isinstance(body, dict) else None,
        })

    def finalize(self, final_digest, final_revision, final_turn, final_phase,
                 final_stop=None):
        self.final = {
            "state_sha256": final_digest,
            "revision": final_revision,
            "economic_turn": final_turn,
            "phase": final_phase,
            "last_stop": final_stop,
        }

    def to_document(self):
        return {
            "format": RECORD_FORMAT,
            "created": int(time.time()),
            "fixture": self.fixture,
            "build": self.build,
            "initial": self.initial,
            "commands": self.commands,
            "final": getattr(self, "final", None),
        }


def load_record(path):
    with open(path) as f:
        doc = json.load(f)
    if doc.get("format") != RECORD_FORMAT:
        raise SystemExit("not a %s document: %s" % (RECORD_FORMAT, path))
    return doc


def boot_fixture(fixture, port, ckdir=None):
    """Boot a fresh gateway exactly as the record's fixture says.

    Guards: (1) the port must be free first (a health answer means
    another gateway instance owns it - usually an orphan of a dead
    runner - and booting on top of it fails obscurely later, because
    health is public but every state route is token-gated); (2) the
    process is killed on interpreter exit, so a crashed runner can
    never leak a gateway into the next run."""
    from p4common import call
    pre = call(port, "/v1/health")
    if pre.get("ok"):
        raise SystemExit("FAIL: port %d is already served by a gateway "
                         "instance (orphan?); the declared port must be "
                         "free" % port)
    g = None
    if fixture["mode"] == "random":
        # F19: the retail seed is TEXT. The old int() coercion made
        # "042" and "42" the same fixture and dropped any non-numeric
        # seed identity; the env parser takes the string as-is.
        g = LabGame(port, nation=fixture.get("nation", 2),
                    seed=fixture.get("seed_text", "42"),
                    clock=fixture.get("clock", 0),
                    difficulty=fixture.get("difficulty", "normal"),
                    mode="random", shared_ckdir=ckdir)
    elif fixture["mode"] == "scenario":
        # F19: the declared scenario nation is forwarded (it was
        # recorded but silently dropped, so a replay could boot a
        # different nation than the fixture record claims).
        g = LabGame(port, scenario_id=fixture["scenario_id"],
                    nation=fixture.get("nation", 2),
                    shared_ckdir=ckdir)
    else:
        raise SystemExit("unknown fixture mode %r" % fixture["mode"])
    import atexit
    atexit.register(g.kill)
    return g


def initial_fingerprint(g):
    """Boot-time identity of a fresh game: the full-state digest (lab
    layer), the revision and the turn/phase. A replay must match this
    before the first command (fresh-boot determinism)."""
    st = g.full_state()
    from p4common import call
    obs = call(g.port, "/v1/games/local/observation", token=g.token)
    return (digest(st), obs.get("revision"),
            (obs.get("turn") or {}).get("economic_turn"),
            (obs.get("turn") or {}).get("phase"))


def state_digest_of(g):
    return digest(g.full_state())


# ---------------------------------------------------------------------------
# Campaign driving (harness layer, shared by the policies)
# ---------------------------------------------------------------------------

# player_task values that end a campaign (observation.rs player_task)
TERMINAL_TASKS = ("victory", "player_eliminated", "great_power_loss",
                  "session_ended")

# stops the default walker closes the same way for every policy: the
# neutral informational stops plus the terminal close chain
NEUTRAL_CLOSERS = {
    "newspaper": ("close_newspaper", {"music": False}),
    "deal_book": ("close_turn_deal_book", {}),
    "council_of_governors": ("close_council_of_governors", {}),
    "opening_cinematic": ("close_opening_cinematic", {}),
    "decade_cinematic": ("close_opening_cinematic", {}),
    "technology_report": ("acknowledge_technology_report", {}),
    "post_combat_reports": ("close_post_combat_reports", {}),
    "victory": ("close_opening_cinematic", {}),
    "player_eliminated": ("close_opening_cinematic", {}),
    "great_power_loss": ("acknowledge_great_power_loss", {}),
    "game_score": ("close_game_score", {}),
    "high_scores": ("close_high_scores", {}),
}


def is_poisoned(response):
    return isinstance(response, dict) and response.get("error") in (
        "poisoned", "core_panic")


class BasePolicy:
    """The shared decision loop. A policy overrides `turn` (its orders on
    the player-orders screen) and, if it cares, `answer_stop` (its calls
    on pending decisions). The default stop answers are the neutral, or
    peace-preserving, choices: refuse trade offers and war joins, accept
    only peace-family diplomacy offers, close information stops, resolve
    battles in the core's named modes, and close the terminal chain.

    A policy's decision input is a PlayerView only. The harness keeps a
    separate LabGame handle for boot control and scoring (the omniscient
    layer); the two never mix."""

    name = "base"
    objective = "(abstract)"
    horizon = 40

    def __init__(self, view):
        self.turn_count = 0
        self.rejections = {}  # error class -> count (refusals hit)
        self.view = view
        self.began(view)

    def began(self, view):
        """Called once before the first turn (record starting metrics)."""

    # -- decision points --------------------------------------------------
    def turn(self, view):
        """The player-orders screen: issue this policy's standing orders.
        Called exactly once per player turn."""

    def answer_stop(self, view, task, decision):
        """A pending stop other than player_orders/terminal. Returns
        True if it was answered. The default: the neutral/peaceful
        walk (documented above); battle stops resolve in the core's
        named modes (tactical-delegated land, strategic navy)."""
        if task in NEUTRAL_CLOSERS:
            action, args = NEUTRAL_CLOSERS[task]
            self._cmd_checked(view, action, args)
            return True
        if task == "town_naming":
            self._cmd_checked(view, "name_pending_town",
                              {"use_suggestion": True})
            return True
        if task == "capital_selection":
            view.place_capital()
            return True
        if task == "land_battle":
            self._cmd_checked(view, "resolve_land_battle", {})
            return True
        if task == "naval_battle":
            self._cmd_checked(view, "resolve_naval_battle", {})
            return True
        if task == "trade_offer":
            self._cmd_checked(view, "answer_trade_offer",
                              {"quantity": 0, "stop_buying": False})
            return True
        if task == "diplomacy_offer":
            return self._default_diplomacy_offer(view, decision)
        if task == "diplomacy_war_join":
            self._cmd_checked(view, "answer_diplomacy_war_join",
                              {"accept": False})
            return True
        return False

    def _default_diplomacy_offer(self, view, decision):
        """Default diplomacy call: accept peace-family proposals, refuse
        the rest. The card carries what the core will do for each
        answer, so the decision is on player-visible terms."""
        policy = (decision or {}).get("raw", {}).get("policy", "")
        kind = (decision or {}).get("kind", "")
        accept = kind == "diplomacy_offer" and policy in (
            "peace_treaty", "non_aggression_pact", "peace")
        self._cmd_checked(view, "answer_diplomacy_offer", {"accept": accept})
        return True

    def _cmd_checked(self, view, action, args):
        r = view.cmd(action, args)
        if is_poisoned(r):
            raise RuntimeError("%s poisoned the session: %r" % (self.name, r))
        err = r.get("error")
        if err:
            self.rejections[err] = self.rejections.get(err, 0) + 1
        return r

    # -- scoring -----------------------------------------------------------
    def score(self, view, harness):
        """Called at end of run. `harness` is the omniscient-side
        measurements dict (lab layer, not decision input). Returns the
        result row for the report."""
        raise NotImplementedError


def drive_campaign(view, policy, horizon=None, on_turn=None):
    """Run one policy's campaign: `horizon` player turns (or the policy's
    own) or a terminal stop, whichever comes first. The policy's stop
    answers are used for every pending decision; the walker itself adds
    nothing invisible. Returns a summary dict.

    Turn accounting (R08): a completed turn is an OBSERVED economic-turn
    transition, counted from the run's first observation (`last_seen` is
    initialized from it, so the first finish must actually move the
    observed turn before it counts). `summary["turns"]` is the number of
    observed transitions on EVERY exit path. `summary["outcome"]`
    distinguishes the exits: `horizon` (the horizon's turn was fully
    resolved, see below), `terminal:<task>` (the campaign ended in the
    core's own end state), `stalled` (an unexplained stall: finishes
    that never move the observed turn, or the step budget exhausted —
    a verification failure, never a result).

    Final boundary (R08): the horizon is reached at the Nth observed
    transition, which happens MID-turn (at the first stop after the
    economic tick). The old code stopped there, so the final state
    digest of 16 of 18 records caught the turn with its deal book /
    trade offer / battle still pending — the last action's resolution
    was not in the recorded final state. The final boundary is now the
    FIRST STABLE boundary after the Nth transition: the walker keeps
    answering the horizon turn's remaining stops (no further
    finish_player_orders is issued) until PlayerOrders or a terminal
    stop. At that point every action of the Nth turn is resolved, and
    "N ticks" means N fully resolved player turns. The observed final
    economic turn is recorded in the run's final fingerprint.

    `on_turn(n)` (harness hook, lab layer only) is invoked right after
    each observed transition so the harness can take its per-turn
    measurements (the unit roster history for the loss metric)."""
    horizon = horizon or policy.horizon
    if view.task() == "capital_selection":
        view.place_capital()
    summary = {"policy": policy.name, "objective": policy.objective,
               "horizon": horizon, "turns": 0, "terminal": None,
               "outcome": None}
    max_steps = 600
    completed = 0
    finish_rejects = 0
    player_orders_streak = 0
    # R08: initialize from the run's first observation — the first
    # finish only counts if it moves the observed turn.
    last_seen = (view.observation().get("turn") or {}).get("economic_turn")
    in_drain = False  # after the horizon transition: stops only, no finish
    for _ in range(max_steps):
        t = view.task()
        if t in TERMINAL_TASKS:
            summary["terminal"] = (completed, t)
            summary["outcome"] = "terminal:%s" % t
            break
        if t == "player_orders":
            if completed >= horizon:
                # The final boundary: the horizon turn's stops are all
                # resolved (we only arrive here after walking them)
                # and no further turn is started.
                summary["outcome"] = "horizon"
                break
            if not in_drain:
                policy.turn(view)
                policy._cmd_checked(view, "finish_player_orders",
                                    {"turn_alerts": False})
                seen = (view.observation().get("turn") or {}).get(
                    "economic_turn")
                if seen is not None and (last_seen is None
                                         or seen > last_seen):
                    completed += 1
                    policy.turn_count += 1
                    last_seen = seen
                    player_orders_streak = 0
                    if on_turn is not None:
                        on_turn(completed)
                    if completed >= horizon:
                        # R08: do NOT stop here — this turn's stops
                        # (deal book, offers, battles) are still
                        # pending. Keep walking until the boundary.
                        in_drain = True
                else:
                    finish_rejects += 1
                    player_orders_streak += 1
                    if player_orders_streak >= 4:
                        summary["stalled"] = True
                        summary["stall_reason"] = (
                            "finish_player_orders issued %d times at the "
                            "PlayerOrders boundary with no observed "
                            "economic-turn transition (last seen %r)"
                            % (finish_rejects, last_seen))
                        summary["outcome"] = "stalled"
                        break
            continue
        if t is None:
            # the driver parked with no decision (campaign_in_progress);
            # the only way through it is the advance nudge, which the
            # drain needs just as much (the horizon turn's phases may
            # park between stops)
            policy._cmd_checked(view, "advance", {})
            player_orders_streak = 0
            continue
        if not policy.answer_stop(view, t, view.pending_decision()):
            # the policy declined to answer; nudge the driver
            policy._cmd_checked(view, "advance", {})
            player_orders_streak = 0
            continue
        player_orders_streak = 0
    if summary["outcome"] is None:
        # R08: the step budget is gone with neither horizon nor a
        # terminal: that is an unexplained stall, a verification
        # failure, not a result. (The old guard here checked
        # `"terminal" not in summary`, but the key is initialized on
        # every run, so it never fired.)
        summary["stalled"] = True
        summary["stall_reason"] = (
            "step budget exhausted with no terminal stop and horizon "
            "not reached (%d observed turns)" % completed)
        summary["outcome"] = "stalled"
    summary["turns"] = completed
    summary["turn_attempts_refused"] = finish_rejects
    summary["rejections"] = policy.rejections
    return summary

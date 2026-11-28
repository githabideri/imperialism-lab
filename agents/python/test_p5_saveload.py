#!/usr/bin/env python3
"""P5 lane 9 (patch 0007, work item) — scenario save/load
regression on the 1820 'Recovery of France' scenario (s0), the
game class whose pre-seeded missions broke checkpoint restore.

Procedure (all boots legitimate; no state injection):
  A  control: boot s0, place capital, WARM turns, then CONT turns;
     record the state digest at the boundary tick and after the
     continuation.
  B  source:  boot s0 identically, play to the same boundary tick,
     save a checkpoint through the gateway's own save endpoint,
     kill.
  C  restore: boot a FRESH gateway, load B's checkpoint, verify
     the restored state digest equals the saved one, then play
     the same CONT turns.

  A2  (boot-determinism probe): a second fresh boot driven
     identically to A; if fresh scenario boots are deterministic,
     A's continuation digest must equal C's. If they are not
     deterministic (the scenario boot may ignore the seed), the
     criterion is adapted and reported: two independent
     restore-and-continue boots (C and C2) must match each
     other, which proves the restore+continuation path itself is
     deterministic given the saved state.

No step may poison the gateway (checked after every command).

Ports: 8653 (A), 8654 (B + A2), 8655 (C) — declared for this
lane; C2 reuses 8655 after C is killed.
"""
import json
import os
import sys

def decide(boots_deterministic, da_c, dc_c, dc2_c=None):
    """F02-strict verdict for the save/restore exactness test.

    A PASS requires the restored continuation to equal the uninterrupted
    control.  Where fresh boots are not bit-identical, the control
    comparison is not valid; agreement of two independent restores is
    then a documented finding, and it must never be printed as a claim
    that the continuation matched the control.
    Returns (status, text) with status in {"pass", "fail", "finding"}.
    """
    if boots_deterministic:
        if da_c == dc_c:
            return ("pass",
                    "unbroken control continuation == restored "
                    "continuation (fresh boots deterministic)")
        return ("fail",
                "exact restore diverged from the uninterrupted control "
                "(A=%s C=%s)" % (da_c[:16], dc_c[:16]))
    if dc2_c is None or dc_c != dc2_c:
        return ("fail",
                "two independent restores diverge (C=%s C2=%s)"
                % (dc_c[:16], (dc2_c or "missing")[:16]))
    return ("finding",
            "documented: fresh scenario boots are not bit-identical; "
            "restored continuation is exact within the restore family "
            "(C==C2) and is not comparable to the uninterrupted control")


def _selftest():
    """The gate must reject the failure modes it exists to catch."""
    x, y, z = "a" * 32, "b" * 32, "c" * 32
    assert decide(True, x, x)[0] == "pass"
    assert decide(True, x, y)[0] == "fail", \
        "must fail: deterministic boots, control diverged"
    assert decide(True, x, y, z)[0] == "fail", \
        "must fail: deterministic boots, control diverged (C2 irrelevant)"
    assert decide(False, x, y, z)[0] == "fail", \
        "must fail: restore family diverged"
    assert decide(False, x, y, y)[0] == "finding"
    print("SELFTEST: save/restore verdict logic rejects false success")


if "--selftest" in sys.argv:
    _selftest()
    sys.exit(0)


from p5common import LabGame

PORT_A = 8653
PORT_B = 8654
PORT_C = 8655
WARM = 5        # turns before the checkpoint boundary
CONT = 8        # continuation turns after the boundary


def check(g, r, label):
    if isinstance(r, dict) and r.get("error") in ("poisoned", "core_panic"):
        line = None
        try:
            for l in open(g.errlog).read().splitlines():
                if "panicked at" in l:
                    line = l.strip()
        except Exception:
            pass
        raise SystemExit("FAIL: %s poisoned: %s %s"
                         % (label, json.dumps(r)[:160], line or ""))


def drive(g, label, to_warm=True, cont=0):
    """Play WARM turns (or to the boundary), return the digest at
    the boundary; then play cont turns and return both digests."""
    if to_warm:
        for i in range(WARM):
            check(g, g._cmd("finish_player_orders",
                            {"turn_alerts": False}), label)
            if not g.drain_to_player_orders():
                raise SystemExit("FAIL: %s drain stalled at %r"
                                 % (label, g.task()))
    d_boundary = g.state_digest()
    for i in range(cont):
        check(g, g._cmd("finish_player_orders",
                        {"turn_alerts": False}), label)
        if not g.drain_to_player_orders():
            raise SystemExit("FAIL: %s drain stalled at %r"
                             % (label, g.task()))
    return d_boundary, g.state_digest()


def boot_s0(port, ckdir=None):
    g = LabGame(port, scenario_id=0, shared_ckdir=ckdir)
    if g.task() == "capital_selection":
        g.place_capital()
    return g


def main():
    print("P5 lane 9: scenario save/load regression (patch 0007; "
          "s0 'Recovery of France 1820', ports %d-%d)"
          % (PORT_A, PORT_C))

    # A: control boot (warm + continuation)
    a = boot_s0(PORT_A)
    try:
        da_b, da_c = drive(a, "A", cont=CONT)
        print("  A  control:  boundary=%s continuation=%s (tick %d)"
              % (da_b[:12], da_c[:12],
                 a.full_state()["turn"]["economic_turn"]))
    finally:
        a.kill()

    # B: source boot (warm only), then save
    b = boot_s0(PORT_B)
    try:
        db_b, _ = drive(b, "B", cont=0)
        saved = b.checkpoint_save()
        name = os.path.basename(saved)
        raw = json.load(open(saved))
        saved_state_digest = None
        import hashlib
        saved_state_digest = hashlib.sha256(
            json.dumps(raw["state"], sort_keys=True).encode()
        ).hexdigest()
        print("  B  source:   boundary=%s (doc state=%s, tick %d)"
              % (db_b[:12], saved_state_digest[:12],
                 b.full_state()["turn"]["economic_turn"]))
        # dedicated restore dir: the fixture must not share a directory
        # with any LabGame that rmtree's its own ckdir on construction
        # (A2's ctor would wipe B's file out from under a later C2 load)
        import shutil
        fixdir = os.path.join("/tmp", "p5_saveload_fix_%d" % os.getpid())
        shutil.rmtree(fixdir, ignore_errors=True)
        os.makedirs(fixdir)
        shutil.copy(saved, os.path.join(fixdir, name))
        b.kill()
    finally:
        b.kill()

    # C: fresh gateway, load, verify restore identity, continue
    c = LabGame(PORT_C, shared_ckdir=fixdir)
    try:
        load = c.checkpoint_load(name)
        check(c, load, "C")
        assert not load.get("error"), \
            "FAIL: scenario checkpoint did not load: %s" % json.dumps(load)
        dc_b, dc_c = drive(c, "C", to_warm=False, cont=CONT)
        c_tick = c.full_state()["turn"]["economic_turn"]
        print("  C  restore:  restored=%s continuation=%s (tick %d)"
              % (dc_b[:12], dc_c[:12], c_tick))
        assert dc_b == db_b, \
            "FAIL: restored state digest differs from the saved one"
        print("  C  restore identity: MATCH")
    finally:
        c.kill()

    # A2: boot-determinism probe
    a2 = boot_s0(PORT_B)
    try:
        da2_b, da2_c = drive(a2, "A2", cont=CONT)
        a2_tick = a2.full_state()["turn"]["economic_turn"]
        print("  A2 second boot: boundary=%s continuation=%s (tick %d)"
              % (da2_b[:12], da2_c[:12], a2_tick))
    finally:
        a2.kill()

    boots_deterministic = (da_b == da2_b) and (da_c == da2_c)
    dc2_c = None
    if not boots_deterministic:
        c2 = LabGame(PORT_C, shared_ckdir=fixdir)
        try:
            check(c2, c2.checkpoint_load(name), "C2")
            _, dc2_c = drive(c2, "C2", to_warm=False, cont=CONT)
        finally:
            c2.kill()
    status, verdict = decide(boots_deterministic, da_c, dc_c, dc2_c)
    print("VERDICT: %s" % verdict)
    if status == "fail":
        raise SystemExit("FAIL: %s" % verdict)
    if status == "finding":
        print("RESULT: %s" % verdict)
    else:
        print("PASS: s0 scenario checkpoint restores on a fresh gateway "
              "and the continuation matches the control")


if __name__ == "__main__":
    main()

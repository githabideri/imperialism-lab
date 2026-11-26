#!/usr/bin/env python3
"""P5 lane 5 — save/load reliability: midgame restore continuation,
post-restore identity, and explicit compatibility errors.

1. Midgame restore: boot the standard fixture, play 5 turns, save at
   the PlayerOrders boundary; kill the gateway (our own child); boot a
   FRESH gateway (new process, same checkpoint dir) and load the save;
   the loaded state digest must equal the digest at save time (the
   exact-continuation contract), and two more turns must advance
   cleanly after the restore.

2. Post-restore identity: load the same save into a gateway booted for
   a DIFFERENT nation; the session identity must come from the save
   (the loaded game's player), not from the boot parameter — the
   observation's human_nation is asserted against the save's.

3. Explicit save/load compatibility errors — every one must be a clean
   JSON error (no 500, no process death; health stays ok afterwards):
   * missing name / malformed name (path traversal);
   * nonexistent checkpoint name;
   * a corrupt file (garbage bytes);
   * an unsupported version field;
   * a checkpoint not saved at the PlayerOrders boundary (phase != 5);
   * a structurally valid state that fails the core's own deserialize
     (a nation id out of range in the injected field).
"""
import json
import os
import sys

from p5common import LabGame, call

PORT = 8646
SIDE = os.environ.get("P5_SIDECAR", "")
CKDIR = os.path.join("/tmp", "p5gw-%d" % os.getpid(), "ck8646")


def make_save():
    g = LabGame(PORT, shared_ckdir=CKDIR)
    for _ in range(5):
        if not g.advance_one_turn():
            break
    path = g.checkpoint_save()
    name = g.checkpoint_name(path)
    digest = g.state_digest()
    human = g.observation()["turn"]["human_nation"]
    g.kill()
    return name, path, digest, human


def restore_and_continue(name, boot_nation=2):
    g = LabGame(PORT, nation=boot_nation, shared_ckdir=CKDIR)
    load = g.checkpoint_load(name)
    if load.get("error"):
        g.kill()
        raise SystemExit("FAIL: restore load: %r" % load)
    digest = g.state_digest()
    human = g.observation()["turn"]["human_nation"]
    ok = True
    for _ in range(2):
        if not g.advance_one_turn():
            ok = False
            break
    g.kill()
    return digest, human, ok


def expect_error(label, g, name, want_errors, want_status=None):
    r = g.checkpoint_load(name)
    code = r.get("http_status")
    if want_status and code != want_status:
        raise SystemExit("FAIL: %s: status %s, want %s (%r)"
                         % (label, code, want_status, r))
    if r.get("error") not in want_errors:
        raise SystemExit("FAIL: %s: error %r not in %r (full %r)"
                         % (label, r.get("error"), want_errors, r))
    print("  %s -> %s %s" % (label, code, r.get("error")))


def main():
    print("P5 lane 5: save/load reliability")
    os.makedirs(CKDIR, exist_ok=True)
    name, path, digest, human = make_save()
    print("  save %s (digest %s, human %s)" % (name, digest[:16], human))

    # 1. restore continuation
    digest2, human2, ok = restore_and_continue(name)
    assert digest == digest2, \
        "restore digest mismatch: %s vs %s" % (digest[:16], digest2[:16])
    assert ok, "turns did not advance after restore"
    print("  restore: identical state digest; 2 turns advanced")

    # 2. post-restore identity
    _, human3, ok3 = restore_and_continue(name, boot_nation=4)
    print("  restore into a boot for nation 4: session human is %s"
          % human3)
    assert human3 == human, \
        "post-restore identity: expected the save's player %s, got %s" \
        % (human, human3)
    print("  identity follows the save (the loaded game's player)")

    # 3. explicit errors
    g = LabGame(PORT, shared_ckdir=CKDIR)
    try:
        expect_error("malformed name", g, "../x.json",
                     ("validation",), 422)
        expect_error("missing name", g, "", ("validation",), 422)
        expect_error("nonexistent", g, "nope-%s.json" % 1,
                     ("not_found",), 404)
        # corrupt file
        p = os.path.join(CKDIR, "corrupt-%d.json" % os.getpid())
        open(p, "w").write("this is not json at all {{{")
        expect_error("corrupt file", g, os.path.basename(p),
                     ("bad_checkpoint",), 422)
        # unsupported version
        doc = json.load(open(path))
        doc["version"] = 3
        p = os.path.join(CKDIR, "badver-%d.json" % os.getpid())
        json.dump(doc, open(p, "w"))
        expect_error("bad version", g, os.path.basename(p),
                     ("unsupported_version",), 422)
        # wrong boundary
        doc = json.load(open(path))
        doc["phase"] = 9
        p = os.path.join(CKDIR, "badphase-%d.json" % os.getpid())
        json.dump(doc, open(p, "w"))
        expect_error("wrong boundary", g, os.path.basename(p),
                     ("wrong_boundary",), 409)
        # out-of-range nation id inside the state (the core's own
        # bounded deserializer rejects it)
        doc = json.load(open(path))
        doc["state"]["diplomacy"]["last_processed_nation"] = 99
        p = os.path.join(CKDIR, "bados-%d.json" % os.getpid())
        json.dump(doc, open(p, "w"))
        expect_error("out-of-range id", g, os.path.basename(p),
                     ("bad_checkpoint", "bad_state", "state_rejected"),
                     422)
        # the gateway must still be healthy after all of that
        h = call(g.port, "/v1/health", token=g.token)
        assert h.get("ok"), "gateway unhealthy after error cases: %r" % h
        print("  gateway healthy after all error cases")
    finally:
        g.kill()

    print("PASS: restore continuation exact; identity follows the save; "
          "all six error classes clean")
    if SIDE:
        with open(SIDE, "a") as f:
            f.write(json.dumps({
                "lane": "reliability",
                "save": name,
                "digest": digest,
                "human": human,
                "identity_follows_save": True,
            }) + "\n")


if __name__ == "__main__":
    main()

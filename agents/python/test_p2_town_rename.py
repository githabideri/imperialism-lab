#!/usr/bin/env python3
"""P2 town-rename lane: the rename tool, exercised end to end.

  D1  the tool builds (the build script produced the binary) and its
      --selftest passes: rename-only diffs are permitted, unrelated
      field changes and key reorders are refused.
  D2  end to end on a real fixture: a scenario s1 (historical, so the
      map carries the retail placeholder town names) is booted, a v2
      checkpoint is saved, and the tool renames every placeholder town
      with the core's own generator advancing the document's
      town_names LCG stream. The tool's own verification gate must
      pass (only the renamed names + the LCG stream may differ).
  D3  the RENAMED document boots: the single validating decoder
      accepts it (the LCG stream state is part of the serialized
      state, so the continuation stays exact), and two independent
      boots of the renamed document with the same action sequence
      produce byte-identical state digests (the LCG stream continues
      deterministically from the renamed state).

Usage: test_p2_town_rename.py <port>
"""
import json
import os
import subprocess
import sys

import p5common as P
from p5common import LabGame, call

TOOL = os.environ.get(
    "IMPERIALISM_TOWN_RENAME_BIN",
    "/srv/imperialism-lab/tools/town-rename/target/release/town-rename")

PASS = []
FAIL = []


def check(label, cond, detail=""):
    if cond:
        PASS.append(label)
        print("PASS %s %s" % (label, detail))
    else:
        FAIL.append(label)
        print("FAIL %s %s" % (label, detail))


def town_names(node):
    out = set()

    def walk(n):
        if isinstance(n, dict):
            for k, v in n.items():
                if k == "name" and isinstance(v, str):
                    out.add(v)
                else:
                    walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)

    walk(node)
    return out


def main():
    port = int(sys.argv[1])

    # D1: the selftest exercises the verification gate in memory.
    check("D1-tool-exists", os.path.isfile(TOOL), "tool %s" % TOOL)
    if os.path.isfile(TOOL):
        p = subprocess.run([TOOL, "--selftest"],
                           capture_output=True, timeout=120)
        out = p.stdout.decode(errors="replace")
        check("D1-selftest", p.returncode == 0
              and out.count("PASS") >= 3 and "FAIL" not in out,
              "rc %r\n%s" % (p.returncode, out[-600:]))
    else:
        check("D1-selftest", False, "skipped: no binary")

    # D2/D3: the real fixture path.
    g = LabGame(port, nation=2, scenario_id=1)
    try:
        g.place_capital()
        g.advance_one_turn()
        save = call(port, "/v1/games/local/checkpoint",
                    body={}, method="POST", token=g.token)
        path = save.get("path")
        check("D2-save", bool(path), "save -> %r" % (save,))
        doc = json.load(open(path))

        names_before = town_names(doc.get("state", {}))
        placeholders = [n for n in names_before
                        if n in ("FrogCity", "Frog City")]
        check("D2-placeholders-present", len(placeholders) >= 1,
              "%d placeholder names (e.g. %r)"
              % (len(placeholders), sorted(placeholders)[:4]))

        in_path = path
        if not placeholders:
            # Controlled variant: mark one town as a placeholder in a
            # copy the tool reads (the tool validates that nothing but
            # names + the LCG stream change, so the controlled mark is
            # itself caught if the gate regresses).
            doc2 = json.loads(json.dumps(doc))
            majors = doc2["state"]["nations"]["majors"]
            marked = False
            for k, m in majors.items():
                for t, town in (m.get("towns") or {}).items():
                    if town.get("name"):
                        town["name"] = "FrogCity"
                        marked = True
                        break
                if marked:
                    break
            check("D2-controlled-mark", marked,
                  "no town name found to mark in %r" % path)
            in_path = os.path.join(g.ckdir, "p2-rename-input.json")
            with open(in_path, "w") as f:
                json.dump(doc2, f)

        out_path = os.path.join(g.ckdir, "p2-rename-output.json")
        p = subprocess.run([TOOL, in_path, out_path],
                           capture_output=True, timeout=300)
        out = p.stdout.decode(errors="replace")
        err = p.stderr.decode(errors="replace")
        check("D2-tool-runs", p.returncode == 0,
              "rc %r stdout %r stderr %r"
              % (p.returncode, out[-300:], err[-300:]))
        check("D2-tool-verified", "verified:" in out, out[-300:])
        if p.returncode == 0:
            before_doc = json.load(open(in_path))
            after_doc = json.load(open(out_path))
            names_after = town_names(after_doc.get("state", {}))
            check("D2-placeholders-gone",
                  "FrogCity" not in names_after
                  and "Frog City" not in names_after,
                  "after-names sample %r" % (sorted(names_after)[:8],))
            lcg_before = before_doc.get("state", {}).get("rng", {}) \
                .get("town_names")
            lcg_after = after_doc.get("state", {}).get("rng", {}) \
                .get("town_names")
            check("D2-lcg-stream-advanced", lcg_before != lcg_after,
                  "town_names before %r after %r" % (lcg_before, lcg_after))

            # D3: the renamed document boots (the SAME validating
            # decoder runs at boot) and stays deterministic across
            # two independent processes. The fixture gateway's job is
            # done, so it yields its lane port; the renamed document
            # is copied to a stable path the LabGame ckdir teardown
            # cannot touch.
            persist = os.path.join(P.CHUNK, "p2-rename-persist-%d.json"
                                   % os.getpid())
            os.makedirs(P.CHUNK, exist_ok=True)
            with open(persist, "w") as f:
                f.write(open(out_path).read())
            g.kill()
            g = None
            b1 = LabGame(port, nation=2, seed=42, clock=0,
                         extra_env={"IMPERIALISM_CHECKPOINT": persist})
            b1.drain_to_player_orders()
            boot_digest = b1.state_digest()
            b1.advance_one_turn()
            turn_digest = b1.state_digest()
            b1.kill()
            check("D3-boot-rename", boot_digest is not None,
                  "boot digest %s" % boot_digest)
            b2 = LabGame(port, nation=2, seed=42, clock=0,
                         extra_env={"IMPERIALISM_CHECKPOINT": persist})
            b2.drain_to_player_orders()
            boot_digest2 = b2.state_digest()
            b2.advance_one_turn()
            turn_digest2 = b2.state_digest()
            b2.kill()
            check("D3-boot-identical", boot_digest == boot_digest2,
                  "boot1 %s boot2 %s" % (boot_digest, boot_digest2))
            check("D3-turn-deterministic", turn_digest == turn_digest2,
                  "after-one-turn boot1 %s boot2 %s"
                  % (turn_digest, turn_digest2))
    finally:
        if g is not None:
            g.kill()

    print("== D: %d passed, %d failed ==" % (len(PASS), len(FAIL)))
    for f in FAIL:
        print("  FAILED: %s" % f)
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()

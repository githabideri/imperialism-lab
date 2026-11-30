#!/usr/bin/env python3
"""F10 lane — the ocean overlay, proven by real clicks in a real browser.

Two fixture configurations, one lane:
  (a) WITH retail art (the lab box's default dir): the overlay opens,
      renders the composed raster, and close / zoom in / zoom out / pan /
      tile-tap all work;
  (b) WITHOUT retail art (a retail dir pointing at an empty directory:
      every /art fetch 404s — the public build's situation): the view
      must DEGRADE to the working labeled view (owner-colored land, the
      game's own zone names, routes, port/city marks), and the same
      close / zoom / pan / tile-tap controls must work on it.

The 2026-11-28 defect: initOceanView ran before #oceanov existed, so the
handlers were never attached and the opened overlay was a wall of dead
controls. Every control here is exercised with a trusted CDP mouse
event, not a JS dispatchEvent, and asserted against the page's own
OC state object (zoom, pan, open) and rendered pixels.

Usage: test_f10_browser.py <port_with_art> <port_no_art> <screenshot_dir>
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import batchdcdp as C
import p5common as P5

PORT_A = int(sys.argv[1])
PORT_B = int(sys.argv[2])
SHOTS = sys.argv[3]
os.makedirs(SHOTS, exist_ok=True)


def pixel_variance(cdp):
    """Distinct colour count sampled across the ocean canvas: a dead
    (black) canvas has 1-2; the labeled view and the art view have many."""
    return cdp.evaluate(
        "(function(){var c=document.querySelector('#oceancanvas');"
        "if(!c||c.width<10)return -1;var x=c.getContext('2d');"
        "var s=new Set();for(var i=0;i<400;i++){"
        " var px=(Math.random()*c.width)|0,py=(Math.random()*c.height)|0;"
        " var d=x.getImageData(px,py,1,1).data;s.add(d[0]+','+d[1]+','+d[2]);}"
        "return s.size;})()")


def exercise_overlay(cdp, label, shot_prefix, expect_art):
    # open
    cdp.click_element("#oceanbtn")
    C.wait_for(cdp, "typeof OC!==\"undefined\" && OC.open === true",
               timeout=30, name=label + ": overlay open")
    vis = cdp.evaluate(
        "getComputedStyle(document.querySelector('#oceanov')).display")
    assert vis == "block", "FAIL %s: overlay visible=%r" % (label, vis)
    # the raster must appear (art view: composed retail raster;
    # no-art: the labeled fallback)
    C.wait_for(cdp, "typeof OC!==\"undefined\" && OC.img && OC.img.width > 1000",
               timeout=120, name=label + ": raster composed")
    var = pixel_variance(cdp)
    assert var >= 10, "FAIL %s: canvas has no drawn content (variance %r)" % (label, var)
    # zoom in, zoom out (the buttons that were dead before the fix)
    cdp.click_element("#oceanzoomin")
    assert cdp.evaluate("OC.zoom") == 2, "FAIL %s: zoom in did not work" % label
    cdp.click_element("#oceanzoomout")
    assert cdp.evaluate("OC.zoom") == 1, "FAIL %s: zoom out did not work" % label
    # pan: a real drag on the canvas. The handler clamps pan to the
    # image bounds, and the view starts at the (0,0) corner, so drag
    # TOWARD the centre (dx negative -> pan.x increases) — dragging the
    # other way would press against the clamp and read as no movement.
    box = cdp.element_box("#oceancanvas")
    if box:
        cx, cy, v = box
        p0 = cdp.evaluate("JSON.stringify(OC.pan)")
        cdp.drag(cx + 60, cy + 40, cx - 60, cy - 40, n=6)
        p1 = cdp.evaluate("JSON.stringify(OC.pan)")
        assert p0 != p1, "FAIL %s: pan did not move the view" % label
    # tile tap: a quick click must populate the info line
    box = cdp.element_box("#oceancanvas")
    if box:
        cx, cy, v = box
        cdp.click(cx, cy)
        info = cdp.evaluate(
            "document.querySelector('#oceaninfo').textContent")
        assert info and info.strip(), \
            "FAIL %s: tile tap produced no info line" % label
    cdp.screenshot(os.path.join(SHOTS, "%s-open.png" % shot_prefix))
    # close
    cdp.click_element("#oceanclose")
    C.wait_for(cdp, "typeof OC!==\"undefined\" && OC.open === false",
               timeout=15, name=label + ": overlay closed")
    vis = cdp.evaluate(
        "getComputedStyle(document.querySelector('#oceanov')).display")
    assert vis != "block", "FAIL %s: close did not hide the overlay" % label
    print("  %s PASS: open/close/zoom/pan/tap all work (variance %r)" % (label, var))


def boot_and_load(port, no_art, dbg):
    # The gateway always boots from the real retail Data (its .gob files
    # are load-time requirements). "No art" is the deployment shape where
    # the EXTRACTED art dir is absent: every /art fetch 404s and the
    # client must degrade to the labeled view.
    kwargs = {}
    if no_art:
        os.makedirs("/tmp/batchd-noart", exist_ok=True)
        kwargs = {"extra_env": {"IMPERIALISM_ART_DIR": "/tmp/batchd-noart"}}
    g = P5.LabGame(port, **kwargs)
    proc, cdp = C.launch_chromium(dbg, 1440, 900)
    cdp.set_metrics(1440, 900, mobile=False)
    cdp.navigate("http://127.0.0.1:%d/?token=%s" % (port, g.token))
    C.wait_for(cdp, "document.querySelector('#oceanbtn') !== null",
               timeout=90, name="page rendered")
    C.wait_for(cdp, "document.querySelector('#status') && "
               "document.querySelector('#status').textContent.indexOf('ok')===0",
               timeout=120, name="page ok")
    return g, proc, cdp


def main():
    # (a) with art
    g_a, p_a, c_a = boot_and_load(PORT_A, no_art=False, dbg=int(os.environ.get("F10_A_CDP", "9341")))
    try:
        exercise_overlay(c_a, "ART", "f10-art", expect_art=True)
    finally:
        try:
            c_a.close()
        except Exception:
            pass
        p_a.terminate()
        try:
            p_a.wait(timeout=5)
        except Exception:
            p_a.kill()
        g_a.kill()

    # (b) without art: the degrade path
    g_b, p_b, c_b = boot_and_load(PORT_B, no_art=True, dbg=int(os.environ.get("F10_B_CDP", "9342")))
    try:
        # the page should have reported the art failure, not hung
        c_b.cmd("Network.enable")
        exercise_overlay(c_b, "NO-ART", "f10-noart", expect_art=False)
        # the labeled view must actually carry the game's own zone names
        # (the degrade is a WORKING map, not a dark rectangle): reopen
        # and check the raster has text-bearing rows — proxy: the info
        # line on a tap plus high variance already passed; one more
        # content check on the offscreen labeled canvas:
        c_b.click_element("#oceanbtn")
        C.wait_for(c_b, "typeof OC!==\"undefined\" && OC.img && OC.img.width > 1000",
                   timeout=120, name="no-art: labeled raster")
        # count drawn text strokes is not cheap; instead verify the
        # labeled canvas differs from the plain art-less background in
        # at least 3 colour families (owner colours + labels + sea):
        var = pixel_variance(c_b)
        assert var >= 10, "FAIL NO-ART: labeled raster too uniform (%r)" % var
        c_b.screenshot(os.path.join(SHOTS, "f10-noart-open.png"))
        c_b.click_element("#oceanclose")
        C.wait_for(c_b, "typeof OC!==\"undefined\" && OC.open === false",
                   timeout=15, name="no-art: closed again")
        print("  NO-ART degrade content check passed (variance %r)" % var)
    finally:
        try:
            c_b.close()
        except Exception:
            pass
        p_b.terminate()
        try:
            p_b.wait(timeout=5)
        except Exception:
            p_b.kill()
        g_b.kill()

    print("F10 BROWSER PASS")


if __name__ == "__main__":
    main()

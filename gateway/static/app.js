// Imperialism Lab — browser client.
//
// The gateway is authoritative for all game facts; this file only
// projects and presents. The one piece of map math that lives here is
// the staggered-row projection and its exact inverse (one pair, shared
// by drawing and picking), which mirrors the original detail view's
// layout: odd rows shifted half a tile to the right, 108x60 grid with
// horizontal wrap (upstream strategic_map/map_projection.rs, pin
// a46830297). No game rules, food math or movement logic are in this
// file.

const BASE = location.origin + location.pathname.replace(/\/$/, "");
const $ = (id) => document.getElementById(id);

// ---- projection -------------------------------------------------------
// Tile-unit coordinates: even rows start at x=0, odd rows at x=0.5.
// A tile's drawing rect is [x, x+1) x [y, y+1) in these units.

function tileUnits(i, w) {
  const r = Math.floor(i / w);
  const c = i % w;
  return { x: c + ((r & 1) ? 0.5 : 0), y: r };
}

// Exact inverse of the projection: pixel -> tile index (or null).
function pickTile(px, py, view, w, h) {
  const r = Math.floor((py - view.y) / view.t);
  if (r < 0 || r >= h) return null;
  const off = (r & 1) ? 0.5 : 0;
  const c = Math.floor((px - view.x) / view.t - off);
  if (c < 0 || c >= w) return null;
  return r * w + c;
}

// ---- palettes ----------------------------------------------------------

const TERRAIN_COLORS = {
  water: "#16405f",
  farmland: "#5d7a30",
  plains: "#7d9c4b",
  forest: "#2c5230",
  hills: "#6e5f43",
  mountain: "#6a675e",
  desert: "#c2a45c",
  swamp: "#33523f",
  tundra: "#5d6d6d",
  ice: "#8fa8b8",
  unknown: "#333333",
};

// The seven player nations get fixed, mutually distinct colors
// (the retail flag palette in spirit); minor states get stable
// derived hues so every territory is still distinguishable.
const NATION_COLORS = [
  "#4f7dd9", // France
  "#d94f4f", // Britain
  "#e8e8e8", // Prussia
  "#c9a227", // Russia
  "#7a5299", // Austria
  "#d97d4f", // Ottoman Empire
  "#3fae8a", // Sicily
];
function ownerColor(o) {
  if (o === null || o === undefined) return null;
  if (o >= 0 && o < 7) return NATION_COLORS[o];
  const hue = (o * 47) % 360;
  return `hsl(${hue} 32% 46%)`;
}

// ---- Original (retail) art mode ----------------------------------------
// A toggleable rendering variant that uses the game's own visual language.
// The retail strategic map is drawn procedurally (colored hex tiles); the
// original *assets* are the sprite families (flags, coats of arms, unit and
// ship sprites) and the game's 256-color DIB palette (Data/950.BMP). The
// art is extracted on the lab machine only (never committed; see
// scripts/export-retail-art.sh) and served read-only from /art/.
//
// viewMgrColor is a port of the decompiled retail TViewMgr::GetColor table
// (upstream imperialism-formats retail_palette.rs); palette950.json is the
// decoded 950.BMP palette. The owner-map overview below is a port of the
// decompiled TMapPreviewView composition (satellite_preview.rs): 3px hex
// micro-tiles, the decompiled border rules, majors colored by their
// decompiled palette index, every minor state one gray, sea transparent.
const RETAIL = {
  on: false,
  loading: false,
  ready: false,
  palette: null,   // 256 x [r,g,b]
  flags: null,     // Image: flag atlas (23 cells, 32x24, nation N at x=32N)
  coats: {},       // nation id -> Image (coat of arms 4550 + nation id)
  infantry: null,  // Image: map unit sprite
  ship: null,      // Image: map ship sprite
};

// Decompiled retail TViewMgr::GetColor (the exact table in retail_palette.rs).
function viewMgrColor(code) {
  if (code > 200) {
    if (code < 0x2b68) {
      if (code == 0x2b67) return 0;
      switch (code) {
        case 0xc9: return 0x2d;
        case 0xca: return 0x30;
        case 0xcb: return 0x2e;
        case 0xcc: return 0x27;
        case 0xcd: return 0x24;
        case 0xce: return 0x26;
        case 0xcf: return 0x18;
        case 0xd0: return 0x14;
        default: return 0xff;
      }
    }
    switch (code) {
      case 0x2b68: return 0x13;
      case 0x2b69: return 0xcb;
      case 0x2b6a: return 0x5c;
      case 0x2b6b: return 0xd2;
      case 0x2b6c: return 0x28;
      case 0x2b6d: return 1;
      default: return 0xff;
    }
  }
  if (code === 200) return 0x20;
  switch (code) {
    case 0: return 0x16;
    case 1: return 0x2a;
    case 2: case 0x40: return 0x22;
    case 3: case 0x3c: case 0x4e: return 0x1c;
    case 4: return 0x2b;
    case 5: return 0x1e;
    case 6: return 0x2e;
    case 7: case 0x35: return 10;
    case 8: case 0x3d: return 0xb;
    case 9: return 0xd;
    case 10: case 0x43: return 0x29;
    case 0xb: return 0xde;
    case 0xc: case 0x47: return 0xdf;
    case 0xd: case 0x49: return 0xfa;
    case 0xe: case 0x38: return 0x2c;
    case 0xf: case 0x4a: return 0x31;
    case 0x10: return 0x33;
    case 0x11: return 0x41;
    case 0x12: return 0x48;
    case 0x13: return 0xd0;
    case 0x14: return 0xcd;
    case 0x15: return 0xce;
    case 0x25: case 0x3f: return 0x20;
    case 0x32: return 0x1a;
    case 0x33: return 0x2d;
    case 0x34: return 0x18;
    case 0x37: return 0xbd;
    case 0x3a: return 0xc6;
    case 0x3b: return 0x27;
    case 0x3e: return 0x15;
    case 0x41: return 0x1b;
    case 0x42: return 0x21;
    case 0x44: return 0x17;
    case 0x45: return 0x5f;
    case 0x46: return 0xbe;
    case 0x48: return 100;
    case 0x4b: return 0x66;
    case 0x4c: return 0x89;
    case 0x4d: return 0xad;
    case 0x4f: return 0xe7;
    case 0x50: return 0xe6;
    case 0x51: return 0xf6;
    case 0x52: return 0xc;
    case 0x53: return 0xef;
    case 0x54: return 0xf9;
    default: return 0xff;
  }
}

function retailRgb(idx) {
  const p = RETAIL.palette;
  if (!p) return null;
  const e = p[idx];
  return e ? "rgb(" + e[0] + "," + e[1] + "," + e[2] + ")" : null;
}

// Nation colors from the original palette. On the main map every nation
// 0..21 keeps its own decompiled color; on the owner-map overview the
// decompiled rule applies: the seven majors are distinct, every minor
// state is the same gray (decompiled nation_owner_palette).
function retailNationColor(id, ownerMap) {
  if (id === null || id === undefined || id < 0) return null;
  if (ownerMap && id >= 7) return retailRgb(0x0b);
  if (id < 22) return retailRgb(viewMgrColor(id));
  return ownerColor(id);
}

function retailCoatSrc(nationId) {
  // The decompiled UI looks coats up in the picture archives in the
  // order pictenu, pictpaid, pictwv0, pictuniv; the extractor prefixes
  // the archive, so we try the same order.
  return ["pictenu", "pictpaid", "pictwv0", "pictuniv"]
    .map((a) => a + "_" + (4550 + nationId) + ".BMP.bmp");
}

function loadImg(url) {
  return new Promise((resolve, reject) => {
    const im = new Image();
    im.onload = () => resolve(im);
    im.onerror = () => reject(new Error("art load failed: " + url));
    im.src = url;
  });
}

async function tryLoadCoat(nationId) {
  for (const name of retailCoatSrc(nationId)) {
    try {
      return await loadImg(BASE + "/art/" + name);
    } catch (e) { /* try the next archive */ }
  }
  return null;
}

async function loadRetailArt() {
  if (RETAIL.loading || RETAIL.ready) return;
  RETAIL.loading = true;
  setSiteline("Loading the original art (palette, flags, coats of arms, sprites)…");
  const base = BASE + "/art/";
  try {
    const [palette, flags, infantry, ship] = await Promise.all([
      fetch(base + "palette950.json").then((r) => {
        if (!r.ok) throw new Error("palette950 missing");
        return r.json();
      }),
      loadImg(base + "pictwv0_8699.BMP.bmp"),  // flag atlas
      loadImg(base + "pictuniv_2112.BMP.bmp"), // unit sprite
      loadImg(base + "pictuniv_570.BMP.bmp"),  // ship sprite
    ]);
    RETAIL.palette = palette;
    RETAIL.flags = flags;
    RETAIL.infantry = infantry;
    RETAIL.ship = ship;
    if (state.human !== null && state.human < 22) {
      RETAIL.coats[state.human] = await tryLoadCoat(state.human);
    }
    RETAIL.ready = true;
    RETAIL.on = true;
    localStorage.setItem("imp-art", "1");
    loadRetailMapArt(); // the full 1997 map; degrades silently if unavailable
    updateArtButton();
    drawMap(); drawMinimap();
    renderLegend();
    setSiteline(
      "Original art: on — the map uses the game's own palette, flags, coats of arms and sprites; " +
      "the legend carries the original owner map. Toggle it off from the map bar."
    );
  } catch (e) {
    RETAIL.on = false;
    updateArtButton();
    setSiteline("Could not load the original art (" + e.message + ") — staying on the standard map.");
  } finally {
    RETAIL.loading = false;
  }
}

function toggleRetailArt() {
  if (RETAIL.ready) {
    RETAIL.on = !RETAIL.on;
    localStorage.setItem("imp-art", RETAIL.on ? "1" : "0");
    updateArtButton();
    drawMap(); drawMinimap();
    renderLegend();
    setSiteline(RETAIL.on
      ? "Original art: on."
      : "Original art: off — back to the standard map.");
  } else {
    loadRetailArt();
  }
}

function updateArtButton() {
  const b = $("arttoggle");
  if (!b) return;
  b.classList.toggle("active", RETAIL.on);
  b.textContent = RETAIL.on ? "original art ✓" : "original art";
}

// The retail owner map: 324x180, exactly as the decompiled TMapPreviewView
// composes it (retail odd-row hex packing, decompiled border micro-tile
// rules, TViewMgr::GetColor nation palette, minors gray, sea transparent).
function buildOwnerMap() {
  if (!state.map || !RETAIL.palette) return null;
  const W = 324, H = 180;
  const cv = document.createElement("canvas");
  cv.width = W;
  cv.height = H;
  cv.className = "ownmap";
  const ctx = cv.getContext("2d");
  const tiles = state.map.tiles;
  const ownerAt = (r, c) => {
    if (r < 0 || r >= 60 || c < 0 || c >= 108) return -1; // bounded, like the decomp
    const o = tiles[r * 108 + c].owner;
    return o === null || o === undefined || o < 0 ? -1 : o;
  };
  // retail neighbor order: 0=NE 1=E 2=SE 3=SW 4=W 5=NW
  const nb = (r, c, d) => {
    const odd = r & 1;
    switch (d) {
      case 0: return ownerAt(r - 1, c + (odd ? 1 : 0));
      case 1: return ownerAt(r, c + 1);
      case 2: return ownerAt(r + 1, c + (odd ? 1 : 0));
      case 3: return ownerAt(r + 1, c + (odd ? 0 : -1));
      case 4: return ownerAt(r, c - 1);
      case 5: return ownerAt(r - 1, c + (odd ? 0 : -1));
    }
    return -1;
  };
  const BORDER = -2;
  const colOf = (v) => (v === BORDER ? "#000000" : retailNationColor(v, true));
  for (let r = 0; r < 60; r++) {
    const odd = r & 1;
    for (let c = 0; c < 108; c++) {
      const o = ownerAt(r, c);
      const n = [0, 1, 2, 3, 4, 5].map((d) => nb(r, c, d));
      const ul = (o === n[5]) ? o
        : ((odd && n[5] === n[4]) || (!odd && n[5] === n[0] && n[4] === n[0])) ? n[5]
        : BORDER;
      const um = odd ? (o === n[5] ? o : BORDER)
        : (o === n[0] || o === n[5] ? o : BORDER);
      const ur = odd ? (o === n[0] || (o === n[1] && o === n[5]) ? o : BORDER)
        : (o === n[0] ? o : BORDER);
      const lf = (o === n[4]) ? o : BORDER;
      const micro = [[ul, um, ur], [lf, o, o], [lf, o, o]];
      const px = 3 * c + odd, py = 3 * r;
      for (let ly = 0; ly < 3; ly++) {
        for (let lx = 0; lx < 3; lx++) {
          const x = px + lx, y = py + ly;
          if (x < 0 || x >= W || y < 0 || y >= H) continue;
          const col = colOf(micro[ly][lx]);
          if (col) {
            ctx.fillStyle = col;
            ctx.fillRect(x, y, 1, 1);
          }
        }
      }
    }
  }
  return cv;
}

function flagCell(nationId) {
  // One 32x24 flag from the loaded atlas, color-keyed (the atlas keys on
  // its own palette index 0x10, which in the plain image reads as the
  // magenta border color).
  if (!RETAIL.flags || nationId === null || nationId === undefined || nationId >= 23) return null;
  const cv = document.createElement("canvas");
  cv.width = 24;
  cv.height = 18;
  cv.className = "flagcell";
  const key = (function () {
    try {
      const k = document.createElement("canvas");
      k.width = 1; k.height = 1;
      const kc = k.getContext("2d");
      kc.drawImage(RETAIL.flags, 0, 0, 1, 1, 0, 0, 1, 1);
      return kc.getImageData(0, 0, 1, 1).data;
    } catch (e) { return null; }
  })();
  try {
    const tmp = document.createElement("canvas");
    tmp.width = 32; tmp.height = 24;
    const tc = tmp.getContext("2d");
    tc.drawImage(RETAIL.flags, nationId * 32, 0, 32, 24, 0, 0, 32, 24);
    if (key) {
      const img = tc.getImageData(0, 0, 32, 24);
      for (let i = 0; i < img.data.length; i += 4) {
        if (img.data[i] === key[0] && img.data[i + 1] === key[1] &&
            img.data[i + 2] === key[2] && img.data[i + 3] === key[3]) img.data[i + 3] = 0;
      }
      tc.putImageData(img, 0, 0);
    }
    const ctx = cv.getContext("2d");
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(tmp, 0, 0, 32, 24, 0, 0, 24, 18);
  } catch (e) { /* leave the cell blank */ }
  return cv;
}

// ---- retail map: the 1997 strategic map, composed from the retail
// picture archives -----------------------------------------------
// Port of the upstream-decompiled strategic-map composer
// (strategic_map/{terrain,borders,overlays,map_projection}.rs, pin
// a46830297): each tile is a 64x64 picture composed from a 51-frame
// terrain atlas (base frame + transition wedges + coast corners), a
// keyed river mask, nation/city border guide paths, settlement/depot/
// port/fort markers and the resource icon/development atlases. All
// pictures load from /art/ at runtime (never committed); the per-tile
// picture choices come from the serialized state (map/render route).

const RM = {
  ready: false,
  loading: false,
  tiles: null,       // /v1/games/local/map/render payload
  frames: [],        // 51 terrain atlas frames (parsed: {w,h,idx})
  baseCanvas: [],    // 51 pre-rendered 64x64 RGB canvases (fast path)
  masks: [],         // 36 river/rail masks
  impr: [],          // 15 improvement pictures
  atlas750: null,    // resource icon atlas (20x24 cells)
  atlas751: null,    // development/activity atlas (38x26 cells)
  civIdle: [],       // 9 static idle pictures (400+class)
  civWork: [],       // 9 static working pictures (418+class)
  civAnim: [],       // 9 animation atlases (per kind; frame 0 static)
  armyCounts: [],    // 8 army count pictures (570-577: even=bucket, odd=selected)
  flagStrip: null,   // owner-flag strip (580, 9x6 cells)
  orderMarkers: null,// order-marker atlas (806, 64px cells)
  fleetStrat: [],    // 15 strategic fleet atlases (1380+n+7v)
  fleetOcean: [],    // 15 ocean fleet atlases (1401+n+7v)
  unitArmy: null,    // Map tile -> composed unit canvas
  unitNaval: null,
  unitCiv: null,
  pal: null,         // palette950 as flat [r,g,b] x 256
  tileCache: new Map(),
};

const RM_FRAME_IDS =
  Array.from({ length: 42 }, (_, f) => 10000 + f)
  .concat([10094, 10095, 10096, 10097, 10100, 10101, 10102, 10103, 10110]); // 51
const RM_MASK_IDS =
  Array.from({ length: 16 }, (_, m) => 10048 + m)
  .concat(Array.from({ length: 8 }, (_, m) => 10086 + m))
  .concat(Array.from({ length: 6 }, (_, m) => 10042 + m))
  .concat(Array.from({ length: 6 }, (_, m) => 10080 + m)); // 36
const RM_IMPR_IDS = [550, 551, 552, 553, 554, 555, 556, 557, 560, 561, 562, 10104, 10105, 578, 579];
// Unit-sprite pictures (decompiled strategic_map/units.rs): civilian
// idle 400+class, working 418+class, per-kind animation atlases; army
// count badges 570-577, owner-flag strip 580, order-marker atlas 806;
// fleet atlases 1380+ (strategic) and 1401+ (ocean) per nation and
// technology variant.
const RM_CIV_IDLE_IDS = Array.from({ length: 9 }, (_, c) => 400 + c);
const RM_CIV_WORK_IDS = Array.from({ length: 9 }, (_, c) => 418 + c);
const RM_CIV_ANIM_IDS = [14000, 14005, 14011, 14015, 14021, 14026, 14035, 14040];
const RM_CIV_ANIM_FRAME_COUNTS = [5, 4, 2, 4, 3, 2, 3, 3, 2];
const RM_ARMY_COUNT_IDS = [570, 571, 572, 573, 574, 575, 576, 577];
const RM_FLEET_STRAT_IDS = [];
const RM_FLEET_OCEAN_IDS = [];
for (let v = 0; v < 3; v++) {
  for (let nn = 0; nn < 7; nn++) {
    RM_FLEET_STRAT_IDS.push(1380 + nn + 7 * v);
    RM_FLEET_OCEAN_IDS.push(1401 + nn + 7 * v);
  }
}

// Source-byte offsets into the retail terrain strip (terrain.rs).
const RM_BASE_LAND = [
  [0x140, 0x140], [0, 0], [0x200, 0x200], [0x240, 0x240], [0x300, 0x300],
  [0x1c0, 0x1c0], [0x3c0, 0x3c0], [0x700, 0x700], [0x080, 0x080],
  [0x0c0, 0x2c0], [0x100, 0x100], [0x180, 0x180], [0xb80, 0xb80],
  [0x040, 0x040], [0, 0], [0xc00, 0xc00],
];
const RM_BASE_WATER = [0x140, 0x980, 0x9c0, 0xa00, 0xa40, 0, 0, 0];
const RM_PRIMARY_TRANS = [
  [0x140, 0x140, 0, 0, 0], [0, 0, 0, 0, 0], [0x280, 0x280, 0, 0, 0],
  [0x340, 0x340, 0, 0, 0], [0x300, 0x300, 0, 0, 0], [0x680, 0x680, 0, 0, 0],
  [0x940, 0x940, 0, 0, 0], [0x740, 0x740, 0, 0, 0], [0x440, 0x440, 0, 0, 0],
  [0x4c0, 0x780, 0, 0, 0], [0x540, 0x540, 0, 0, 0],
  [0x640, 0x6c0, 0x900, 0x380, 0xbc0], [0xbc0, 0, 0, 0, 0x400],
  [0x400, 0, 0, 0, 0], [0, 0, 0, 0, 0xc40], [0xc40, 0, 0, 0, 0],
];
const RM_SECONDARY_TRANS = [
  [0, 0], [0, 0], [0, 0], [0, 0], [0, 0], [0, 0], [0, 0],
  [0x800, 0x800], [0x480, 0x480], [0x500, 0x7c0], [0, 0], [0, 0],
  [0, 0], [0, 0], [0, 0], [0, 0],
];
const RM_DEV_SOURCE_X = [0, 798, 114, 228, 342, -114, 684, -114, -114, -114,
  -114, -114, -114, -114, -114, -114, -114, 0, 0, -114, 798, 570, 456, 0,
  0, 0, 0, 0];

function rmFrameForOffset(off) { return off / 64; }

// 8bpp BMP (BITMAPINFOHEADER or COREHEADER, bottom-up) -> top-down index
// array + palette. The retail pictures are plain DIBs; parsing ourselves
// keeps the index space exact (keyed blits use palette indices, not RGB).
function rmParseBmp(bytes) {
  const dv = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  let p = 14;
  const hsize = dv.getUint32(p, true);
  const w = dv.getInt32(p + 4, true);
  const h = dv.getInt32(p + 8, true);
  const depth = dv.getUint16(p + 14, true); // biBitCount (p+12 is biPlanes)
  const palSize = hsize === 40 ? 40 : 12;
  const palStride = hsize === 40 ? 4 : 3;
  const topDown = h < 0;
  const H = Math.abs(h);
  const palStart = p + palSize;
  const dataStart = palStart + 256 * palStride;
  const stride = ((w * depth + 31) >> 5) << 2;
  if (depth !== 8 || w < 1 || H < 1) throw new Error("unsupported dib " + w + "x" + H);
  const pal = new Uint8Array(256 * 3);
  for (let i = 0; i < 256; i++) {
    const o = palStart + i * palStride;
    if (palStride === 4) { pal[i * 3] = bytes[o + 2]; pal[i * 3 + 1] = bytes[o + 1]; pal[i * 3 + 2] = bytes[o]; }
    else { pal[i * 3] = bytes[o + 2]; pal[i * 3 + 1] = bytes[o + 1]; pal[i * 3 + 2] = bytes[o]; }
  }
  const idx = new Uint8Array(w * H);
  for (let r = 0; r < H; r++) {
    const srcRow = topDown ? r : H - 1 - r;
    idx.set(bytes.subarray(dataStart + srcRow * stride, dataStart + srcRow * stride + w), r * w);
  }
  return { w, h: H, pal, idx };
}

function rmToCanvas(img) {
  const c = document.createElement("canvas");
  c.width = img.w; c.height = img.h;
  const ctx = c.getContext("2d");
  const im = ctx.createImageData(img.w, img.h);
  for (let p = 0; p < img.idx.length; p++) {
    const pi = img.idx[p] * 3;
    im.data[p * 4] = img.pal[pi];
    im.data[p * 4 + 1] = img.pal[pi + 1];
    im.data[p * 4 + 2] = img.pal[pi + 2];
    im.data[p * 4 + 3] = 255;
  }
  ctx.putImageData(im, 0, 0);
  return c;
}

// Keyed blit in index space (same palette domain: palette950).
function rmBlit(src, dst, sx, sy, sw, sh, dx, dy, key) {
  sw = Math.min(sw, src.w - sx); // never read past the source picture
  sh = Math.min(sh, src.h - sy);
  for (let y = 0; y < sh; y++) {
    for (let x = 0; x < sw; x++) {
      const v = src.idx[(sy + y) * src.w + (sx + x)];
      if (v === key) continue;
      const xx = dx + x, yy = dy + y;
      if (xx < 0 || xx >= 64 || yy < 0 || yy >= 64) continue;
      dst[yy * 64 + xx] = v;
    }
  }
}

// copy_dib_span: both buffers top-down; the decompiled tables address
// DIB (bottom-up) row numbers.
function rmCopySpan(src, dst, dibRow, firstCol, count) {
  const row = 63 - dibRow;
  const s = row * 64 + firstCol;
  if (count <= 0) return;
  dst.set(src.subarray(s, s + count), s);
}

// The six directional transition wedges (terrain.rs, verbatim).
function rmCopyWedge(dir, src, dst) {
  if (dir === 0) { for (let r = 0x20; r < 0x40; r++) rmCopySpan(src, dst, r, 0x20, r - 0x1f); }
  else if (dir === 1) {
    for (let r = 1; r < 0x20; r++) rmCopySpan(src, dst, r, 0x40 - r, r);
    for (let r = 0x20; r < 0x3f; r++) rmCopySpan(src, dst, r, r + 1, 0x3f - r);
  }
  else if (dir === 2) { for (let r = 0; r < 0x20; r++) rmCopySpan(src, dst, r, 0x20, 0x20 - r); }
  else if (dir === 3) { for (let r = 0; r < 0x20; r++) rmCopySpan(src, dst, r, r, 0x20 - r); }
  else if (dir === 4) {
    for (let r = 0; r < 0x20; r++) rmCopySpan(src, dst, r, 0, r + 1);
    for (let r = 0x20; r < 0x40; r++) rmCopySpan(src, dst, r, 0, 0x40 - r);
  }
  else if (dir === 5) { for (let r = 0x21; r < 0x40; r++) rmCopySpan(src, dst, r, 0x40 - r, r - 0x20); }
}

function rmCopyCoastCorner(corner, src, dst) {
  if (corner === 0) { for (let r = 0x20; r < 0x40; r++) { const half = (r - 0x20) >> 1; rmCopySpan(src, dst, r, 0x1f - half, 2 + half * 2); } }
  else if (corner === 1) { for (let r = 0x20; r < 0x40; r++) { const first = 0x20 + ((r - 0x20) >> 1); rmCopySpan(src, dst, r, first, 0x40 - first); } }
  else if (corner === 2) { for (let r = 0; r < 0x20; r++) { let first = 0x30 - (r >> 3) * 4; if (r & 2) first -= 1; rmCopySpan(src, dst, r, first, 0x40 - first); } }
  else if (corner === 3) { for (let r = 0; r < 0x20; r++) { const first = 0x10 + (r >> 1); const pair = (r >> 1) & 3; const end = 0x30 + ((4 - pair) & 3); rmCopySpan(src, dst, r, first, end - first); } }
  else if (corner === 4) { for (let r = 0; r < 0x20; r++) rmCopySpan(src, dst, r, 0, 0x10 + (r >> 1)); }
  else if (corner === 5) { for (let r = 0x20; r < 0x40; r++) rmCopySpan(src, dst, r, 0, 0x20 - ((r - 0x20) >> 1)); }
}

function rmCoastCornerVariant(mask, corner) {
  if (mask === 0x05 && corner === 1) return 0;
  const prevDir = (corner + 5) % 6;
  const prev = (mask & (1 << prevDir)) !== 0;
  const cur = (mask & (1 << corner)) !== 0;
  if (!prev && !cur) return 0;
  if (prev && cur) return 1;
  if (!prev && cur && corner % 2 === 0) return 2;
  if (prev && !cur && prevDir % 2 === 0) return 2;
  return 3;
}

function rmRiverMouthCoast(corner, rs) {
  if (rs == null) return false;
  return (corner === 1 && (rs === 0x33 || rs === 0x34)) ||
    (corner === 2 && (rs === 0x35 || rs === 0x36)) ||
    (corner === 3 && (rs === 0x36 || rs === 0x37)) ||
    (corner === 4 && (rs === 0x37 || rs === 0x39)) ||
    (corner === 5 && (rs === 0x38 || rs === 0x3a));
}

// ---- borders (borders.rs, verbatim) ---------------------------------

// Guide paths (relation, variant) -> polyline points in the 64x64 tile.
const RM_GUIDE = {
  0: [
    [[0x18, 0], [0x20, 9], [0x26, 6], [0x2c, 8]],
    [[0x16, 0], [0x1e, 10], [0x26, 8], [0x2c, 10]],
    [[0x1a, 0], [0x22, 6], [0x26, 4], [0x2c, 6]],
  ],
  1: [
    [[0x2c, 8], [0x36, 0xd], [0x34, 0x14], [0x3a, 0x19], [0x38, 0x20]],
    [[0x2c, 10], [0x34, 0xf], [0x31, 0x14], [0x38, 0x19], [0x36, 0x20]],
    [[0x2c, 6], [0x37, 0xb], [0x36, 0x13], [0x3c, 0x19], [0x3a, 0x20]],
  ],
  2: [
    [[0x38, 0], [0x36, 9], [0x3a, 0x12], [0x36, 0x19], [0x38, 0x20]],
    [[0x36, 0], [0x34, 9], [0x38, 0x12], [0x34, 0x19], [0x36, 0x20]],
    [[0x3a, 0], [0x38, 9], [0x3c, 0x12], [0x38, 0x19], [0x3a, 0x20]],
  ],
  3: [
    [[0x2c, 8], [0x38, 0]],
    [[0x2c, 10], [0x39, 0]],
    [[0x2c, 5], [0x37, -3]],
  ],
  5: [
    [[0x2c, 0x38], [0x39, 0x40]],
    [[0x2c, 0x36], [0x39, 0x3e]],
    [[0x2c, 0x3a], [0x3a, 0x42]],
  ],
  6: [
    [[0x38, 0x20], [0x36, 0x29], [0x3a, 0x32], [0x36, 0x39], [0x38, 0x40]],
    [[0x36, 0x20], [0x34, 0x29], [0x38, 0x32], [0x34, 0x39], [0x36, 0x40]],
    [[0x3a, 0x20], [0x38, 0x29], [0x3c, 0x32], [0x38, 0x39], [0x3a, 0x40]],
  ],
  7: [
    [[0x2c, 0x38], [0x36, 0x33], [0x34, 0x2c], [0x3a, 0x27], [0x38, 0x20]],
    [[0x2c, 0x36], [0x34, 0x31], [0x30, 0x2c], [0x37, 0x27], [0x36, 0x20]],
    [[0x2c, 0x3a], [0x37, 0x35], [0x36, 0x2d], [0x3c, 0x27], [0x3a, 0x20]],
  ],
  9: [
    [[0x18, 0x40], [0x1a, 0x3b], [0x24, 0x36], [0x2a, 0x38], [0x2c, 0x38]],
    [[0x16, 0x3f], [0x18, 0x39], [0x24, 0x33], [0x2a, 0x36], [0x2c, 0x36]],
    [[0x1a, 0x40], [0x1c, 0x3b], [0x24, 0x38], [0x2a, 0x3a], [0x2c, 0x3a]],
  ],
};

function rmGdiLine(dst, a, b, color, pen) {
  let x0 = a[0], y0 = a[1], x1 = b[0], y1 = b[1];
  x0 = Math.max(0, Math.min(63, x0)); y0 = Math.max(0, Math.min(63, y0));
  x1 = Math.max(0, Math.min(63, x1)); y1 = Math.max(0, Math.min(63, y1));
  const dx = Math.abs(x1 - x0), dy = Math.abs(y1 - y0);
  const steps = Math.max(dx, dy) || 1;
  for (let s = 0; s <= steps; s++) {
    const x = Math.round(x0 + (x1 - x0) * s / steps);
    const y = Math.round(y0 + (y1 - y0) * s / steps);
    if (pen >= 2) {
      for (let ox = 0; ox < 2; ox++) for (let oy = 0; oy < 2; oy++) {
        if (x + ox < 64 && y + oy < 64) dst[(y + oy) * 64 + (x + ox)] = color;
      }
    } else {
      if (x < 64 && y < 64) dst[y * 64 + x] = color;
    }
  }
}

function rmGuidePath(family, variant) {
  const fam = RM_GUIDE[family];
  if (!fam || !fam[variant]) return null;
  return fam[variant];
}

function rmStrokeGuide(dst, relation, variant, color, pen) {
  const families = relation === 4 ? [1, 3] : relation === 8 ? [7, 5] : [relation];
  for (const f of families) {
    const path = rmGuidePath(f, variant);
    if (!path) continue;
    for (let i = 0; i + 1 < path.length; i++) rmGdiLine(dst, path[i], path[i + 1], color, pen);
  }
}

// Neighbors in retail direction-bit order (NE=1 E=2 SE=4 SW=8 W=16 NW=32),
// horizontal wrap (the topology is wrapping), top/bottom edges absent.
function rmNeighbors6(i) {
  const row = (i / 108) | 0, col = i % 108;
  const d = row % 2 === 1
    ? [[-1, 1], [0, 1], [1, 1], [1, 0], [0, -1], [-1, 0]]
    : [[-1, 0], [0, 1], [1, 0], [1, -1], [0, -1], [-1, -1]];
  const out = [];
  for (let k = 0; k < 6; k++) {
    const nr = row + d[k][0], nc = (col + d[k][1] + 108) % 108;
    out.push(nr >= 0 && nr < 60 ? nr * 108 + nc : null);
  }
  return out; // [NE, E, SE, SW, W, NW]
}

function rmBorderPalette(owner) {
  if (owner == null) return 0x0a;              // MINOR_NATION_BORDER_PALETTE
  return owner < 7 ? viewMgrColor(owner) : 0x0a;
}

function rmVisitLandBorders(t, out, mask, visit) {
  const n = rmNeighbors6(t.i);
  const d1 = (mask & 2) !== 0;
  if (d1) {
    if (!(mask & 1)) visit(2, n[1]);
    else { visit(1, n[1]); if (mask & 0x40) visit(3, n[0]); }
    if (!(mask & 4)) visit(6, n[1]);
    else { visit(7, n[2]); if (mask & 0x80) visit(5, n[2]); }
  }
  if (mask & 1) { visit(0, n[0]); if (!d1) visit(3, n[0]); }
  if (mask & 4) { visit(9, n[2]); if (!d1) visit(5, n[2]); }
  if (n[0] != null && RM_TERRAIN(n[0]) === 5 && (mask & 0x20) && !d1) { visit(0, n[5]); visit(3, n[5]); }
  if (n[2] != null && RM_TERRAIN(n[2]) === 5 && (mask & 8) && !d1) { visit(5, n[3]); visit(9, n[3]); }
}

function RM_TERRAIN(i) { return RM.tiles.tiles[i][0]; }

function rmDrawNationBorders(t, out) {
  const mask = t.obm;
  if (!mask) return;
  const owner = rmBorderPalette(t.own);
  if (t.tn !== 5) {
    rmVisitLandBorders(t, out, mask, (relation, neighbor) => {
      const other = neighbor != null ? rmBorderPalette(RM.tiles.tiles[neighbor][8]) : 0x0a;
      const families = relation === 4 ? [1, 3] : relation === 8 ? [7, 5] : [relation];
      for (const f of families) {
        const p1 = rmGuidePath(f, 1);
        if (p1) for (let k = 0; k + 1 < p1.length; k++) rmGdiLine(out, p1[k], p1[k + 1], owner, 2);
        const p2 = rmGuidePath(f, 2);
        if (p2) for (let k = 0; k + 1 < p2.length; k++) rmGdiLine(out, p2[k], p2[k + 1], other, 2);
      }
    });
  } else if (t.cm !== 0) {
    // Sea-zone borders: short two-color segments where two land owners
    // meet across a water tile (borders.rs pair table, verbatim).
    const n = rmNeighbors6(t.i);
    const pairs = [[3, 2], [2, 1], [4, 3], [5, 0], [0, 1], [4, 5]];
    const segs = [
      [[[0x16, 0x40], [0x16, 0x38]], [[0x1a, 0x40], [0x1a, 0x38]], [[0x18, 0x40], [0x18, 0x38]]],
      [[[0x36, 0x40], [0x36, 0x36], [0x31, 0x2e]], [[0x39, 0x40], [0x39, 0x36], [0x34, 0x2a]], [[0x38, 0x40], [0x38, 0x36], [0x33, 0x2c]]],
      [[[0x16, 0x40], [0x16, 0x38]], [[0x19, 0x40], [0x19, 0x38]], [[0x18, 0x40], [0x18, 0x38]]],
      [[[0x16, 0], [0x16, 8]], [[0x1a, 0], [0x1a, 8]], [[0x18, 0], [0x18, 8]]],
      [[[0x36, 0], [0x36, 8]], [[0x3a, 0], [0x3a, 8]], [[0x38, 0], [0x38, 8]]],
      [[[0x16, 0], [0x16, 8]], [[0x1a, 0], [0x1a, 8]], [[0x18, 0], [0x18, 8]]],
    ];
    const diffOwners = (a, b) => {
      if (a == null || b == null) return false;
      const ta = RM.tiles.tiles[a], tb = RM.tiles.tiles[b];
      return ta.tn !== 5 && tb.tn !== 5 && ta.own !== tb.own;
    };
    for (let k = 0; k < 6; k++) {
      if (!diffOwners(n[pairs[k][0]], n[pairs[k][1]])) continue;
      const ca = rmBorderPalette(n[pairs[k][0]] != null ? RM.tiles.tiles[n[pairs[k][0]]][8] : null);
      const cb = rmBorderPalette(n[pairs[k][1]] != null ? RM.tiles.tiles[n[pairs[k][1]]][8] : null);
      for (let j = 0; j < 3; j++) {
        const path = segs[k][j];
        const color = j === 2 ? 0x13 : (j === 0 ? ca : cb);
        const pen = j === 2 ? 1 : 2;
        for (let m = 0; m + 1 < path.length; m++) rmGdiLine(out, path[m], path[m + 1], color, pen);
      }
    }
  }
  // City borders (1px white guide, palette 0x13).
  if (t.tn !== 5 && t.cbm) {
    rmVisitLandBorders(t, out, t.cbm, (relation) => {
      const path = rmGuidePath(relation === 4 ? 1 : relation === 8 ? 7 : relation, 0);
      if (path) for (let k = 0; k + 1 < path.length; k++) rmGdiLine(out, path[k], path[k + 1], 0x13, 1);
    });
  }
}

// ---- improvements + resources (overlays.rs) --------------------------

function rmCityMarkerIndex(t) {
  const f = t.fl;
  const minor = t.frm != null && t.frm >= 7;
  if (!minor) {
    if (f & 1) return 0;                        // 0x6c0
    if (f & 2) return [1, 2, 3][t.stage] || 1;  // 0x700 / 0x740 / 0x780
    return null;
  }
  if (f & 1) return 12;                        // 0x9c0
  if (f & 2) return 11;                        // 0x980
  return null;
}

function rmTransportMarkerIndex(t) {
  const f = t.fl;
  if ((f & 0x14) === 0 || (f & 1) !== 0) return null;
  let off;
  if (f & 4) off = (f & 0x10) ? (t.linked ? 0x840 : 0xa40) : (t.linked ? 0x880 : 0xa00);
  else if (f & 0x10) off = t.linked ? 0x7c0 : 0x800;
  else return null;
  const idx = (off - 0x6c0) / 64;
  return idx >= 0 && idx < RM.impr.length ? idx : null;
}

function rmCompose(t, out) {
  // 1. base terrain frame
  let frame;
  if (t.tn === 5) {
    const variant = t.cm !== 0 ? 0 : (t.sv & 7);
    frame = RM_BASE_WATER[variant] ? rmFrameForOffset(RM_BASE_WATER[variant]) : 4;
  } else {
    const sub = (t.g & 0xff) & 15;
    const variant = t.tn === 3 ? (t.sv & 1) : 0;
    const off = RM_BASE_LAND[sub][variant] || 0;
    frame = rmFrameForOffset(off);
  }
  if (frame >= 0 && frame < RM.frames.length) out.set(RM.frames[frame].idx);
  else return;

  // 2. transition wedges (land)
  if (t.tn !== 5) {
    const sub = (t.g & 0xff) & 15;
    const pvar = t.sv;
    for (let d = 0; d < 6; d++) {
      const bit = 1 << d;
      let off;
      if (t.tm & bit) off = RM_PRIMARY_TRANS[sub][Math.min(pvar, 4)] || 0;
      else if (t.cm & bit && t.tn !== 6) off = RM_SECONDARY_TRANS[sub][Math.min(pvar, 1)] || 0;
      else continue;
      if (!off) continue;
      const src = RM.frames[rmFrameForOffset(off)];
      if (src) rmCopyWedge(d, src.idx, out);
    }
  }

  // 3. water coast corners
  if (t.tn === 5 && t.cm !== 0) {
    for (let corner = 0; corner < 6; corner++) {
      const prevDir = (corner + 5) % 6;
      if (t.cm & ((1 << prevDir) | (1 << corner)) === 0) continue;
      const variant = rmCoastCornerVariant(t.cm, corner);
      if (variant === 0) continue;
      let f;
      if (rmRiverMouthCoast(corner, t.rs)) {
        const extra = (variant === 1 && t.rs != null &&
          (t.rs === 0x33 || t.rs === 0x36 || t.rs === 0x39 || t.rs === 0x3a)) ? 1 : 0;
        f = variant + 41 + extra * 3;
      } else if (t.sv & (1 << corner)) {
        f = variant + 32;
      } else {
        f = variant + 21;
      }
      if (f < RM.frames.length) rmCopyCoastCorner(corner, RM.frames[f].idx, out);
    }
  }

  // 4. river mask (land)
  if (t.tn !== 5 && t.rs != null) {
    let n = t.rs;
    if (n > 0x1a) n -= 0x10;
    const m = n - 0x0b;
    if (m >= 0 && m < RM.masks.length) rmBlit(RM.masks[m], out, 0, 0, 64, 64, 0, 0, 0x10);
  }

  // 5. borders
  rmDrawNationBorders(t, out);

  // 5b. railways (decomp overlays.rs: completed = mask 24-29,
  // pending = mask 30-35, one keyed 64x64 blit per direction)
  if (t.tl !== 0) {
    for (let d = 0; d < 6; d++) {
      if (t.tl & (1 << d)) rmBlit(RM.masks[24 + d], out, 0, 0, 64, 64, 0, 0, 0x10);
    }
  }
  if (t.prl !== 0) {
    for (let d = 0; d < 6; d++) {
      if (t.prl & (1 << d)) rmBlit(RM.masks[30 + d], out, 0, 0, 64, 64, 0, 0, 0x10);
    }
  }

  // 6. settlement / transport / fort markers
  const cityOrTown = (t.fl & 3) !== 0 && t.g !== 0;
  const cityIdx = cityOrTown ? rmCityMarkerIndex(t) : null;
  const transIdx = rmTransportMarkerIndex(t);
  if (cityIdx != null) rmBlit(RM.impr[cityIdx], out, 0, 0, 64, 64, 0, 0, 0x10);
  if (transIdx != null) rmBlit(RM.impr[transIdx], out, 0, 0, 64, 64, 0, 0, 0x10);
  if (cityOrTown && t.fort > 0) {
    const fi = 8 + t.fort - 1; // FORT_PICTURE_IDS 560/561/562
    if (fi < RM.impr.length) rmBlit(RM.impr[fi], out, 0, 0, 64, 64, 0, 0, 0x10);
  }
  // Activity overlay: a minor (or unowned) tile whose secondary owner is a
  // major shows that major's 38x26 activity cell.
  if (!cityOrTown && t.own != null && t.own >= 7 && t.sec != null && t.sec < 7 && RM.atlas751) {
    const sx = (t.sec + 0x1b) * 38;
    rmBlit(RM.atlas751, out, sx, 0, 38, 26, 0x1e, 0x12, 0x10);
  }

  // 7. resource icons + development overlays
  if (!cityOrTown && RM.atlas750 && RM.atlas751) {
    const prospect = (r) => r != null && (r === 3 || r === 4 || r === 6 || r === 21 || r === 22);
    const devBlit = (r, level, dx, dy) => {
      if (level === 0 || r == null) return;
      const base = RM_DEV_SOURCE_X[r];
      if (base < 0) return;
      rmBlit(RM.atlas751, out, base - 38 + level * 38, 0, 38, 26, dx, dy, 0x10);
    };
    const iconBlit = (r, dx, dy) => rmBlit(RM.atlas750, out, r * 20, 0, 20, 24, dx, dy, 0x10);
    if (prospect(t.r1)) {
      if (t.e !== 0) devBlit(t.r1, t.e, 2, 2);
      else if (t.v1) iconBlit(t.r1, 0, 0);
    } else if (t.s !== 0 && t.r1 != null) {
      devBlit(t.r1, t.s, 2, 2);
    }
    if (prospect(t.r2)) {
      if (t.e !== 0) devBlit(t.r2, t.e, 2, 0x1c);
      else if (t.v2) iconBlit(t.r2, 0, 0x1c);
    }
    if (t.r2 === 20 && (t.r1 === 3 || t.r1 === 4) && t.s !== 0) devBlit(20, t.s, 2, 0x1c);
  }
}

// --- unit sprites (decomp units.rs composition, still frames) ---

function rmRawCanvas(w, h, idx) {
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  const ctx = c.getContext("2d");
  const im = ctx.createImageData(w, h);
  const pal = RM.pal;
  for (let p = 0; p < w * h; p++) {
    const pi = idx[p] * 3;
    im.data[p * 4] = pal[pi];
    im.data[p * 4 + 1] = pal[pi + 1];
    im.data[p * 4 + 2] = pal[pi + 2];
    // the unit-sprite key index is transparent (retail blits these
    // sprites over the tile surface; 0x10 is the palette transparency)
    im.data[p * 4 + 3] = idx[p] === 0x10 ? 0 : 255;
  }
  ctx.putImageData(im, 0, 0);
  return c;
}

function rmFrame0(pic) {
  // first 64x64 frame of a (possibly multi-frame) atlas picture
  if (!pic) return null;
  if (pic.w <= 64 && pic.h <= 64) return pic;
  const idx = new Uint8Array(64 * 64);
  const h = Math.min(64, pic.h);
  const w = Math.min(64, pic.w);
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) idx[y * 64 + x] = pic.idx[y * pic.w + x];
  }
  return { w: 64, h: 64, idx, pal: pic.pal };
}

function rmArmyCanvas(a) {
  // a = [tile, bucket, ownerSlot, fortLevel, orderMarker]
  if (!RM.armyCounts.length) return null;
  const out = new Uint8Array(64 * 64).fill(0x10);
  rmBlit(RM.armyCounts[a[1] * 2], out, 0, 0, 64, 64, 0, 0, 0x10);
  if (RM.flagStrip && a[2] != null) {
    rmBlit(RM.flagStrip, out, a[2] * 9, 0, 9, 6, 7, 2, 0x10);
  }
  if (a[3] > 0 && a[3] <= 3) {
    rmBlit(RM.impr[8 + a[3] - 1], out, 0, 0, 64, 64, 0, 0, 0x10);
  }
  if (a[4] > 0 && a[4] <= 15 && RM.orderMarkers) {
    rmBlit(RM.orderMarkers, out, (a[4] - 1) * 64, 0, 64, 64, 0, 0, 0x10);
  }
  return rmRawCanvas(64, 64, out);
}

function rmNavalCanvas(nv) {
  // nv = [tile, frame]; atlas chosen by the payload's fleet_atlas id
  if (!RM.fleetStrat.length) return null;
  const idx = (RM.tiles.fleet_atlas || 0) - 1380;
  const pic = RM.fleetStrat[idx];
  if (!pic) return null;
  const out = new Uint8Array(64 * 64).fill(0x10);
  rmBlit(pic, out, 64 * nv[1], 0, 64, 64, 0, 0, 0x10);
  return rmRawCanvas(64, 64, out);
}

function rmCivCanvas(c) {
  // c = [tile, kind, class, pose, badgeSlot|null, framed]
  // pose: 0 idle, 1 animated (own-nation work), 2 working
  let pic = null;
  if (c[3] === 1) pic = RM.civAnim[c[1]];
  else if (c[3] === 2) pic = RM.civWork[c[2]] || RM.civAnim[c[1]];
  else pic = RM.civIdle[c[2]] || RM.civAnim[c[1]];
  pic = rmFrame0(pic);
  if (!pic) return null; // the retail game draws no sprite for missing art
  const w = c[5] ? pic.w + 2 : pic.w;
  const h = c[5] ? pic.h + 2 : pic.h;
  const out = new Uint8Array(w * h).fill(0x10);
  if (c[5]) {
    rmBlit(pic, out, 0, 0, pic.w, pic.h, 1, 1, 0x10);
    for (let x = 0; x < w; x++) {
      out[x] = 0x13;
      out[(h - 1) * w + x] = 0x13;
    }
    for (let y = 0; y < h; y++) {
      out[y * w] = 0x13;
      out[y * w + w - 1] = 0x13;
    }
  } else {
    rmBlit(pic, out, 0, 0, pic.w, pic.h, 0, 0, 0x10);
  }
  if (c[4] != null && RM.flagStrip) {
    rmBlit(RM.flagStrip, out, c[4] * 9, 0, 9, 6, 28, 2, 0x10);
  }
  return rmRawCanvas(w, h, out);
}

function rmBuildUnitCanvases() {
  const u = RM.tiles.units || {};
  RM.unitArmy = new Map();
  RM.unitNaval = new Map();
  RM.unitCiv = new Map();
  for (const a of u.army || []) {
    const cv = rmArmyCanvas(a);
    if (cv) RM.unitArmy.set(a[0], cv);
  }
  for (const nv of u.naval || []) {
    const cv = rmNavalCanvas(nv);
    if (cv) RM.unitNaval.set(nv[0], cv);
  }
  for (const c of u.civilian || []) {
    const cv = rmCivCanvas(c);
    if (cv) RM.unitCiv.set(c[0], cv);
  }
}

// The render payload rows are positional; wrap them into a readable
// object once (cheap, and keeps the JSON small).
function rmDecodeRows() {
  const out = new Array(RM.tiles.tiles.length);
  for (let i = 0; i < RM.tiles.tiles.length; i++) {
    const r = RM.tiles.tiles[i];
    out[i] = {
      i, tn: r[0], g: r[1], sv: r[2], rs: r[3], tm: r[4], cm: r[5],
      obm: r[6], cbm: r[7], own: r[8], sec: r[9], frm: r[10], fl: r[11],
      s: r[12], e: r[13], r1: r[14], r2: r[15], tl: r[16], prl: r[17],
      fort: r[18], stage: r[19], linked: r[20] === true, v1: r[21] === true, v2: r[22] === true,
      prov: r[23] == null ? null : r[23],
      action: r[24] == null ? null : r[24],
      visd: r[25] == null ? 0 : r[25],
    };
  }
  RM.row = out;
}

function rmBaseFrameIndex(t) {
  if (t.tn === 5) {
    const variant = t.cm !== 0 ? 0 : (t.sv & 7);
    return RM_BASE_WATER[variant] ? rmFrameForOffset(RM_BASE_WATER[variant]) : 4;
  }
  const sub = (t.g & 0xff) & 15;
  const variant = t.tn === 3 ? (t.sv & 1) : 0;
  const off = RM_BASE_LAND[sub][variant] || 0;
  return rmFrameForOffset(off);
}

function rmHasMarkers(t) {
  const cityOrTown = (t.fl & 3) !== 0 && t.g !== 0;
  if (cityOrTown) return true;
  if ((t.fl & 0x14) !== 0 && (t.fl & 1) === 0) return true;
  if (t.fort > 0) return true;
  if (t.own != null && t.own >= 7 && t.sec != null && t.sec < 7) return true;
  if (t.r1 != null && (t.v1 || t.s !== 0 || t.e !== 0)) return true;
  if (t.r2 != null && (t.v2 || t.s !== 0 || t.e !== 0)) return true;
  return false;
}

function rmComposeCanvas(i) {
  const t = RM.row[i];
  const out = new Uint8Array(4096);
  rmCompose(t, out);
  const c = document.createElement("canvas");
  c.width = 64; c.height = 64;
  const ctx = c.getContext("2d");
  const im = ctx.createImageData(64, 64);
  const pal = RM.pal;
  for (let p = 0; p < 4096; p++) {
    const pi = out[p] * 3;
    im.data[p * 4] = pal[pi];
    im.data[p * 4 + 1] = pal[pi + 1];
    im.data[p * 4 + 2] = pal[pi + 2];
    im.data[p * 4 + 3] = 255;
  }
  ctx.putImageData(im, 0, 0);
  return c;
}

function rmQuickCanvas(i) {
  const t = RM.row[i];
  if (!rmHasMarkers(t)) {
    const f = rmBaseFrameIndex(t);
    return RM.baseCanvas[f];
  }
  return rmComposeCanvas(i);
}

function rmActive() {
  return RETAIL.on && RETAIL.ready && RM.ready && RM.tiles && RM.row;
}

function rmDrawTile(ctx, i, sx, sy, t) {
  let cv;
  if (t >= 21) {
    cv = RM.tileCache.get(i);
    if (!cv) {
      cv = rmComposeCanvas(i);
      if (RM.tileCache.size >= 500) RM.tileCache.delete(RM.tileCache.keys().next().value);
      RM.tileCache.set(i, cv);
    }
  } else {
    cv = rmQuickCanvas(i);
    if (cv && RM.tileCache.size < 500) RM.tileCache.set(i, cv);
  }
  if (!cv) return;
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(cv, sx, sy, t + 0.5, t + 0.5);
  ctx.imageSmoothingEnabled = true;
}

async function loadRetailMapArt(refreshPictures) {
  if (RM.loading) return;
  RM.loading = true;
  try {
    if (refreshPictures !== false || !RM.frames.length) {
      const ids = RM_FRAME_IDS.concat(RM_MASK_IDS).concat(RM_IMPR_IDS).concat([750, 751]);
      const optIds = RM_CIV_IDLE_IDS.concat(RM_CIV_WORK_IDS)
        .concat(RM_CIV_ANIM_IDS).concat([580, 806])
        .concat(RM_ARMY_COUNT_IDS).concat(RM_FLEET_STRAT_IDS).concat(RM_FLEET_OCEAN_IDS);
      const files = {};
      // The decompiled RetailAssets::picture() searches the archives in
      // the order pictenu, pictpaid, pictwv0, pictuniv; most map pictures
      // live in pictuniv but the seam frame 10110 is in pictpaid, so the
      // same search order is used here (first 200 wins).
      const artOf = (id) => ["pictenu", "pictpaid", "pictwv0", "pictuniv"]
        .map((a) => BASE + "/art/" + a + "_" + id + ".BMP.bmp");
      const grab = async (id) => {
        for (const u of artOf(id)) {
          const r = await fetch(u);
          if (r.ok) return rmParseBmp(new Uint8Array(await r.arrayBuffer()));
        }
        throw new Error("picture " + id + " unavailable");
      };
      for (let k = 0; k < ids.length; k += 12) {
        const chunk = ids.slice(k, k + 12);
        const rs = await Promise.all(chunk.map(grab));
        chunk.forEach((id, j) => { files[id] = rs[j]; });
      }
      // optional unit pictures: a missing art file just means the
      // original had no sprite for that case (e.g. the fisherman)
      const tryGrab = async (id) => {
        for (const u of artOf(id)) {
          const r = await fetch(u);
          if (r.ok) return rmParseBmp(new Uint8Array(await r.arrayBuffer()));
        }
        return null;
      };
      for (let k = 0; k < optIds.length; k += 12) {
        const chunk = optIds.slice(k, k + 12);
        const rs = await Promise.all(chunk.map(tryGrab));
        chunk.forEach((id, j) => { files[id] = rs[j]; });
      }
      RM.frames = RM_FRAME_IDS.map((id) => files[id]);
      RM.masks = RM_MASK_IDS.map((id) => files[id]);
      RM.impr = RM_IMPR_IDS.map((id) => files[id]);
      RM.atlas750 = files[750];
      RM.atlas751 = files[751];
      RM.baseCanvas = RM.frames.map(rmToCanvas);
      RM.civIdle = RM_CIV_IDLE_IDS.map((id) => files[id] || null);
      RM.civWork = RM_CIV_WORK_IDS.map((id) => files[id] || null);
      RM.civAnim = RM_CIV_ANIM_IDS.map((id) => files[id] || null);
      RM.armyCounts = RM_ARMY_COUNT_IDS.map((id) => files[id] || null).filter(Boolean);
      RM.flagStrip = files[580] || null;
      RM.orderMarkers = files[806] || null;
      RM.fleetStrat = RM_FLEET_STRAT_IDS.map((id) => files[id] || null);
      RM.fleetOcean = RM_FLEET_OCEAN_IDS.map((id) => files[id] || null);
    }
    if (!RM.pal && RETAIL.palette) {
      RM.pal = new Uint8Array(256 * 3);
      for (let i = 0; i < 256; i++) {
        RM.pal[i * 3] = RETAIL.palette[i][0];
        RM.pal[i * 3 + 1] = RETAIL.palette[i][1];
        RM.pal[i * 3 + 2] = RETAIL.palette[i][2];
      }
    }
    RM.tiles = await api("/v1/games/local/map/render");
    rmDecodeRows();
    RM.tileCache.clear();
    rmBuildUnitCanvases();
    RM.ready = true;
    drawMap();
  } catch (e) {
    RM.ready = false; // the tinted art mode stays in force
    console.error("retail-map load failed: " + (e && e.message ? e.message : e));
  } finally {
    RM.loading = false;
    if (RM.pendingRefresh) {
      RM.pendingRefresh = false;
      loadRetailMapArt(false);
    }
  }
}


// --- retail ocean detail view (decompiled strategic_map/ocean_raster.rs
// and ocean_view.rs, verbatim tables). The ocean screen is a 16px-cell
// view of the same hex map: land cells fill with the owner's ocean
// palette color, borders are per-pixel patterns keyed to the tile
// index, markers (port-zone fleet frames, visited atlases, the 1422/
// 1423 improvement cells, worker and garrison sprites) sit on top, and
// the ocean routes are 0xc6 bresenham lines in doubled-column space.
const OC = {
  open: false,
  loading: false,
  img: null,            // full-map offscreen image (W x H at 16px cells)
  oc: null,             // /v1/games/local/ocean payload
  zoom: 1,              // 1 / 2 / 3 -> cell 16 / 32 / 48 px
  pan: { x: 0, y: 0 },  // image-space origin of the viewport
  drag: null,
  W: 108 * 16 + 8,
  H: 60 * 16,
  OWNER: [0xf3, 0x2a, 0x25, 0x1d, 0xf6, 0x8c, 0xbd, 0x0a, 0x0b, 0x0d, 0x29,
    0xde, 0xdf, 0xfa, 0x2c, 0x31, 0x33, 0x41, 0x48, 0xd0, 0xcd, 0xce, 0xcf, 0x1a],
  BORDER: [0x15, 0x2d, 0x1e, 0x1c, 0x30, 0xae, 0xca, 0x7d, 0x7d, 0x7d, 0x7d,
    0xe2, 0xe2, 0xe2, 0xe2, 0x51, 0x51, 0x51, 0x51, 0xf0, 0xf0, 0xf0, 0xf0, 0xc6],
  VOFF: [[5, 6, 7, 11, 5, 6, 7, 8, 10, 11, 12, 13, 2, 3, 4, 5],
    [2, 3, 9, 13, 2, 11, 12, 13, 2, 3, 4, 5, 10, 11, 12, 13],
    [4, 8, 10, 12, 3, 4, 9, 10, 6, 7, 8, 9, 6, 7, 8, 9]],
  DOFF: [[4, 5, 2, 2, 5, 5, 5, 5],
    [3, 3, 3, 4, 4, 4, 3, 4],
    [2, 2, 5, 5, 2, 3, 2, 2]],
  baseA: null, baseB: null, visited: null,
};

function ocOwner(t) {
  return t.own == null ? 23 : Math.min(t.own, 23);
}

function ocPut(out, x, y, c) {
  if (x >= 0 && x < OC.W && y >= 0 && y < OC.H) out[y * OC.W + x] = c;
}

// The decompiled per-edge pixel patterns (ocean_raster.rs). Directions:
// 0 NE, 1 E, 2 SE, 3 SW, 4 W, 5 NW (the core's neighbour order).
function ocBorderW(t, x, y, out, owners, provs, owner, current, put) {
  if (owners[4] < 0 || owners[4] === owner) {
    if (t.prov !== provs[4]) { for (let py = 0; py < 16; py++) put(0, py, current); }
    return;
  }
  const neighbor = owners[4];
  const border = OC.BORDER[neighbor];
  const pattern = (t.i % 4) * 4;
  if (owners[5] === owners[4]) {
    put(0, 0, OC.OWNER[neighbor]); put(1, 0, border);
    put(0, 1, border); put(1, 1, current);
  } else {
    put(0, 0, current); put(0, 1, current);
  }
  for (let o = 0; o < 4; o++) {
    const a = OC.VOFF[0][pattern + o], b = OC.VOFF[1][pattern + o], c = OC.VOFF[2][pattern + o];
    put(0, c, current); put(0, b, border); put(1, b, current);
    if (t.tn === 5) { put(0, a, current); put(1, c, current); put(2, b, current); }
  }
  if (owners[3] === owners[4]) {
    put(0, 14, border); put(1, 14, current);
    put(0, 15, border); put(1, 15, OC.OWNER[neighbor]);
  } else {
    put(0, 14, current); put(0, 15, current);
  }
}

function ocBorderE(t, x, y, out, owners, provs, owner, current, put, nb) {
  if (owners[1] < 0 || owners[1] === owner) return;
  const neighbor = owners[1];
  const border = OC.BORDER[neighbor];
  const pattern = ((nb[1] == null ? t.i : nb[1]) % 4) * 4;
  if (owners[0] === owners[1]) {
    put(14, 0, border); put(15, 0, OC.OWNER[Math.max(0, owners[4])]);
    put(15, 1, border); put(14, 1, current);
  } else {
    put(15, 0, current); put(15, 1, current);
  }
  for (let o = 0; o < 4; o++) {
    const a = OC.VOFF[0][pattern + o], b = OC.VOFF[1][pattern + o], c = OC.VOFF[2][pattern + o];
    put(15, c, current); put(15, b, border); put(14, b, current);
    if (t.tn === 5) { put(15, a, current); put(14, c, current); put(13, b, current); }
  }
  if (owners[2] === owners[1]) {
    put(15, 14, border); put(14, 14, current);
    put(15, 15, border); put(14, 15, OC.OWNER[Math.max(0, owners[4])]);
  } else {
    put(15, 14, current); put(15, 15, current);
  }
}

function ocUpperEdge(t, x, y, out, owners, provs, owner, current, put, nb, right) {
  const direction = right ? 0 : 5;
  const base_x = right ? 8 : 0;
  if (owners[direction] < 0 || owners[direction] === owner) {
    if (t.prov !== provs[direction]) { for (let px = 0; px < 8; px++) put(base_x + px, 0, current); }
    return;
  }
  const border = OC.BORDER[owners[direction]];
  const pattern_tile = right ? (nb[direction] == null ? t.i : nb[direction]) : t.i;
  const pattern = (pattern_tile % 4) * 2;
  if (!right && owners[5] !== owners[4]) { put(base_x, 0, current); put(base_x + 1, 0, current); }
  else if (right && owners[5] !== owner) { put(base_x, 0, current); put(base_x + 1, 0, current); }
  for (let o = 0; o < 2; o++) {
    const a = OC.DOFF[0][pattern + o], b = OC.DOFF[1][pattern + o], c = OC.DOFF[2][pattern + o];
    put(base_x + b, 0, current); put(base_x + a, 0, border); put(base_x + a, 1, current);
    if (t.tn === 5) { put(base_x + c, 0, current); put(base_x + b, 1, current); put(base_x + a, 2, current); }
  }
  if (!right && owners[0] !== owner) { put(base_x + 6, 0, current); put(base_x + 7, 0, current); }
  else if (right && owners[0] !== owners[1]) { put(base_x + 6, 0, current); put(base_x + 7, 0, current); }
}

function ocLowerEdge(t, x, y, out, owners, owner, current, put, nb, right) {
  const direction = right ? 2 : 3;
  if (owners[direction] < 0 || owners[direction] === owner) return;
  const base_x = right ? 8 : 0;
  const border = OC.BORDER[owners[direction]];
  const pattern_tile = right ? (nb[direction] == null ? t.i : nb[direction]) : t.i;
  const pattern = (pattern_tile % 4) * 2;
  if (right || owners[3] !== owners[4]) { put(base_x, 15, current); put(base_x + 1, 15, current); }
  for (let o = 0; o < 2; o++) {
    const a = OC.DOFF[0][pattern + o], b = OC.DOFF[1][pattern + o], c = OC.DOFF[2][pattern + o];
    put(base_x + b, 15, current); put(base_x + c, 15, border); put(base_x + c, 14, current);
    if (t.tn === 5) { put(base_x + a, 15, current); put(base_x + b, 14, current); put(base_x + c, 13, current); }
  }
  if ((right && owners[2] !== owners[1]) || (!right && owners[3] !== owners[2])) {
    put(base_x + 6, 15, current); put(base_x + 7, 15, current);
  }
}

function ocBorders(t, x, y, out) {
  const nb = rmNeighbors6(t.i);
  const owners = nb.map((nn) => nn == null ? -1 : ocOwner(RM.row[nn]));
  const provs = nb.map((nn) => nn == null ? null : RM.row[nn].prov);
  const owner = ocOwner(t);
  const current = OC.BORDER[owner];
  const put = (lx, ly, c) => ocPut(out, x + lx, y + ly, c);
  ocBorderW(t, x, y, out, owners, provs, owner, current, put);
  ocBorderE(t, x, y, out, owners, provs, owner, current, put, nb);
  ocUpperEdge(t, x, y, out, owners, provs, owner, current, put, nb, false);
  ocUpperEdge(t, x, y, out, owners, provs, owner, current, put, nb, true);
  ocLowerEdge(t, x, y, out, owners, owner, current, put, nb, true);
  ocLowerEdge(t, x, y, out, owners, owner, current, put, nb, false);
}

// The 1422/1423 improvement cells (ocean_raster.ocean_improvement_source_x).
function ocImprovementSourceX(t) {
  const owner = t.own == null ? 23 : t.own;
  if (t.fl & 1) return owner < 7 ? (owner + 0x16) * 16 : 0x1d * 16;
  if (t.fl & 32) return owner < 7 ? (owner * 2 + 0x40) * 16 : 0x4e * 16;
  if (t.fl & 4) return owner < 7 ? (owner + 0x26) * 16 : 0x2d * 16;
  return 0;
}

function ocBlitCell(dst, src, sx, x, y) {
  if (!src) return;
  for (let dy = 0; dy < 16; dy++) {
    for (let dx = 0; dx < 16; dx++) {
      const v = src.idx[dy * src.w + sx + dx];
      if (v === 0x10) continue;
      ocPut(dst, x + dx, y + dy, v);
    }
  }
}

// The full retail ocean raster (ocean_raster.compose_ocean_raster),
// computed once per map revision into the shared 950 palette index
// space; OC.img is its RGB rendering.
async function ocCompose() {
  const out = new Uint8Array(OC.W * OC.H).fill(0x1a);
  // 1. land ownership fills + borders
  for (let i = 0; i < RM.row.length; i++) {
    const t = RM.row[i];
    const row = (i / 108) | 0, col = i % 108;
    const x = col * 16 - (row % 2 === 0 ? 8 : 0);
    const y = row * 16;
    if (t.tn !== 5) {
      const c = OC.OWNER[ocOwner(t)];
      for (let dy = 0; dy < 16; dy++) {
        for (let dx = 0; dx < 16; dx++) ocPut(out, x + dx, y + dy, c);
      }
    }
    if (x >= 0) ocBorders(t, x, y, out);
  }
  // 2. markers: port-zone fleet frames, visited atlas, improvement cells
  const fleetIdx = (RM.tiles.ocean_fleet_atlas || 0) - 1401;
  const fleet = RM.fleetOcean[fleetIdx] || null;
  for (let i = 0; i < RM.row.length; i++) {
    const t = RM.row[i];
    const row = (i / 108) | 0, col = i % 108;
    const x = col * 16 - (row % 2 === 0 ? 8 : 0);
    const y = row * 16;
    const interesting = (t.action != null || t.visd > 0 ||
      ((t.fl & 3) !== 0 && t.g !== 0) || (t.fl & 4) !== 0);
    if (!interesting) continue;
    if (t.action != null && t.action >= 2 && fleet) {
      ocBlitCell(out, fleet, t.action * 16, x, y);
    } else if (t.visd > 0 && OC.visited) {
      ocBlitCell(out, OC.visited, (t.visd - 1) * 16, x, y);
    } else {
      const sx = ocImprovementSourceX(t);
      if (sx < 1024) ocBlitCell(out, OC.baseA, sx, x, y);
      else ocBlitCell(out, OC.baseB, sx - 1024, x, y);
    }
  }
  // 3. unit overlays (decomp draw_unit_overlays): civilians paint their
  // tile with the owner color plus the 0xe0 worker cell; each garrisoned
  // province paints its city tile with the owner color plus the
  // improvement cell.
  const units = RM.tiles.units || {};
  for (const c of units.civilian || []) {
    const t = RM.row[c[0]];
    if (!t) continue;
    const row = (c[0] / 108) | 0, col = c[0] % 108;
    const x = col * 16 - (row % 2 === 0 ? 8 : 0);
    const y = row * 16;
    const colr = OC.OWNER[ocOwner(t)];
    for (let dy = 0; dy < 16; dy++) {
      for (let dx = 0; dx < 16; dx++) ocPut(out, x + dx, y + dy, colr);
    }
    ocBlitCell(out, OC.baseA, 0xe0, x, y);
  }
  const cityByProv = new Map();
  if (OC.oc && OC.oc.prov_city) {
    for (const pc of OC.oc.prov_city) cityByProv.set(pc[0], pc[1]);
  }
  const seenProv = new Set();
  for (const a of units.army || []) {
    const t = RM.row[a[0]];
    if (!t || t.prov == null || seenProv.has(t.prov)) continue;
    seenProv.add(t.prov);
    const ct = cityByProv.get(t.prov) != null ? cityByProv.get(t.prov) : a[0];
    const tt = RM.row[ct];
    if (!tt) continue;
    const row = (ct / 108) | 0, col = ct % 108;
    const x = col * 16 - (row % 2 === 0 ? 8 : 0);
    const y = row * 16;
    const colr = OC.OWNER[ocOwner(tt)];
    for (let dy = 0; dy < 16; dy++) {
      for (let dx = 0; dx < 16; dx++) ocPut(out, x + dx, y + dy, colr);
    }
    const sx = ocImprovementSourceX(tt);
    if (sx < 1024) ocBlitCell(out, OC.baseA, sx, x, y);
    else ocBlitCell(out, OC.baseB, sx - 1024, x, y);
  }
  // 4. routes (0xc6 bresenham, doubled-column grid points)
  if (OC.oc) {
    for (const r of OC.oc.routes) {
      const sx = (((r[0] - 1 + 216) % 216)) * 8;
      const sy = r[1] * 16;
      const ex = (((r[2] - 1 + 216) % 216)) * 8;
      const ey = r[3] * 16;
      ocBresenham(out, sx, sy, ex, ey, 0xc6);
    }
  }
  // index -> RGB
  const c = document.createElement("canvas");
  c.width = OC.W; c.height = OC.H;
  const ctx = c.getContext("2d");
  const im = ctx.createImageData(OC.W, OC.H);
  const pal = RM.pal;
  for (let p = 0; p < out.length; p++) {
    const pi = out[p] * 3;
    im.data[p * 4] = pal[pi];
    im.data[p * 4 + 1] = pal[pi + 1];
    im.data[p * 4 + 2] = pal[pi + 2];
    im.data[p * 4 + 3] = 255;
  }
  ctx.putImageData(im, 0, 0);
  OC.img = c;
}

function ocBresenham(out, x0, y0, x1, y1, color) {
  let dx = Math.abs(x1 - x0), dy = Math.abs(y1 - y0);
  const sx = x0 < x1 ? 1 : -1, sy = y0 < y1 ? 1 : -1;
  let err = dx - dy, x = x0, y = y0;
  for (;;) {
    ocPut(out, x, y, color);
    if (x === x1 && y === y1) break;
    const e2 = 2 * err;
    if (e2 > -dy) { err -= dy; x += sx; }
    if (e2 < dx) { err += dx; y += sy; }
  }
}

async function loadOceanView() {
  if (OC.loading) return;
  OC.loading = true;
  try {
    if (!OC.baseA) {
      const artOf = (id) => ["pictenu", "pictpaid", "pictwv0", "pictuniv"]
        .map((a) => BASE + "/art/" + a + "_" + id + ".BMP.bmp");
      const grab = async (id) => {
        for (const u of artOf(id)) {
          const r = await fetch(u);
          if (r.ok) return rmParseBmp(new Uint8Array(await r.arrayBuffer()));
        }
        return null;
      };
      const [ba, bb, vi] = await Promise.all([grab(1422), grab(1423), grab(807)]);
      OC.baseA = ba; OC.baseB = bb; OC.visited = vi;
    }
    if (!OC.oc) OC.oc = await api("/v1/games/local/ocean");
    // the raster needs the shared palette and the fleet atlases, which
    // load with the map art; wait for that (bounded) instead of racing.
    // F10: once the art is definitively unavailable (load finished and
    // failed), stop waiting — the labeled view below is what we have.
    for (let i = 0; i < 60 && !(RM.pal && RM.tiles && RM.fleetOcean.length); i++) {
      if (!RETAIL.loading && !RETAIL.ready) break;
      await new Promise((r) => setTimeout(r, 500));
    }
    if (RM.pal && RM.tiles && RM.fleetOcean.length) await ocCompose();
    else await ocComposeLabeled(); // F10: art-less degrade, not a dead canvas
    if (OC.img) ocRenderVisible();
  } catch (e) {
    console.error("ocean view load failed: " + (e && e.message ? e.message : e));
  } finally {
    OC.loading = false;
  }
}

// F10: when the retail art is unavailable (it is not part of a public
// build), the ocean view degrades to a WORKING labeled view: owner-colored
// land from the standard /map payload, the game's own sea-zone names,
// the route lines, and port/depot/city marks. Close/zoom/pan/tap operate
// identically on either raster.
async function ocComposeLabeled() {
  const c = document.createElement("canvas");
  c.width = OC.W; c.height = OC.H;
  const ctx = c.getContext("2d");
  ctx.fillStyle = "#05070c"; ctx.fillRect(0, 0, OC.W, OC.H);
  const tiles = state.map && state.map.tiles;
  if (tiles) {
    for (const t of tiles) {
      const row = (t.i / 108) | 0, col = t.i % 108;
      const x = col * 16 - (row % 2 === 0 ? 8 : 0), y = row * 16;
      if (t.terrain && t.terrain !== "water") {
        ctx.fillStyle = ownerColor(t.owner) || "#454b54";
        ctx.fillRect(x, y, 16, 16);
        if (t.city || t.port || t.depot) {
          ctx.fillStyle = "#e8edf3";
          ctx.font = "600 10px system-ui";
          ctx.textAlign = "left"; ctx.textBaseline = "alphabetic";
          ctx.fillText(t.port ? "P" : (t.depot ? "D" : "C"), x + 5, y + 11);
        }
      }
    }
  }
  if (OC.oc) {
    ctx.strokeStyle = "rgba(160,175,190,0.55)"; ctx.lineWidth = 1;
    for (const r of OC.oc.routes) {
      const sx = (((r[0] - 1 + 216) % 216)) * 8, sy = r[1] * 16;
      const ex = (((r[2] - 1 + 216) % 216)) * 8, ey = r[3] * 16;
      ctx.beginPath(); ctx.moveTo(sx, sy); ctx.lineTo(ex, ey); ctx.stroke();
    }
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.font = "600 12px system-ui";
    for (const z of OC.oc.zones) {
      if (!z.display_name || z.active_tile == null) continue;
      const row = (z.active_tile / 108) | 0, col = z.active_tile % 108;
      const ix = (col * 16 + 8 - (row % 2 === 0 ? 8 : 0));
      const iy = row * 16 + 8;
      ctx.strokeStyle = "rgba(0,0,0,0.85)"; ctx.lineWidth = 3;
      ctx.strokeText(z.display_name, ix, iy);
      ctx.fillStyle = "#dfe6ee";
      ctx.fillText(z.display_name, ix, iy);
    }
  }
  OC.img = c;
}

function ocClampPan() {
  const cv = $("oceancanvas");
  if (!cv) return;
  const vw = cv.clientWidth / OC.zoom;
  const vh = cv.clientHeight / OC.zoom;
  OC.pan.x = Math.min(Math.max(OC.pan.x, 0), Math.max(0, OC.W - vw));
  OC.pan.y = Math.min(Math.max(OC.pan.y, 0), Math.max(0, OC.H - vh));
}

function ocRenderVisible() {
  const cv = $("oceancanvas");
  if (!cv || !OC.img) return;
  const dpr = window.devicePixelRatio || 1;
  const w = cv.clientWidth, h = cv.clientHeight;
  if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) {
    cv.width = Math.round(w * dpr);
    cv.height = Math.round(h * dpr);
  }
  const ctx = cv.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.fillStyle = "#05070c";
  ctx.fillRect(0, 0, w, h);
  ocClampPan();
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(OC.img, OC.pan.x, OC.pan.y, w / OC.zoom, h / OC.zoom, 0, 0, w, h);
  ctx.imageSmoothingEnabled = true;
  // zone labels at zoom >= 2
  if (OC.zoom >= 2 && OC.oc) {
    ctx.font = "600 11px system-ui";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.lineWidth = 3;
    ctx.strokeStyle = "rgba(0,0,0,0.8)";
    for (const z of OC.oc.zones) {
      if (!z.display_name || z.active_tile == null) continue;
      const row = (z.active_tile / 108) | 0, col = z.active_tile % 108;
      const ix = (col * 16 + 8 - (row % 2 === 0 ? 8 : 0)) - OC.pan.x;
      const iy = (row * 16 + 8) - OC.pan.y;
      const px = ix * OC.zoom, py = iy * OC.zoom;
      if (px < -60 || py < -20 || px > w + 60 || py > h + 20) continue;
      ctx.strokeText(z.display_name, px, py);
      ctx.fillStyle = "#dfe6ee";
      ctx.fillText(z.display_name, px, py);
      ctx.fillStyle = "#dfe6ee";
    }
  }
}

function ocTileAtPoint(px, py) {
  const ix = Math.floor(OC.pan.x + px / OC.zoom);
  const iy = Math.floor(OC.pan.y + py / OC.zoom);
  const row = Math.floor(iy / 16);
  if (row < 0 || row >= 60) return null;
  const col = Math.floor((ix + (row % 2 === 0 ? 8 : 0)) / 16);
  if (col < 0 || col >= 108) return null;
  return row * 108 + col;
}

function ocInfoLine(i) {
  const el = $("oceaninfo");
  if (!el) return;
  if (RM.row && RM.row[i]) {
    const t = RM.row[i];
    const parts = ["tile " + i, TERRAIN_CODES[t.tn] ? " " + TERRAIN_CODES[t.tn] : ""];
    if (t.own != null && t.own < 23) parts.push((t.own < 7 ? "major" : "minor") + " #" + t.own);
    if (t.prov != null) parts.push("province " + t.prov);
    if (t.fl & 4) parts.push("port");
    if (t.fl & 16) parts.push("depot");
    if (t.fort > 0) parts.push("fort lv" + t.fort);
    if (t.tl !== 0) parts.push("transport");
    el.textContent = parts.join(" \u00b7 ");
    return;
  }
  // F10: art-less view — the standard map's tiles carry the same facts.
  const t = state.map && state.map.tiles ? state.map.tiles[i] : null;
  if (!t) { el.textContent = ""; return; }
  const parts = ["tile " + i, t.terrain ? " " + (TERRAIN_CODES[t.terrain] || t.terrain) : ""];
  if (t.owner != null) parts.push((t.owner < 7 ? "major" : "minor") + " #" + t.owner);
  if (t.province != null && t.province >= 0) parts.push("province " + t.province);
  if (t.port) parts.push("port");
  if (t.depot) parts.push("depot");
  if (t.fortified) parts.push("fortified");
  el.textContent = parts.join(" \u00b7 ");
}

function toggleOceanView() {
  const btn = $("oceanbtn");
  const ov = $("oceanov");
  if (!ov) return;
  // the ocean raster lives in the retail palette: art mode is a
  // prerequisite, so open it if needed
  if (!OC.open && !(RETAIL.on && RETAIL.ready && RM.ready)) {
    if (!RETAIL.on) toggleRetailArt();
  }
  OC.open = !OC.open;
  ov.style.display = OC.open ? "block" : "none";
  if (OC.open) {
    if (btn) btn.classList.add("active");
    loadOceanView();
  } else if (btn) {
    btn.classList.remove("active");
  }
}

function initOceanView() {
  const btn = $("oceanbtn");
  if (btn) btn.addEventListener("click", toggleOceanView);
  const ov = $("oceanov");
  if (!ov) return;
  const close = $("oceanclose");
  if (close) close.addEventListener("click", toggleOceanView);
  const zin = $("oceanzoomin"), zout = $("oceanzoomout");
  if (zin) zin.addEventListener("click", () => { OC.zoom = Math.min(3, OC.zoom + 1); ocRenderVisible(); });
  if (zout) zout.addEventListener("click", () => { OC.zoom = Math.max(1, OC.zoom - 1); ocRenderVisible(); });
  const cv = $("oceancanvas");
  if (!cv) return;
  cv.addEventListener("pointerdown", (e) => {
    OC.drag = { x: e.clientX, y: e.clientY, px: OC.pan.x, py: OC.pan.y, moved: false };
    cv.setPointerCapture(e.pointerId);
  });
  cv.addEventListener("pointermove", (e) => {
    if (!OC.drag) return;
    const dx = e.clientX - OC.drag.x, dy = e.clientY - OC.drag.y;
    if (Math.abs(dx) + Math.abs(dy) > 4) OC.drag.moved = true;
    OC.pan.x = OC.drag.px - dx / OC.zoom;
    OC.pan.y = OC.drag.py - dy / OC.zoom;
    ocRenderVisible();
  });
  cv.addEventListener("pointerup", (e) => {
    if (OC.drag && !OC.drag.moved) {
      const r = cv.getBoundingClientRect();
      ocInfoLine(ocTileAtPoint(e.clientX - r.left, e.clientY - r.top));
    }
    OC.drag = null;
  });
  cv.addEventListener("wheel", (e) => {
    e.preventDefault();
    if (e.deltaY < 0) OC.zoom = Math.min(3, OC.zoom + 1);
    else OC.zoom = Math.max(1, OC.zoom - 1);
    ocRenderVisible();
  }, { passive: false });
  ov.addEventListener("keydown", (e) => { if (e.key === "Escape") toggleOceanView(); });
}
const RESOURCE_STYLES = {
  grain: { letter: "G", color: "#e8c84a" },
  fish: { letter: "F", color: "#5aa8d9" },
  timber: { letter: "T", color: "#8a6a3a" },
  iron: { letter: "I", color: "#9aa0a8" },
  coal: { letter: "C", color: "#4a4a4a" },
  livestock: { letter: "L", color: "#b08a5a" },
  fruit: { letter: "R", color: "#c25a7a" },
  cotton: { letter: "O", color: "#d8d8c8" },
  wool: { letter: "W", color: "#c8b8a8" },
  oil: { letter: "O", color: "#3a3a3a" },
  gold: { letter: "$", color: "#e8c84a" },
  gems: { letter: "◆", color: "#7ad9c8" },
  horses: { letter: "H", color: "#a88868" },
};

// Two-letter terrain codes, drawn on land tiles at working zooms.
// The retail map art conveys the same public fact with per-terrain
// icons; a code is the legible substitute (it is the terrain kind,
// which the manual's Terrain Tiles Table maps to possible resources).
const TERRAIN_CODES = {
  plains: "PL", farmland: "FA", forest: "FO", hills: "HI",
  mountain: "MO", swamp: "SW", desert: "DE",
};
// The manual's Terrain Tiles Table (retail manual p.19), collapsed to
// the core's eight terrain kinds: what each terrain can produce.
const TERRAIN_INFO = {
  plains: "grain, cotton, fruit, stock or horses (worked variants)",
  farmland: "grain, cotton or fruit (worked fields)",
  forest: "timber",
  hills: "wool and stock; barren hills carry iron or coal (prospector first)",
  mountain: "iron, coal, gold, gems (prospector first)",
  swamp: "oil (driller, prospector first)",
  desert: "oil (driller, prospector first)",
  water: "fish for adjacent ports; rivers can host ports",
};

const UNIT_LETTERS = {
  farmer: "f", prospector: "p", forester: "o", engineer: "e",
  rancher: "r", driller: "d", miner: "m", fisherman: "f",
  developer: "D",
};

// ---- state --------------------------------------------------------------

const state = {
  token: localStorage.getItem("imp-token") || "",
  map: null,
  // P3 (R04 client half): the map cache is keyed on the PAIR (session_id,
  // revision), not the revision alone. A replacement (new game / checkpoint
  // load) resets the revision to 0; keyed on revision alone the client
  // kept the prior world's map while claiming the current game was shown.
  lastMapKey: null,
  mapFirstFit: false,
  lastFittedSessionId: undefined,
  // P3 (R12/U5): the last successful world read, for the stale-status line.
  lastGood: null,
  phase: null,
  human: null,
  task: null,
  civilians: [],
  moveUnit: null,
  // P3 (R12): map-based work selection mode (a worker is picked for work;
  // the full legal set is highlighted on the map; a tap previews first).
  workMode: false,
  workUnit: null,
  workTile: null,
  workLegal: null,
  selection: null,       // tile under inspection (any phase)
  site: null,            // candidate tile under capital inspection
  footprint: [],         // tiles behind the site report
  capital: null,         // placed capital tile (marker + go-to)
  pendingCapital: null,
  pending: null,         // pending decision document
  instance: { sessions: false },
  newspaper: null,
  diagnostics: false,
};

// view: pan origin in px + tile size in px (discrete zoom steps)
const view = { x: 0, y: 0, t: 11 };
// Watch mode (2026-11-28): the pan/zoom position survives page reloads,
// so refreshing while watching a played world does not jump the view.
function restoreView() {
  if (view.restored) return;
  view.restored = true;
  try {
    const v = JSON.parse(localStorage.getItem("imp-view") || "null");
    if (v && Number.isFinite(v.x) && Number.isFinite(v.y) && Number.isFinite(v.t)) {
      view.x = v.x; view.y = v.y;
      if (ZOOM_STEPS.indexOf(v.t) >= 0) view.t = v.t;
    }
  } catch (e) { /* ignore */ }
}
let _viewSaveTimer = null;
function persistView() {
  if (_viewSaveTimer) clearTimeout(_viewSaveTimer);
  _viewSaveTimer = setTimeout(() => {
    try { localStorage.setItem("imp-view", JSON.stringify(view)); } catch (e) {}
  }, 400);
}
const ZOOM_STEPS = [4, 8, 13, 21, 34, 54, 64]; // 64 = the retail native tile size

// ---- api ----------------------------------------------------------------

async function api(path, body) {
  const res = await fetch(BASE + path, {
    method: body ? "POST" : "GET",
    headers: {
      "content-type": "application/json",
      ...(state.token ? { authorization: "Bearer " + state.token } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const j = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(j.detail || j.error || res.status), { status: res.status, j });
  return j;
}

// ---- map drawing ----------------------------------------------------------

function mapWUnits() { return 108.5; } // odd rows extend half a tile past col 107
function mapHUnits() { return 60; }

function drawMap() {
  restoreView();
  persistView();
  const c = $("map"), ctx = c.getContext("2d");
  const dpr = window.devicePixelRatio || 1;
  const cw = c.clientWidth, ch = c.clientHeight;
  if (c.width !== Math.round(cw * dpr) || c.height !== Math.round(ch * dpr)) {
    c.width = Math.round(cw * dpr);
    c.height = Math.round(ch * dpr);
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, cw, ch);
  if (!state.map) return;
  const m = state.map;
  const tiles = m.tiles;
  const t = view.t;
  const x0 = Math.max(0, Math.floor(-view.x / t) - 1);
  const x1 = Math.min(108, Math.ceil((cw - view.x) / t) + 1);
  const y0 = Math.max(0, Math.floor(-view.y / t) - 1);
  const y1 = Math.min(60, Math.ceil((ch - view.y) / t) + 1);

  // direction bits: NE=1 E=2 SE=4 SW=8 W=16 NW=32 (retail order)
  const EDGE = [
    [[0.5, 0], [1, 0.5]],   // NE
    [[1, 0], [1, 1]],       // E
    [[1, 0.5], [0.5, 1]],   // SE
    [[0.5, 1], [0, 0.5]],   // SW
    [[0, 0], [0, 1]],       // W
    [[0, 0.5], [0.5, 0]],   // NW
  ];

  for (let r = y0; r < y1; r++) {
    for (let c2 = x0; c2 < x1; c2++) {
      const i = r * 108 + c2;
      const tl = tiles[i];
      if (!tl) continue;
      const u = tileUnits(i, 108);
      const sx = view.x + u.x * t;
      const sy = view.y + u.y * t;
      if (sx + t < 0 || sy + t < 0 || sx > cw || sy > ch) continue;
      // Original-art mode: the tile is the composed retail picture
      // (terrain frame + wedges + coast + river + borders + markers +
      // resources) instead of the standard flat rendering.
      if (rmActive()) { rmDrawTile(ctx, i, sx, sy, t); continue; }

      // terrain
      ctx.fillStyle = TERRAIN_COLORS[tl.terrain] || "#333";
      ctx.fillRect(sx, sy, t + 0.5, t + 0.5);

      // ownership tint (preserves terrain: semi-transparent)
      const oc = RETAIL.on ? (retailNationColor(tl.owner, false) || ownerColor(tl.owner)) : ownerColor(tl.owner);
      if (oc) {
        ctx.globalAlpha = tl.owner < 7 ? 0.42 : 0.3;
        ctx.fillStyle = oc;
        ctx.fillRect(sx, sy, t + 0.5, t + 0.5);
        ctx.globalAlpha = 1;
      }

      if (t >= 6) {
        // borders
        if (tl.border) {
          ctx.strokeStyle = "rgba(10,10,14,0.75)";
          ctx.lineWidth = Math.max(1, t * 0.08);
          for (let d = 0; d < 6; d++) {
            if (tl.border & (1 << d)) {
              const [a, b] = EDGE[d];
              ctx.beginPath();
              ctx.moveTo(sx + a[0] * t, sy + a[1] * t);
              ctx.lineTo(sx + b[0] * t, sy + b[1] * t);
              ctx.stroke();
            }
          }
        }
        // coast
        if (tl.coast && tl.terrain === "water") {
          ctx.strokeStyle = "rgba(150,200,235,0.8)";
          ctx.lineWidth = Math.max(1, t * 0.12);
          for (let d = 0; d < 6; d++) {
            if (tl.coast & (1 << d)) {
              const [a, b] = EDGE[d];
              ctx.beginPath();
              ctx.moveTo(sx + a[0] * t, sy + a[1] * t);
              ctx.lineTo(sx + b[0] * t, sy + b[1] * t);
              ctx.stroke();
            }
          }
        }
        // river (presence marker; the core holds the exact sprite)
        if (tl.river) {
          ctx.fillStyle = "#2e6f9e";
          const cx = sx + t / 2, cy = sy + t / 2;
          ctx.beginPath();
          ctx.arc(cx, cy, Math.max(1.5, t * 0.14), 0, Math.PI * 2);
          ctx.fill();
        }
      }

      // terrain code (legibility at working zooms; the terrain kind
      // is public data, the map art just usually spells it with icons)
      if (t >= 21) {
        const code = TERRAIN_CODES[tl.terrain];
        if (code) {
          ctx.font = `600 ${Math.max(7, Math.round(t * 0.36))}px system-ui`;
          ctx.textAlign = "left";
          ctx.textBaseline = "top";
          ctx.lineWidth = 1;
          ctx.strokeStyle = "rgba(0,0,0,0.6)";
          ctx.strokeText(code, sx + 1.5, sy + 1.5);
          ctx.fillStyle = "#ffffff";
          ctx.fillText(code, sx + 1.5, sy + 1.5);
          ctx.textBaseline = "alphabetic";
        }
      }

      // resources (lettered; hidden deposits are simply absent —
      // the gateway already applies the visibility rule)
      if (t >= 8 && tl.resources && tl.resources.length) {
        tl.resources.slice(0, 2).forEach((res, k) => {
          const st = RESOURCE_STYLES[res] || { letter: res[0].toUpperCase(), color: "#ddd" };
          const px = sx + t * (0.32 + 0.36 * k);
          const py = sy + t * 0.42;
          ctx.font = `bold ${Math.max(8, Math.round(t * 0.5))}px system-ui`;
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          ctx.lineWidth = 2.5;
          ctx.strokeStyle = "rgba(0,0,0,0.8)";
          ctx.strokeText(st.letter, px, py);
          ctx.fillStyle = st.color;
          ctx.fillText(st.letter, px, py);
        });
        const dev = tl.dev || {};
        const dsum = (dev.surface || 0) + (dev.extractive || 0);
        if (dsum > 0) {
          ctx.font = `${Math.max(7, Math.round(t * 0.38))}px system-ui`;
          ctx.fillStyle = "#ffe9a8";
          ctx.textAlign = "right";
          ctx.fillText("lv" + dsum, sx + t - 1, sy + t - 1);
        }
      }

      // town / capital / fort markers
      const cx = sx + t / 2, cy = sy + t / 2;
      if (tl.fortified) {
        ctx.strokeStyle = "rgba(255,255,255,0.55)";
        ctx.lineWidth = 1;
        const s = Math.max(2, t * 0.3);
        ctx.strokeRect(cx - s / 2, cy - s / 2, s, s);
      }
      if (tl.city || tl.depot || tl.port) {
        ctx.fillStyle = "#fff";
        const s = Math.max(3, t * 0.4);
        ctx.fillRect(cx - s / 2, cy - s / 2, s, s);
        if (t >= 16 && (tl.port || tl.depot)) {
          ctx.font = `bold ${Math.max(7, Math.round(t * 0.32))}px system-ui`;
          ctx.fillStyle = "#ffe9a8";
          ctx.textAlign = "center";
          ctx.fillText((tl.port ? "P" : "") + (tl.depot ? "D" : ""), cx, sy - 2);
        }
      }

      // units on this tile
      if (t >= 8 && tl.units && tl.units.length) {
        tl.units.slice(0, 3).forEach((un, k) => {
          const ux = sx + t * (0.25 + 0.25 * k);
          const uy = sy + t * 0.8;
          if (RETAIL.on && RETAIL.ready && RETAIL.infantry && t >= 13) {
            // original unit sprite (magenta-keyed in the source art)
            const s = Math.max(8, Math.round(t * 0.5));
            ctx.drawImage(RETAIL.infantry, ux - s / 2, uy - s, s, s * 1.2);
          } else {
            ctx.fillStyle = RETAIL.on ? (retailNationColor(un.owner, false) || "#ccc") : (ownerColor(un.owner) || "#ccc");
            ctx.beginPath();
            ctx.arc(ux, uy, Math.max(2, t * 0.13), 0, Math.PI * 2);
            ctx.fill();
            if (t >= 16) {
              ctx.font = `${Math.max(7, Math.round(t * 0.28))}px system-ui`;
              ctx.fillStyle = "#000";
              ctx.textAlign = "center";
              ctx.textBaseline = "middle";
              ctx.fillText(UNIT_LETTERS[un.type] || "?", ux, uy);
            }
          }
        });
      }

      // footprint highlight (capital site report)
      if (state.footprint.length && state.footprint.includes(i)) {
        ctx.strokeStyle = "#ffd24d";
        ctx.lineWidth = Math.max(1.5, t * 0.1);
        ctx.strokeRect(sx + 1, sy + 1, t - 2, t - 2);
      }
      // selection
      if (state.selection === i) {
        ctx.strokeStyle = "#ffe08a";
        ctx.lineWidth = Math.max(2, t * 0.14);
        ctx.strokeRect(sx + 1, sy + 1, t - 2, t - 2);
      }
    }
  }

  // original-art unit pass: army badges, fleet frames and civilian
  // sprites (decomp z-order per tile: army, naval, civilian), drawn
  // over the tiles but under the capital marker and labels
  if (rmActive() && RM.unitArmy) {
    for (let r = y0; r < y1; r++) {
      for (let c2 = x0; c2 < x1; c2++) {
        const i = r * 108 + c2;
        const u2 = tileUnits(i, 108);
        const sx = view.x + u2.x * t;
        const sy = view.y + u2.y * t;
        if (sx + t < 0 || sy + t < 0 || sx > cw || sy > ch) continue;
        for (const m of [RM.unitArmy, RM.unitNaval, RM.unitCiv]) {
          const cv = m.get(i);
          if (!cv) continue;
          const scale = t / 64;
          ctx.imageSmoothingEnabled = false;
          ctx.drawImage(cv, sx + (t - cv.width * scale) / 2, sy + (t - cv.height * scale) / 2, cv.width * scale, cv.height * scale);
          ctx.imageSmoothingEnabled = true;
        }
      }
    }
  }

  // P3 (R12): work-mode legal-site highlights. Drawn in their own pass
  // (the per-tile block above is skipped in original-art mode, so this
  // pass is what makes the highlights work in both render modes).
  // Gold = a legal work site for the picked worker; white = the site
  // currently previewed in the site box.
  if (state.workMode && state.workLegal) {
    for (let r = y0; r < y1; r++) {
      for (let c2 = x0; c2 < x1; c2++) {
        const i = r * 108 + c2;
        if (!state.workLegal.has(i)) continue;
        const u = tileUnits(i, 108);
        const sx = view.x + u.x * t;
        const sy = view.y + u.y * t;
        if (sx + t < 0 || sy + t < 0 || sx > cw || sy > ch) continue;
        const preview = state.workTile === i;
        ctx.strokeStyle = preview ? "#ffffff" : "rgba(255, 210, 77, 0.95)";
        ctx.lineWidth = Math.max(2, t * (preview ? 0.16 : 0.1));
        ctx.strokeRect(sx + 1, sy + 1, t - 2, t - 2);
      }
    }
  }

  // capital marker (on top of everything); in original-art mode the
  // nation's own coat of arms stands beside the cross.
  if (state.capital != null) {
    const u = tileUnits(state.capital, 108);
    const cx = view.x + (u.x + 0.5) * t;
    const cy = view.y + (u.y + 0.5) * t;
    if (cx > -t && cy > -t && cx < cw + t && cy < ch + t) {
      const s = Math.max(5, t * 0.42);
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = Math.max(2, t * 0.12);
      ctx.beginPath();
      ctx.moveTo(cx - s, cy); ctx.lineTo(cx + s, cy);
      ctx.moveTo(cx, cy - s); ctx.lineTo(cx, cy + s);
      ctx.stroke();
      if (RETAIL.on && RETAIL.ready && state.human !== null) {
        const coat = RETAIL.coats[state.human];
        if (coat) {
          const cs = Math.max(18, Math.round(t * 1.1));
          ctx.drawImage(coat, cx + s + 4, cy - cs / 2, cs, cs);
        }
      }
    }
  }

  // nation labels (always drawn; font scales with zoom)
  if (m.nations) {
    const fs = Math.min(22, Math.max(9, t * 0.7));
    if (t >= 4) {
      ctx.font = `600 ${fs}px system-ui`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      for (const n of m.nations) {
        if (!n.label || !n.owned_tiles) continue;
        const lx = view.x + n.label.x * t;
        const ly = view.y + n.label.y * t;
        if (lx < -60 || ly < -20 || lx > cw + 60 || ly > ch + 20) continue;
        ctx.lineWidth = 3;
        ctx.strokeStyle = "rgba(0,0,0,0.85)";
        const label = n.id === state.human ? n.name + " (you)" : n.name;
        ctx.strokeText(label, lx, ly);
        ctx.fillStyle = n.id === state.human ? "#ffe9a8" : "#ffffff";
        ctx.fillText(label, lx, ly);
      }
    }
    // town names at readable zoom
    if (t >= 16) {
      ctx.font = `500 ${Math.max(9, Math.round(t * 0.4))}px system-ui`;
      for (const tl of tiles) {
        if (!tl.town || !tl.town.name) continue;
        if (tl.i < y0 * 108 || tl.i >= y1 * 108) continue;
        const u = tileUnits(tl.i, 108);
        const tx = view.x + (u.x + 0.5) * t;
        const ty = view.y + (u.y + 0.5) * t;
        if (tx < -40 || ty < -20 || tx > cw + 40 || ty > ch + 20) continue;
        ctx.textAlign = "center";
        ctx.lineWidth = 2.5;
        ctx.strokeStyle = "rgba(0,0,0,0.85)";
        ctx.strokeText(tl.town.name, tx, ty - t * 0.55 - 2);
        ctx.fillStyle = "#fff";
        ctx.fillText(tl.town.name, tx, ty - t * 0.55 - 2);
      }
    }
  }
}

function drawMinimap() {
  const c = $("minimap"), ctx = c.getContext("2d");
  const w = c.width, h = c.height;
  ctx.clearRect(0, 0, w, h);
  if (!state.map) return;
  const sx = w / mapWUnits(), sy = h / mapHUnits();
  for (const tl of state.map.tiles) {
    const u = tileUnits(tl.i, 108);
    ctx.fillStyle = TERRAIN_COLORS[tl.terrain] || "#333";
    ctx.fillRect(u.x * sx, u.y * sy, sx + 0.5, sy + 0.5);
    if (tl.owner !== null) {
      ctx.globalAlpha = 0.5;
      ctx.fillStyle = ownerColor(tl.owner);
      ctx.fillRect(u.x * sx, u.y * sy, sx + 0.5, sy + 0.5);
      ctx.globalAlpha = 1;
    }
  }
  if (state.capital != null) {
    const u = tileUnits(state.capital, 108);
    ctx.fillStyle = "#fff";
    ctx.fillRect(u.x * sx - 1, u.y * sy - 1, 3, 3);
  }
  // viewport rectangle
  const mc = $("map").clientWidth, mh = $("map").clientHeight;
  const rx = (-view.x / view.t) * sx;
  const ry = (-view.y / view.t) * sy;
  const rw = (mc / view.t) * sx;
  const rh = (mh / view.t) * sy;
  ctx.strokeStyle = "#ffe08a";
  ctx.lineWidth = 1.5;
  ctx.strokeRect(rx, ry, rw, rh);
}

function clampPan() {
  const mc = $("map").clientWidth, mh = $("map").clientHeight;
  const mw = mapWUnits() * view.t, mh2 = mapHUnits() * view.t;
  view.x = Math.min(mc * 0.5, Math.max(mc - mw - mc * 0.5, view.x));
  view.y = Math.min(mh * 0.5, Math.max(mh - mh2 - mh * 0.5, view.y));
}

function fitWholeMap() {
  const mc = $("map").clientWidth, mh = $("map").clientHeight;
  const fit = Math.min(mc / mapWUnits(), mh / mapHUnits());
  let zi = 0;
  for (let i = 0; i < ZOOM_STEPS.length; i++) if (ZOOM_STEPS[i] <= fit) zi = i;
  view.t = ZOOM_STEPS[zi];
  view.x = (mc - mapWUnits() * view.t) / 2;
  view.y = (mh - mapHUnits() * view.t) / 2;
  $("zoomlabel").textContent = "zoom " + view.t + "px";
  clampPan();
  drawMap();
  drawMinimap();
}

function centerOn(pxUnits, pyUnits) {
  const mc = $("map").clientWidth, mh = $("map").clientHeight;
  view.x = mc / 2 - pxUnits * view.t;
  view.y = mh / 2 - pyUnits * view.t;
  clampPan();
  drawMap();
  drawMinimap();
}

// ---- map interactions ----------------------------------------------------

function initArtToggle() {
  const b = $("arttoggle");
  if (b) {
    b.onclick = (e) => {
      e.preventDefault();
      toggleRetailArt();
    };
  }
}

function initMapInput() {
  const c = $("map");
  let down = null, moved = false;
  const ptrs = new Map();
  let pinch = null;
  const pinchState = () => {
    const [a, b] = [...ptrs.values()];
    return {
      d: Math.hypot(a.x - b.x, a.y - b.y),
      mx: (a.x + b.x) / 2,
      my: (a.y + b.y) / 2,
    };
  };
  c.addEventListener("pointerdown", (e) => {
    c.setPointerCapture(e.pointerId);
    ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (ptrs.size === 2) {
      // second finger lands: hand over from pan to pinch
      pinch = { d0: pinchState().d, t0: view.t };
      down = null;
      moved = false;
    } else if (ptrs.size === 1) {
      down = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y };
      moved = false;
    }
  });
  c.addEventListener("pointermove", (e) => {
    if (ptrs.has(e.pointerId)) ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pinch && ptrs.size === 2) {
      const s = pinchState();
      if (pinch.d0 > 0 && s.d > 0) {
        const r = c.getBoundingClientRect();
        const px = s.mx - r.left, py = s.my - r.top;
        const uxA = (px - view.x) / view.t, uyA = (py - view.y) / view.t;
        view.t = Math.min(ZOOM_STEPS[ZOOM_STEPS.length - 1],
                          Math.max(ZOOM_STEPS[0], pinch.t0 * (s.d / pinch.d0)));
        view.x = px - uxA * view.t;
        view.y = py - uyA * view.t;
        $("zoomlabel").textContent = "zoom " + Math.round(view.t) + "px";
        clampPan();
        drawMap();
        drawMinimap();
      }
      return;
    }
    if (!down) return;
    const dx = e.clientX - down.x, dy = e.clientY - down.y;
    if (!moved && Math.hypot(dx, dy) > 4) moved = true;
    if (moved) {
      view.x = down.vx + dx;
      view.y = down.vy + dy;
      clampPan();
      drawMap();
      drawMinimap();
    }
  });
  c.addEventListener("pointerup", (e) => {
    c.releasePointerCapture(e.pointerId);
    ptrs.delete(e.pointerId);
    if (pinch) {
      if (ptrs.size < 2) {
        // last finger of the pinch: keep the survivor as a pure pan so a
        // release can never fire a tile pick
        pinch = null;
        const rest = [...ptrs.values()];
        if (rest.length) {
          down = { x: rest[0].x, y: rest[0].y, vx: view.x, vy: view.y };
          moved = true;
        }
      }
      return;
    }
    const wasDrag = moved;
    down = null;
    moved = false;
    if (wasDrag) return;
    const r = c.getBoundingClientRect();
    const i = pickTile(e.clientX - r.left, e.clientY - r.top, view, 108, 60);
    if (i === null) return;
    if (state.phase === "CapitalSelection") selectSite(i);
    else if (state.moveUnit) moveCivilian(state.moveUnit, i);
    else selectTile(i);
  });
  c.addEventListener("pointercancel", (e) => {
    ptrs.delete(e.pointerId);
    if (pinch && ptrs.size < 2) pinch = null;
    down = null;
    moved = false;
  });
  c.addEventListener("wheel", (e) => {
    e.preventDefault();
    zoomStep(e.deltaY < 0 ? 1 : -1, e);
  }, { passive: false });
  $("zoomin").onclick = () => zoomStep(1);
  $("zoomout").onclick = () => zoomStep(-1);
  $("resetview").onclick = fitWholeMap;
  $("gotohome").onclick = () => {
    if (state.map && state.map.nations) {
      const n = state.map.nations.find((n) => n.id === state.human);
      if (n && n.label) centerOn(n.label.x, n.label.y);
    }
  };
  $("gotocapital").onclick = () => {
    if (state.capital != null) {
      const u = tileUnits(state.capital, 108);
      centerOn(u.x + 0.5, u.y + 0.5);
    }
  };
  $("minimap").addEventListener("click", (e) => {
    if (!state.map) return;
    const r = e.target.getBoundingClientRect();
    const mx = (e.clientX - r.left) / e.target.width * mapWUnits();
    const my = (e.clientY - r.top) / e.target.height * mapHUnits();
    centerOn(mx, my);
  });
  window.addEventListener("resize", () => { clampPan(); drawMap(); drawMinimap(); });
}

function zoomStep(dir, e) {
  const zi = ZOOM_STEPS.indexOf(view.t);
  const next = Math.min(ZOOM_STEPS.length - 1, Math.max(0, (zi < 0 ? 2 : zi) + dir));
  if (next === zi && zi >= 0) return;
  const mc = $("map").clientWidth, mh = $("map").clientHeight;
  const px = e ? e.offsetX : mc / 2;
  const py = e ? e.offsetY : mh / 2;
  const uxA = (px - view.x) / view.t;
  const uyA = (py - view.y) / view.t;
  view.t = ZOOM_STEPS[next];
  view.x = px - uxA * view.t;
  view.y = py - uyA * view.t;
  $("zoomlabel").textContent = "zoom " + view.t + "px";
  clampPan();
  drawMap();
  drawMinimap();
}

// ---- legend ----------------------------------------------------------------

function renderLegend() {
  const el = $("legendcontent");
  if (!state.map || !state.map.nations) return;
  const parts = ["<div class='lgroup'>Nations</div>"];
  for (const n of state.map.nations) {
    const you = n.id === state.human ? " (you)" : "";
    const sw = RETAIL.on
      ? `<span class='sw' style='background:${retailNationColor(n.id, false) || NATION_COLORS[n.id]}'></span>`
      : `<span class='sw' style='background:${NATION_COLORS[n.id]}'></span>`;
    parts.push(`<div class='lrow'>${sw}${n.name}${you}</div>`);
  }
  if (RETAIL.on) {
    parts.push("<div class='lgroup'>Original art (retail)</div>");
    parts.push(`<div class='lrow muted'>the map above is the original 1997 rendering — the game's own terrain pictures, borders, settlements and icons; the owner map below is the original overview (majors distinct, minors gray, sea empty)</div>`);
    parts.push(`<div class='lrow ownmaprow'><span id='ownmapslot'></span></div>`);
    if (RETAIL.flags) {
      parts.push(`<div class='lrow muted'>major flags (from the original atlas):</div><div class='lrow flagrow'>`);
      for (let id = 0; id < 7; id++) {
        parts.push(`<span class='flagcellwrap' data-flag='${id}'></span>`);
      }
      parts.push(`</div>`);
    }
    if (state.human !== null && RETAIL.coats[state.human]) {
      parts.push(`<div class='lrow owncoatrow'><span id='owncoatslot'></span><span class='muted'>your coat of arms (original)</span></div>`);
    }
    parts.push(`<div class='lrow muted'>toggle: the “original art” button in the map bar</div>`);
  }
  parts.push(`<div class='lrow muted' style='margin-top:4px'>shaded land = other states</div>`);
  parts.push("<div class='lgroup'>Terrain (code on the map)</div>");
  for (const name of ["plains", "farmland", "forest", "hills", "mountain", "swamp", "desert", "water"]) {
    const code = TERRAIN_CODES[name] ? ` <span class='muted'>${TERRAIN_CODES[name]}</span>` : "";
    parts.push(`<div class='lrow'><span class='sw' style='background:${TERRAIN_COLORS[name] || "#333"}'></span>${name}${code}<br><span class='muted'>→ ${TERRAIN_INFO[name]}</span></div>`);
  }
  parts.push(`<div class='lrow muted'>mineral and oil deposits stay hidden until a prospector finds them (retail rule); the terrain tells you what to expect</div>`);
  parts.push("<div class='lgroup'>Markers</div>");
  parts.push(`<div class='lrow'><span class='sw swx' style='background:#fff'></span>town · capital = white cross</div>`);
  parts.push(`<div class='lrow'><span class='sw' style='background:none;border:1px solid #999'></span>fortified</div>`);
  parts.push(`<div class='lrow'><span class='sw' style='background:#2e6f9e;border-radius:50%'></span>river</div>`);
  parts.push(`<div class='lrow muted'>P/D = port / depot · lv = development level</div>`);
  parts.push("<div class='lgroup'>Resources visible to you</div>");
  {
    const seen = {};
    for (const tl of state.map.tiles) for (const r of tl.resources || []) seen[r] = (seen[r] || 0) + 1;
    const names = Object.keys(seen).sort();
    if (names.length) {
      for (const r of names) {
        const st = RESOURCE_STYLES[r] || { letter: r[0].toUpperCase(), color: "#ddd" };
        parts.push(`<div class='lrow'><span class='sw' style='background:${st.color}'></span>${r} ×${seen[r]}</div>`);
      }
    } else {
      parts.push(`<div class='lrow muted'>none yet — mineral deposits stay hidden until a prospector discovers them (retail rule); developed land shows its produce</div>`);
    }
  }
  parts.push("<div class='lgroup'>Controls</div>");
  parts.push(`<div class='lrow muted'>drag to pan · pinch / wheel / + − to zoom · tap the minimap to jump</div>`);
  el.innerHTML = parts.join("");
  if (RETAIL.on && state.map) {
    const slot = $("ownmapslot");
    if (slot) {
      const om = buildOwnerMap();
      if (om) slot.appendChild(om);
    }
    if (RETAIL.flags) {
      el.querySelectorAll(".flagcellwrap").forEach((w) => {
        const f = flagCell(parseInt(w.dataset.flag, 10));
        if (f) w.appendChild(f);
      });
    }
    const cs = $("owncoatslot");
    if (cs && state.human !== null && RETAIL.coats[state.human]) {
      const im = new Image();
      im.className = "owncoat";
      im.src = RETAIL.coats[state.human].src;
      cs.appendChild(im);
    }
  }
  const lg = $("legend");
  // At phone-size maps the legend would cover a big share of the map,
  // so it starts collapsed below 1100px in either orientation (user can
  // still open it on purpose). Desktop widths keep the standing legend.
  // Once the user has toggled it we never override them again.
  if (!lg._userTouched && window.innerWidth < 1100) {
    lg.classList.add("hidden");
    $("legendtoggle").textContent = "legend";
  }
  $("legendtoggle").onclick = () => {
    lg._userTouched = true;
    const hidden = lg.classList.toggle("hidden");
    $("legendtoggle").textContent = hidden ? "legend" : "hide";
  };
}


// Phone layout: the worker flow is the first thing a player wants to
// reach (move a worker, order work), but on a phone page it sat four
// sections down, behind the city orders and the economy loop (owner
// 2026-11-29: tapped a tile on the phone, saw only tile info, never
// found the worker list). On phone widths the "Your people" pair moves
// directly below the selected-place pair; on desktop widths the
// original order is restored. Pure DOM reordering: no observation,
// digest or command surface changes.
const PANEL_PHONE_WIDTH = 1100; // same breakpoint as the legend
let panelPhoneState = null;
function layoutPanels() {
  const panel = $("panel");
  if (!panel) return;
  const box = $("peoplebox");
  if (!box || !box.previousElementSibling) return;
  const h2 = box.previousElementSibling;
  const phone = window.innerWidth < PANEL_PHONE_WIDTH;
  if (phone === panelPhoneState) return;
  panelPhoneState = phone;
  const anchor = phone ? $("sitebox") : $("economybox");
  if (!anchor) return;
  const after = anchor.nextSibling;
  if (after !== h2) {
    panel.insertBefore(h2, after);
    panel.insertBefore(box, h2.nextSibling);
  }
}

// Scroll the response panel into view after a map selection, so a
// phone user who just tapped a tile sees the result without hunting
// for it. block:'nearest' only moves the page if the box is out of
// view; in the two-column layout it nudges the panel's inner scroll.
function revealSitebox() {
  $("sitebox").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

// ---- site / tile inspection -------------------------------------------------

// The strip directly under the map. The capital-selection loop is
// tap, read, tap, read: the result must update in place, in thumb
// reach, without the page scrolling away from the map. The detailed
// card (sitebox) still renders below for the deliberate actions
// (confirm / cancel), it just no longer yanks the page.
function setSiteline(html) {
  const el = $("siteline");
  if (el) el.innerHTML = html;
}
function footprintSummary(footprint) {
  const m = state.map;
  const counts = {};
  let rivers = 0, towns = 0;
  for (const i of footprint || []) {
    const tl = m.tiles[i];
    if (!tl) continue;
    counts[tl.terrain] = (counts[tl.terrain] || 0) + 1;
    if (tl.river) rivers++;
    if (tl.town) towns++;
  }
  const bits = Object.entries(counts).map(([k, v]) => v + " " + k).join(", ");
  let s = bits;
  if (rivers) s += ` · ${rivers} river${rivers > 1 ? "s" : ""}`;
  if (towns) s += ` · ${towns} town${towns > 1 ? "s" : ""}`;
  return s;
}

async function selectSite(tile) {
  state.selection = tile;
  state.site = tile;
  state.footprint = [];
  const m = state.map;
  const x = Math.floor(tile / m.width), y = tile % m.width;
  $("sitebox").innerHTML = `<b>site ${tile} (${x}, ${y})</b> — checking…`;
  drawMap();
  drawMinimap();
  let p;
  try {
    p = await api("/v1/games/local/capital-preview?tile=" + tile);
  } catch (e) {
    $("sitebox").innerHTML = `<b>site ${tile}</b> — preview failed: ${esc(e.message)}`;
    return;
  }
  if (state.site !== tile) return; // superseded by a newer selection
  const tl = state.map.tiles[tile] || {};
  const tname = esc(tl.terrain || "?");
  if (!p.legal) {
    $("sitebox").innerHTML =
      `<b>site ${tile} (${x}, ${y}): cannot build here</b><br>${esc(p.reason)}<br>
       <button id="sitecancel" type="button">cancel selection</button>`;
    $("sitecancel").onclick = cancelSite;
    setSiteline(`<span class='sl-illegal'>site (${x}, ${y}) ${tname} — ${esc(p.reason)}</span>`);
  } else {
    state.footprint = p.footprint;
    const yields = Object.entries(p.yields || {})
      .filter(([, v]) => v > 0).map(([k, v]) => k + " " + v).join(", ") || "none visible yet (discovery)";
    $("sitebox").innerHTML =
      `<b>site ${tile} (${x}, ${y}): legal capital site</b><br>
       around the site → ${esc(footprintSummary(p.footprint))}<br>
       resources around the site → ${esc(yields)}<br>
       total local food: <b>${p.total_food}</b> · sustainable population: <b>${p.sustainable_population}</b><br>
       <span class="muted">${esc(p.assumptions)}</span><br>
       <button id="siteconfirm" class="primary" type="button">establish capital here</button>
       <button id="sitecancel" type="button">cancel</button>`;
    $("siteconfirm").onclick = () => {
      state.pendingCapital = tile;
      sendCommand("confirm_capital_site", { tile });
    };
    $("sitecancel").onclick = cancelSite;
    setSiteline(`<span class='sl-legal'>legal</span> · site (${x}, ${y}) <b>${tname}</b> — around: ${esc(footprintSummary(p.footprint))} — resources: ${esc(yields)} — food ${p.total_food} · pop ${p.sustainable_population}`);
  }
  drawMap();
  drawMinimap();
}

function cancelSite() {
  state.site = null;
  state.selection = null;
  state.footprint = [];
  $("sitebox").innerHTML = "<span class='muted'>Selection cancelled — nothing was built.</span>";
  setSiteline("<span class='muted'>selection cancelled — nothing was built</span>");
  drawMap();
  drawMinimap();
}

async function selectTile(tile) {
  state.selection = tile;
  drawMap();
  // P3 (R12): map-mode work selection. A tap on a highlighted (legal)
  // site previews the work in the site box — the core's own cost, turns
  // and action — and only the explicit "yes, order it" sends anything.
  if (state.workMode && state.workLegal && state.workLegal.has(tile)) {
    state.workTile = tile;
    drawMap();
    workPreviewSite(tile);
    return;
  }
  const m = state.map;
  const t = m.tiles[tile];
  const x = Math.floor(tile / m.width), y = tile % m.width;
  const ownerName = t.owner === null ? "unclaimed"
    : (t.owner < 7 ? (m.nations[t.owner] ? m.nations[t.owner].name : t.owner) : "other state " + t.owner);
  let html = `<b>tile ${tile} (${x}, ${y})</b><br>`;
  html += `terrain: ${esc(t.terrain)} · owner: ${esc(ownerName)}`;
  if (t.province !== null && t.province !== undefined) html += ` · province ${t.province}`;
  if (t.river) html += `<br>river`;
  if (t.resources && t.resources.length) html += `<br>resources: ${t.resources.map(esc).join(", ")}`;
  const dv = (t.dev && t.dev.surface) || (t.dev && t.dev.extractive);
  if (dv) html += ` · developed to level ${dv}`;
  if (t.town) html += `<br>town: <b>${esc(t.town.name) || "(unnamed)"}</b>`;
  if (t.port) html += ` · port`;
  if (t.depot) html += ` · depot`;
  if (t.fortified) html += ` · fortified`;
  if (t.railway) html += ` · railway`;
  if (t.units && t.units.length) {
    // 2026-11-28: interactive worker rows (the decompiled original manages
    // civilians from its panels; the web UI picks the worker straight off
    // the map and reuses the move-check flow).
    html += `<br><div class='econ-sec'>workers on this tile</div><div class='people-row'>`;
    for (const u of t.units) {
      const nm = (typeof CIV_NAMES !== "undefined" && CIV_NAMES[u.type]) || u.type;
      const sel = state.moveUnit === u.unit;
      html += `<button class='actionbtn small${sel ? " picked" : ""}' data-civ="${u.unit}">${nm} #${u.unit}</button>`;
    }
    html += `</div>`;
  }
  if (state.moveUnit)
    html += `<div class='hint'>Worker ${state.moveUnit} is picked up — tap a destination tile to move (the game checks the move first), tap the worker again to cancel.</div>`;
  else if (state.workMode && state.workLegal && !state.workLegal.has(tile))
    html += `<div class='hint'>Map work view is open for worker ${state.workUnit} — this tile is not one of its highlighted sites. Tap a gold-outlined tile, or close the view from the worker card.</div>`;
  else {
    const nworkers = (peopleCivilians ? peopleCivilians.length : 0) + (peopleEngineers ? peopleEngineers.length : 0);
    if (nworkers && !(t.units && t.units.length))
      html += `<br><div class='hint'>To move a worker here: pick one in “Your people”, then tap this tile. (Work orders for a worker live in the same panel.)</div>`;
  }
  $("sitebox").innerHTML = html;
  $("sitebox").querySelectorAll("[data-civ]").forEach((b) => {
    b.onclick = () => {
      const u = parseInt(b.dataset.civ, 10);
      state.moveUnit = state.moveUnit === u ? null : u;
      selectTile(tile);
    };
  });
  const rline = t.river ? " · river" : "";
  const resline = t.resources && t.resources.length ? ` · ${t.resources.map(esc).join(", ")}` : "";
  setSiteline(`tile (${x}, ${y}) <b>${esc(t.terrain)}</b> · ${esc(ownerName)}${rline}${resline}${t.town ? ` · town: ${esc(t.town.name || "(unnamed)")}` : ""}`);
}

// ---- task panel (M07) ---------------------------------------------------------

const TASK_BUTTONS = {
  player_orders: () => [["End turn", () => sendCommand("finish_player_orders", { turn_alerts: false })]],
  newspaper: () => [
    ["Read the newspaper", async () => {
      try {
        state.newspaper = await api("/v1/games/local/newspaper");
        renderNewspaper();
      } catch (e) {
        $("sitebox").innerHTML = `newspaper error: ${esc(e.message)}`;
      }
    }],
    ["Close the newspaper (and continue)", () => sendCommand("close_newspaper", { music: true })],
  ],
  deal_book: () => [
    ["Review the deal book", () => showDealBook()],
    ["Close the deal book (and continue)", () => sendCommand("close_turn_deal_book", {})],
  ],
  trade_offer: () => {
    const o = (state.pending && state.pending.kind === "trade_offer") ? state.pending : null;
    if (o) {
      return [
        ["Buy all " + o.amount + " " + o.commodity + " (" + o.total_cost + " cash)",
          () => sendCommand("answer_trade_offer", { quantity: o.amount, stop_buying: false })],
        ["Buy a smaller amount…", () => {
          const n = parseInt(prompt("How many " + o.commodity + " to buy? (max " + o.amount + ", cash " + o.buyer_cash + ")", String(o.amount)), 10);
          if (n >= 1 && n <= o.amount) sendCommand("answer_trade_offer", { quantity: n, stop_buying: false });
        }],
        ["Decline the offer", () => sendCommand("answer_trade_offer", { quantity: 0, stop_buying: false })],
        ["Decline and stop buying " + o.commodity + " from now on", () => sendCommand("answer_trade_offer", { quantity: 0, stop_buying: true })],
      ];
    }
    return [
      ["Refuse the offer", () => sendCommand("answer_trade_offer", { quantity: 0, stop_buying: false })],
      ["Refuse and stop buying this good", () => sendCommand("answer_trade_offer", { quantity: 0, stop_buying: true })],
    ];
  },
  diplomacy_offer: () => [
    ["Accept", () => sendCommand("answer_diplomacy_offer", { accept: true })],
    ["Refuse", () => sendCommand("answer_diplomacy_offer", { accept: false })],
  ],
  diplomacy_war_join: () => [
    ["Join the war", () => sendCommand("answer_diplomacy_war_join", { accept: true })],
    ["Refuse to join", () => sendCommand("answer_diplomacy_war_join", { accept: false })],
  ],
  land_battle: () => {
    const c = state.pending && state.pending.kind === "land_battle" ? state.pending : null;
    const resolveLabel = c ? ("Resolve \u2014 " + c.mode_label) : "Resolve the battle";
    const playLabel = c && c.play_label ? c.play_label : "Play the tactical battlefield yourself";
    return [
      [resolveLabel, () => sendCommand(c ? c.resolve_action : "resolve_land_battle", {})],
      [playLabel, () => sendCommand(c ? c.play_action : "play_tactical_battle", {})],
    ];
  },
  victory: () => [
    ["Show the end report", () => loadEndReport(true)],
    ["Finish the session", () => sendCommand("close_opening_cinematic", {})],
  ],
  player_eliminated: () => [
    ["Show the end report", () => loadEndReport(true)],
    ["Finish the session", () => sendCommand("close_opening_cinematic", {})],
  ],
  session_ended: () => [
    ["Show the end report", () => loadEndReport(true)],
  ],
  naval_battle: () => {
    const c = state.pending && state.pending.kind === "naval_battle" ? state.pending : null;
    const label = c ? ("Resolve \u2014 " + c.mode_label) : "Resolve the battle";
    return [[label, () => sendCommand(c ? c.resolve_action : "resolve_naval_battle", {})]];
  },
  town_naming: () => [
    ["Name the new town (suggested name)", () => sendCommand("name_pending_town", { use_suggestion: true })],
    ["Name the new town (custom name)", () => {
      const name = prompt("Name for the new town:", "");
      if (name && name.trim()) sendCommand("name_pending_town", { name: name.trim() });
    }],
  ],
  technology_report: () => [["Continue", () => sendCommand("acknowledge_technology_report", {})]],
  opening_cinematic: () => [["Begin the campaign", () => sendCommand("close_opening_cinematic", {})]],
  decade_cinematic: () => [["Continue", () => sendCommand("close_opening_cinematic", {})]],
  council_of_governors: () => [["Continue", () => sendCommand("close_council_of_governors", {})]],
  great_power_loss: () => [["Continue", () => sendCommand("acknowledge_great_power_loss", {})]],
  post_combat_reports: () => [["Continue", () => sendCommand("close_post_combat_reports", {})]],
  game_score: () => [["Continue", () => sendCommand("close_game_score", {})]],
  high_scores: () => [["Continue", () => sendCommand("close_high_scores", {})]],
};

function renderTask() {
  const box = $("taskbox");
  const det = $("taskdetail");
  const t = state.task;
  if (!t) { box.innerHTML = "<span class='muted'>…</span>"; return; }
  let html = `<b style='font-size:15px'>${esc(t.label)}</b><br>${esc(t.description)}`;
  // Capital placement is the one turn-0 decision the player makes blind
  // by retail rules; the map question ("why can't I see resources?")
  // belongs in the card that is being read, not buried in the legend.
  if (t.task === "capital_selection") {
    html += `<div class='tradecard' style='font-size:13px'><span class='muted'><b>How to judge a site:</b> the capital tile automatically produces its terrain's resource at the highest level, so the terrain decides your opening economy — <b>FO</b> forest: timber · <b>PL/FA</b> plains/fields: grain, cotton, fruit · <b>HI</b> hills: wool or ore · <b>MO</b> mountains: iron, coal, gold, gems · <b>SW/DE</b> swamp/desert: oil. Mineral and oil deposits stay hidden until a prospector finds them (retail rule); the legend has the full terrain table.<br>Tap a tile to compare sites — the report appears in the strip right under the map, no scrolling. Controls: drag to pan · pinch / wheel / + − to zoom · tap the minimap to jump.</span></div>`;
  }
  // The trade offer card (P2): the offer sheet with the numbers a
  // decision needs — who sells what, at what price against the market,
  // and whether the buyer can pay.
  if (t.task === "trade_offer" && state.pending && state.pending.kind === "trade_offer") {
    const o = state.pending;
    const vsMarket = o.market_price === o.unit_price ? "at market price" : (o.unit_price < o.market_price ? "below market (" + o.market_price + ") — a good price" : "above market (" + o.market_price + ")");
    const afford = o.buyer_cash >= o.total_cost ? "you can pay in full" : "your cash (" + o.buyer_cash + ") does not cover the full amount";
    html += `<div class='tradecard'><b>${esc(o.seller)}</b> offers <b>${o.amount} ${esc(o.commodity)}</b> at <b>${o.unit_price}</b> each (${vsMarket})<br>` +
      `<span class='muted'>buyer: ${esc(o.buyer)} · total ${o.total_cost} cash · ${afford}</span></div>`;
  }
  // P3 decision cards: who is proposing what, the relationships that
  // matter, and what each answer does (the core's own consequences).
  if (t.task === "diplomacy_offer" && state.pending && state.pending.kind === "diplomacy_offer") {
    const o = state.pending;
    const list = (x) => (x || []).map((n) => n.name).join(", ");
    html += `<div class='tradecard'><b>${esc(o.summary)}</b><br>
      <span class='muted'>relationship: ${esc(o.relationship)} · standing ${o.standing}<br>
      their allies: ${esc(list(o.their_allies) || "none")} · their wars: ${esc(list(o.their_wars) || "none")}<br>
      your allies: ${esc(list(o.our_allies) || "none")} · your wars: ${esc(list(o.our_wars) || "none")}</span><br>
      <b>Accept:</b> ${esc(o.accept)}<br><b>Refuse:</b> ${esc(o.refuse)}</div>`;
  }
  if (t.task === "diplomacy_war_join" && state.pending && state.pending.kind === "diplomacy_war_join") {
    const o = state.pending;
    const list = (x) => (x || []).map((n) => n.name).join(", ");
    html += `<div class='tradecard'><b>${esc(o.summary)}</b><br>
      <span class='muted'>${esc(o.source_name)} — allies: ${esc(list(o.their_allies) || "none")} · wars: ${esc(list(o.their_wars) || "none")}<br>
      ${esc(o.target_name)} — allies: ${esc(list(o.target_allies) || "none")} · wars: ${esc(list(o.target_wars) || "none")}</span><br>
      <b>Accept:</b> ${esc(o.accept)}<br><b>Refuse:</b> ${esc(o.refuse)}</div>`;
  }
  // P4 battle card: the named mode, who fights where, and the units at stake.
  // The resolve button (below) is the explicit choice; nothing auto-advances.
  if (t.task === "land_battle" && state.pending && state.pending.kind === "land_battle") {
    const o = state.pending;
    const units = (arr) => (arr && arr.length ? arr.map((u) => esc(u.name) + " (" + esc(u.kind) + ")").join(", ") : "none listed");
    html += `<div class='tradecard'><b>${esc(o.mode_label)}</b><br>
      <span class='muted'>${esc(o.attacker)} attacks ${esc(o.defender)} at ${esc(o.city)}</span><br>
      <b>Attacker:</b> ${units(o.attacker_units)}<br><b>Defender:</b> ${units(o.defender_units)}</div>`;
  }
  if (t.task === "naval_battle" && state.pending && state.pending.kind === "naval_battle") {
    const o = state.pending;
    html += `<div class='tradecard'><b>${esc(o.mode_label)}</b><br>
      <span class='muted'>task force ${o.attacker} meets task force ${o.defender} at sea</span></div>`;
  }
  box.innerHTML = html;
  const makers = TASK_BUTTONS[t.task];
  if (makers) {
    for (const [label, fn] of makers()) {
      const b = document.createElement("button");
      b.textContent = label;
      b.classList.add("actionbtn");
      b.onclick = () => { fn(); renderTask(); };
      box.appendChild(b);
    }
  }
  if (t.task === "capital_selection") {
    // Complementary to the description above: you may inspect ANY tile
    // (including foreign and water) and are told why a site is not
    // buildable; the description already covers the inspect/establish
    // split, so this hint adds only the "what happens if it is illegal"
    // fact.
    box.insertAdjacentHTML("beforeend",
      `<div class='hint'>Any tile can be inspected — foreign land and water included. Illegal sites say why; only your own land can be established.</div>`);
  }
  if (t.task === "player_orders") {
    // The move selector lives in the people panel; this only re-states
    // the current selection state next to the turn actions.
    if (state.moveUnit) {
      box.insertAdjacentHTML("beforeend",
        `<div class='hint'>worker <b>${state.moveUnit}</b> is picked up — tap a destination tile to move it there (it refuses where the game says so).</div>`);
    }
  }
  const d = t.diagnostics || {};
  det.innerHTML = state.diagnostics
    ? `<span class='muted'>diagnostics — phase ${esc(d.phase)} (${d.phase_code}) · stop ${esc(d.last_stop || "none")} · rev ${d.revision}</span>`
    : "";
}

function renderNewspaper() {
  const n = state.newspaper;
  if (!n) return;
  let html = `<div id='newsbox'><b>📰 ${esc(n.date)}</b><br><i>${esc(n.spec)}</i><hr>`;
  if (!n.story_count) {
    html += `<span class='muted'>No stories on this page.</span>`;
  } else {
    const byCol = [[], [], []];
    for (const s of n.stories) byCol[s.column].push(s);
    html += `<div class='newsgrid'>`;
    for (let c2 = 0; c2 < 3; c2++) {
      html += `<div>`;
      for (const s of byCol[c2]) {
        html += `<div class='newsstory ${s.feature ? "feature" : ""}'>` +
          `<b>${esc(s.headline)}</b><span>${esc(s.body)}</span></div>`;
      }
      html += `</div>`;
    }
    html += `</div>`;
  }
  html += `</div>`;
  $("sitebox").innerHTML = html;
}

async function showDealBook() {
  try {
    const j = await api("/v1/observation/deal-book");
    const t = (j.deals && j.deals.totals) || {};
    const d = j.deals || { sold: [], bought: [] };
    const rows = (side, list) => {
      if (!list.length) return `<div class='econ-sec'><b>${side}</b></div><div class='econ-note'>nothing this turn</div>`;
      let h = `<div class='econ-sec'><b>${side}</b></div>`;
      for (const g of list) {
        h += `<div class='econ-list'><b>${esc(g.commodity)}</b>` +
          (g.aid ? " (aid)" : ` <span class='muted'>market ${g.market_price}</span>`) +
          (g.deals || []).map((x) =>
            `<br>&nbsp;&nbsp;${esc(x.counterparty)} — ${x.executed ? "bought" : "requested"} ${x.amount} at ${x.unit_price}`).join("") +
          `</div>`;
      }
      return h;
    };
    $("sitebox").innerHTML =
      `<b>Deal book</b> (the record of this turn's trade activity)<br>` +
      rows("Sold", d.sold) + rows("Bought", d.bought) +
      `<br><span class='muted'>military expenses ${t.military_expenses} · aid given ${t.aid_given} · budget pool ${t.budget_pool} · remaining ${t.remaining}</span>`;
  } catch (e) {
    $("sitebox").innerHTML = "deal book error: " + esc(e.message);
  }
}

// ---- trade board (P3) ------------------------------------------------------
// The retail Bid and Offers screen. Orders post via set_trade_order (no
// turn advance); the market resolves when the turn ends.

async function loadTradePanel() {
  const box = $("tradepanel");
  if (!box) return;
  const gen = refreshGen;
  try {
    const j = await api("/v1/games/local/board-of-trade");
    if (gen !== refreshGen) return;
    const ordersOpen = state.phase === "PlayerOrders" && !state.pending;
    if (panelUnchanged("trade", [j, ordersOpen])) return;
    if (!j || !j.rows) { box.innerHTML = "<span class='muted'>no market yet</span>"; return; }
    let h = `<div class='econ-note'>merchant marine ${j.merchant_marine} · cargo left this turn ${j.available_cargo}<br>` +
      `<span class='muted'>${esc(j.note)}</span></div>`;
    const actionRows = [];
    for (const r of j.rows) {
      const cur = r.order === "buy" ? "buying" : r.order === "none" ? "—" : r.order;
      const lock = r.locked ? " <span class='muted'>(locked until the oil technology)</span>" : "";
      h += `<div class='econ-list' data-commodity='${esc(r.commodity)}'><b>${esc(r.name)}</b> <span class='muted'>price ${r.price ?? "?"} (base ${r.base_price ?? "?"})</span>${lock}<br>
      <span class='muted'>stock ${r.stock} · sell cap ${r.sell_limit} · offers ${r.offer_count ?? "?"} · buyers ${r.request_count ?? "?"}</span><br>
      <span class='muted'>your line: ${cur}</span></div>`;
      if (ordersOpen) actionRows.push(tradeRowButtons(r));
    }
    box.innerHTML = h;
    actionRows.forEach((row, i) => {
      const target = box.querySelectorAll("[data-commodity]")[i];
      if (target) target.append(row);
    });
  } catch (e) {
    if (e.status !== 401) box.innerHTML = `<span class='muted'>trade board unavailable (${esc(e.message || e.status)})</span>`;
  }
}

function tradeRowButtons(r) {
  const mk = (label, args, confirm) => {
    const b = document.createElement("button");
    b.textContent = label;
    b.onclick = () => {
      if (confirm && !window.confirm(confirm)) return;
      sendCommand("set_trade_order", args);
    };
    return b;
  };
  const row = document.createElement("div");
  row.className = "dip-actions";
  const clear = mk("clear", { commodity: r.commodity, order: "clear" },
    r.order !== "none" ? "Clear your " + r.name + " line?" : null);
  const buy = mk("buy", { commodity: r.commodity, order: "buy" }, null);
  const sellN = mk("sell", null, null);
  sellN.onclick = () => {
    const n = parseInt(prompt("How many " + r.name + " to offer for sale? (max " + r.sell_limit + " — stock " + r.stock + ", merchant marine " + (r.sell_limit <= r.stock ? r.sell_limit : "—") + ")", String(r.sell_limit)), 10);
    if (n >= 1 && n <= Math.max(1, r.sell_limit)) sendCommand("set_trade_order", { commodity: r.commodity, order: "sell", quantity: n });
  };
  row.append(clear, buy, sellN);
  return row;
}

// ---- diplomacy panel (P3) --------------------------------------------------
// The nations as the core records them, and the player's diplomacy-map
// orders. Ordering is diplomacy_order; rejections arrive in player words.

const DIP_RELATION_WORDS = {
  alliance: "allied", non_aggression_pact: "non-aggression pact", peace: "peace",
  joined_empire: "joined the empire", war: "AT WAR",
};
const DIP_SUBSIDY_LADDER = [[95, "mild"], [90, "moderate"], [75, "strong"], [50, "severe"], [25, "heavy"], [0, "total"]];

function dipPolicyLabel(p) {
  if (p === 100) return "neutral";
  if (p === 300) return "BOYCOTT";
  const hit = DIP_SUBSIDY_LADDER.find(([v]) => v === p);
  if (hit) return hit[1] + " subsidy";
  return "policy " + p;
}

async function loadArmyPanel() {
  const box = $("armypanel");
  if (!box) return;
  const gen = refreshGen;
  try {
    const j = await api("/v1/games/local/armies");
    if (gen !== refreshGen) return;
    // F11: the readiness view is a working surface (ready toggles, idle
    // orders, destination choices); an unchanged payload must not re-render.
    if (panelUnchanged("army", j)) return;
    if (!j || (!j.provinces || !j.provinces.length) && (!j.roster || !j.roster.length)) {
      box.innerHTML = "<span class='muted'>no army yet — recruit regiments in your cities</span>";
      return;
    }
    const orderOpts = (cur) => ["sleep", "latr", "done"].map((m) =>
      `<option value='${m}'${(cur === m) ? " selected" : ""}>${m}</option>`).join("");
    let h = `<div class='hint'>Per province: <b>ready</b> selects a unit for movement (the map then offers destinations); <b>idle order</b> sets what idle units there do (sleep / latr / done). Army-wide orders below.</div>`;
    for (const p of (j.provinces || [])) {
      const g = p.garrison || [];
      if (!g.length) continue;
      const comp = (p.composition || []).map((c) => c.category + " " + c.count).join(" · ");
      const fort = p.fort_level != null ? " · fort " + p.fort_level : "";
      h += `<div class='dip-card'><b>${esc(p.city)}</b><span class='muted'> — ${g.length} unit${g.length > 1 ? "s" : ""}${fort}</span>`;
      h += `<br><span class='muted'>${esc(comp || "—")}</span>`;
      for (const u of g) {
        const idleTag = u.idle ? " (idle)" : "";
        const milTag = u.militia ? " militia" : "";
        const readyBtn = (!u.militia && u.idle != null)
          ? `<button class='micro' onclick='armyReady(${u.unit})' title='Select/deselect this unit for movement (ready)'>${u.idle ? "deselect" : "ready"}</button>`
          : "";
        h += `<br>&nbsp;&nbsp;• ${esc(u.name)} <span class='muted'>${esc(u.kind)}${milTag}${idleTag}</span> ${readyBtn}`;
      }
      h += `<br><span class='muted'>idle order:</span> <select class='micro' onchange='setProvinceOrders(${p.province}, this.value)'>${orderOpts(p.idle_order || "")}</select>`;
      h += `</div>`;
    }
    if (!h) {
      const r = (j.roster || []).slice(0, 12).map((u) => `${esc(u.name)} (${esc(u.kind)}) @ ${esc(u.city)}`).join(", ");
      h = `<span class='muted'>no garrisons in your provinces; army-wide: ${esc(r || "none")}</span>`;
    }
    // F14: the movement surface is source province + the core's OWN
    // classified destination offers (adjacent / redeploy / attack with a
    // covering war). The old from→to selects could only ever submit
    // friendly redeploys — the hostile flag was never sent, so an attack
    // could not be ordered from the UI at all.
    const movableProvs = (j.provinces || []).filter((p) =>
      (p.garrison || []).some((u) => u.idle === true && !u.militia));
    // P3 (R02): the first movable province is the initial selection, so a
    // player with exactly one movable source gets its destinations on
    // open — the flow no longer depends on a change event firing on an
    // unchanged value.
    h += `<div class='dip-card'><b>Movement</b>
      <br><span class='muted'>pick the province to move from; the destinations are the core's own classification of what a move there would be (adjacent moves free, redeploy spends the movement budget, attack needs the running war):</span>
      <br><select id='armyfrom' class='micro' onchange='armyDestinations(this.value)'>${movableProvs.map((p, k) => `<option value='${p.province}'${k === 0 ? " selected" : ""}>${esc(p.city)}</option>`).join("")}</select>
      <span class='muted' id='armydestmsg'>choose a province to see its destinations</span>
      <br><select id='armydest' class='micro' onchange='armyDestChanged()'></select>
      <button class='micro' id='armymove' onclick='moveGarrison()' disabled>move</button>
    </div>`;
    box.innerHTML = h;
    if (movableProvs.length) armyDestinations(movableProvs[0].province);
  } catch (e) {
    if (e.status !== 401) box.innerHTML = `<span class='muted'>army view unavailable (${esc(e.message || e.status)})</span>`;
  }
}

// P5 interactive army orders: each call posts a core command; the events
// feed (below) shows the core's own confirmation of what changed.
async function armyReady(unit) {
  try {
    const r = await sendCommand("ready_army_unit", { unit });
    if (r && r.error) flashCommandError(r);
  } catch (e) { flashCommandError({ error: e.message }); }
  fullRefresh();
}
async function setProvinceOrders(province, mode) {
  try {
    const r = await sendCommand("set_army_orders", { province, mode });
    if (r && r.error) flashCommandError(r);
  } catch (e) { flashCommandError({ error: e.message }); }
  fullRefresh();
}
// F14: ask the core (its own map-cursor classifier) what destinations the
// selected province can take orders to, and offer exactly those.
// P3 (R02): the destination select is RE-ENABLED once its options are
// populated (the old flow left it disabled forever, so the move button
// could be pressed but a destination could never be chosen). No control
// in this flow is left permanently disabled: with zero legal destinations
// the select stays usable and says so, and the move button is the only
// thing disabled.
async function armyDestinations(prov) {
  const sel = $("armydest"), btn = $("armymove"), msg = $("armydestmsg");
  if (sel) { sel.disabled = true; sel.innerHTML = ""; }
  if (btn) btn.disabled = true;
  if (msg) msg.textContent = "asking the core…";
  try {
    const j = await api("/v1/games/local/army-destinations?from=" + prov);
    if (!$("armydest") || $("armydest") !== sel) return; // a rebuild raced us
    sel.disabled = false; // the control is live again, whatever the answer
    if (!j.movable) {
      sel.innerHTML = `<option value=''>— no destinations —</option>`;
      if (msg) msg.textContent = "no movable units there (idle, non-militia)";
      return;
    }
    const relLabel = {
      adjacent: "adjacent — moves free",
      redeploy: "redeploy — distance spends the movement budget",
      attack: "ATTACK",
    };
    sel.innerHTML = `<option value=''>— choose a destination —</option>` +
      j.destinations.map((d) =>
        `<option value='${d.province}' data-hostile='${d.hostile ? 1 : 0}'>${esc(d.city)} (${relLabel[d.relation] || d.relation}${d.hostile ? " · " + esc(d.owner_name) : ""})</option>`).join("");
    if (msg) msg.textContent = j.destinations.length ? "" : "no legal destination for this province right now";
    armyDestChanged();
  } catch (e) {
    if (sel) sel.disabled = false;
    if (msg) msg.textContent = "destinations unavailable (" + (e.j && e.j.detail || e.message) + ")";
  }
}
// P3 (R02): the move button is enabled exactly when a valid destination
// is selected (and the core offered at least one for this source).
function armyDestChanged() {
  const sel = $("armydest"), btn = $("armymove");
  if (!btn) return;
  const o = sel && sel.selectedOptions[0];
  btn.disabled = !o || o.value === "";
}
// F14: the hostile flag is no longer a guess: the destination's own
// classification (from the core, above) decides it. A hostile move parks
// the battle at the end of the turn — the task card then offers the
// named combat modes (play it yourself / let the minister resolve it).
async function moveGarrison() {
  const from = $("armyfrom") && $("armyfrom").value;
  const o = $("armydest") && $("armydest").selectedOptions[0];
  if (from == null || !o || o.value === "") { flashCommandError({ error: "pick a province and a destination" }); return; }
  const hostile = o.dataset.hostile === "1";
  try {
    await sendCommand("move_army", { from: +from, to: +o.value, hostile });
  } catch (e) { flashCommandError(e); }
  fullRefresh();
}
function flashCommandError(r) {
  const det = $("taskdetail");
  if (det) det.innerHTML = `<span class='muted'>the core said: ${esc(r.detail || r.error || "refused")}</span>`;
}

async function loadNavyPanel() {
  const box = $("navypanel");
  if (!box) return;
  const gen = refreshGen;
  try {
    const j = await api("/v1/games/local/navy");
    if (gen !== refreshGen) return;
    if (panelUnchanged("navy", j)) return;
    // P3 (R03): prune drafts whose force no longer exists (the engine
    // frees a force when it has no ships left); the rest survive the
    // rebuild — the draft lives in _navyDrafts, not in the card DOM.
    if (j && j.forces) {
      const live = new Set(j.forces.map((f) => f.force));
      for (const k in _navyDrafts) if (!live.has(+k)) delete _navyDrafts[k];
    }
    _navyLast = j;
    navyRender(j);
  } catch (e) {
    if (e.status !== 401) box.innerHTML = `<span class='muted'>navy view unavailable (${esc(e.message || e.status)})</span>`;
  }
}

// P3 (R03): the rendered navy panel, decoupled from the fetch so that a
// draft cancel/confirm can re-render from the last payload without a
// round-trip. Called by loadNavyPanel and by navyCancel.
let _navyLast = null;
function navyRender(j) {
  const box = $("navypanel");
  if (!box) return;
  if (!j || (!j.ships || !j.ships.length) && (!j.forces || !j.forces.length)) {
    box.innerHTML = "<span class='muted'>no fleet yet — build ships at your ports</span>";
    return;
  }
  const orderOpts = (cur) => ["sail", "patrol", "marines", "blockade", "repair", "evade"]
    .map((m) => `<option value='${m}'${(cur === m) ? " selected" : ""}>${m}</option>`).join("");
  const aggrOpts = (cur) => ["cautious", "balanced", "aggressive"]
    .map((m) => `<option value='${m}'${(cur === m) ? " selected" : ""}>${m}</option>`).join("");
  let h = `<div class='hint'>A task force follows one standing order (sail / patrol / marines / blockade / repair / evade), one named target, and one aggression setting — the core executes them on its own clock. Changing the mission opens a draft: you can read the targets the core offers for it and wait as long as you like; nothing is sent until you press CONFIRM (one order, mission and target together), and CANCEL puts the force back the way it was. Loose warships (no force yet) are below: form a force to order them.</div>`;
  for (const f of (j.forces || [])) {
    const comp = (f.composition || []).map((c) => c.type + " " + c.count).join(" · ");
    // F14: the report's `order` is the retail NUMBER; the dropdown speaks
    // NAMES. The gateway's order_name field is what gets pre-selected.
    const cur = f.order_name || "";
    const d = _navyDrafts[f.force];
    const draftOpen = !!(d && d.open);
    const shown = draftOpen ? d.order : cur;
    h += `<div class='dip-card'><b>Force ${f.force}</b><span class='muted'> — ${esc(f.zone_name || ("zone " + f.zone))}</span>`;
    h += `<br><span class='muted'>${esc(comp || "—")}${f.admiral != null ? " · admiral " + f.admiral : ""}</span>`;
    h += `<br>mission <select id='navyorder${f.force}' class='micro' onchange='navyMissionChanged(${f.force}, this)'>${orderOpts(shown)}</select>`;
    if (draftOpen) {
      h += ` <span id='navytarget${f.force}' class='navy-draft'><span class='muted'>draft: ${esc(d.order)} — nothing is sent until you confirm</span></span>`;
    } else {
      h += ` <span id='navytarget${f.force}'><span class='muted'>pick a mission to see its reachable targets</span></span>`;
      if (f.target_name) h += `<br><span class='muted'>current target: ${esc(f.target_name)}</span>`;
    }
    h += `<br>aggression <select class='micro' onchange='navySetAggression(${f.force}, this.value)'>${aggrOpts(f.aggression || "balanced")}</select>`;
    h += `</div>`;
  }
  // F14: loose ships are no longer hidden behind the forces: every zone
  // holding your unassigned warships gets a form-a-force button.
  const loose = (j.ships || []).filter((s) => s.force == null);
  if (loose.length) {
    const byZone = {};
    for (const s of loose) (byZone[s.zone] = byZone[s.zone] || []).push(s);
    h += `<div class='dip-card'><b>Loose warships</b>`;
    for (const z of Object.keys(byZone).sort((a, b) => a - b)) {
      const zs = byZone[z];
      h += `<br><span class='muted'>${zs.map((s) => esc(s.name)).join(", ")} @ ${esc(zs[0].zone_name || ("zone " + z))}</span>
          <button class='micro' style='margin-left:6px' onclick='navyFormForce(${z})'>form a force</button>`;
    }
    h += `</div>`;
  }
  box.innerHTML = h || "<span class='muted'>no fleet yet — build ships at your ports</span>";
  // P3 (R03): restore open drafts on rebuild — the card is rebuilt from
  // each poll payload, but the draft (keyed by force id, outside the DOM)
  // survives: waiting through polls with the chooser open keeps it.
  for (const f of (j.forces || [])) {
    const d = _navyDrafts[f.force];
    if (d && d.open) navyRenderChooser(f.force);
  }
}

// P3 (R03): opening (or changing) the mission chooser. SENDING NOTHING is
// the point: the old flow posted navy_order {order, target:"none"}
// immediately, which the core executed (clearing any existing target)
// and then rebuilt the card, removing the chooser while the player was
// still reading it. Now: local draft state + a read-only targets preview.
function navyMissionChanged(force, sel) {
  const d = _navyDrafts[force] || (_navyDrafts[force] = {});
  d.open = true;
  d.order = sel.value;
  d.target = null;
  navyRenderChooser(force);
}

// P3 (R03): the draft's target chooser. The options are the gateway's
// per-order LEGALITY (navy_targets' `legal` field — the same player-path
// checks the navy_order command validates): only targets the core would
// actually accept are offered, so no "none" commit can happen for an
// order that requires a target, and no unreachable target is listed.
async function navyRenderChooser(force) {
  const host = $("navytarget" + force);
  const d0 = _navyDrafts[force];
  if (!host || !d0 || !d0.open) return;
  host.innerHTML = "<span class='muted'> targets: asking the core…</span>";
  let j;
  try {
    j = await api("/v1/games/local/navy-targets?force=" + force);
  } catch (e) {
    if ($("navytarget" + force) === host)
      host.innerHTML = "<span class='muted'> targets unavailable (" + (e.j && e.j.detail || e.message) + ")</span>";
    return;
  }
  if ($("navytarget" + force) !== host) return; // a rebuild raced us
  if (j.error) {
    host.innerHTML = `<span class='muted'> targets unavailable (${esc(j.error)})</span>`;
    return;
  }
  const d = _navyDrafts[force];
  if (!d || !d.open) return; // cancelled while the preview was in flight
  const legal = j.legal || {};
  const order = d.order;
  const el = (tag, cls, txt) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (txt != null) n.textContent = txt;
    return n;
  };
  host.innerHTML = "";
  const wrap = el("span");
  let confirmable = false, note = null, tsel = null;
  if (order === "sail" || order === "blockade") {
    const zs = legal[order] || [];
    if (!zs.length) {
      note = (order === "blockade" ? "the core offers no blockade right now (a blockade is only offered on a hostile port adjacent to the force's zone, with an established war)" : "the core offers no reachable sail target right now (the hop-limited reach rule)");
    } else {
      tsel = el("select", "micro");
      tsel.id = "navytargetsel" + force;
      tsel.innerHTML = `<option value=''>— pick a target —</option>` +
        zs.map((z) => `<option value='zone:${z.zone}'>zone · ${esc(z.name)}</option>`).join("");
      tsel.onchange = () => { d.target = tsel.value || null; navyChooserButtons(force); };
      // a previously picked target that is still offered keeps its choice
      if (d.target && tsel.querySelector(`option[value='${d.target}']`)) tsel.value = d.target;
    }
  } else if (order === "marines") {
    const ps = legal.marines || [];
    if (!ps.length) {
      note = "the core offers no landing right now (marines land only on a province owned by an established-war nation, in the force's landing reach)";
    } else {
      tsel = el("select", "micro");
      tsel.id = "navytargetsel" + force;
      tsel.innerHTML = `<option value=''>— pick a target —</option>` +
        ps.map((p) => `<option value='province:${p.province}'>landing · ${esc(p.city)}${p.owner_name ? " (" + esc(p.owner_name) + ")" : ""}</option>`).join("");
      tsel.onchange = () => { d.target = tsel.value || null; navyChooserButtons(force); };
      if (d.target && tsel.querySelector(`option[value='${d.target}']`)) tsel.value = d.target;
    }
  } else {
    // patrol / repair / evade: no map target in the original (patrol is
    // offered only while the force's own zone is a port; repair/evade are
    // toolbar orders). The single option is the whole commit.
    if (!legal[order]) {
      note = order === "patrol"
        ? "the core does not offer patrol for this force right now (patrol is offered only at the force's own zone while that zone is a port)"
        : "the core does not offer " + order + " for this force right now";
    } else {
      tsel = el("select", "micro");
      tsel.id = "navytargetsel" + force;
      tsel.innerHTML = `<option value='none' selected>— order only, no target —</option>`;
      tsel.onchange = () => { d.target = tsel.value; navyChooserButtons(force); };
    }
  }
  if (tsel) {
    wrap.appendChild(el("span", "muted", " target"));
    wrap.appendChild(tsel);
    confirmable = (order === "patrol" || order === "repair" || order === "evade")
      ? true
      : !!(d.target && d.target !== "none");
  }
  if (note) {
    wrap.appendChild(el("span", "muted", " " + note));
  }
  const conf = el("button", "micro", "confirm this order");
  conf.id = "navyconfirm" + force;
  conf.onclick = () => navyConfirm(force);
  const can = el("button", "micro", "cancel");
  can.onclick = () => navyCancel(force);
  const row = el("span");
  row.appendChild(conf);
  row.appendChild(can);
  wrap.appendChild(row);
  if (note) conf.disabled = true;
  host.appendChild(wrap);
  navyChooserButtons(force);
}

function navyChooserButtons(force) {
  const d = _navyDrafts[force];
  const conf = $("navyconfirm" + force);
  const tsel = $("navytargetsel" + force);
  if (!conf) return;
  if (!d || !d.open) { conf.disabled = true; return; }
  const noTargetOrder = d.order === "patrol" || d.order === "repair" || d.order === "evade";
  if (!noTargetOrder && !tsel) { conf.disabled = true; return; }
  conf.disabled = !noTargetOrder && !((d.target || "") !== "none" && (d.target || "") !== "");
}

// P3 (R03): the ONLY path that turns a draft into a command: one
// navy_order carrying the final mission + target together (target
// "none" only for the orders the original pairs with no target).
async function navyConfirm(force) {
  const d = _navyDrafts[force];
  if (!d || !d.open) return;
  const order = d.order;
  let target = "none", target_id = 0;
  if (d.target && d.target !== "none") {
    const [kind, id] = d.target.split(":");
    target = kind; target_id = +id;
  }
  delete _navyDrafts[force];
  try {
    const r = await sendCommand("navy_order", { force: +force, order, target, target_id });
    if (r && r.error) flashCommandError(r);
  } catch (e) {
    if (e.name !== "stale_session") flashCommandError(e);
  }
  fullRefresh();
}

// P3 (R03): cancel clears the draft and sends nothing; the card re-renders
// from the last payload (the committed order/target come back as they were).
function navyCancel(force) {
  delete _navyDrafts[force];
  if (_navyLast) navyRender(_navyLast);
  else loadNavyPanel();
}

async function navyFormForce(zone) {
  try {
    await sendCommand("form_navy_force", { zone: +zone });
  } catch (e) { flashCommandError(e); }
  fullRefresh();
}
async function navySetAggression(force, aggression) {
  try {
    const r = await sendCommand("navy_aggression", { force, aggression });
    if (r && r.error) flashCommandError(r);
  } catch (e) { flashCommandError({ error: e.message }); }
  fullRefresh();
}

// ---- P5: the tactical battlefield ----------------------------------------
// The core runs the battlefield; the UI is a mirror of its state. Every
// click acts with the SELECTED unit on a hex the core classifies; the pips
// are the core's own hover classification, so what you see is what happens.

const TACT_COLS = 29;          // the core's column_count()
// Shared geometry of the battlefield grid (draw and hit-test MUST agree:
// the 2026-11-28 build drew pips at y=12+17r and units at y=11+17r and
// hit-tested with a FLOOR column that disagreed with the drawn hex
// centres on the right slice of every cell — F09).
const TACT_ROWS = 15;
const TACT_X0 = 11, TACT_Y0 = 11;   // origin (left of column 0, top of row 0)
const TACT_CW = 20, TACT_RH = 17;   // cell pitch
const TACT_ODD = 10;                // odd-row half-pitch offset
function tactCenterX(col, row) { return TACT_X0 + col * TACT_CW + (row % 2 ? TACT_ODD : 0); }
function tactCenterY(row) { return TACT_Y0 + row * TACT_RH; }
function tactHexAt(px, py) {
  // nearest-centre selection: a hex is a 19px-wide cell and the column
  // pitch is 20, so the column boundary is at the midpoint between
  // centres — the only rule that matches the drawn cells exactly.
  const row = Math.max(0, Math.min(TACT_ROWS - 1, Math.round((py - TACT_Y0) / TACT_RH)));
  const off = row % 2 ? TACT_ODD : 0;
  const col = Math.max(0, Math.min(TACT_COLS - 1, Math.round((px - TACT_X0 - off) / TACT_CW)));
  return row * TACT_COLS + col;
}
const TACT_COLORS = {
  wait: "#5b6470", move: "#2e7d32", attack: "#c62828", deploy: "#1565c0",
  done: "#00838f", invalid: "#2b3038", unreachable: "#23272e",
  dig: "#ef6c00", melee: "#7b1fa2", mine: "#f9a825", rally: "#4fc3f7",
  undeploy: "#e0e0e0", can_attack: "#ec407a", // hover_name emits "can_attack" (2026-11-29: the old key "canattack" never matched, these fell to invalid-gray)
};

let tactEvents = []; // the last battle events the core told us about

async function loadTactical() {
  const wrap = $("tacticalwrap");
  const box = $("tacticalbox");
  if (!box || !wrap) return;
  const gen = refreshGen;
  wrap.style.display = "none";
  let j;
  try {
    j = await api("/v1/games/local/tactical");
    if (gen !== refreshGen) return; // superseded: the newer refresh renders the battlefield
  } catch (e) {
    if (gen !== refreshGen) return;
    if (e.status !== 401) { box.innerHTML = `<span class='muted'>battlefield unavailable (${esc(e.message || e.status)})</span>`; wrap.style.display = "block"; }
    return;
  }
  if (!j.pending) return;
  wrap.style.display = "block";
  if (!j.live) {
    // A land battle is parked but not opened for hands-on play yet.
    box.innerHTML = `<div class='tactical-card'>
      <b>The battlefield is set</b> — ${esc(j.attacker || "the attacker")} vs ${esc(j.defender || "the defender")}.
      <span class='muted'>${esc(j.note || "")}</span>
      <div class='btnrow'>
        <button class='actionbtn' onclick='tactPlay()'>Play it yourself</button>
      </div></div>`;
    return;
  }
  renderTactical(j);
}

function renderTactical(j) {
  const box = $("tacticalbox");
  const canvas = document.createElement("canvas");
  const W = TACT_COLS * 20 + 22, H = 15 * 17 + 14;
  canvas.width = W; canvas.height = H;
  canvas.className = "tactical-canvas";
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", "Tactical battlefield, " + TACT_COLS + " by 15 hex grid");
  // pip pass: the core's hover classification per hex
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#171a1f"; ctx.fillRect(0, 0, W, H);
  (j.tiles || []).forEach((t, i) => {
    const row = Math.floor(i / TACT_COLS), col = i % TACT_COLS;
    ctx.fillStyle = TACT_COLORS[t.hover] || TACT_COLORS.invalid;
    hexPath(ctx, tactCenterX(col, row), tactCenterY(row), 9.5); ctx.fill();
    ctx.strokeStyle = "#0e1013"; ctx.lineWidth = 1; hexPath(ctx, tactCenterX(col, row), tactCenterY(row), 9.5); ctx.stroke();
  });
  // unit pass (same origin as the pips)
  (j.units || []).forEach((u) => {
    if (u.hex == null) return;
    const row = Math.floor(u.hex / TACT_COLS), col = u.hex % TACT_COLS;
    ctx.beginPath(); ctx.arc(tactCenterX(col, row), tactCenterY(row), 5.5, 0, Math.PI * 2);
    ctx.fillStyle = u.side === "attacker" ? "#ff8a65" : "#64b5f6";
    ctx.fill();
    if (u.selected) { ctx.lineWidth = 2; ctx.strokeStyle = "#ffffff"; ctx.beginPath(); ctx.arc(tactCenterX(col, row), tactCenterY(row), 7, 0, Math.PI * 2); ctx.stroke(); }
  });
  canvas.onclick = (e) => {
    const r = canvas.getBoundingClientRect();
    // canvas CSS scales the node; map the click back into the W x H
    // drawing space, then use the same nearest-centre rule the drawing
    // uses (F09: floor/round + origin must agree on every cell).
    const sx = (e.clientX - r.left) * (W / r.width), sy = (e.clientY - r.top) * (H / r.height);
    tactClick(tactHexAt(sx, sy));
  };
  const sel = (j.units || []).find((u) => u.selected);
  const selHtml = sel
    ? `<div class='tactical-card'><b>${esc(sel.name)}</b>
       <span class='muted'>${esc(sel.kind)} · ${sel.side}</span><br>
       <span class='muted'>strength ${sel.strength} · morale ${sel.morale} · action points ${sel.action_points} · hex ${sel.hex}</span></div>`
    : `<div class='tactical-card'><span class='muted'>no unit selected — the active side's first unit is selected by the core; tap a hex to act with it</span></div>`;
  const evHtml = tactEvents.length
    ? `<div class='tactical-events'>${tactEvents.slice(-6).map((e) => `<span class='muted'>${esc(e)}</span><br>`).join("")}</div>` : "";
  box.innerHTML = `
    <div class='tactical-head'>
      <b>${esc(j.nation.attacker)}</b> vs <b>${esc(j.nation.defender)}</b>
      <span class='muted'> — ${j.stage} · turn ${j.turn}</span>
    </div>
    <div id='tactcanvasslot'></div>
    <div class='btnrow tact-tools'>
      <button class='micro' title="End the selected unit's move (Enter)" onclick='tactCmd("tactical_end_move")'>End move</button>
      <button class='micro' title='Aim at the next enemy (T)' onclick='tactCmd("tactical_cycle_target")'>Cycle target</button>
      <button class='micro' title='The Defence Minister takes your side (D)' onclick='tactCmd("tactical_delegate")'>Delegate</button>
      <button class='micro danger' title='Withdraw all your forces (R)' onclick='tactCmd("tactical_retreat")'>Retreat</button>
    </div>
    ${selHtml}
    ${evHtml}
    <div class='hint'>Tap a hex: the game acts with your selected unit the way its rules say (move / wait / attack / deploy / done — the pip colours). End move passes to the next unit in the initiative order.</div>`;
  // F09: mount the ACTUAL node that was painted and wired above. The old
  // code inserted canvas.outerHTML — HTML serialization keeps attributes
  // but not the bitmap and not the property-assigned onclick, so the live
  // page got a blank, inert canvas even though a toolbar sat under it.
  $("tactcanvasslot").appendChild(canvas);
}

function hexPath(ctx, x, y, r) {
  ctx.beginPath();
  for (let k = 0; k < 6; k++) {
    const a = Math.PI / 180 * (60 * k - 30);
    const px = x + r * Math.cos(a), py = y + r * Math.sin(a);
    if (k === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
  }
  ctx.closePath();
}

async function tactPlay() {
  try {
    const r = await sendCommand("play_tactical_battle", {});
    if (r && r.error) flashCommandError(r);
  } catch (e) { flashCommandError({ error: e.message }); }
  fullRefresh();
}

async function tactClick(hex) {
  await tactCmd("tactical_action", { hex });
}

async function tactCmd(action, args) {
  try {
    const r = await sendCommand(action, args || {});
    if (r && r.error) { flashCommandError(r); }
    if (r && Array.isArray(r.events)) {
      for (const e of r.events) tactEvents.push(tactEventText(e));
    }
  } catch (e) { flashCommandError({ error: e.message }); }
  fullRefresh();
}

function tactEventText(e) {
  const kind = e.kind || "event";
  const unit = e.unit != null ? ` (unit ${e.unit})` : "";
  const from = e.hex != null ? ` → hex ${e.hex}` : "";
  let t = kind + unit + from;
  if (e.morale_delta != null) t += `  morale ${e.morale_delta > 0 ? "+" : ""}${e.morale_delta}`;
  if (e.strength_delta != null) t += `  strength ${e.strength_delta}`;
  if (e.result) t += `  [${e.result}]`;
  return t;
}

// ---- P5: the end-of-campaign report ---------------------------------------

async function loadEndReport(force) {
  const wrap = $("endreportwrap");
  const box = $("endreportbox");
  if (!box || !wrap) return;
  const gen = refreshGen;
  wrap.style.display = "none";
  const t = state.task && state.task.task;
  const terminal = ["victory", "player_eliminated", "great_power_loss", "session_ended", "game_score", "high_scores"].includes(t);
  if (!terminal && !force) { box.innerHTML = ""; return; }
  let j;
  try { j = await api("/v1/games/local/end-report"); }
  catch (e) { if (gen !== refreshGen) return; if (e.status !== 401) { box.innerHTML = `<span class='muted'>end report unavailable (${esc(e.message || e.status)})</span>`; wrap.style.display = "block"; } return; }
  if (gen !== refreshGen) return;
  if (panelUnchanged("endreport", j)) return;
  wrap.style.display = "block";
  const tone = j.outcome === "victory" ? "good" : j.outcome === "defeat" ? "bad" : "";
  const syn = j.synthetic ? "<span class='badge'>SYNTHETIC FIXTURE — injected end state, not legitimate play</span>" : "";
  const nations = (j.nations || []).map((n) =>
    `<tr${n.is_human ? " class='me'" : ""}>
      <td>${esc(n.name)}${n.is_human ? " (you)" : ""}</td>
      <td>${n.regions}</td><td>${n.treasury}</td><td>${n.military_power}</td>
      <td>${esc(n.status && n.status.kind ? n.status.kind : "?")}</td></tr>`).join("");
  const votes = (j.council && j.council.votes_by_nation ? Object.entries(j.council.votes_by_nation)
    .map(([k, v]) => `nation ${k}: ${v}`).join(" · ") : "none");
  const s = j.game_score || {};
  const scoreRows = [["labor", s.labor], ["transport", s.transport], ["industry", s.industry],
    ["provinces", s.provinces], ["military", s.military], ["navy", s.navy],
    ["diplomacy", s.diplomacy], ["merchant marine", s.merchant_marine]]
    .map(([k, v]) => `<span class='muted'>${k}: ${v == null ? "—" : v}</span>`).join(" · ");
  box.innerHTML = `
    <div class='endreport tone-${tone}'>
      <b>${j.ended ? "The campaign is over" : "Campaign status"}${syn}</b>
      <p>${esc(j.summary || "")}</p>
      <table class='endtable'>
        <tr><th>nation</th><th>provinces</th><th>treasury</th><th>military</th><th>status</th></tr>
        ${nations}
      </table>
      <div class='muted'>council: chairman ${j.council && j.council.chairman != null ? j.council.chairman : "—"} · votes ${votes}</div>
      <div class='muted'>your game score — subtotal ${s.subtotal} · difficulty ${s.difficulty_percent}% · <b>total ${s.total}</b><br>${scoreRows}</div>
    </div>`;
}

// ---- technology: the board with its purchase and cancel (F15) ----------
// The original technology decision: a slot is either being researched by
// your scientists, already researched, or purchasable outright (the price
// is charged now; the capability applies when the technology phase
// processes it). While a purchase is unapplied it can be cancelled for a
// full refund; buying it twice is refused.
const _techNameByIndex = {};
async function loadTechPanel() {
  const box = $("techpanel");
  if (!box) return;
  const gen = refreshGen;
  try {
    const j = await api("/v1/games/local/technologies");
    if (gen !== refreshGen) return;
    const ordersOpen = state.phase === "PlayerOrders" && !state.pending;
    if (panelUnchanged("tech", [j, ordersOpen])) return;
    state.technologies = j.technologies || [];
    for (const t of state.technologies) _techNameByIndex[t.index] = t.name;
    let h = `<div class='hint'>The technology board as the game keeps it. Buying a slot charges the price now and the capability applies when the game's technology phase processes the purchase; cancelling while it is unapplied refunds the full price.</div>`;
    for (const t of state.technologies) {
      const chip = t.status === "researched" ? "researched"
        : t.status === "pending" ? "purchased (applies in the technology phase)"
        : "not yet";
      let row = `<div class='tech-card'><b>${esc(t.name)}</b> <span class='muted'>· ${chip} · ${t.cost} cash</span>`;
      if (t.missing_prerequisites && t.missing_prerequisites.length) {
        const names = t.missing_prerequisites.map((i) => _techNameByIndex[i] || ("slot " + i)).join(", ");
        row += `<br><span class='muted'>prerequisites first: ${esc(names)}</span>`;
      }
      if (ordersOpen && t.status === "not_started"
          && !t.missing_prerequisites.length && t.globally_available) {
        row += ` <button class='actionbtn small' data-techbuy='${t.index}'>purchase (${t.cost})</button>`;
      }
      if (ordersOpen && t.status === "pending") {
        row += ` <button class='actionbtn small' data-techancl='${t.index}'>cancel (refund ${t.cost})</button>`;
      }
      row += "</div>";
      h += row;
    }
    box.innerHTML = h;
    box.querySelectorAll("[data-techbuy]").forEach((b) => {
      b.onclick = () => {
        b.disabled = true;
        sendCommand("purchase_technology", { technology: parseInt(b.dataset.techbuy, 10) })
          .then(() => fullRefresh())
          .catch((e) => {
            b.disabled = false;
            $("status").textContent = "refused: " + ((e.j && e.j.detail) || e.message || e.status);
          });
      };
    });
    box.querySelectorAll("[data-techancl]").forEach((b) => {
      b.onclick = () => {
        b.disabled = true;
        sendCommand("cancel_technology", { technology: parseInt(b.dataset.techancl, 10) })
          .then(() => fullRefresh())
          .catch((e) => {
            b.disabled = false;
            $("status").textContent = "refused: " + ((e.j && e.j.detail) || e.message || e.status);
          });
      };
    });
  } catch (e) {
    if (e.status !== 401) box.innerHTML = `<span class='muted'>technology view unavailable (${esc(e.message || e.status)})</span>`;
  }
}

async function loadDipPanel() {
  const box = $("dippanel");
  if (!box) return;
  const gen = refreshGen;
  try {
    const j = await api("/v1/games/local/diplomacy");
    if (gen !== refreshGen) return;
    const ordersOpen = state.phase === "PlayerOrders" && !state.pending;
    if (panelUnchanged("dip", [j, ordersOpen])) return;
    if (!j || !j.nations) { box.innerHTML = "<span class='muted'>no nations yet</span>"; return; }
    let h = "";
    const actionRows = [];
    for (const n of j.nations) {
      const status = n.status && n.status.kind !== "independent"
        ? (n.status.kind === "colony_of" ? "colony" : "supported") + " (" + dipName(n.status.master, j) + ")"
        : (n.kind === "great_power" ? "great power" : "independent state");
      let intel = `<span class='muted'>mission ${n.mission === "trade_consulate" ? "consulate" : n.mission} · ${DIP_RELATION_WORDS[n.relationship] || n.relationship} · standing ${n.standing} · trade ${dipPolicyLabel(n.trade_policy)} · treasury ${n.treasury ?? "?"} · territory ${n.territory ?? "?"}</span>`;
      if (n.kind === "great_power") {
        intel += `<br><span class='muted'>military ${["very weak","weak","ordinary","strong","formidable"][n.military_band] ?? "?"} · industry ${["very weak","weak","ordinary","strong","formidable"][n.industry_band] ?? "?"} · population ${n.population ?? "?"}</span>`;
      } else {
        const fav = n.favorite_trading_partner ? ` · favourite partner: ${esc(n.favorite_trading_partner)}` : "";
        const strong = n.strongest_relationship ? ` · strongest ties: ${esc(n.strongest_relationship)}` : "";
        const exps = (n.exports || []).slice(0, 4).map((x) => x.resource + " " + x.amount).join(", ");
        intel += `<br><span class='muted'>exports: ${esc(exps || "none recorded")}${fav}${strong}</span>`;
      }
      if (n.grant) intel += `<br><span class='muted'>your grant: ${n.grant.amount} ${n.grant.recurring ? "(recurring)" : "(one-time)"}</span>`;
      h += `<div class='dip-card' data-nation='${n.nation}'><b>${esc(n.name)}</b> <span class='muted'>(${status})</span><br>${intel}</div>`;
      if (ordersOpen) actionRows.push(dipActionRow(n));
    }
    const c = j.council;
    if (c && c.convened) {
      h += `<div class='dip-card'><b>Council of Governors</b><br><span class='muted'>chairman ${esc(c.chairman)} (${c.chairman_support} provinces) · counterpart ${esc(c.counterpart)} (${c.counterpart_support}) · neutral ${c.neutral_support}</span></div>`;
    }
    box.innerHTML = h || "<span class='muted'>no nations yet</span>";
    actionRows.forEach((row, i) => {
      const target = box.querySelectorAll("[data-nation]")[i];
      if (target) target.append(row);
    });
  } catch (e) {
    if (e.status !== 401) box.innerHTML = `<span class='muted'>diplomacy unavailable (${esc(e.message || e.status)})</span>`;
  }
}

function dipName(id, j) {
  const hit = (j.nations || []).find((n) => n.nation === id);
  return hit ? hit.name : "nation " + id;
}

function dipActionRow(n) {
  const row = document.createElement("div");
  row.className = "dip-actions";
  const kind = n.kind;
  const isMajor = kind === "great_power";
  const atWar = n.relationship === "war";
  const mk = (label, args, confirmText, retryOnEntanglement) => {
    const b = document.createElement("button");
    b.textContent = label;
    b.onclick = () => {
      if (confirmText && !window.confirm(confirmText)) return;
      api("/v1/games/local/commands", {
        action: "diplomacy_order", args,
        request_id: crypto.randomUUID ? crypto.randomUUID() : String(Date.now()),
      }).then(() => fullRefresh())
        .catch((e) => {
          const j = e.j || {};
          if (retryOnEntanglement && j.result === "entanglement_confirmation_required") {
            if (window.confirm(j.detail + " Proceed?")) {
              api("/v1/games/local/commands", {
                action: "diplomacy_order",
                args: Object.assign({}, args, { confirm: true }),
                request_id: crypto.randomUUID ? crypto.randomUUID() : String(Date.now()),
              }).then(() => fullRefresh())
                .catch((e2) => { $("status").textContent = "rejected: " + ((e2.j && e2.j.detail) || e2.message || e2.status); });
            }
            return;
          }
          $("status").textContent = "rejected: " + (j.detail || e.message || e.status);
        });
    };
    return b;
  };
  if (!atWar) {
    if (!isMajor) row.append(mk("consulate 500", { target: n.nation, kind: "consulate" }));
    if (n.mission === "trade_consulate") row.append(mk("embassy 5000", { target: n.nation, kind: "embassy" }));
  }
  if (n.mission === "embassy") {
    const g = mk("grant…", null, null);
    g.onclick = () => dipGrantPrompt(n, row);
    row.append(g);
  }
  if (n.mission !== "none") {
    const s = mk("subsidy…", null, null);
    s.onclick = () => dipSubsidyPrompt(n, row);
    row.append(s);
    const by = mk("boycott", { target: n.nation, kind: "boycott" },
      n.trade_policy === 300 ? "Lift the boycott of " + n.name + "?" : "Boycott all trade with " + n.name + "? Any grant to it is withdrawn.");
    row.append(by);
  }
  if (!isMajor && n.mission === "embassy") row.append(mk("incorporate",
    { target: n.nation, kind: "incorporate", confirm: true },
    "Invite " + n.name + " to join your empire? The state answers at this turn\u2019s diplomacy resolution \u2014 it joins only while it clearly favours you over every other great power."));
  if (isMajor && !n.us) row.append(mk("boycott its colonies",
    { target: n.nation, kind: "colony_boycott" },
    "Boycott the colonies of " + n.name + "? Your people stop buying what they sell."));
  if (!isMajor) row.append(mk("non-aggression", { target: n.nation, kind: "non_aggression_pact" }, n.name + " accepts a non-aggression pact at this turn's diplomacy resolution. Continue?"));
  if (isMajor) row.append(mk("alliance", { target: n.nation, kind: "alliance" },
    "Propose an alliance with " + n.name + "? The answer comes as a decision of its own.", true));
  if (atWar) row.append(mk("peace", { target: n.nation, kind: "peace" }, "Offer a peace treaty to " + n.name + "?"));
  if (!atWar) row.append(mk("declare war", { target: n.nation, kind: "declare_war" },
    "Declare war on " + n.name + " from the very next diplomacy resolution? Trade with them is boycotted on both sides, missions close, and your grants to them are withdrawn. There is no undo within the turn."));
  return row;
}

function dipGrantPrompt(n, row) {
  const sub = document.createElement("div");
  sub.className = "dip-sub";
  for (const amount of [1000, 3000, 5000, 10000]) {
    for (const recurring of [false, true]) {
      const b = document.createElement("button");
      b.textContent = amount + (recurring ? "/turn" : " once");
      b.onclick = () => sendCommand("diplomacy_order", { target: n.nation, kind: "grant", grant_amount: amount, recurring })
        .then(() => fullRefresh())
        .catch((e) => { $("status").textContent = "rejected: " + (e.j && e.j.detail || e.message); });
      sub.append(b);
    }
  }
  const c = document.createElement("button");
  c.textContent = "close";
  c.onclick = () => sub.remove();
  sub.append(c);
  row.after(sub);
}

function dipSubsidyPrompt(n, row) {
  const sub = document.createElement("div");
  sub.className = "dip-sub";
  // P3 (R12/U7): the effective policy is shown, and "clearing" uses the
  // core's own toggle semantics: the core's trade-policy toggle turns a
  // policy OFF when the requested score equals the CURRENT effective
  // score (core diplomacy.rs toggle_player_trade_policy) — it has no
  // "send 100" path, which is why the old neutral (100) button was
  // always rejected with a 422.
  const cur = n.trade_policy != null ? n.trade_policy : 100;
  const info = document.createElement("div");
  info.className = "muted";
  info.textContent = "current: " + dipPolicyLabel(cur) +
    (n.posted_policy && n.posted_policy !== "None" ? " · posted: " + n.posted_policy : "");
  sub.append(info);
  for (const [score, label] of DIP_SUBSIDY_LADDER) {
    const b = document.createElement("button");
    b.textContent = label + " (" + score + ")" + (cur === score ? " [active]" : "");
    b.title = "The core's toggle: sending the active level again turns it OFF (back to neutral); any other level replaces it.";
    b.onclick = () => sendCommand("diplomacy_order", { target: n.nation, kind: "subsidy", policy_score: score })
      .then(() => fullRefresh())
      .catch((e) => { $("status").textContent = "rejected: " + (e.j && e.j.detail || e.message); });
    sub.append(b);
  }
  const c = document.createElement("button");
  if (cur === 100) {
    c.textContent = "already neutral";
    c.disabled = true;
    c.title = "no subsidy is active; the core's toggle has nothing to turn off";
  } else if (cur === 300) {
    // the active policy is the boycott — its toggle is the boycott kind
    // (the subsidy ladder never carries 300).
    c.textContent = "clear the boycott (toggle off)";
    c.onclick = () => sendCommand("diplomacy_order", { target: n.nation, kind: "boycott" })
      .then(() => fullRefresh())
      .catch((e) => { $("status").textContent = "rejected: " + (e.j && e.j.detail || e.message); });
  } else {
    c.textContent = "clear " + dipPolicyLabel(cur) + " (toggle off)";
    c.onclick = () => sendCommand("diplomacy_order", { target: n.nation, kind: "subsidy", policy_score: cur })
      .then(() => fullRefresh())
      .catch((e) => { $("status").textContent = "rejected: " + (e.j && e.j.detail || e.message); });
  }
  sub.append(c);
  const x = document.createElement("button");
  x.textContent = "close";
  x.onclick = () => sub.remove();
  sub.append(x);
  row.after(sub);
}

// ---- save / load (M08) ----------------------------------------------------

let lastSaveMsg = "";

async function refreshSaveBox() {
  const box = $("savebox");
  if (!box) return;
  const gen = refreshGen;
  const canSave = state.phase === "PlayerOrders";
  let html = "";
  let resumeCks = null;
  if (state.needsResume) {
    try {
      const j = await api("/v1/games/local/checkpoints");
      if (gen !== refreshGen) return;
      resumeCks = (j.checkpoints || []).slice().sort((a, b) => b.turn - a.turn);
    } catch (e) { /* list unavailable: fall through to the normal box */ }
    if (gen !== refreshGen) return;
  }
  // F11: an unchanged save box must not re-render — the expanded
  // checkpoint list and the last-message line are the player's own
  // working state. (The list fetch itself happens only on demand below.)
  const taskLabel = state.task ? state.task.task : null;
  if (panelUnchanged("savebox", [canSave, state.needsResume, lastSaveMsg, taskLabel, state.turn])) return;
  if (state.needsResume && resumeCks && resumeCks.length) {
    const c = resumeCks[0];
    html += `<div class='resumebanner'><b>The game looks freshly restarted</b> (now turn ${state.turn ?? 0}). Your latest save is <b>${esc(c.name)}</b> (turn ${c.turn}).<br>
      <button id="resumeload" type="button" class="primary">load it and continue</button>
      <button id="resumedismiss" type="button">dismiss</button></div>`;
  }
  if (!canSave) {
    html += `<span class='muted'>Saving is available at the end of your orders phase, with no decision pending.` +
      (state.task && state.task.task !== "player_orders" ? ` Right now: ${esc(state.task.label)}.` : "") +
      `</span><br>`;
  }
  html += `<button id="savenow" type="button" ${canSave ? "" : "disabled"}>save this game</button>
           <span id="savemsg" class='muted'>${esc(lastSaveMsg)}</span>`;
  html += `<button id="listckpts" type="button" style="margin-top:6px">saved checkpoints…</button><div id="ckplist"></div>
           <span class='muted' style='display:block;margin-top:6px'>Starting a new game or loading a checkpoint replaces the loaded game; a snapshot of it is taken automatically first (while it is savable), so nothing is lost.</span>`;
  // F11: the expanded list is player state — a rebuild (new checkpoint,
  // phase change, remote revision) restores it instead of silently
  // collapsing it. The flag lives in state, not in the DOM: two rebuilds
  // racing one async fetch (tick N re-expands, tick N+1 re-reads the DOM
  // before the fetch lands and sees it collapsed) would otherwise lose
  // the expansion forever.
  if (state.ckExpanded === undefined) {
    const old = $("ckplist");
    state.ckExpanded = !!(old && old.children.length > 0);
  }
  box.innerHTML = html;
  const lb0 = $("listckpts");
  if (lb0) lb0.onclick = async () => { state.ckExpanded = true; fillCkplist(); };
  if (state.ckExpanded) fillCkplist();
  const rl = $("resumeload");
  if (rl) {
    // the handler re-fetches the latest checkpoint itself, so it cannot
    // rely on closure state from the html build above
    rl.onclick = async () => {
      state.needsResume = false;
      let latest = null;
      try {
        const j = await api("/v1/games/local/checkpoints");
        latest = (j.checkpoints || []).slice().sort((a, b) => b.turn - a.turn)[0];
      } catch (e) { /* ignore */ }
      if (!latest) return;
      if (!confirm(`Load ${latest.name} (turn ${latest.turn})? The current game will be replaced; a snapshot of it is taken automatically first.`)) { state.needsResume = true; refreshSaveBox(); return; }
      justStarted = true;
      try {
        const r = await api("/v1/games/local/checkpoints/load",
            { name: latest.name,
              ...(lastSessionId != null ? { expected_session_id: lastSessionId } : {}) });
        lastSaveMsg = `loaded ${r.loaded} (turn ${r.turn})`;
        fullRefresh();
      } catch (e2) {
        lastSaveMsg = "load failed: " + (e2.j && e2.j.detail || e2.message);
        refreshSaveBox();
      }
    };
  }
  const rd = $("resumedismiss");
  if (rd) rd.onclick = () => { state.needsResume = false; refreshSaveBox(); };
  $("savenow").onclick = async () => {
    try {
      const j = await api("/v1/games/local/checkpoint", {});
      lastSaveMsg = `saved: ${j.path.split("/").pop()} (turn ${j.turn})`;
      await refreshSaveBox();
    } catch (e) {
      const d = e.j && e.j.player ? e.j.player : (e.j && e.j.detail ? e.j.detail : e.message);
      lastSaveMsg = "save unavailable: " + d;
      await refreshSaveBox();
    }
  };
}

// The checkpoint list behind "saved checkpoints…". Shared by the list
// button and by refreshSaveBox's re-expansion (F11).
async function fillCkplist() {
  const el = $("ckplist");
  if (!el) return;
  try {
    const j = await api("/v1/games/local/checkpoints");
    // a rebuild during the fetch replaces the node; the new box's own
    // re-expansion (state.ckExpanded) owns the new node — this stale
    // write would land on a detached node and is discarded.
    if (!el.isConnected) return;
    el.innerHTML = (j.checkpoints || []).map((c) =>
      `<div class='ckrow'><span class='muted'>turn ${c.turn} · v${c.version}</span> ${esc(c.name)} `
      + `<button type="button" data-n="${esc(c.name)}">load</button></div>`).join("")
      || "<span class='muted'>no checkpoints saved yet</span>";
    el.querySelectorAll("button[data-n]").forEach((b) => {
      b.onclick = async () => {
        if (!confirm("Load this checkpoint? The current game will be replaced; a snapshot of it is taken automatically first.")) return;
        justStarted = true;
        try {
          const r = await api("/v1/games/local/checkpoints/load",
            { name: b.dataset.n,
              ...(lastSessionId != null ? { expected_session_id: lastSessionId } : {}) });
          lastSaveMsg = `loaded ${r.loaded} (turn ${r.turn})`;
          fullRefresh();
        } catch (e2) {
          $("savemsg").textContent = "load failed: " + (e2.j && e2.j.detail || e2.message);
        }
      };
    });
  } catch (e) {
    el.innerHTML = "checkpoint list error: " + esc(e.message);
  }
}

// ---- setup / new game (M03) ---------------------------------------------------

let setupOptions = null;

async function refreshSetupBox() {
  const box = $("setupbox");
  const gen = refreshGen;
  // 2026-11-28: the new-game form is reachable on every instance (the
  // replacement is protected by the gateway's auto-snapshot).
  $("setupwrap").style.display = "";
  // F11: the form is a local draft. It is built ONCE per instance and
  // never re-rendered by the poll: an edit the human is thinking about
  // (nation, seed, scenario) survives any number of unchanged polls and
  // survives a revision bump from another client. It is rebuilt only when
  // setupOptions is reset (new game started / instance replaced), which
  // also clears the box first (see the startgame handler).
  if (setupOptions && box.querySelector("#setmode")) return;
  if (!setupOptions) {
    try {
      setupOptions = await api("/v1/setup/options");
      if (gen !== refreshGen) return;
    } catch (e) {
      if (gen !== refreshGen) return;
      box.innerHTML = `<span class='muted'>setup options unavailable: ${esc(e.message)}</span>`;
      return;
    }
  }
  const r = setupOptions.random;
  const sc = setupOptions.scenarios || [];
  let html = `
    <label><span>mode</span>
      <select id="setmode">
        <option value="random" selected>random world</option>
        <option value="scenario">historical scenario</option>
      </select>
    </label>
    <div id="randopts">
      <label><span>your nation</span>
        <select id="setnation">${r.nations.map((n) => `<option value="${n.id}">${n.name}</option>`).join("")}</select>
      </label>
      <label><span>difficulty</span>
        <select id="setdiff">${r.difficulties.map((d) => `<option ${d === "normal" ? "selected" : ""}>${d}</option>`).join("")}</select>
      </label>
      <label><span>world seed (text)</span><input id="setseed" value="42"></label>
      <label><span>marker clock</span><input id="setclock" type="number" value="0"></label>
      <span class='muted'>standard test fixture = seed 42 · clock 0 · Prussia · normal</span>
    </div>
    <div id="scenopts" style="display:none">
      <label><span>scenario</span>
        <select id="setscenario">${sc.map((s) => `<option value="${s.id}">s${s.id} — ${esc(s.title)}</option>`).join("")}</select>
      </label>
      <label id="scennationwrap"><span>your nation</span><select id="setscennation"></select></label>
      <span class='muted' id="scennationhint"></span>
    </div>
    <button id="startgame" class="primary" type="button">start this game</button>
    <span id="setmsg" class='muted'></span>`;
  box.innerHTML = html;
  const modeSel = $("setmode");
  const fillScenNation = () => {
    const s = sc.find((x) => String(x.id) === $("setscenario").value);
    const sel = $("setscennation");
    sel.innerHTML = (s ? s.nations : []).map((n) =>
      `<option value="${n.id}">${n.name} (${n.difficulty})</option>`).join("");
    $("scennationhint").textContent = s && s.nations.length === 1
      ? "this scenario has one playable nation"
      : "difficulty is fixed by the scenario";
  };
  modeSel.onchange = () => {
    $("randopts").style.display = modeSel.value === "random" ? "" : "none";
    $("scenopts").style.display = modeSel.value === "scenario" ? "" : "none";
    if (modeSel.value === "scenario") { fillScenNation(); $("setscenario").onchange = fillScenNation; }
  };
  $("startgame").onclick = async () => {
    const msg = $("setmsg");
    const body = modeSel.value === "random"
      ? { mode: "random", nation: parseInt($("setnation").value, 10),
          difficulty: $("setdiff").value, seed_text: $("setseed").value,
          random_clock: parseInt($("setclock").value || "0", 10) }
      : { mode: "scenario", scenario_id: parseInt($("setscenario").value, 10),
          nation: parseInt($("setscennation").value, 10) };
    if (!confirm("Start this new game? The currently loaded game will be replaced; a snapshot of it is taken automatically first.")) {
      msg.textContent = "";
      return;
    }
    msg.textContent = "starting…";
    justStarted = true;
    try {
      const res = await api("/v1/games/local/new-game", body);
      msg.textContent = `started: ${res.human_nation} · ${res.phase}`;
      setupOptions = null;
      // F11: the form is player state — a replacement game starts from a
      // clean draft (defaults), rebuilt on the next refresh.
      box.innerHTML = "";
      fullRefresh();
    } catch (e) {
      msg.textContent = "start failed: " + (e.j && e.j.detail || e.message);
    }
  };
}

// ---- the refresh coordinator (F11, 2026-11-29) -----------------------------
// ONE timer for the whole page (the 2026-11-28 watch-mode poll and the old
// 3s fullRefresh interval were two timers; the interval one rebuilt every
// panel every 3 seconds no matter what, resetting forms, expanded lists
// and the camera while a human was using them).
//
// tick: every 3 seconds (visible tab only) re-read the revision. UNCHANGED
// revision -> the page does nothing at all: no fetch storm, no panel
// rebuild, forms/drafts/camera exactly as the human left them. CHANGED
// revision -> one fullRefresh, which re-reads every surface. Each loader
// rebuilds its panel only when ITS payload actually changed (fingerprint
// below), so a revision bump that does not touch the army still keeps the
// army panel's mounted DOM (selections, open lists) in place.
//
// refreshGen: incremented at the start of each fullRefresh. Loaders capture
// it before their await and drop their result when a newer refresh has
// started (obsolete in-flight reads are discarded, never applied on top of
// the fresh state).
//
// single-flight: a second trigger while one is running is queued, not
// stacked (the queued pass runs when the current one finishes).
let lastObsRevision = null;
// F12 (browser half): the session (generation) the page last observed.
// The gateway rotates it on every game replacement (new game or
// checkpoint load). Commands carry it as expected_session_id, and a
// 409 stale_session answer means the game changed under this page.
let lastSessionId = null;
let refreshGen = 0;
let refreshBusy = false;
let refreshQueued = false;

// Fingerprint gate for the per-panel loaders: returns true (and the caller
// returns) when the payload is byte-identical to the one the panel is
// already showing. `extra` folds in non-payload inputs the render depends
// on (phase, needsResume, ...).
//
// P3 (R12/U6): the stored fingerprint means "what the DOM is actually
// showing", not "what we last fetched". A loader that defers its DOM
// update (an open chooser owns the panel) must not advance the stored
// fingerprint here — it calls panelSkip() instead, so the NEXT refresh
// with the same (new) payload re-renders the panel for real.
const _panelFp = {};
function panelUnchanged(key, payload, extra) {
  const fp = JSON.stringify([payload, extra == null ? null : extra]);
  if (_panelFp[key] === fp) return true;
  _panelFp[key] = fp;
  return false;
}
function panelSkip(key) { _panelFp[key] = undefined; }

// P3 (R03): the navy mission/target draft. Local browser state keyed by
// force id, OUTSIDE the card DOM, so the card can be rebuilt from every
// poll payload and the draft restored on rebuild. Only navyConfirm() may
// turn a draft into the single navy_order command.
const _navyDrafts = {};
// P3 (R12): the same pattern for the work chooser, keyed by worker id.
const _workDrafts = {};

// P3 (R04 client half): one place to mark every world-derived UI state
// invalid when the session identity changes. The new world's payload has
// not been seen yet — nothing is to be treated as current until it is
// re-read (map, selection, drafts, panel fingerprints, retail tile cache).
function invalidateWorld() {
  state.map = null;
  state.lastMapKey = null;
  state.selection = null;
  state.site = null;
  state.footprint = [];
  state.capital = null;
  state.pendingCapital = null;
  state.moveUnit = null;
  state.workMode = false;
  state.workUnit = null;
  state.workTile = null;
  state.workLegal = null;
  state.newspaper = null;
  for (const k in _panelFp) delete _panelFp[k];
  for (const k in _navyDrafts) delete _navyDrafts[k];
  for (const k in _workDrafts) delete _workDrafts[k];
  RM.tileCache.clear();
  OC.oc = null;
  if (OC.open) loadOceanView();
  // the site box is the player's current question about the old world.
  const sb = $("sitebox");
  if (sb) sb.innerHTML = "<span class='muted'>the game was replaced — the view below re-reads the current world</span>";
}

async function pollRevision() {
  if (document.visibilityState !== "visible" || !state.token) return;
  try {
    const o = await api("/v1/games/local/observation");
    const sid = (o.session_id != null) ? o.session_id : null;
    // P3 (R04): a session identity change means a replacement happened
    // (new game or checkpoint load). Every world-derived cache of this
    // page belongs to the OLD world — mark it invalid BEFORE adopting
    // the new identity, and force the re-read (lastObsRevision reset: a
    // same-revision replacement must not read as "nothing changed").
    if (sid !== lastSessionId) {
      invalidateWorld();
      lastObsRevision = null;
    }
    if (o.revision !== lastObsRevision || sid !== lastSessionId) {
      lastObsRevision = o.revision;
      lastSessionId = sid;
      await fullRefresh();
    }
    // unchanged: nothing runs (no panel rebuild, no notice churn). A
    // previously failed poll recovers here: the stale notice clears
    // without touching the panels.
    if (lastErrorKind === "conn") {
      lastErrorKind = "ok";
      if (state.lastGood) $("status").textContent = "ok · rev " + state.lastGood.rev + " (back online)";
      setMapNotice("", false);
    }
  } catch (e) {
    // P3 (R12/U5): a failed poll is no longer silently swallowed into a
    // status line that says "ok". Distinguish auth from connectivity and
    // report the age of the last good read, so a multi-device client sees
    // a truthful freshness state while the world it shows is stale.
    if (e.status === 401 || !state.token) {
      lastErrorKind = "auth";
      $("status").textContent = "token required";
      renderAuthGate();
    } else {
      lastErrorKind = "conn";
      const rev = state.lastGood ? state.lastGood.rev : (lastObsRevision == null ? "never read" : lastObsRevision);
      const age = state.lastGood ? Math.max(0, (Date.now() - state.lastGood.at) / 1000) : null;
      const ageTxt = age == null ? "" : " (" + (age < 90 ? Math.round(age) + " s" : Math.round(age / 60) + " min") + " old)";
      $("status").textContent = "stale · last good read rev " + rev + ageTxt + " — connection problem";
      setMapNotice("Connection to the lab failed on the last poll — what is shown is the last good read (rev " + rev + "), not the current world. The page retries by itself.", true);
    }
  }
}

// F12 (browser half): the recovery for a 409 stale_session answer.
// The game was replaced (new game or checkpoint load) after this page
// last observed it. The command was NOT executed. Recovery: everything
// this page believes about the world is about the OLD game — mark all of
// it invalid first, then adopt the new identity from the answer itself and
// re-observe immediately (the normal 3 s poll would be up to three seconds
// late). The new world's revision is deliberately NOT adopted here: it is
// adopted only when the fresh observation actually arrives. The command
// is never re-issued: re-issuing it against a different game is exactly
// the kind of mistake this gate exists to prevent.
async function handleStaleSession(e) {
  const actual = e.j && e.j.actual;
  invalidateWorld();
  if (actual != null) lastSessionId = actual;
  lastObsRevision = null; // unseen revision is never treated as current
  $("status").textContent =
    "the game changed (new game or checkpoint load) - your command was " +
    "not executed; re-reading the current game";
  setMapNotice("the game was replaced while this page was open - " +
               "everything below now shows the current game", true);
  await pollRevision();
}
// (the 3 s poll is registered once, in bootPage(), after the first
// fullRefresh — a second module-scope registration removed 2026-11-29:
// it doubled the refresh frequency for the document's lifetime)


// ---- commands ------------------------------------------------------------------

// F11: sendCommand is awaitable. It resolves with the gateway's structured
// command result (revision, per-action body — outcome, note, route, ...) or
// REJECTS with the gateway's own refusal detail. It does not refresh on
// its own: the caller awaits, uses the result, and triggers the single
// post-command refresh once. (Before: it returned nothing, refreshed
// internally AND the callers refreshed again — a double refresh per
// command, and no caller ever saw the outcome.)
async function sendCommand(action, args) {
  const req = {
    action,
    args: args || {},
    request_id: crypto.randomUUID ? crypto.randomUUID() : String(Date.now() + Math.random()),
  };
  if (lastSessionId != null) req.expected_session_id = lastSessionId;
  try {
    const r = await api("/v1/games/local/commands", req);
    $("status").textContent = "ok · rev " + r.revision;
    return r;
  } catch (e) {
    if (e.j && e.j.error === "stale_session") {
      await handleStaleSession(e);
      throw Object.assign(new Error("stale_session"), { status: e.status, j: e.j });
    }
    const detail = (e.j && (e.j.detail || e.j.player)) || e.message || e.status;
    $("status").textContent = "rejected: " + detail;
    throw Object.assign(new Error(detail), { status: e.status, j: e.j });
  }
}

async function moveCivilian(unit, tile) {
  const hint = $("movehint") || $("sitebox");
  try {
    // The pickup is an explicit move: the command itself is the check
    // (the panel says "the game checks the move first and tells you if
    // it refuses"). A probe-first gate (2026-11-28) made engineers
    // unmovable in the UI: their tile-action vocabulary is
    // rail/same-tile only, so the probe never answered "move" even when
    // the core's own assign rules allow the move.
    const req = {
      action: "move_civilian",
      args: { unit: parseInt(String(unit), 10), tile },
      request_id: crypto.randomUUID ? crypto.randomUUID() : String(Date.now() + Math.random()),
    };
    if (lastSessionId != null) req.expected_session_id = lastSessionId;
    const r = await api("/v1/games/local/commands", req);
    state.moveUnit = null;
    hint.textContent = `unit ${unit} moved to tile ${tile} (rev ${r.revision})`;
  } catch (err) {
    if (err.j && err.j.error === "stale_session") {
      await handleStaleSession(err);
      hint.textContent = "move failed: the game changed; re-reading the current game";
      return;
    }
    const d = (err.j && err.j.detail) ? err.j.detail
      : (err.j && err.j.phase) ? (err.j.error + " in phase " + err.j.phase)
      : err.message;
    hint.textContent = `move failed: ${d}`;
  }
  fullRefresh();
}

// ---- city orders ------------------------------------------------------------------

const ORDER_GROUPS = [
  ["Production", /^item:/],
  ["City economy", /^(food_processing|power_plant|transport_capacity|population_growth)/],
  ["Civilian specialists", /^civilian_recruit:/],
  ["Military recruitment", /^military_recruit:/],
  ["Shipbuilding", /^ship:/],
  ["Workforce training", /^training:/],
  ["Facility expansion", /^expansion:/],
];
const ALL_ORDERS = [
  "item:fabric","item:lumber","item:paper","item:steel","item:fuel",
  "item:clothing","item:furniture","item:hardware","item:arms",
  "food_processing","power_plant","transport_capacity","population_growth",
  "civilian_recruit:miner","civilian_recruit:prospector","civilian_recruit:farmer",
  "civilian_recruit:forester","civilian_recruit:engineer","civilian_recruit:rancher",
  "civilian_recruit:fisherman","civilian_recruit:developer","civilian_recruit:driller",
  "military_recruit:light_infantry","military_recruit:regular_infantry",
  "military_recruit:heavy_infantry","military_recruit:light_cavalry",
  "military_recruit:heavy_cavalry","military_recruit:light_artillery",
  "military_recruit:heavy_artillery","military_recruit:demolitionist",
  "ship:merchant_early_primary","ship:merchant_early_secondary",
  "ship:merchant_advanced_primary","ship:merchant_advanced_secondary",
  "ship:warship_early_primary","ship:warship_early_secondary",
  "ship:warship_advanced_primary","ship:warship_advanced_secondary",
  "training:medium","training:high",
  "expansion:textile_mill","expansion:clothing_factory","expansion:steel_mill",
  "expansion:metalworks","expansion:lumber_mill","expansion:furniture_factory",
  "expansion:oil_refinery",
];

let cityOrderCache = null;

// Resume detection: a mid-game turn followed by a fresh boot means the
// gateway restarted (phone users will hit this: the game lives in
// memory). justStarted suppresses the banner after an intentional new
// game or an intentional checkpoint load.
let lastSeenTurn = null, justStarted = false;
let lastErrorKind = "ok"; // ok | auth | conn — a page that never got valid
                          // data in this session gets guidance boxes on
                          // any error; a page with live data keeps its
                          // panels through short interruptions (the status
                          // line and map notice carry the state).

// Persistent knowledge of the last game this page played (per instance
// path): a reload after a gateway restart wipes the in-memory history,
// so localStorage carries the "I was on turn 5" fact across reloads.
const LS_KEY = "imp-lastgame-" + location.pathname;
function persistGame() {
  try {
    localStorage.setItem(LS_KEY, JSON.stringify({ turn: state.turn ?? 0, nation: state.human, ts: Date.now() }));
  } catch (e) {}
}
function checkStoredResume() {
  if (!state.instance.sessions || state.needsResume || justStarted) return;
  let last = null;
  try { last = JSON.parse(localStorage.getItem(LS_KEY) || "null"); } catch (e) {}
  if (last && last.turn > 3 && (state.turn ?? 99) <= 2 && last.nation === state.human) {
    state.needsResume = true;
  }
}

async function loadCityOrders() {
  const gen = refreshGen;
  try {
    const j = await api("/v1/games/local/city-orders");
    if (gen !== refreshGen) return; // a newer refresh owns the panel now
    cityOrderCache = j.orders || [];
    // F11: the orders panel is a working surface (its +/- are the player's
    // own draft for this turn); an unchanged payload must not re-render it.
    if (panelUnchanged("cityorders", cityOrderCache)) return;
  } catch (e) {
    if (gen !== refreshGen) return;
    if (e.status !== 401) cityOrderCache = null;
    return;
  }
  const el = $("cityorders");
  el.innerHTML = "";
  for (const [label, re] of ORDER_GROUPS) {
    const rows = cityOrderCache.filter((o) => re.test(o.order));
    if (!rows.length) continue;
    const h = document.createElement("h4");
    h.textContent = label;
    el.appendChild(h);
    for (const o of rows) {
      const li = document.createElement("li");
      const nm = document.createElement("span");
      nm.className = "order-name";
      nm.textContent = o.label || o.order;
      nm.title = (o.description ? o.description + " — " : "") + "constraint: " + (o.constraint_phrase || o.constraint);
      const b1 = document.createElement("button");
      b1.textContent = "−";
      b1.onclick = () => sendCommand("set_city_order", { order: o.order, quantity: Math.max(0, o.quantity - 1) });
      const val = document.createElement("span");
      val.className = "order-val";
      if (o.limit === 0) {
        val.textContent = o.quantity + " (blocked: " + (o.constraint_phrase || o.constraint) + ")";
      } else {
        val.textContent = o.quantity + " / " + o.limit;
      }
      const b2 = document.createElement("button");
      b2.textContent = "+";
      b2.onclick = () => sendCommand("set_city_order", { order: o.order, quantity: o.quantity + 1 });
      li.append(nm, b1, val, b2);
      el.appendChild(li);
    }
  }
}

// ---- city economy (P2) ----------------------------------------------------

// The home city in player language: people, food, warehouse, money,
// in-progress work, the production plan. Pure read endpoint.
async function loadEconomy() {
  const box = $("economybox");
  if (!box) return;
  const gen = refreshGen;
  try {
    const j = await api("/v1/games/local/city-economy");
    if (gen !== refreshGen) return;
    if (panelUnchanged("economy", j)) return;
    if (!j || !j.population) { box.innerHTML = "<span class='muted'>no city yet</span>"; return; }
    const p = j.population, f = j.food;
    let h = "";
    h += `<div class='econ-sec'><b>${esc(j.city || "Home city")}</b> — ${p.count} citizens, ` +
      `${p.workers.low} low / ${p.workers.medium} medium / ${p.workers.high} high-skill workers` +
      (p.workers_in_training && (p.workers_in_training.low || p.workers_in_training.medium || p.workers_in_training.high)
        ? ` (${p.workers_in_training.low + p.workers_in_training.medium + p.workers_in_training.high} in training)` : "") +
      ` · power ${p.power_available}</div>`;
    // Food: what is on the shelf, what the people need, what is coming,
    // and the game's own forecast for the coming turn.
    const gap = (k, need, plan, stock) => {
      const diff = plan - need;
      return `<tr><td>${k}</td><td>${stock}</td><td>${need}</td><td>${plan} ${diff < 0 ? "<span class='bad'>(short " + (-diff) + ")</span>" : ""}</td></tr>`;
    };
    h += `<div class='econ-sec'><b>Food</b> — on the shelf, what the people need this turn, and what is planned to arrive</div>` +
      `<table class='econ-tab'><tr><th>source</th><th>stored</th><th>needed</th><th>planned</th></tr>` +
      gap("grain", f.needs_this_turn.grain, f.planned_supply.grain, f.stock.grain) +
      gap("fruit", f.needs_this_turn.fruit, f.planned_supply.fruit, f.stock.fruit) +
      gap("fish + livestock", f.needs_this_turn.animal, f.planned_supply.fish + f.planned_supply.livestock, f.stock.fish + f.stock.livestock) +
      gap("canned", "—", "—", f.stock.canned) +
      `</table>`;
    if (f.forecast.starving > 0) {
      h += `<div class='econ-warn'>${f.forecast.starving} workers will go <b>hungry</b> this turn unless the supply changes.` +
        (f.forecast.substituted_workers > 0 ? ` ${f.forecast.substituted_workers} more would subsist on food they are used to. ` : "") +
        `Grow more, build the cannery, or trade.</div>`;
    } else if (f.forecast.substituted_workers > 0) {
      h += `<div class='econ-note'>No one starves; ${f.forecast.substituted_workers} worker(s) subsist on a mix of foods.</div>`;
    }
    // Warehouse (the city's stock) and the reservations the industries
    // hold on it.
    const wh = Object.entries(j.warehouse || {}).filter(([, v]) => v !== 0);
    if (wh.length) h += `<div class='econ-sec'><b>Warehouse</b></div><div class='econ-list'>` +
      wh.map(([k, v]) => `${esc(k)}: ${v}`).join(" · ") + `</div>`;
    const rv = Object.entries(j.reservations || {});
    if (rv.length) h += `<div class='econ-note'>reserved by industries: ${rv.map(([k, v]) => `${esc(k)} ${v}`).join(" · ")}</div>`;
    // Money, as the construction dialog sees it.
    h += `<div class='econ-sec'><b>Cash</b> — treasury ${j.money.treasury}, usable ${j.money.available} (the diplomacy budget shares it)</div>`;
    // Production plan: what the economy expects to hold, versus what it
    // holds now — the incoming resources the player can plan around.
    if (j.production_plan && j.production_plan.length) {
      h += `<div class='econ-sec'><b>Production plan</b> (held now → expected)</div><div class='econ-list'>` +
        j.production_plan.map((r) => `${esc(r.commodity)}: ${r.current} → ${r.planned}` +
          (r.change > 0 ? ` <span class='good'>+${r.change}</span>` : r.change < 0 ? ` <span class='bad'>${r.change}</span>` : ""))
          .join(" · ") + `</div>`;
    }
    // In-progress work: construction, shipbuilding, recruits.
    if (j.tasks && j.tasks.length) {
      h += `<div class='econ-sec'><b>In progress</b></div><div class='econ-list'>` +
        j.tasks.map((t) => `work on an order: ${esc(t.requested)} requested, ${t.remaining} effort left` +
          (t.operation && t.operation.choice ? ` (${esc(t.operation.choice)})` : "")).join(" · ") + `</div>`;
    }
    if (j.transport.order_quantity > 0) {
      h += `<div class='econ-note'>transport order: ${j.transport.order_quantity} unit(s) moving resources to the city</div>`;
    }
    // Built infrastructure you can see on the map (depots, forts, ports),
    // with its location and the town it serves.
    if (state.map && state.map.tiles) {
      const infra = [];
      const seen = new Set();
      for (const t of state.map.tiles) {
        if (!t || seen.has(t.i)) continue;
        const tags = [];
        if (t.depot) tags.push("depot");
        if (t.port) tags.push("port");
        if (tags.length && t.owner === state.human) {
          seen.add(t.i);
          const town = t.town ? t.town.name : "";
          // F20: town names are player-chosen strings — the one
          // unescaped user-name surface in this view.
          infra.push(`${tags.join("/")} at tile ${t.i}${town ? " (" + esc(town) + ")" : ""}`);
        }
      }
      if (infra.length) {
        h += `<div class='econ-sec'>your built infrastructure</div><div class='econ-list'>` +
          infra.join(" · ") + `</div>`;
      }
    }
    // The development loop, one honest line per stage, from the same
    // views the panels use (no synthetic data): shortage (a production
    // order constrained on a resource), work (workers the game has at
    // work), connection (transport ties the city already has), delivery
    // (what the warehouse gained since the last render) and production
    // (the plan above).
    {
      const loop = [];
      try {
        const co = await api("/v1/games/local/city-orders").catch(() => null);
        const constrained = ((co && co.orders) || []).filter((o) =>
          o.constraint === "resources" && (o.limit || 0) > 0);
        loop.push("shortage — " + (constrained.length
          ? constrained.map((o) => esc(o.order) + " (limit " + o.limit + ")").join(", ")
          : "none right now"));
      } catch (e) { loop.push("shortage — n/a"); }
      const atWork = (state.civilians || []).filter((c) => c.order && typeof c.order === "object");
      loop.push("work — " + (atWork.length
        ? atWork.map((c) => (CIV_NAMES[c.type] || c.type) + " " +
            Object.keys(c.order)[0].replace("_", " ")).join(", ")
        : "none (pick a worker in the people panel below)"));
      if (state.map && state.map.tiles) {
        const ties = state.map.tiles.filter((t) => t && t.owner === state.human && t.railway).length;
        loop.push("connection — " + ties + " of your tiles carry transport (depot, rail or pending rail)");
      }
      const nowWh = {};
      Object.entries(j.warehouse || {}).forEach(([k, v]) => { if (v !== 0) nowWh[k] = v; });
      const last = state.lastWarehouse || {};
      const gained = Object.keys(nowWh).filter((k) => (nowWh[k] || 0) > (last[k] || 0))
        .map((k) => k + " +" + (nowWh[k] - (last[k] || 0)));
      const lost = Object.keys(nowWh).filter((k) => (nowWh[k] || 0) < (last[k] || 0))
        .map((k) => k + " " + (nowWh[k] - (last[k] || 0)));
      loop.push("delivery — " + ((gained.length || lost.length)
        ? gained.concat(lost).join(", ") + " since the last render"
        : "warehouse unchanged since the last render"));
      state.lastWarehouse = nowWh;
      h += `<div class='loop-line'>` + loop.join("<br>") + `</div>`;
    }
    box.innerHTML = h;
  } catch (e) {
    if (e.status !== 401) box.innerHTML = `<span class='muted'>economy view unavailable (${esc(e.message || e.status)})</span>`;
  }
}

// ---- your people: move and build (P2) ---------------------------------
// Civilians: a pick-up/move flow over the core's own action preview (a
// tap previews before it commits; the core says when a move is legal).
// Engineers: the construction dialog's options as buttons, with the
// core's own costs.
const CIV_NAMES = { miner: "miner", prospector: "prospector", farmer: "farmer", forester: "forester",
  engineer: "engineer", rancher: "rancher", fisherman: "fisherman", developer: "developer", driller: "driller" };
const BUILD_NAMES = { fort: "depot", rail: "fort", port: "port" }; // retail dialog mapping
let peopleCivilians = [], peopleEngineers = [];

async function loadPeople() {
  const box = $("peoplebox");
  if (!box) return;
  const gen = refreshGen;
  try {
    const cv = await api("/v1/games/local/civilians");
    peopleCivilians = cv.civilians || [];
  } catch (e) { if (e.status !== 401) peopleCivilians = []; }
  try {
    const en = await api("/v1/games/local/engineers");
    peopleEngineers = en.engineers || [];
  } catch (e) { if (e.status !== 401) peopleEngineers = []; }
  if (gen !== refreshGen) return;
  state.civilians = peopleCivilians;
  // P3 (R12/U6): the skip check runs BEFORE the fingerprint advances.
  // While a work chooser is live (tile buttons or yes/no present), the
  // panel must not be rebuilt (F13: the 3 s refresh once ate the open
  // list between the tile click and the confirm) AND the stored
  // fingerprint must stay frozen at what the DOM actually shows — the
  // old order advanced the fingerprint first, so a payload that changed
  // while the chooser was open was never rendered again, even after the
  // chooser closed. Now: the chooser open freezes the fingerprint;
  // when it closes and the payload differs from the frozen one, the
  // panelUnchanged check below returns false and the rebuild happens
  // immediately on that same refresh.
  const wtOpen = box.querySelector(".work-targets");
  if (wtOpen && wtOpen.querySelector("button")) return;
  if (panelUnchanged("people", [peopleCivilians, peopleEngineers])) return;
  box.innerHTML = "";
  if (!peopleCivilians.length && !peopleEngineers.length) {
    box.innerHTML = "<span class='muted'>no workers in service yet — recruit specialists in the orders panel above.</span>";
    return;
  }
  if (peopleCivilians.length) {
    const byType = {};
    for (const c of peopleCivilians) byType[c.type] = (byType[c.type] || 0) + 1;
    box.insertAdjacentHTML("beforeend",
      `<div class='econ-sec'>workers in service</div><div class='econ-list'>` +
      Object.entries(byType).map(([k, n]) => `${CIV_NAMES[k] || k} ×${n}`).join(" · ") + `</div>`);
    const row = document.createElement("div");
    row.className = "people-row";
    box.insertAdjacentHTML("beforeend",
      `<div class='econ-sec'>move a worker (pick it up, then tap a destination tile)</div>`);
    box.appendChild(row);
    for (const c of peopleCivilians) {
      const b = document.createElement("button");
      b.className = "actionbtn small";
      b.textContent = `${CIV_NAMES[c.type] || c.type} #${c.unit} (tile ${c.tile})`;
      b.onclick = () => {
        state.moveUnit = (state.moveUnit === c.unit) ? null : c.unit;
        row.querySelectorAll("button").forEach((x) => x.classList.remove("picked"));
        if (state.moveUnit) { b.classList.add("picked"); }
        $("sitebox").innerHTML = state.moveUnit
          ? `<b>${CIV_NAMES[c.type] || c.type} #${c.unit}</b> picked up — tap a destination tile. The game checks the move first and tells you if it refuses.`
          : "<span class='muted'>Selection cancelled.</span>";
        revealSitebox();
      };
      row.appendChild(b);
    }
  }
  // The original work workflows (F13): a worker is picked, the core's own
  // classification lists where it can work (prospect / develop / rail /
  // purchase), the tap previews the exact cost and duration, and the
  // confirm issues the order. An active work order shows its cancel
  // (the refund). All of it is the core's legality; a refusal is the
  // core's own word and nothing changed.
  if (peopleCivilians.length) {
    box.insertAdjacentHTML("beforeend",
      `<div class='econ-sec'>work (pick a worker, then choose where it works)</div>`);
    for (const c of peopleCivilians) {
      const w = document.createElement("div");
      w.className = "work-row";
      const order = c.order && typeof c.order === "object" ? c.order : null;
      const atWork = order ? Object.keys(order)[0] : null;
      w.innerHTML = `<span class='work-pick'><b>${CIV_NAMES[c.type] || c.type} #${c.unit}</b> ` +
        `<span class='muted'>(tile ${c.tile})</span>` +
        (atWork ? ` <span class='good'>— at work: ${esc(atWork.replace("_", " "))} (turns left ${order[atWork] && order[atWork].turns != null ? order[atWork].turns : "?"})</span>`
                : ` <span class='muted'>— idle</span>`) + `</span>`;
      const pick = document.createElement("button");
      pick.className = "actionbtn small";
      pick.textContent = "choose where it works";
      pick.onclick = () => workTargetsFor(c, w, box);
      w.appendChild(pick);
      // P3 (R12): the map-based selection — the full legal set is
      // highlighted on the map and a tap previews before any order.
      if (!atWork) {
        const mp = document.createElement("button");
        mp.className = "actionbtn small";
        mp.textContent = "on the map";
        mp.onclick = () => workMapMode(c);
        w.appendChild(mp);
      }
      if (atWork) {
        const cancel = document.createElement("button");
        cancel.className = "actionbtn small";
        cancel.textContent = "cancel (refund the cost)";
        cancel.onclick = () => {
          sendCommand("cancel_civilian_work", { unit: parseInt(String(c.unit), 10) })
            .then(() => fullRefresh())
            .catch((e) => { $("status").textContent = "refused: " + ((e.j && e.j.detail) || e.message || e.status); });
        };
        w.appendChild(cancel);
      }
      box.appendChild(w);
    }
  }


function workTargetsFor(c, hostRow, box, _retries) {
  // P3 (R12): the old "no" path appended a fresh list below the old one,
  // so a back-and-forth choice built a growing stack of stale lists.
  // The old list is removed before the new one is attached.
  const old = hostRow.querySelectorAll(".work-targets");
  for (const o of old) o.remove();
  const list = document.createElement("div");
  list.className = "work-targets";
  // P3 (R12): the full legal set can be long (a prospector gets ~90);
  // the list scrolls instead of running the card off the page.
  list.style.maxHeight = "260px";
  list.style.overflowY = "auto";
  list.innerHTML = "<span class='muted'>asking the game where this worker can work…</span>";
  hostRow.appendChild(list);
  // P3 (R12/U4): full=1 lifts the gateway's list cap — every legal site
  // is offered, not an 8-item slice per kind.
  api(`/v1/games/local/civilians/${encodeURIComponent(String(c.unit))}/targets?full=1`)
    .then((t) => {
      if (!list.isConnected) {
        // the panel re-rendered while the answer was in flight and
        // destroyed this list with it; start again in the live panel
        // (bounded: a re-render storm must not loop forever)
        if ((_retries || 0) < 3) {
          const row = box.querySelector(".work-row")
            ? Array.from(box.querySelectorAll(".work-row"))
                .find(r => r.textContent.indexOf("#" + c.unit) >= 0)
            : null;
          if (row) { workTargetsFor(c, row, box, (_retries || 0) + 1); return; }
        }
        return;
      }
      if (t.error) { list.innerHTML = `<span class='bad'>${esc(t.error)}</span>`; return; }
      const kinds = {
        prospect: "prospect (find hidden resources)",
        develop_resource: "develop a home resource",
        build_rail: "lay a rail link",
        purchase_land: "purchase land",
      };
      const cmdOf = { prospect: "prospect", develop_resource: "develop_resource",
        build_rail: "build_rail", purchase_land: "purchase_land" };
      // The tile buttons are elements, not markup: building the header
      // into an html string and then doing list.innerHTML = h wipes out
      // the buttons that were appended before it (2026-11-29, F13 lane:
      // the header "… N tile(s) offered" rendered with zero buttons
      // behind it). Build everything as elements instead.
      list.innerHTML = "";
      let any = false;
      for (const [k, label] of Object.entries(kinds)) {
        const tiles = (t.targets && t.targets[k]) || [];
        if (!tiles.length) continue;
        any = true;
        const hd = document.createElement("div");
        hd.className = "muted";
        hd.textContent = `${label} — ${t.counts ? t.counts[k] : tiles.length} tile(s) offered:`;
        list.appendChild(hd);
        for (const tile of tiles) {
          const b = document.createElement("button");
          b.className = "actionbtn small";
          b.textContent = "tile " + tile;
          b.onclick = () => {
            list.innerHTML = `<span class='muted'>previewing tile ${tile}…</span>`;
            api(`/v1/games/local/civilians/${encodeURIComponent(String(c.unit))}/action/${tile}`)
              .then((pv) => {
                if (!list.isConnected) return; // re-rendered under us
                list.innerHTML = "";
                const cost = pv.cost != null ? pv.cost : 0;
                const turns = pv.turns != null ? pv.turns : "?";
                const note = document.createElement("div");
                note.className = "muted";
                note.textContent = `${pv.action} — cost ${cost} cash, ${turns} turn(s). ` +
                  (pv.is_move ? "(this is a move)" : (pv.command ? "Confirm?" : "(the game does not accept that site)"));
                const yes = document.createElement("button");
                yes.className = "actionbtn small";
                yes.textContent = "yes, order it";
                yes.disabled = !pv.command;
                yes.onclick = () => {
                  list.innerHTML = "<span class='muted'>ordering…</span>";
                  sendCommand(cmdOf[k], { unit: parseInt(String(c.unit), 10), tile: tile })
                    .then(() => fullRefresh())
                    .catch((e) => {
                      list.innerHTML = `<span class='bad'>refused: ${esc((e.j && e.j.detail) || e.message || e.status)}</span>`;
                      $("status").textContent = "refused: " + ((e.j && e.j.detail) || e.message || e.status);
                    });
                };
                const no = document.createElement("button");
                no.className = "actionbtn small";
                no.textContent = "no";
                no.onclick = () => { workTargetsFor(c, hostRow, box); };
                list.appendChild(note);
                list.appendChild(yes);
                list.appendChild(no);
              })
              .catch((e) => {
                if (!list.isConnected) return;
                list.innerHTML = `<span class='bad'>${esc(e.message || e.status)}</span>`;
              });
          };
          list.appendChild(b);
        }
      }
      if (!any) list.innerHTML = "<span class='muted'>the game offers no work tile for this worker right now (its targets are the dimmed tiles on the map).</span>";
    })
    .catch((e) => {
      list.innerHTML = `<span class='bad'>${esc(e.message || e.status)}</span>`;
    });
}

  if (peopleEngineers.length) {
    box.insertAdjacentHTML("beforeend", `<div class='econ-sec'>engineers (build with these)</div>`);
    for (const en of peopleEngineers) {
      const d = document.createElement("div");
      d.className = "econ-list";
      const loc = en.location && (en.location.OnMap !== undefined ? en.location.OnMap : en.location.onMap);
      d.innerHTML = `<b>engineer #${en.unit}</b> — tile ${loc !== undefined ? loc : "?"}`;
      if (en.options && en.options.length) {
        for (const o of en.options) {
          const nm = BUILD_NAMES[o.choice] || o.choice;
          const b = document.createElement("button");
          b.className = "actionbtn small";
          b.textContent = `build ${nm} (${o.cost} cash)`;
          b.onclick = () => {
            sendCommand("engineer_construct", { unit: parseInt(String(en.unit), 10), choice: o.choice });
            b.textContent = `build ${nm} — ordered, completes over turns`;
            b.disabled = true;
          };
          d.appendChild(document.createElement("br"));
          d.appendChild(b);
        }
      } else {
        d.insertAdjacentHTML("beforeend", " <span class='muted'>no build option here right now</span>");
      }
      box.appendChild(d);
    }
  }
}

// P3 (R12): map-based selection for a worker. The full legal set (all
// kinds) is highlighted on the map; a tap on a highlighted site previews
// the exact cost/turns/action in the site box before any order is sent.
// The worker's card mirrors the state; closing the view restores the
// normal site panel.
async function workMapMode(c) {
  const box = $("peoplebox");
  const row = box ? Array.from(box.querySelectorAll(".work-row"))
    .find(r => r.textContent.indexOf("#" + c.unit) >= 0) : null;
  const host = row ? row.querySelector(".work-targets") : null;
  if (row) for (const o of row.querySelectorAll(".work-targets")) o.remove();
  const list = document.createElement("div");
  list.className = "work-targets";
  list.innerHTML = "<span class='muted'>asking the game for all legal work sites…</span>";
  if (row) row.appendChild(list);
  state.workMode = true;
  state.workUnit = c.unit;
  state.workTile = null;
  state.workLegal = null;
  try {
    const t = await api(`/v1/games/local/civilians/${encodeURIComponent(String(c.unit))}/targets?full=1`);
    if (state.workUnit !== c.unit) return; // closed while in flight
    if (t.error) throw new Error(t.error);
    const legal = new Set();
    for (const k in (t.targets || {})) for (const tile of t.targets[k]) legal.add(tile);
    if (!legal.size) {
      state.workMode = false; state.workLegal = null;
      if (list.isConnected) list.innerHTML = "<span class='muted'>the game offers no work site for this worker right now.</span>";
      return;
    }
    state.workLegal = legal;
    if (list.isConnected) list.innerHTML =
      `<span class='muted'>${legal.size} legal sites are gold-outlined on the map — tap one to preview it.</span>`;
    const nm = (typeof CIV_NAMES !== "undefined" && CIV_NAMES[c.type]) || c.type;
    $("sitebox").innerHTML =
      `<b>choosing work for ${nm} #${c.unit}</b><br>` +
      `<span class='muted'>gold outline = legal work site (${legal.size}); white = the site you are previewing. ` +
      `Tap a site to see its exact cost and duration before ordering.</span><br>` +
      `<button class='actionbtn small' onclick='workExitMapMode(${c.unit})'>close map view</button>`;
    revealSitebox();
    drawMap();
  } catch (e) {
    state.workMode = false; state.workLegal = null; state.workUnit = null;
    if (list.isConnected) list.innerHTML = `<span class='bad'>${esc(e.message || e.status)}</span>`;
    if ($("sitebox").innerHTML.indexOf("choosing work") === 0) $("sitebox").innerHTML = "<span class='muted'>map view closed.</span>";
  }
}

// P3 (R12): the preview for a tapped site (map mode). Nothing is sent
// until the explicit yes; the worker card mirrors the preview.
async function workPreviewSite(tile) {
  const unit = state.workUnit;
  const sb = $("sitebox");
  sb.innerHTML = "<span class='muted'>asking the game what this work costs…</span>";
  let pv;
  try {
    pv = await api(`/v1/games/local/civilians/${encodeURIComponent(String(unit))}/action/${tile}`);
  } catch (e) {
    if ($("sitebox") === sb) sb.innerHTML = `<span class='bad'>preview unavailable (${esc(e.message || e.status)})</span>`;
    return;
  }
  if ($("sitebox") !== sb) return; // a rebuild raced us
  const nm = (typeof CIV_NAMES !== "undefined" && (CIV_NAMES[(peopleCivilians || []).find((c) => c.unit === unit)?.type])) || "worker";
  const cost = pv.cost != null ? pv.cost : 0;
  const turns = pv.turns != null ? pv.turns : "?";
  sb.innerHTML = "";
  const head = document.createElement("b");
  head.textContent = `work preview: ${nm} #${unit} → tile ${tile}`;
  const note = document.createElement("div");
  note.className = "muted";
  note.textContent = `${pv.action} — cost ${cost} cash, ${turns} turn(s). ` +
    (pv.is_move ? "(this is a move)" : (pv.command ? "Confirm?" : "(the game does not accept that site for this worker)"));
  const yes = document.createElement("button");
  yes.className = "actionbtn small";
  yes.textContent = "yes, order it";
  yes.disabled = !pv.command;
  yes.onclick = () => {
    sb.innerHTML = "<span class='muted'>ordering…</span>";
    sendCommand(pv.command, { unit: parseInt(String(unit), 10), tile: tile })
      .then(() => { workExitMapMode(unit); fullRefresh(); })
      .catch((e) => {
        if ($("sitebox") === sb) sb.innerHTML = `<span class='bad'>refused: ${esc((e.j && e.j.detail) || e.message || e.status)}</span>`;
        $("status").textContent = "refused: " + ((e.j && e.j.detail) || e.message || e.status);
      });
  };
  const no = document.createElement("button");
  no.className = "actionbtn small";
  no.textContent = "no";
  no.onclick = () => {
    state.workTile = null;
    drawMap();
    if ($("sitebox") === sb) $("sitebox").innerHTML =
      `<b>choosing work for ${nm} #${unit}</b><br><span class='muted'>tap a gold-outlined site to preview it.</span><br>` +
      `<button class='actionbtn small' onclick='workExitMapMode(${unit})'>close map view</button>`;
  };
  const close = document.createElement("button");
  close.className = "actionbtn small";
  close.textContent = "close map view";
  close.onclick = () => workExitMapMode(unit);
  sb.appendChild(head);
  sb.appendChild(note);
  sb.appendChild(yes);
  sb.appendChild(no);
  sb.appendChild(close);
  // the worker's card mirrors the preview
  const box = $("peoplebox");
  const row = box ? Array.from(box.querySelectorAll(".work-row"))
    .find(r => r.textContent.indexOf("#" + unit) >= 0) : null;
  if (row) {
    for (const o of row.querySelectorAll(".work-targets")) o.remove();
    const m = document.createElement("div");
    m.className = "work-targets";
    m.innerHTML = `<span class='muted'>previewing tile ${tile} — ${cost} cash, ${turns} turn(s); confirm in the map panel</span>`;
    row.appendChild(m);
  }
}

// P3 (R12): exit the map work view (cancel/after an order): the
// highlights go away and the site box returns to the selected tile.
function workExitMapMode(unit) {
  if (state.workUnit !== unit) return;
  state.workMode = false;
  state.workLegal = null;
  state.workTile = null;
  state.workUnit = null;
  drawMap();
  const box = $("peoplebox");
  const row = box ? Array.from(box.querySelectorAll(".work-row"))
    .find(r => r.textContent.indexOf("#" + unit) >= 0) : null;
  if (row) for (const o of row.querySelectorAll(".work-targets")) o.remove();
  if (state.selection != null) selectTile(state.selection);
  else $("sitebox").innerHTML = "<span class='muted'>map view closed.</span>";
}
// ---- events ----------------------------------------------------------------------

const EVENT_LABELS = {
  close_newspaper: "read the newspaper",
  finish_player_orders: "ended the turn",
  answer_trade_offer: "answered a trade offer",
  prospect: "sent a prospector to work",
  develop_resource: "sent a worker to develop a resource",
  build_rail: "sent an engineer to lay a rail link",
  purchase_land: "purchased land",
  cancel_civilian_work: "cancelled a work order",
  purchase_technology: "purchased a technology",
  cancel_technology: "cancelled a technology purchase",
  answer_diplomacy_offer: "answered a diplomatic offer",
  answer_diplomacy_war_join: "answered a war-join request",
  close_turn_deal_book: "reviewed the deal book",
  acknowledge_technology_report: "reviewed the technology report",
  close_opening_cinematic: "continued the campaign",
  close_council_of_governors: "continued after the council",
  acknowledge_great_power_loss: "noted a great power's loss",
  close_post_combat_reports: "reviewed the battle reports",
  close_game_score: "reviewed the final results",
  close_high_scores: "reviewed the scores",
  auto_resolve_land_battle: "resolved a land battle (Auto)",
  auto_resolve_naval_battle: "resolved a naval battle (Auto)",
  name_pending_town: "named a new town",
  confirm_capital_site: "established the capital",
  skip_capital_selection: "skipped capital selection",
  set_city_order: "set a city order",
  engineer_construct: "ordered a construction",
  move_civilian: "moved a unit",
  new_game: "started a new game",
  load_checkpoint: "loaded a checkpoint",
  advance: "the turn advanced",
};

function renderEvents(ev) {
  const ol = $("events");
  // F11: the feed is a read-only log; an unchanged list must not re-render
  // (re-rendering it scrolled and flickered the panel every poll).
  if (panelUnchanged("events", ev)) return;
  ol.innerHTML = (ev.events || []).slice(-20).map((e) => {
    const label = EVENT_LABELS[e.action] || e.action;
    let text = label;
    if (e.action === "set_city_order" && e.body) {
      const q = e.body.quantity != null ? e.body.quantity : "";
      text = `order ${esc(e.body.order || "")} → ${q}`;
    }
    return `<li title='${e.request_id || ""}'>${text}</li>`;
  }).join("");
}

// ---- refresh --------------------------------------------------------------------

function esc(x) {
  return String(x ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;");
}

// The page must never sit at a wall of "…" or an empty floating legend,
// whatever the cause (no token, token refused, gateway down, machine
// restarted). Every state gets a sentence that names the problem and
// the way out (owner phone screenshot 2026-11-25 16:00: the old empty
// state read as "a broken game").
function setMapNotice(text, on) {
  const n = $("mapnotice");
  if (n) n.textContent = text;
  document.body.classList.toggle("mapnotice", !!on);
}
function setGuidanceBoxes(msg) {
  $("taskbox").innerHTML = `<span class='muted'>${msg}</span>`;
  $("savebox").innerHTML = `<span class='muted'>${msg}</span>`;
  if ($("setupbox")) $("setupbox").innerHTML = `<span class='muted'>${msg}</span>`;
}

async function fullRefresh() {
  if (refreshBusy) { refreshQueued = true; return; }
  refreshBusy = true;
  refreshGen++;
  try {
    setMapNotice("Loading the map…", !state.map);
    const obs = await api("/v1/games/local/observation");
    lastErrorKind = "ok";
    lastObsRevision = obs.revision;
    // F12: adopt the observed session identity on every successful read,
    // not only on the 3 s poll — otherwise the window between a command
    // answer and the next poll would issue commands without the identity
    // guard. P3: the last-good-read timestamp feeds the stale status line.
    lastSessionId = (obs.session_id != null) ? obs.session_id : null;
    state.lastGood = { rev: obs.revision, at: Date.now() };
    const turn = obs.turn.economic_turn;
    if (justStarted) {
      if (turn > 2) justStarted = false;
    } else if (lastSeenTurn !== null && lastSeenTurn > 3 && turn <= 2 && state.instance.sessions) {
      state.needsResume = true; // mid-game turn followed by a fresh boot: the machine restarted
    }
    lastSeenTurn = turn;
    state.turn = turn;
    state.phase = obs.turn.phase;
    state.human = obs.turn.human_nation;
    state.task = obs.player_task;
    state.pending = obs.pending_decision;
    checkStoredResume();
    persistGame();
    renderHeader(obs);
    renderTask();
    handleCapitalState(obs);
    await loadMapIfNeeded(obs.revision, obs);
    const ev = await api("/v1/games/local/events").catch(() => ({ events: [] }));
    renderEvents(ev);
    const civ = await api("/v1/games/local/civilians").catch(() => ({ civilians: [] }));
    state.civilians = civ.civilians || [];
    loadCityOrders();
    loadEconomy();
    loadPeople();
    loadTradePanel();
    loadDipPanel();
    loadTechPanel();
    loadArmyPanel();
    loadNavyPanel();
    loadTactical();
    loadEndReport(false);
    refreshSaveBox();
    refreshSetupBox();
    $("status").textContent = "ok · rev " + obs.revision;
  } catch (e) {
    if (e.status === 401 || !state.token) {
      $("status").textContent = "token required";
      lastErrorKind = "auth";
      renderAuthGate();
    } else {
      $("status").textContent = "connection problem";
      setMapNotice("Connection to the lab is interrupted.", true);
      if (!state.map || lastErrorKind === "auth") {
        setGuidanceBoxes(`The connection to the game is interrupted (${esc(e.message || e.status)}). The page retries by itself. If the lab machine restarted, the in-memory game is gone — load your latest save below or start a new game.`);
      }
      lastErrorKind = "conn";
    }
  } finally {
    refreshBusy = false;
    if (refreshQueued) {
      refreshQueued = false;
      fullRefresh();
    }
  }
}

// The pre-auth state must say what it is waiting for. Without a token the
// page is a bearer-gated shell; the panels used to sit at undecorated
// "…" placeholders, which reads as a dead page (owner's phone, 2026-11-25).
function renderAuthGate() {
  const hasToken = !!$("token").value.trim();
  const msg = hasToken
    ? "The token was refused — check the “bearer token” field at the top of the page, then tap away. The game loads automatically."
    : "Waiting for a token — paste the lab's bearer token into the “bearer token” field at the top of the page, then tap away. Everything below loads automatically.";
  $("taskbox").innerHTML = `<span class='muted'>${msg}</span>`;
  $("savebox").innerHTML = `<span class='muted'>${msg}</span>`;
  $("setupbox").innerHTML = `<span class='muted'>${msg}</span>`;
  $("mapoverlays").style.display = "none";
  setMapNotice("Map waiting for the bearer token — the field is at the top of the page", true);
}

function renderHeader(obs) {
  const t = obs.turn;
  $("meta").textContent = `${t.season}, ${t.year} · turn ${t.economic_turn} · ${t.human_nation_name || "—"}`;
  if (state.pending && state.pending !== null) {
    $("status").textContent = "decision pending · rev " + obs.revision;
  }
}

function handleCapitalState(obs) {
  if (state.pendingCapital && obs.turn.phase !== "CapitalSelection") {
    state.capital = state.pendingCapital;
    state.pendingCapital = null;
    state.site = null;
    state.selection = null;
    state.footprint = [];
    $("sitebox").innerHTML =
      `<b>your capital is established</b><br><span class='muted'>it starts with its own depot and port; transport and production build on that. The white cross marks it — use “go to capital” any time.</span>`;
    if (state.map) {
      const u = tileUnits(state.capital, 108);
      centerOn(u.x + 0.5, u.y + 0.5);
    }
    return;
  }
  if (obs.turn.phase !== "CapitalSelection" && state.capital == null) {
    // restored game: derive the capital from the map view
    if (state.map) {
      const t = state.map.tiles.find((t) => t.fortified && t.city && t.owner === state.human);
      if (t) {
        state.capital = t.i;
        $("sitebox").innerHTML =
          `<b>your capital: ${t.town ? esc(t.town.name) : "tile " + t.i}</b><br>` +
          `<button id="sitegoto" type="button">go to capital</button>`;
        const g = $("sitegoto");
        if (g) g.onclick = () => $("gotocapital").onclick();
      }
    }
  }
}

async function loadMapIfNeeded(revision, obs) {
  // P3 (R04 client half): the map cache is keyed on the PAIR
  // (session_id, revision) — the envelope carries both on every poll.
  // A same-revision replacement (every new game starts at revision 0)
  // changes the session id, so the key changes and the new world's map
  // is fetched; a plain turn in the same session reuses the cache as
  // before.
  const key = (obs && obs.session_id != null ? obs.session_id : "s") + ":" + revision;
  if (state.lastMapKey !== key) {
    try {
      state.map = await api("/v1/games/local/map");
      state.lastMapKey = key;

    // A persisted original-art preference restores itself once the map
    // (and with it the palette's nation data) exists.
    if (localStorage.getItem("imp-art") === "1" && !RETAIL.ready && !RETAIL.loading) { loadRetailArt().catch(() => {}); }
    // Watch mode (2026-11-28): refresh only the per-tile render payload
    // (the static atlas does not change between revisions) and keep the
    // old tiles on screen until the new ones are fully ready, so the map
    // never flashes back to the placeholder while a turn is running.
    if (RETAIL.on) {
      if (RM.loading) RM.pendingRefresh = true;
      else loadRetailMapArt(false);
    }
    if (OC.open) {
      OC.oc = null; // the ocean fleet picture belongs to the observed world
      loadOceanView();
    }
    } catch (e) {
      return; // transient fetch error: the loading notice stays up
    }
    drawMap();
    drawMinimap();
    renderLegend();
    if (state.phase === "CapitalSelection") {
      setSiteline("<span class='muted'>tap a tile: its terrain and the site report appear right here, no scrolling</span>");
    }
    // F11: fit the camera exactly twice in a page's life: the first map
    // arrival, and a game REPLACEMENT (new session identity — new game or
    // checkpoint load). A plain revision change (a turn played, by anyone)
    // must not drag the camera back to the home zoom: the old guard
    // (`mapFirstFit === false ? return : fit`) re-ran the fit on every
    // changed revision. The user's own pan/zoom (view + imp-view) is
    // never touched by a refresh.
    const sid = obs ? obs.session_id : null;
    if (!state.mapFirstFit || sid != null && state.lastFittedSessionId !== sid) {
      state.mapFirstFit = true;
      state.lastFittedSessionId = sid;
      // First map arrival: open on the player's own territory at a readable
      // zoom. The retail map is a local window you pan, never a world view,
      // and a phone screen cannot pick 4px tiles. "whole map" keeps the
      // overview on demand.
      view.t = 21;
      let hx = 54, hy = 30;
      if (state.capital != null) {
        const u = tileUnits(state.capital, 108);
        hx = u.x + 0.5; hy = u.y + 0.5;
      } else {
        const n = state.map.nations && state.map.nations.find((n) => n.id === state.human);
        if (n && n.label) { hx = n.label.x; hy = n.label.y; }
      }
      centerOn(hx, hy);
    }
  }
  if (state.map) {
    // data is in: the floating minimap/legend may appear, the waiting
    // notice goes away. They never show while the map is still empty.
    $("mapoverlays").style.display = "";
    setMapNotice("", false);
  }
}

// ---- boot ------------------------------------------------------------------------

// A ?token= deep link seeds the bearer token without a manual paste.
const _q = new URLSearchParams(location.search);
if (_q.get("token")) {
  state.token = _q.get("token");
  localStorage.setItem("imp-token", state.token);
}
if (state.token) $("token").value = state.token;
$("token").addEventListener("change", () => {
  state.token = $("token").value.trim();
  localStorage.setItem("imp-token", state.token);
  fullRefresh();
});
$("diagtoggle").addEventListener("change", (e) => {
  state.diagnostics = e.target.checked;
  document.body.classList.toggle("showdiag", e.target.checked);
  renderTask();
});

layoutPanels();
window.addEventListener("resize", () => layoutPanels());
initArtToggle();
initOceanView();
initGameBtn();

function initGameBtn() {
  const b = $("gamebtn");
  if (!b) return;
  b.addEventListener("click", () => {
    const el = $("setupwrap");
    if (!el) return;
    el.style.display = "";
    el.scrollIntoView({ behavior: "smooth", block: "start" });
  });
}
  initMapInput();
async function bootPage() {
  setMapNotice("Contacting the lab…", true);
  try {
    const h = await api("/v1/health");
    state.instance = { sessions: !!h.sessions_enabled, checkpoint_dir: h.checkpoint_dir };
    $("instance").textContent = state.instance.sessions ? "TEST" : "PRODUCTION";
    $("instance").title = "test instances allow new games and checkpoint loads; production preserves the owner's game";
  } catch (e) {
    $("status").textContent = "gateway unreachable";
    setMapNotice("Cannot reach the lab gateway.", true);
    setGuidanceBoxes("The gateway is not reachable. The page retries by itself; if the lab machine is off, it must be started first.");
  }
  await fullRefresh();
  setInterval(pollRevision, 3000);
}
bootPage();

// P5 keyboard access: the battlefield toolbar doubles as keyboard
// shortcuts (Enter ends the move, T cycles the target, D delegates,
// R retreats) when the tactical screen is visible.
document.addEventListener("keydown", (e) => {
  const wrap = $("tacticalwrap");
  if (!wrap || wrap.style.display === "none") return;
  if (e.target && /^(input|select|textarea)$/i.test(e.target.tagName)) return;
  const k = e.key.toLowerCase();
  if (k === "enter") { e.preventDefault(); tactCmd("tactical_end_move"); }
  else if (k === "t") tactCmd("tactical_cycle_target");
  else if (k === "d") tactCmd("tactical_delegate");
  else if (k === "r") tactCmd("tactical_retreat");
});

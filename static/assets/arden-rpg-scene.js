/* Arden RPG house scene — © 2026 Zachary Scott Nelson (O.G. Interwebs) / ANTE, MIT.
   16-bit room: idle = coffee at her table; working = walks to the desk,
   sits, types. Driven ONLY by real UI state: #arden-caricature[data-state]
   (idle/thinking/speaking/listening/awaiting/heartbeat, set by the existing
   setArdenState + turn-status poll) and 'arden-activity' CustomEvents
   dispatched from handleStreamEvent (thinking/tool_call/status/model/token/
   tool_result/approval_request/error). No invented activity: the monitor
   shows code only while a turn is really running, the tool bubble shows the
   real tool name, and she walks home when the turn really ends. */
(function () {
  'use strict';
  var host = document.getElementById('arden-caricature');
  if (!host) return;
  var canvas = document.getElementById('arden-rpg-canvas');
  if (!canvas) return;
  var ctx = canvas.getContext('2d');
  ctx.imageSmoothingEnabled = false;

  /* Grid: 80x60 "pixels", each 3 canvas px => 240x180. */
  var P = 3, W = 80, H = 60;
  function r(x, y, w, h, c) { ctx.fillStyle = c; ctx.fillRect(x * P, y * P, w * P, h * P); }
  function px(x, y, c) { r(x, y, 1, 1, c); }

  var C = {
    wall: '#2b3550', wall2: '#333f5e', trim: '#1c2338',
    floor: '#6b4a2f', floor2: '#7d5738', floorLine: '#54381f',
    rug: '#7a2e4a', rug2: '#93405f', rugTrim: '#d9a441',
    wood: '#8a5a33', woodD: '#6e4525', woodL: '#a06a3d',
    night: '#101a33', star: '#cfe6ff', moon: '#f4e9c8',
    skin: '#f2e3d5', skinS: '#ddc3ab',
    hair: '#dfe6f2', hairS: '#aebbd2', hairD: '#8296b5',
    dress: '#33549e', dressD: '#243d75', dressL: '#4a6fc0',
    gold: '#e8b64c', boot: '#2a2438',
    screen: '#0e2a1e', screenOff: '#16202e', code: '#7ee787',
    code2: '#79c0ff', code3: '#d2a8ff', amber: '#e3b341', red: '#f85149',
    white: '#f4f6fb', black: '#141824', coffee: '#4a2c17', mug: '#c94f6d',
    plant: '#3f9e57', plantD: '#2c7a40', pot: '#b0623a',
    book1: '#b84a4a', book2: '#4a7ab8', book3: '#4ab87a', book4: '#b8a04a',
    lamp: '#ffd98a', chair: '#5a3a63', chairD: '#46304e'
  };

  /* ---- real state ---- */
  var uiState = (host.getAttribute('data-state') || 'idle').toLowerCase();
  var lastTool = '', lastKind = '', lastEventAt = 0;
  var bubble = '', bubbleUntil = 0;

  function working() {
    return uiState === 'thinking' || uiState === 'heartbeat' ||
           uiState === 'speaking' || uiState === 'awaiting' ||
           uiState === 'approval' || uiState === 'listening';
  }

  /* ---- character position / pose state machine ---- */
  var HOME_X = 17, DESK_X = 58, FLOOR_Y = 44; /* feet row, sprite 14w x 24h */
  var x = HOME_X, mode = 'home'; /* home | walk-desk | desk | walk-home */
  var walkPhase = 0, frame = 0, lastT = 0;

  function syncMode() {
    if (working() && (mode === 'home' || mode === 'walk-home')) mode = 'walk-desk';
    if (!working() && (mode === 'desk' || mode === 'walk-desk')) mode = 'walk-home';
  }

  new MutationObserver(function () {
    uiState = (host.getAttribute('data-state') || 'idle').toLowerCase();
    syncMode();
  }).observe(host, { attributes: true, attributeFilter: ['data-state'] });

  window.addEventListener('arden-activity', function (e) {
    var d = (e && e.detail) || {};
    lastKind = d.kind || ''; lastEventAt = Date.now();
    if (d.kind === 'tool_call' && d.tool) {
      lastTool = String(d.tool);
      bubble = lastTool; bubbleUntil = Date.now() + 4000;
    } else if (d.kind === 'approval_request') {
      bubble = '!'; bubbleUntil = Date.now() + 6000;
    } else if (d.kind === 'error') {
      bubble = '!?'; bubbleUntil = Date.now() + 4000;
    }
    /* A streamed event means a turn is really running even if the badge
       poll has not flipped yet. */
    if (['thinking', 'tool_call', 'status', 'model', 'token'].indexOf(d.kind) !== -1 &&
        (mode === 'home' || mode === 'walk-home')) mode = 'walk-desk';
  });

  /* ================= room ================= */
  function room(t) {
    r(0, 0, W, 40, C.wall);
    for (var i = 0; i < W; i += 8) r(i, 0, 1, 40, C.wall2);       /* wallpaper stripes */
    r(0, 38, W, 2, C.trim);                                        /* skirting */
    r(0, 40, W, 20, C.floor);
    for (var y = 43; y < H; y += 4) r(0, y, W, 1, C.floorLine);    /* planks */
    for (var j = 0; j < 14; j++) r((j * 13 + ((j % 3) * 4)) % W, 40 + (j % 5) * 4, 6, 1, C.floor2);
    /* rug */
    r(24, 50, 34, 8, C.rug); r(24, 50, 34, 1, C.rugTrim); r(24, 57, 34, 1, C.rugTrim);
    r(27, 52, 28, 4, C.rug2);
    /* window with night sky (left) */
    r(3, 4, 18, 20, C.woodD); r(4, 5, 16, 18, C.night);
    px(6, 7, C.star); px(11, 6, C.star); px(17, 9, C.star); px(8, 13, C.star);
    px(15, 16, C.star); px(5, 18, C.star); px(18, 20, C.star);
    r(15, 6, 4, 4, C.moon); px(15, 6, C.night);                    /* crescent */
    r(11, 5, 1, 18, C.woodD); r(4, 13, 16, 1, C.woodD);
    r(2, 24, 20, 1, C.wood);                                       /* sill */
    r(5, 21, 3, 3, C.pot); r(4, 18, 5, 3, C.plant); px(6, 17, C.plant); /* sill plant */
    /* bookshelf (centre) */
    r(30, 8, 14, 26, C.woodD); r(31, 9, 12, 24, '#241a30');
    var books = [C.book1, C.book2, C.book3, C.book4, C.book2, C.book1];
    for (var s = 0; s < 3; s++) {
      var by = 11 + s * 8;
      for (var b = 0; b < 6; b++) r(32 + b * 2, by + (b % 2), 1, 5 - (b % 2), books[(b + s) % 6]);
      r(31, by + 5, 12, 1, C.wood);
    }
    /* framed picture */
    r(47, 6, 9, 8, C.gold); r(48, 7, 7, 6, '#274b73');
    px(50, 9, C.moon); r(48, 11, 7, 2, '#1d5c3a'); px(53, 10, C.white);
    /* wall clock — hands from the real local time */
    var now = new Date();
    r(68, 4, 7, 7, C.woodD); r(69, 5, 5, 5, C.white);
    var ma = (now.getMinutes() / 60) * Math.PI * 2 - Math.PI / 2;
    var ha = (((now.getHours() % 12) + now.getMinutes() / 60) / 12) * Math.PI * 2 - Math.PI / 2;
    px(71 + Math.round(Math.cos(ma) * 2), 7 + Math.round(Math.sin(ma) * 2), C.black);
    px(71 + Math.round(Math.cos(ha) * 1.4), 7 + Math.round(Math.sin(ha) * 1.4), C.black);
    px(71, 7, C.red);
    /* hanging lamp glow over table */
    r(24, 0, 1, 5, C.black); r(21, 5, 7, 2, C.gold); r(22, 7, 5, 1, C.lamp);
    if (Math.floor(t / 900) % 2 === 0) { px(21, 8, C.lamp); px(27, 8, C.lamp); }
  }

  function tableAndChair() {
    /* chair she sits on at home (behind sprite) */
    r(10, 33, 2, 13, C.chairD); r(10, 33, 9, 2, C.chair); r(11, 44, 8, 2, C.chair);
    r(11, 46, 1, 6, C.chairD); r(18, 46, 1, 6, C.chairD);
    /* round-ish table to her right with mug + plate */
    r(24, 40, 12, 2, C.woodL); r(24, 42, 12, 1, C.woodD);
    r(26, 43, 2, 9, C.woodD); r(32, 43, 2, 9, C.woodD);
    r(27, 37, 3, 3, C.mug); r(27, 37, 3, 1, C.coffee); px(30, 38, C.mug); /* mug */
    r(31, 39, 4, 1, C.white); px(32, 38, C.book4); px(33, 38, C.book1);  /* plate/snack */
  }

  function desk(t, active) {
    /* desk */
    r(58, 40, 20, 2, C.woodL); r(58, 42, 20, 1, C.woodD);
    r(59, 43, 2, 9, C.woodD); r(75, 43, 2, 9, C.woodD);
    r(70, 43, 7, 6, C.wood); px(73, 45, C.gold);                  /* drawer */
    /* monitor */
    r(63, 26, 14, 12, C.black);
    r(64, 27, 12, 10, active ? C.screen : C.screenOff);
    if (active) {
      var cols = [C.code, C.code2, C.code3, C.code, C.amber, C.code2];
      for (var i = 0; i < 6; i++) {
        var len = 3 + ((i * 5 + Math.floor(t / 350)) % 8);
        r(65, 28 + i, Math.min(len, 10), 1, cols[i]);
      }
      if (Math.floor(t / 400) % 2 === 0) px(65 + (Math.floor(t / 350) % 9), 34, C.white); /* cursor */
    } else {
      px(69, 31, '#2c3e55'); px(70, 31, '#2c3e55');               /* standby dot pair */
    }
    r(69, 38, 2, 2, C.black); r(66, 39, 8, 1, C.black);           /* stand */
    /* keyboard */
    r(56, 39, 13, 1, '#22293d');
    for (var k = 0; k < 6; k++) px(57 + k * 2, 39, '#3a4560');
    /* desk lamp */
    r(76, 34, 1, 6, C.black); r(74, 32, 4, 2, C.gold);
    if (active) { px(75, 35, C.lamp); px(74, 36, C.lamp); }
    /* mug on desk too */
    r(59, 37, 3, 3, C.book2); r(59, 37, 3, 1, C.coffee);
    /* office chair (behind sprite when seated) */
    r(53, 32, 2, 14, C.chairD); r(53, 32, 9, 2, C.chair);
    r(54, 44, 8, 2, C.chair); r(57, 46, 2, 5, C.black);
    r(54, 51, 9, 1, C.black); px(54, 52, C.black); px(62, 52, C.black);
    /* floor plant right */
    r(2, 48, 4, 5, C.pot); r(1, 43, 6, 5, C.plantD); r(2, 41, 4, 3, C.plant); px(4, 40, C.plant);
  }

  /* ================= Arden sprite =================
     Side profile 14x24, facing dir (+1 right / -1 left): at the desk she
     faces the monitor, at home she faces her table, walking she faces her
     direction of travel — never the viewer. pose: 'sit-coffee' | 'walk' |
     'sit-type' | 'sit-look' (approval/listening/speaking). */
  function arden(cx, feetY, pose, phase, t, dir) {
    var x0 = Math.round(cx) - 7, y0 = feetY - 24;
    /* No vertical bob/float in any pose (Zach: portrait must not move
       up/down). Walk reads from leg/arm swing only; y0 stays fixed. */
    /* u = column in facing direction (0 = behind her, 13 = in front) */
    function rr(u, y, w, h, c) { r(dir > 0 ? x0 + u : x0 + 14 - u - w, y, w, h, c); }
    function pp(u, y, c) { rr(u, y, 1, 1, c); }
    /* hair: bun + back mass + long back lock (behind her) */
    rr(2, y0, 3, 2, C.hairS); pp(1, y0 + 1, C.hairS);
    pp(2, y0 + 1, C.gold);                                        /* hair pin */
    rr(2, y0 + 1, 7, 7, C.hair);
    rr(2, y0 + 8, 3, 8, C.hairS);                                 /* back lock */
    /* face in profile, looking toward u+ (monitor / table) */
    rr(7, y0 + 3, 4, 5, C.skin);
    pp(11, y0 + 6, C.skin);                                       /* nose */
    rr(8, y0 + 8, 3, 1, C.skin);                                  /* jaw */
    rr(3, y0 + 2, 7, 2, C.hair); pp(9, y0 + 4, C.hair);           /* top + fringe */
    var blink = (Math.floor(t / 2600) % 4 === 3) && (t % 2600) < 160;
    pp(9, y0 + 5, blink ? C.skinS : '#33415e');                   /* one eye */
    pp(10, y0 + 7, '#c97b84');                                    /* mouth */
    pp(8, y0 + 6, '#e8b7a8');                                     /* cheek */
    /* torso / dress */
    rr(4, y0 + 8, 6, 7, C.dress);
    rr(4, y0 + 8, 6, 1, C.dressL);
    rr(4, y0 + 9, 1, 5, C.dressD);                                /* back shading */
    pp(9, y0 + 9, C.gold);                                        /* brooch */
    rr(4, y0 + 14, 6, 1, C.gold);                                 /* belt */
    var sitting = pose !== 'walk';
    if (sitting) {
      /* lap/thighs extend forward toward desk/table, shins drop, toes fwd */
      rr(8, y0 + 19, 2, 4, C.skinS); rr(8, y0 + 23, 4, 1, C.boot);   /* far leg */
      rr(3, y0 + 15, 10, 3, C.dressD);                               /* skirt over lap */
      rr(11, y0 + 15, 2, 3, C.dress);                                /* skirt front */
      rr(10, y0 + 19, 2, 4, C.skin); rr(10, y0 + 23, 4, 1, C.boot);  /* near leg */
    } else {
      rr(3, y0 + 15, 8, 3, C.dressD);                                /* skirt */
      var swing = phase % 2 === 0 ? 1 : -1;
      rr(4 - swing, y0 + 18, 2, 5, C.skinS);
      rr(3 - swing, y0 + 23, 4, 1, C.boot);
      rr(7 + swing, y0 + 18, 2, 5, C.skin);
      rr(7 + swing, y0 + 23, 4, 1, C.boot);
    }
    /* arms by pose — reaching forward when typing / holding coffee */
    if (pose === 'walk') {
      var sw = phase % 2 === 0 ? 1 : -1;
      rr(4 + sw, y0 + 9, 2, 5, C.dressD); pp(4 + sw, y0 + 14, C.skinS);
      rr(6 - sw, y0 + 9, 2, 6, C.dressD); pp(6 - sw, y0 + 15, C.skin);
    } else if (pose === 'sit-type') {
      var tap = phase % 2 === 0 ? 0 : 1;
      rr(5, y0 + 9, 2, 4, C.dressD); rr(6, y0 + 12 + (1 - tap), 6, 1, C.skinS);
      rr(7, y0 + 9, 2, 4, C.dressD); rr(8, y0 + 11 + tap, 6, 1, C.skin);
    } else if (pose === 'sit-coffee') {
      rr(4, y0 + 9, 2, 6, C.dressD); pp(4, y0 + 15, C.skinS);     /* far arm rests */
      var sip = (t % 5200) > 3600;                                /* sip ~1.6s every 5.2s */
      if (sip) {
        rr(7, y0 + 9, 2, 3, C.dressD); rr(8, y0 + 8, 3, 2, C.skin);
        rr(10, y0 + 6, 2, 2, C.mug); rr(10, y0 + 6, 2, 1, C.coffee);
      } else {
        rr(7, y0 + 9, 2, 4, C.dressD); rr(8, y0 + 12, 4, 1, C.skin);
        rr(11, y0 + 10, 3, 3, C.mug); rr(11, y0 + 10, 3, 1, C.coffee);
        var st = Math.floor(t / 450) % 3;                         /* steam curls */
        pp(12 + (st === 1 ? 1 : 0), y0 + 8, '#b9c6dd');
        pp(12 + (st === 2 ? 1 : 0), y0 + 6, '#8fa3c4');
      }
    } else { /* sit-look: hands in lap, still facing the monitor */
      rr(4, y0 + 9, 2, 5, C.dressD); pp(5, y0 + 14, C.skinS);
      rr(6, y0 + 9, 2, 5, C.dressD); rr(7, y0 + 14, 4, 1, C.skin);
    }
  }

  function bubbleDraw(cx, topY, text, t) {
    if (!text) return;
    var label = text.length > 16 ? text.slice(0, 15) + '…' : text;
    ctx.font = 'bold 8px ui-monospace, monospace';
    var w = Math.max(14, ctx.measureText(label).width + 8);
    var bx = Math.min(Math.max(cx * P - w / 2, 2), W * P - w - 2);
    var by = Math.max(2, topY * P - 16);
    ctx.fillStyle = '#f4f6fb'; ctx.fillRect(bx, by, w, 13);
    ctx.fillStyle = '#141824'; ctx.fillRect(bx, by + 13, 4, 3);
    ctx.fillText(label, bx + 4, by + 10);
  }

  function draw(t) {
    frame++;
    /* movement: time-based so 120Hz displays don't walk 2x fast;
       dt clamped so a hidden-tab gap doesn't teleport her. */
    var dt = lastT ? Math.min(t - lastT, 100) : 16.7; lastT = t;
    var speed = 0.033 * dt; /* grid px ~ 33px/s at any refresh rate */
    if (mode === 'walk-desk') {
      x += speed; walkPhase = Math.floor(t / 160);
      if (x >= DESK_X) { x = DESK_X; mode = 'desk'; }
    } else if (mode === 'walk-home') {
      x -= speed; walkPhase = Math.floor(t / 160);
      if (x <= HOME_X) { x = HOME_X; mode = 'home'; }
    }
    var active = working() || mode === 'desk';
    room(t);
    desk(t, active && mode !== 'home');
    tableAndChair();
    var pose, feetY = 52;
    if (mode === 'home') pose = 'sit-coffee';
    else if (mode === 'desk') {
      if (uiState === 'awaiting' || uiState === 'approval' || uiState === 'listening') pose = 'sit-look';
      else pose = 'sit-type';
    } else { pose = 'walk'; } /* same feetY as sitting: no drop */
    arden(x, feetY, pose, pose === 'sit-type' ? Math.floor(t / 140) : walkPhase, t, mode === 'walk-home' ? -1 : 1);
    /* state glyphs, all from real state */
    var glyph = '';
    if (mode !== 'home' && Date.now() < bubbleUntil) glyph = bubble;
    else if (uiState === 'awaiting' || uiState === 'approval') glyph = '!';
    else if (uiState === 'listening') glyph = '♪';
    else if (uiState === 'speaking') glyph = '…';
    else if (mode === 'desk' && lastKind === 'tool_call' && Date.now() - lastEventAt < 5000) glyph = lastTool;
    if (glyph) bubbleDraw(x, feetY - 26, glyph, t);
    requestAnimationFrame(draw);
  }
  syncMode();
  if (working()) x = DESK_X, mode = 'desk'; /* page loaded mid-turn: already at desk */
  requestAnimationFrame(draw);

  /* Test/debug handle (read-only state, no fake controls). */
  window.__ardenRpg = function () {
    return { mode: mode, x: Math.round(x), uiState: uiState, lastTool: lastTool, lastKind: lastKind };
  };
})();

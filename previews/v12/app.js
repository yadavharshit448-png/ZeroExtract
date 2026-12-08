/* ZeroExtract V12 — Antigravity Studio Animations, Radial Particles, Typewriter, 3D Vault, Flat-Space Monitor & Cinetic Plushy */
(function () {
  'use strict';

  var rmQuery = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)');
  var reduced = !!(rmQuery && rmQuery.matches);

  var mouseX = window.innerWidth * 0.5;
  var mouseY = window.innerHeight * 0.4;
  window.addEventListener('pointermove', function (e) {
    mouseX = e.clientX;
    mouseY = e.clientY;
  }, { passive: true });

  /* 1. Header Scroll Progress, Auto-Hide & Announcement Dismiss */
  var header = document.getElementById('site-header');
  var progressBar = document.getElementById('nav-progress');
  var announceStrip = document.getElementById('announce-strip');
  var dismissAnnounce = document.getElementById('dismiss-announce');
  var mobileBtn = document.getElementById('mobile-menu-toggle');
  var mobileSheet = document.getElementById('mobile-sheet');
  var lastScrollY = window.scrollY;

  if (dismissAnnounce && announceStrip) {
    dismissAnnounce.addEventListener('click', function () {
      announceStrip.hidden = true;
    });
  }
  if (mobileBtn && mobileSheet) {
    mobileBtn.addEventListener('click', function () {
      var open = mobileBtn.getAttribute('aria-expanded') === 'true';
      mobileBtn.setAttribute('aria-expanded', String(!open));
      mobileSheet.hidden = open;
    });
    mobileSheet.querySelectorAll('a').forEach(function (a) {
      a.addEventListener('click', function () {
        mobileSheet.hidden = true;
        mobileBtn.setAttribute('aria-expanded', 'false');
      });
    });
  }

  window.addEventListener('scroll', function () {
    var y = window.scrollY;
    var max = document.documentElement.scrollHeight - window.innerHeight;
    if (progressBar) {
      progressBar.style.width = (max > 0 ? Math.min(100, (y / max) * 100) : 0).toFixed(1) + '%';
    }
    if (header) {
      if (y > 140 && y > lastScrollY + 4) header.classList.add('is-hidden');
      else if (y < lastScrollY - 4 || y < 80) header.classList.remove('is-hidden');
    }
    lastScrollY = y;
  }, { passive: true });

  /* 2. Antigravity Character Typewriter + Blinking Iridescent Cursor */
  function runTypewriter(el, textStr, speedMs, onDone) {
    if (!el) return;
    if (reduced) {
      el.innerHTML = textStr.split('|').join('<br>');
      if (onDone) onDone();
      return;
    }
    el.innerHTML = '';
    var lines = textStr.split('|');
    var cursor = document.createElement('span');
    cursor.className = 'typed-cursor';
    cursor.setAttribute('aria-hidden', 'true');
    el.appendChild(cursor);

    var queue = [];
    lines.forEach(function (line, li) {
      for (var ci = 0; ci < line.length; ci++) queue.push({ ch: line[ci] });
      if (li < lines.length - 1) queue.push({ br: true });
    });

    var idx = 0;
    function tickChar() {
      if (idx >= queue.length) {
        setTimeout(function () { cursor.classList.add('is-done'); }, 900);
        if (onDone) onDone();
        return;
      }
      var item = queue[idx++];
      if (item.br) {
        el.insertBefore(document.createElement('br'), cursor);
      } else {
        var sp = document.createElement('span');
        sp.className = 'typed-char';
        sp.textContent = item.ch === ' ' ? '\u00A0' : item.ch;
        el.insertBefore(sp, cursor);
      }
      setTimeout(tickChar, item.ch === ' ' ? speedMs * 0.7 : speedMs);
    }
    tickChar();
  }

  var heroTyped = document.getElementById('hero-typed');
  var heroCtas = document.getElementById('hero-ctas');
  var replayBrand = document.getElementById('replay-brand-btn');
  function playHeroIntro() {
    if (!heroTyped) return;
    if (heroCtas) heroCtas.classList.remove('is-ready');
    var raw = heroTyped.getAttribute('data-typed-text') || 'Unpack 100 GB cleanly|with zero extra space.';
    runTypewriter(heroTyped, raw, 24, function () {
      if (heroCtas) heroCtas.classList.add('is-ready');
    });
  }
  playHeroIntro();
  if (replayBrand) {
    replayBrand.addEventListener('click', function () {
      setTimeout(playHeroIntro, 180);
    });
  }

  // Scroll reveals & scroll-typed headings
  var revealTargets = document.querySelectorAll('.reveal-item, [data-scroll-typed]');
  if ('IntersectionObserver' in window && !reduced) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        var el = entry.target;
        el.classList.add('is-visible');
        var typedStr = el.getAttribute('data-scroll-typed');
        if (typedStr && !el.dataset.typedDone) {
          el.dataset.typedDone = '1';
          runTypewriter(el, typedStr, 18);
        }
        io.unobserve(el);
      });
    }, { threshold: 0.03, rootMargin: '0px 0px -30px 0px' });
    revealTargets.forEach(function (el) { io.observe(el); });
  } else {
    revealTargets.forEach(function (el) { el.classList.add('is-visible'); });
  }

  /* 3. Radial Morphing Particles (Hero Multi-Hue & Download Cobalt Burst) */
  function initRadialField(canvasId, paletteFn, bgClear) {
    var canvas = document.getElementById(canvasId);
    if (!canvas) return;
    var ctx = canvas.getContext('2d');
    var particles = [];
    var COUNT = 175;
    for (var i = 0; i < COUNT; i++) {
      var ang = Math.random() * Math.PI * 2;
      particles.push({
        angle: ang,
        dist: 0.12 + Math.random() * 0.9,
        speed: 0.00055 + Math.random() * 0.00085,
        len: 4 + Math.random() * 7,
        size: 1.5 + Math.random() * 1.4,
        wobble: Math.random() * Math.PI * 2
      });
    }

    function resize() {
      var dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.max(1, canvas.clientWidth * dpr);
      canvas.height = Math.max(1, canvas.clientHeight * dpr);
    }
    window.addEventListener('resize', resize);
    resize();

    var t = 0;
    function frame() {
      var w = canvas.width, h = canvas.height;
      ctx.clearRect(0, 0, w, h);
      if (bgClear) {
        ctx.fillStyle = bgClear;
        ctx.fillRect(0, 0, w, h);
      }
      if (!reduced) t += 0.016;

      var cx = w * 0.5 + (mouseX / Math.max(1, window.innerWidth) - 0.5) * 34;
      var cy = h * 0.48 + (mouseY / Math.max(1, window.innerHeight) - 0.5) * 24;
      var maxR = Math.hypot(w, h) * 0.56;

      for (var i = 0; i < particles.length; i++) {
        var p = particles[i];
        if (!reduced) {
          p.dist += p.speed;
          if (p.dist > 1.04) p.dist = 0.08 + Math.random() * 0.08;
        }
        var a = p.angle + Math.sin(t * 0.6 + p.wobble) * 0.04;
        var r = p.dist * maxR;
        var x = cx + Math.cos(a) * r;
        var y = cy + Math.sin(a) * r;
        var alpha = Math.sin(Math.min(1, p.dist) * Math.PI) * 0.85;

        ctx.save();
        ctx.translate(x, y);
        ctx.rotate(a);
        ctx.fillStyle = paletteFn(a, alpha);
        ctx.beginPath();
        ctx.roundRect(-p.len, -p.size * 0.5, p.len * (0.7 + p.dist * 0.8), p.size, 2);
        ctx.fill();
        ctx.restore();
      }
      requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }

  initRadialField('hero-particles', function (a, alpha) {
    // Blue on right (-PI/2 .. PI/2), purple/rose lower-left, amber/coral upper-left
    var cos = Math.cos(a), sin = Math.sin(a);
    if (cos > 0.1) return 'rgba(50, 121, 249,' + (alpha * 0.65).toFixed(2) + ')';
    if (sin > 0) return 'rgba(139, 92, 246,' + (alpha * 0.55).toFixed(2) + ')';
    return 'rgba(249, 115, 22,' + (alpha * 0.52).toFixed(2) + ')';
  }, null);

  initRadialField('dl-blue-particles', function (a, alpha) {
    return (Math.cos(a) > 0)
      ? 'rgba(96, 165, 250,' + (alpha * 0.78).toFixed(2) + ')'
      : 'rgba(50, 121, 249,' + (alpha * 0.55).toFixed(2) + ')';
  }, null);

  /* Dual Split Stipple Dot Matrices */
  function initDotMatrix(canvasId, dotRgba) {
    var canvas = document.getElementById(canvasId);
    if (!canvas) return;
    var ctx = canvas.getContext('2d');
    function resize() {
      var dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.max(1, canvas.clientWidth * dpr);
      canvas.height = Math.max(1, canvas.clientHeight * dpr);
    }
    window.addEventListener('resize', resize);
    resize();
    var phase = 0;
    function drawDots() {
      var w = canvas.width, h = canvas.height;
      ctx.clearRect(0, 0, w, h);
      if (!reduced) phase += 0.02;
      var step = 34;
      for (var y = 18; y < h; y += step) {
        for (var x = 18; x < w; x += step) {
          var wave = Math.sin((x + y) * 0.015 + phase) * 0.5 + 0.5;
          ctx.fillStyle = dotRgba;
          ctx.globalAlpha = 0.14 + wave * 0.28;
          ctx.beginPath();
          ctx.arc(x, y, 1.4 + wave * 0.7, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      ctx.globalAlpha = 1;
      requestAnimationFrame(drawDots);
    }
    requestAnimationFrame(drawDots);
  }
  initDotMatrix('dots-left', '#121317');
  initDotMatrix('dots-right', '#E11D48');

  /* 4. Sine Wave Icon Bouncers + Subtle 3D Card Tilt */
  (function initIconWave() {
    var pills = document.querySelectorAll('#icon-wave .wave-pill');
    if (!pills.length || reduced) return;
    var t = 0;
    function stepWave() {
      t += 0.028;
      pills.forEach(function (el, idx) {
        var yOff = Math.sin(t + idx * 0.62) * 16;
        el.style.transform = 'translateY(' + yOff.toFixed(1) + 'px)';
      });
      requestAnimationFrame(stepWave);
    }
    requestAnimationFrame(stepWave);
  })();

  if (!reduced) {
    document.querySelectorAll('.tilt-surface').forEach(function (card) {
      card.addEventListener('pointermove', function (e) {
        if (e.pointerType === 'touch') return;
        var r = card.getBoundingClientRect();
        var nx = (e.clientX - r.left) / Math.max(1, r.width) - 0.5;
        var ny = (e.clientY - r.top) / Math.max(1, r.height) - 0.5;
        card.style.setProperty('--ry', (nx * 3.0).toFixed(2) + 'deg');
        card.style.setProperty('--rx', (-ny * 2.5).toFixed(2) + 'deg');
      });
      card.addEventListener('pointerleave', function () {
        card.style.setProperty('--rx', '0deg');
        card.style.setProperty('--ry', '0deg');
      });
    });
  }

  /* 5. Auto-Playing Muted Demo Video + Unmute SFX + Theater Modal */
  var vid = document.getElementById('v12-demo-video');
  var modalVid = document.getElementById('v12-modal-video');
  var soundFab = document.getElementById('v12-sound-fab');
  var soundSvg = document.getElementById('v12-sound-svg');
  var soundLabel = document.getElementById('v12-sound-label');
  var playBtn = document.getElementById('v12-play-btn');
  var muteBtn = document.getElementById('v12-mute-btn');
  var theaterBtn = document.getElementById('v12-theater-btn');
  var dialog = document.getElementById('v12-cinema-dialog');
  var modalSoundBtn = document.getElementById('v12-modal-sound');
  var modalCloseBtn = document.getElementById('v12-modal-close');

  function syncAudioState(isMuted) {
    if (soundSvg) {
      soundSvg.innerHTML = isMuted
        ? '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><line x1="23" y1="9" x2="17" y2="15"/><line x1="17" y1="9" x2="23" y2="15"/>'
        : '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/>';
    }
    if (soundFab) {
      soundFab.classList.toggle('is-unmuted', !isMuted);
      soundFab.setAttribute('aria-label', isMuted ? 'Unmute demo sound effects' : 'Mute demo sound effects');
    }
    if (soundLabel) soundLabel.textContent = isMuted ? 'Muted \u00b7 Tap for SFX' : 'SFX On \u00b7 Tap to Mute';
    if (muteBtn) {
      muteBtn.textContent = isMuted ? 'Unmute SFX' : 'Mute SFX';
      muteBtn.classList.toggle('is-unmuted', !isMuted);
    }
    if (modalSoundBtn) modalSoundBtn.textContent = isMuted ? 'Unmute SFX' : 'Mute SFX';
  }
  function setMuted(next) {
    if (vid) vid.muted = next;
    if (modalVid) modalVid.muted = next;
    syncAudioState(next);
  }
  if (vid) {
    vid.muted = true;
    syncAudioState(true);
    if (reduced) {
      vid.removeAttribute('autoplay');
      vid.pause();
      if (playBtn) playBtn.textContent = 'Play';
    } else {
      vid.play().catch(function () {});
    }
    vid.addEventListener('play', function () { if (playBtn) playBtn.textContent = 'Pause'; });
    vid.addEventListener('pause', function () { if (playBtn) playBtn.textContent = 'Play'; });
    vid.addEventListener('volumechange', function () { syncAudioState(vid.muted || vid.volume === 0); });
  }
  if (soundFab) soundFab.addEventListener('click', function () { setMuted(!(vid ? vid.muted : true)); if (vid && vid.paused) vid.play().catch(function () {}); });
  if (muteBtn) muteBtn.addEventListener('click', function () { setMuted(!(vid ? vid.muted : true)); if (vid && vid.paused) vid.play().catch(function () {}); });
  if (playBtn && vid) playBtn.addEventListener('click', function () { if (vid.paused) vid.play().catch(function () {}); else vid.pause(); });
  if (modalSoundBtn && modalVid) modalSoundBtn.addEventListener('click', function () { setMuted(!modalVid.muted); });
  if (dialog && theaterBtn && modalCloseBtn && modalVid) {
    theaterBtn.addEventListener('click', function () {
      var cm = vid ? vid.muted : true;
      modalVid.muted = cm;
      syncAudioState(cm);
      if (vid) vid.pause();
      if (typeof dialog.showModal === 'function') dialog.showModal(); else dialog.setAttribute('open', '');
      modalVid.currentTime = vid ? vid.currentTime : 0;
      modalVid.play().catch(function () {});
    });
    function closeTheater() {
      modalVid.pause();
      if (typeof dialog.close === 'function') dialog.close(); else dialog.removeAttribute('open');
      if (vid && !reduced) vid.play().catch(function () {});
    }
    modalCloseBtn.addEventListener('click', closeTheater);
    dialog.addEventListener('click', function (e) { if (e.target === dialog) closeTheater(); });
    dialog.addEventListener('close', function () { modalVid.pause(); if (vid && !reduced) vid.play().catch(function () {}); });
  }

  /* 6. Live Animated Space Monitor + Desktop UI Card Progress */
  var sMode = 'zeroextract', sArch = 100, sFree = 12, sName = 'Game_Backup_100GB.zip';
  var sPlay = !reduced, sProg = reduced ? 0.54 : 0, sLast = 0;

  var btnSZero = document.getElementById('v12-sim-zero');
  var btnSStd = document.getElementById('v12-sim-std');
  var btnSPause = document.getElementById('v12-sim-pause');
  var btnSReplay = document.getElementById('v12-sim-replay');
  var fnameEl = document.getElementById('v12-sim-fname');
  var statEl = document.getElementById('v12-sim-status');
  var extEl = document.getElementById('v12-seg-ext');
  var archEl = document.getElementById('v12-seg-arch');
  var errEl = document.getElementById('v12-bar-err');
  var lineEl = document.getElementById('v12-flat-line');
  var areaEl = document.getElementById('v12-flat-area');
  var dotEl = document.getElementById('v12-flat-dot');
  var readEl = document.getElementById('v12-chart-readout');
  var vExt = document.getElementById('v12-val-ext');
  var vArch = document.getElementById('v12-val-arch');
  var vFree = document.getElementById('v12-val-free');
  var featureBar = document.getElementById('feature-ui-bar');
  var featurePct = document.getElementById('feature-ui-pct');

  function renderMonitor() {
    var total = sArch + sFree;
    var p = Math.min(1, Math.max(0, sProg));
    if (fnameEl) fnameEl.textContent = sName;
    if (featureBar) featureBar.style.width = Math.round(p * 100) + '%';
    if (featurePct) featurePct.textContent = Math.round(p * 100) + '% unpacked';

    if (sMode === 'zeroextract') {
      errEl.hidden = true;
      var extG = sArch * p, archG = sArch * (1 - p);
      extEl.style.width = ((extG / total) * 100).toFixed(2) + '%';
      archEl.style.width = ((archG / total) * 100).toFixed(2) + '%';
      vExt.textContent = Math.round(extG) + ' GB';
      vArch.textContent = Math.round(archG) + ' GB';
      vFree.textContent = sFree + ' GB';
      statEl.textContent = (p >= 0.99 ? 'Complete \u00b7 ' : 'Unpacking ' + Math.round(p * 100) + '% \u00b7 ') + sFree + '.0 GB flat';
      statEl.className = 'sim-live-tag';

      var cx = Math.max(4, p * 556);
      lineEl.setAttribute('d', 'M0,22 L' + cx.toFixed(1) + ',22');
      lineEl.setAttribute('stroke', '#10B981');
      areaEl.setAttribute('d', 'M0,22 L' + cx.toFixed(1) + ',22 L' + cx.toFixed(1) + ',62 L0,62 Z');
      areaEl.setAttribute('fill', 'rgba(16,185,129,0.2)');
      dotEl.setAttribute('cx', cx.toFixed(1));
      dotEl.setAttribute('cy', '22');
      dotEl.setAttribute('fill', '#10B981');
      readEl.textContent = 'Locked flat at ' + sFree + '.0 GB';
    } else {
      var crashR = sFree / sArch;
      var hit = p >= crashR;
      var curR = Math.min(p, crashR);
      var curE = Math.round(sArch * curR);
      var curF = Math.max(0, sFree - curE);
      if (hit) {
        errEl.hidden = false;
        errEl.textContent = 'Not enough disk space — Standard extractor needs ' + (sArch - sFree) + ' GB more';
        vExt.textContent = sFree + ' GB (Stopped)';
        vArch.textContent = sArch + ' GB';
        vFree.textContent = '0 GB';
        statEl.textContent = 'Fails at ' + Math.round(crashR * 100) + '% \u00b7 Out of space';
      } else {
        errEl.hidden = true;
        extEl.style.width = ((curE / total) * 100).toFixed(2) + '%';
        archEl.style.width = ((sArch / total) * 100).toFixed(2) + '%';
        vExt.textContent = curE + ' GB';
        vArch.textContent = sArch + ' GB';
        vFree.textContent = curF + ' GB';
        statEl.textContent = 'Eating free space \u00b7 ' + curF + ' GB left';
      }
      statEl.className = 'sim-live-tag is-fail';
      var wx = Math.max(12, crashR * 556);
      var kx = Math.min(wx, Math.max(4, p * 556));
      var ky = 22 + (1 - curF / Math.max(1, sFree)) * 36;
      lineEl.setAttribute('d', 'M0,22 L' + kx.toFixed(1) + ',' + ky.toFixed(1));
      lineEl.setAttribute('stroke', '#DC2626');
      areaEl.setAttribute('d', 'M0,22 L' + kx.toFixed(1) + ',' + ky.toFixed(1) + ' L' + kx.toFixed(1) + ',62 L0,62 Z');
      areaEl.setAttribute('fill', 'rgba(220,38,38,0.18)');
      dotEl.setAttribute('cx', kx.toFixed(1));
      dotEl.setAttribute('cy', ky.toFixed(1));
      dotEl.setAttribute('fill', '#DC2626');
      readEl.textContent = hit ? 'Hit 0.0 GB \u00b7 Stopped' : curF.toFixed(1) + ' GB left';
    }
  }
  function stepMonitor(ts) {
    if (!sLast) sLast = ts;
    var dt = Math.min(0.05, (ts - sLast) / 1000);
    sLast = ts;
    if (sPlay && !reduced) {
      var maxP = sMode === 'zeroextract' ? 1.24 : (sFree / sArch + 0.36);
      sProg += dt * 0.2;
      if (sProg > maxP) sProg = 0;
      renderMonitor();
    }
    requestAnimationFrame(stepMonitor);
  }
  renderMonitor();
  requestAnimationFrame(stepMonitor);

  if (btnSZero && btnSStd) {
    btnSZero.addEventListener('click', function () {
      sMode = 'zeroextract';
      btnSZero.className = 'pill-btn pill-dark';
      btnSStd.className = 'pill-btn pill-secondary';
      sProg = reduced ? 0.54 : 0;
      renderMonitor();
    });
    btnSStd.addEventListener('click', function () {
      sMode = 'standard';
      btnSStd.className = 'pill-btn pill-dark';
      btnSZero.className = 'pill-btn pill-secondary';
      sProg = reduced ? 0.54 : 0;
      renderMonitor();
    });
  }
  if (btnSPause) {
    btnSPause.textContent = sPlay ? 'Pause' : 'Play';
    btnSPause.addEventListener('click', function () { sPlay = !sPlay; btnSPause.textContent = sPlay ? 'Pause' : 'Play'; });
  }
  if (btnSReplay) btnSReplay.addEventListener('click', function () { sProg = 0; sPlay = true; if (btnSPause) btnSPause.textContent = 'Pause'; renderMonitor(); });
  document.querySelectorAll('[data-arch]').forEach(function (b) {
    b.addEventListener('click', function () {
      sArch = Number(b.getAttribute('data-arch'));
      sFree = Number(b.getAttribute('data-free'));
      sName = b.getAttribute('data-name');
      document.querySelectorAll('[data-arch]').forEach(function (x) { x.classList.toggle('is-active', x === b); });
      sProg = reduced ? 0.54 : 0;
      renderMonitor();
    });
  });

  /* 7. Interactive 3D SSD Vault (Three.js r128 + Canvas Fallback) */
  (function init3DVault() {
    var box = document.getElementById('v12-three-box');
    var canvas = document.getElementById('v12-three-canvas');
    var bZero = document.getElementById('v12-3d-zero');
    var bStd = document.getElementById('v12-3d-std');
    var bPause = document.getElementById('v12-3d-pause');
    var note = document.getElementById('v12-3d-note');
    if (!box || !canvas) return;

    var m3d = 'zero', play3d = !reduced, yaw = 0.58, pitch = 0.42, drag = false, lx = 0, ly = 0;
    function sync3dUi() {
      if (bZero && bStd) {
        bZero.className = m3d === 'zero' ? 'pill-btn pill-dark' : 'pill-btn pill-secondary';
        bStd.className = m3d === 'std' ? 'pill-btn pill-dark' : 'pill-btn pill-secondary';
      }
      if (note) {
        note.textContent = m3d === 'zero'
          ? 'Everything stays cleanly inside your drive footprint.'
          : 'Normal extractors pile extra copies outside your SSD headroom.';
        note.classList.toggle('is-fail', m3d !== 'zero');
      }
      if (bPause) bPause.textContent = play3d ? 'Pause 3D' : 'Play 3D';
    }
    sync3dUi();
    if (bZero) bZero.addEventListener('click', function () { m3d = 'zero'; sync3dUi(); });
    if (bStd) bStd.addEventListener('click', function () { m3d = 'std'; sync3dUi(); });
    if (bPause) bPause.addEventListener('click', function () { play3d = !play3d; sync3dUi(); });

    box.addEventListener('pointerdown', function (e) { drag = true; lx = e.clientX; ly = e.clientY; box.setPointerCapture(e.pointerId); });
    box.addEventListener('pointermove', function (e) {
      if (!drag) return;
      yaw += (e.clientX - lx) * 0.008;
      pitch = Math.max(-0.5, Math.min(1.0, pitch + (e.clientY - ly) * 0.007));
      lx = e.clientX; ly = e.clientY;
    });
    box.addEventListener('pointerup', function () { drag = false; });
    box.addEventListener('pointercancel', function () { drag = false; });

    var renderer = null;
    if (typeof window.THREE !== 'undefined') {
      try {
        renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true });
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      } catch (_) { renderer = null; }
    }
    if (renderer) {
      var scene = new THREE.Scene();
      var camera = new THREE.PerspectiveCamera(42, box.clientWidth / Math.max(1, box.clientHeight), 0.1, 100);
      camera.position.set(0, 0.2, 6.2);
      scene.add(new THREE.AmbientLight(0xffffff, 0.8));
      var dl = new THREE.DirectionalLight(0xdbeafe, 0.9); dl.position.set(4, 6, 5); scene.add(dl);
      var group = new THREE.Group(); scene.add(group);
      var edges = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(2.8, 2.3, 2.8)), new THREE.LineBasicMaterial({ color: 0x3279f9, transparent: true, opacity: 0.6 }));
      group.add(edges);
      var cubes = [], cubeGeo = new THREE.BoxGeometry(0.52, 0.44, 0.52), n = 0;
      for (var y = 0; y < 3; y++) for (var x = 0; x < 3; x++) for (var z = 0; z < 2; z++) {
        var mesh = new THREE.Mesh(cubeGeo, new THREE.MeshStandardMaterial({ color: 0x3279f9, roughness: 0.25 }));
        mesh.position.set((x - 1) * 0.78, (y - 1) * 0.62, (z - 0.5) * 0.82);
        mesh.userData = { idx: n++, by: mesh.position.y };
        group.add(mesh); cubes.push(mesh);
      }
      var overflow = [];
      for (var k = 0; k < 6; k++) {
        var om = new THREE.Mesh(cubeGeo, new THREE.MeshStandardMaterial({ color: 0xdc2626, roughness: 0.3 }));
        om.position.set(((k % 3) - 1) * 0.78, 1.65 + Math.floor(k / 3) * 0.52, k % 2 === 0 ? -0.4 : 0.4);
        om.visible = false; group.add(om); overflow.push(om);
      }
      // Three.js Showcase Ambient Floating Dust Halo
      var haloPts = new Float32Array(60 * 3);
      for (var p = 0; p < 60; p++) {
        haloPts[p * 3] = (Math.random() - 0.5) * 4.4;
        haloPts[p * 3 + 1] = (Math.random() - 0.5) * 3.8;
        haloPts[p * 3 + 2] = (Math.random() - 0.5) * 4.4;
      }
      var haloGeo = new THREE.BufferGeometry();
      haloGeo.setAttribute('position', new THREE.BufferAttribute(haloPts, 3));
      var halo = new THREE.Points(haloGeo, new THREE.PointsMaterial({ color: 0x3279f9, size: 0.055, transparent: true, opacity: 0.55 }));
      group.add(halo);
      function rGL() {
        var w = Math.max(1, box.clientWidth), h = Math.max(1, box.clientHeight);
        renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
      }
      window.addEventListener('resize', rGL); rGL();
      var ct = 0;
      function loopGL() {
        if (play3d) { ct += 0.015; if (!drag) yaw += 0.0045; }
        group.rotation.y = yaw; group.rotation.x = pitch;
        var wv = (Math.sin(ct) + 1) * 0.5;
        cubes.forEach(function (c) {
          var th = c.userData.idx / cubes.length;
          c.material.color.setHex(m3d === 'zero' ? (wv > th ? 0x10b981 : 0x3279f9) : (c.userData.idx % 2 === 0 ? 0x3279f9 : 0xf59e0b));
          c.position.y = c.userData.by + (m3d === 'zero' && Math.abs(wv - th) < 0.08 && play3d ? 0.16 : 0);
        });
        edges.material.color.setHex(m3d === 'zero' ? 0x3279f9 : 0xdc2626);
        overflow.forEach(function (o, idx) {
          o.visible = m3d === 'std';
          if (o.visible && play3d) o.position.y = 1.6 + Math.floor(idx / 3) * 0.52 + Math.sin(ct * 2.2 + idx) * 0.08;
        });
        renderer.render(scene, camera);
        requestAnimationFrame(loopGL);
      }
      requestAnimationFrame(loopGL);
    } else {
      var ctx2 = canvas.getContext('2d'), t3 = 0;
      function loopFB() {
        var w = canvas.width = Math.max(1, box.clientWidth), h = canvas.height = Math.max(1, box.clientHeight);
        ctx2.clearRect(0, 0, w, h);
        if (play3d) { t3 += 0.018; if (!drag) yaw += 0.0045; }
        var wv = (Math.sin(t3) + 1) * 0.5;
        for (var i = 0; i < 12; i++) {
          var px = w * 0.5 + (((i % 3) - 1) * 58 * Math.cos(yaw));
          var py = h * 0.52 + ((Math.floor(i / 3) - 1.4) * 44) + (m3d === 'std' && i < 3 ? -36 : 0);
          ctx2.fillStyle = m3d === 'zero' ? (wv > i / 12 ? '#10B981' : '#3279F9') : (i < 3 ? '#DC2626' : '#3279F9');
          ctx2.beginPath(); ctx2.roundRect(px - 20, py - 15, 40, 30, 8); ctx2.fill();
        }
        requestAnimationFrame(loopFB);
      }
      requestAnimationFrame(loopFB);
    }
  })();

  /* 8. Persona Carousel & OS Verify Tabs */
  var personas = [
    { badge: 'PC Gamers & Modders', title: 'Unpack 100 GB mods without deleting other games.', desc: 'Keep your installed library intact on 256 GB or 512 GB SSDs when extracting massive repacks and texture archives.', short: '01 / PC Gamers', sub: 'Windows 10/11 GUI + Explorer right-click menu included.' },
    { badge: '3D Artists & Video Editors', title: 'Extract raw footage & asset kits on tight scratch drives.', desc: 'Pause and resume anytime with journaled recovery — even if your workstation restarts mid-transfer.', short: '02 / Creators', sub: 'Crash-safe atomic extraction prevents corrupted partial files.' },
    { badge: 'Developers & CI Runners', title: 'Zero third-party CLI dependencies on tight build containers.', desc: 'Run headless extraction via pure stdlib Python with --dry-run simulation and configurable free headroom.', short: '03 / Developers', sub: 'Inspect every syscall on github.com/yadavharshit448-png/ZeroExtract.' }
  ];
  var pIdx = 0;
  function showPersona(idx) {
    pIdx = (idx + personas.length) % personas.length;
    var p = personas[pIdx];
    document.getElementById('p-badge').textContent = p.badge;
    document.getElementById('p-headline').textContent = p.title;
    document.getElementById('p-desc').textContent = p.desc;
    document.getElementById('p-short').textContent = p.short;
    document.getElementById('p-sub').textContent = p.sub;
  }
  var prevBtn = document.getElementById('p-prev');
  var nextBtn = document.getElementById('p-next');
  if (prevBtn) prevBtn.addEventListener('click', function () { showPersona(pIdx - 1); });
  if (nextBtn) nextBtn.addEventListener('click', function () { showPersona(pIdx + 1); });

  var osBtns = document.querySelectorAll('[data-v12-os]');
  var osPanes = document.querySelectorAll('[data-v12-pane]');
  osBtns.forEach(function (b) {
    b.addEventListener('click', function () {
      var os = b.getAttribute('data-v12-os');
      osBtns.forEach(function (x) {
        var on = x === b;
        x.className = on ? 'pill-btn pill-dark' : 'pill-btn pill-white';
        x.setAttribute('aria-selected', String(on));
      });
      osPanes.forEach(function (p) { p.hidden = p.getAttribute('data-v12-pane') !== os; });
    });
  });

  function wireCopy(btnId, codeId, idleLabel) {
    var btn = document.getElementById(btnId);
    var src = document.getElementById(codeId);
    if (!btn || !src) return;
    btn.addEventListener('click', function () {
      var txt = src.textContent.trim();
      var done = function () { btn.textContent = 'Copied'; setTimeout(function () { btn.textContent = idleLabel; }, 1600); };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(txt).then(done).catch(done);
      else done();
    });
  }
  wireCopy('v12-copy-sha', 'v12-sha-code', 'Copy SHA-256');
  wireCopy('v12-copy-cli', 'v12-cli-code', 'Copy Install');

  /* 9. Anidoodle + Cinetic Plushy Buddy on Dark Download Banner Seam */
  (function initV12Plushy() {
    var dlSec = document.getElementById('download');
    var stage = document.getElementById('v12-plushy-stage');
    var buddy = document.getElementById('v12-plushy-buddy');
    var head = document.getElementById('v12-plushy-head');
    var pupilL = document.getElementById('v12-pupil-l');
    var pupilR = document.getElementById('v12-pupil-r');
    if (!dlSec || !stage || !head || !pupilL || !pupilR) return;

    var popped = false, eyeX = 0, eyeY = 0, tilt = 0, nod = 0;
    function checkPop() {
      var r = dlSec.getBoundingClientRect();
      var want = r.top < window.innerHeight * 0.90 && r.bottom > 80;
      if (want !== popped) { popped = want; stage.classList.toggle('is-popped', popped); }
    }
    if ('IntersectionObserver' in window) {
      var obs = new IntersectionObserver(function (entries) {
        entries.forEach(function (e) {
          if (e.isIntersecting) { popped = true; stage.classList.add('is-popped'); }
          else if (e.boundingClientRect.top > window.innerHeight * 0.92) { popped = false; stage.classList.remove('is-popped'); }
        });
      }, { threshold: 0.06 });
      obs.observe(dlSec);
    }
    window.addEventListener('scroll', checkPop, { passive: true });
    checkPop();

    var bubbleEl = document.getElementById('v12-plushy-bubble');
    var lines = ['Zero double space!', '12 GB stays free!', 'Boop! Ready to unzip!'];
    var lineIdx = 0;
    if (buddy) {
      buddy.addEventListener('click', function () {
        if (bubbleEl) {
          lineIdx = (lineIdx + 1) % lines.length;
          bubbleEl.textContent = lines[lineIdx];
          bubbleEl.classList.add('is-shown');
          clearTimeout(bubbleEl._tid);
          bubbleEl._tid = setTimeout(function () { bubbleEl.classList.remove('is-shown'); }, 2200);
        }
        stage.classList.remove('is-bouncing');
        void stage.offsetWidth;
        stage.classList.add('is-bouncing');
      });
    }
    setInterval(function () {
      if (!popped || reduced) return;
      stage.classList.add('is-blinking');
      setTimeout(function () { stage.classList.remove('is-blinking'); }, 150);
    }, 3900);

    function trackPlushy() {
      if (popped && !reduced) {
        var r = head.getBoundingClientRect();
        var dx = mouseX - (r.left + r.width * 0.5);
        var dy = mouseY - (r.top + r.height * 0.48);
        var dist = Math.hypot(dx, dy) || 1;
        var reach = Math.min(1, dist / 260);
        eyeX += ((dx / dist) * 5.6 * reach - eyeX) * 0.24;
        eyeY += ((dy / dist) * 3.6 * reach - eyeY) * 0.24;
        tilt += (Math.max(-1, Math.min(1, dx / 420)) * 10.5 - tilt) * 0.11;
        nod += (Math.max(-2.5, Math.min(2.5, (dy / 420) * 2.5)) - nod) * 0.11;
        var tr = 'translate(' + eyeX.toFixed(2) + ' ' + eyeY.toFixed(2) + ')';
        pupilL.setAttribute('transform', tr);
        pupilR.setAttribute('transform', tr);
        head.style.transform = 'translateY(' + nod.toFixed(2) + 'px) rotate(' + tilt.toFixed(2) + 'deg)';
      }
      requestAnimationFrame(trackPlushy);
    }
    requestAnimationFrame(trackPlushy);
  })();

  /* 10. Awwwards Magnetic Buttons, Godly Card Spotlight, GSAP Scroll-Velocity Marquee & Memorables Wipe */
  (function initGalleryPolish() {
    if (!reduced) {
      document.querySelectorAll('.pill-lg').forEach(function (btn) {
        btn.addEventListener('pointermove', function (e) {
          if (e.pointerType === 'touch') return;
          var r = btn.getBoundingClientRect();
          var mx = ((e.clientX - r.left) / Math.max(1, r.width) - 0.5) * 14;
          var my = ((e.clientY - r.top) / Math.max(1, r.height) - 0.5) * 10;
          btn.style.setProperty('--mag-x', mx.toFixed(1) + 'px');
          btn.style.setProperty('--mag-y', my.toFixed(1) + 'px');
        });
        btn.addEventListener('pointerleave', function () {
          btn.style.setProperty('--mag-x', '0px');
          btn.style.setProperty('--mag-y', '0px');
        });
      });
      document.querySelectorAll('.tilt-surface').forEach(function (card) {
        card.addEventListener('pointermove', function (e) {
          var r = card.getBoundingClientRect();
          card.style.setProperty('--mx', (e.clientX - r.left) + 'px');
          card.style.setProperty('--my', (e.clientY - r.top) + 'px');
        });
      });
    }

    var track = document.getElementById('v12-marquee-track');
    if (track && !reduced) {
      var mxPos = 0, velBoost = 0, lastY = window.scrollY;
      window.addEventListener('scroll', function () {
        var dy = Math.abs(window.scrollY - lastY);
        lastY = window.scrollY;
        velBoost = Math.min(7.5, velBoost + dy * 0.08);
      }, { passive: true });
      function tickMarquee() {
        var halfW = track.scrollWidth * 0.5;
        if (halfW > 0) {
          mxPos -= (0.85 + velBoost);
          if (mxPos <= -halfW) mxPos += halfW;
          track.style.transform = 'translate3d(' + mxPos.toFixed(1) + 'px, 0, 0)';
        }
        velBoost *= 0.93;
        requestAnimationFrame(tickMarquee);
      }
      requestAnimationFrame(tickMarquee);
    }

    var wipeStage = document.getElementById('v12-wipe-stage');
    var wipeRange = document.getElementById('v12-wipe-range');
    var wipeReadout = document.getElementById('v12-wipe-readout');
    if (wipeStage && wipeRange) {
      function updateWipe(val) {
        wipeStage.style.setProperty('--wipe', val + '%');
        if (wipeReadout) wipeReadout.textContent = val + '% Split \u00b7 Drag Handle Across Drive';
      }
      wipeRange.addEventListener('input', function () { updateWipe(wipeRange.value); });
      updateWipe(wipeRange.value);
    }
  })();
})();

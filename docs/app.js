/* ZeroExtract V14 — Daylight Atelier Interactive Engine */
(function () {
  'use strict';

  var rmQuery = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)');
  var reduced = !!(rmQuery && rmQuery.matches);
  var onWin = typeof window.addEventListener === 'function' ? function (ev, fn, opts) { window.addEventListener(ev, fn, opts); } : function () {};
  var nowFn = typeof performance !== 'undefined' && performance && typeof performance.now === 'function' ? function () { return performance.now(); } : function () { return Date.now(); };
  var raf = typeof requestAnimationFrame === 'function' ? requestAnimationFrame : (window.requestAnimationFrame ? window.requestAnimationFrame.bind(window) : function () { return 0; });
  var caf = typeof cancelAnimationFrame === 'function' ? cancelAnimationFrame : (window.cancelAnimationFrame ? window.cancelAnimationFrame.bind(window) : function () {});
  var tactileAudio = null;

  /* 0. Scroll Progress */
  var scrollProg = document.getElementById('scroll-progress');
  onWin('scroll', function () {
    if (!scrollProg) return;
    var max = document.documentElement.scrollHeight - window.innerHeight;
    var pct = max > 0 ? Math.min(100, (window.scrollY / max) * 100) : 0;
    scrollProg.style.width = pct.toFixed(1) + '%';
  }, { passive: true });

  /* 1. Daylight SpotlightNavbar + Scroll-Spy + AsciiGlitchRipple + Mobile Drawer */
  (function initNav() {
    var nav = document.getElementById('spotlight-nav');
    if (nav) {
      var links = Array.from(nav.querySelectorAll('a[data-nav-idx]'));
      var activeIdx = 0;

      function moveAmbience(idx) {
        var el = links[idx];
        if (!el) return;
        var nr = nav.getBoundingClientRect();
        var er = el.getBoundingClientRect();
        nav.style.setProperty('--ambience-x', (er.left - nr.left + er.width * 0.5).toFixed(1) + 'px');
        links.forEach(function (a, i) { a.classList.toggle('is-active', i === idx); });
      }

      nav.addEventListener('mousemove', function (e) {
        var r = nav.getBoundingClientRect();
        nav.style.setProperty('--spotlight-x', (e.clientX - r.left).toFixed(1) + 'px');
        nav.style.setProperty('--spotlight-opacity', '1');
      });
      nav.addEventListener('mouseleave', function () {
        nav.style.setProperty('--spotlight-opacity', '0');
      });
      links.forEach(function (a, idx) {
        a.addEventListener('click', function () {
          activeIdx = idx;
          moveAmbience(idx);
        });
      });
      window.addEventListener('resize', function () { moveAmbience(activeIdx); });
      setTimeout(function () { moveAmbience(0); }, 60);

      if ('IntersectionObserver' in window) {
        var spyIds = ['film', 'monitor', 'manual', 'bento', 'safety', 'download'];
        var spyObs = new IntersectionObserver(function (entries) {
          entries.forEach(function (entry) {
            if (!entry.isIntersecting) return;
            var idx = spyIds.indexOf(entry.target.id);
            if (idx >= 0 && idx !== activeIdx) {
              activeIdx = idx;
              moveAmbience(idx);
            }
          });
        }, { rootMargin: '-35% 0px -50% 0px' });
        spyIds.forEach(function (id) {
          var sec = document.getElementById(id);
          if (sec) spyObs.observe(sec);
        });
      }
    }

    // AsciiGlitchRipple on nav links
    var glyphPool = '.:-=+*#0123456789<>[]';
    document.querySelectorAll('[data-ascii-ripple]').forEach(function (el) {
      var orig = el.textContent;
      var anim = 0;
      el.addEventListener('mouseenter', function () {
        if (reduced) return;
        cancelAnimationFrame(anim);
        el.style.width = Math.ceil(el.getBoundingClientRect().width) + 'px';
        var start = performance.now();
        var dur = 360;
        function step(now) {
          var p = Math.min(1, (now - start) / dur);
          var out = '';
          for (var i = 0; i < orig.length; i++) {
            if (orig[i] === ' ' || i / orig.length < p) out += orig[i];
            else out += glyphPool[Math.floor((now / 28 + i * 3) % glyphPool.length)];
          }
          el.textContent = out;
          if (p < 1) anim = requestAnimationFrame(step);
          else { el.textContent = orig; el.style.width = ''; }
        }
        anim = requestAnimationFrame(step);
      });
      el.addEventListener('mouseleave', function () {
        cancelAnimationFrame(anim);
        el.textContent = orig;
        el.style.width = '';
      });
    });

    var mBtn = document.getElementById('mobile-menu-toggle');
    var mDrawer = document.getElementById('mobile-drawer');
    if (mBtn && mDrawer) {
      mBtn.addEventListener('click', function () {
        var open = mBtn.getAttribute('aria-expanded') === 'true';
        mBtn.setAttribute('aria-expanded', String(!open));
        mDrawer.hidden = open;
      });
      mDrawer.querySelectorAll('a').forEach(function (a) {
        a.addEventListener('click', function () {
          mDrawer.hidden = true;
          mBtn.setAttribute('aria-expanded', 'false');
        });
      });
    }
  })();

  /* 2. V16 Static Tactile Green Grid (Voxel Grass, Pixels, Minecraft Grass, Lego Pieces) + Circular Click Wave & Web Audio Synth */
  (function initTactileGreenGrid() {
    var canvas2d = document.getElementById('tactile-grid-canvas');
    var canvas3d = document.getElementById('voxel-grass-canvas');
    var heroStage = document.querySelector('.hero-stage');
    var styleBtns = Array.from(document.querySelectorAll('[data-grid-style]'));
    var soundBtn = document.getElementById('v16-sound-toggle');
    var soundLabel = document.getElementById('v16-sound-label');
    var hintEl = document.getElementById('v16-grid-hint');
    if (!canvas2d || !heroStage) return;

    var STYLES = {
      'voxel-grass': 'Hover to press 3D voxel grass columns or click to send a circular wave',
      pixels: 'Hover to press the green pixels or click to send a circular wave',
      'mc-grass': 'Hover to crunch the grass blocks or click to send a circular wave',
      lego: 'Hover to snap the green LEGO studs down or click to send a circular wave'
    };

    var activeStyle = 'voxel-grass';
    var soundEnabled = true;
    var audioCtx = null;
    var noiseBuffer = null;
    var lastSoundAt = 0;

    function updateSoundUI() {
      if (!soundBtn || !soundLabel) return;
      soundBtn.setAttribute('aria-pressed', String(soundEnabled));
      soundBtn.classList.toggle('is-muted', !soundEnabled);
      if (!soundEnabled) {
        soundBtn.classList.remove('is-armed');
        soundLabel.textContent = 'Sound: Muted';
      } else if (audioCtx && audioCtx.state === 'running') {
        soundBtn.classList.add('is-armed');
        soundLabel.textContent = 'Sound: On';
      } else {
        soundBtn.classList.remove('is-armed');
        soundLabel.textContent = 'Sound: Click Anywhere to Arm';
      }
    }

    function ensureAudioContext(fromGesture) {
      if (!soundEnabled) return null;
      var AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      if (!audioCtx) {
        try {
          audioCtx = new AC();
          var sr = audioCtx.sampleRate || 44100;
          var len = Math.floor(sr * 0.12);
          noiseBuffer = audioCtx.createBuffer(1, len, sr);
          var ch = noiseBuffer.getChannelData(0);
          var prev = 0;
          for (var i = 0; i < len; i++) {
            var white = Math.random() * 2 - 1;
            prev = (prev + 0.08 * white) / 1.08;
            ch[i] = white * 0.68 + prev * 0.82;
          }
        } catch (e) {
          audioCtx = null;
          return null;
        }
      }
      if (fromGesture && audioCtx && audioCtx.state === 'suspended' && typeof audioCtx.resume === 'function') {
        audioCtx.resume().then(updateSoundUI).catch(function () {});
      }
      updateSoundUI();
      return audioCtx;
    }

    function playPressSound(styleName, normX, seedVal, strength, delaySec, bypassCooldown) {
      if (!soundEnabled) return;
      var nowMs = nowFn();
      if (!bypassCooldown && nowMs - lastSoundAt < 26) return;
      var ctx = ensureAudioContext(false);
      if (!ctx || ctx.state !== 'running') return;
      if (!bypassCooldown) lastSoundAt = nowMs;

      var t = ctx.currentTime + (delaySec || 0);
      var vol = Math.min(0.24, Math.max(0.05, 0.16 * (strength || 1)));
      var out = ctx.createGain();
      out.gain.setValueAtTime(vol, t);
      if (typeof ctx.createStereoPanner === 'function') {
        var pan = ctx.createStereoPanner();
        pan.pan.setValueAtTime(Math.max(-0.45, Math.min(0.45, ((normX || 0.5) - 0.5) * 0.85)), t);
        out.connect(pan);
        pan.connect(ctx.destination);
      } else {
        out.connect(ctx.destination);
      }

      var scale = [0, 2, 4, 7, 9, 12];
      var deg = scale[Math.floor((seedVal || 0.4) * scale.length) % scale.length];
      var pitchRatio = Math.pow(2, deg / 12);

      if (styleName === 'lego') {
        // Crisp ABS plastic snap + bright resin click
        var osc = ctx.createOscillator();
        var g = ctx.createGain();
        osc.type = 'triangle';
        osc.frequency.setValueAtTime(760 * pitchRatio, t);
        osc.frequency.exponentialRampToValueAtTime(340 * pitchRatio, t + 0.028);
        g.gain.setValueAtTime(0.55, t);
        g.gain.exponentialRampToValueAtTime(0.001, t + 0.032);
        osc.connect(g);
        g.connect(out);
        osc.start(t);
        osc.stop(t + 0.035);

        if (noiseBuffer) {
          var src = ctx.createBufferSource();
          src.buffer = noiseBuffer;
          var bp = ctx.createBiquadFilter();
          bp.type = 'bandpass';
          bp.frequency.setValueAtTime(2700, t);
          bp.Q.setValueAtTime(3.0, t);
          var ng = ctx.createGain();
          ng.gain.setValueAtTime(0.72, t);
          ng.gain.exponentialRampToValueAtTime(0.001, t + 0.02);
          src.connect(bp);
          bp.connect(ng);
          ng.connect(out);
          src.start(t);
          src.stop(t + 0.024);
        }
      } else if (styleName === 'mc-grass') {
        // Classic Minecraft grass step/place: multi-grain crunchy grass-blade rustle + soft dirt thud
        var thud = ctx.createOscillator();
        var tg = ctx.createGain();
        thud.type = 'triangle';
        thud.frequency.setValueAtTime(145 + (seedVal || 0.5) * 30, t);
        thud.frequency.exponentialRampToValueAtTime(58, t + 0.045);
        tg.gain.setValueAtTime(0.58, t);
        tg.gain.exponentialRampToValueAtTime(0.001, t + 0.048);
        thud.connect(tg);
        tg.connect(out);
        thud.start(t);
        thud.stop(t + 0.052);

        if (noiseBuffer) {
          var grains = [
            { at: 0.0, freq: 2350, q: 1.8, dur: 0.028, gain: 0.72 },
            { at: 0.015, freq: 1450, q: 1.5, dur: 0.032, gain: 0.85 },
            { at: 0.031, freq: 2800, q: 2.1, dur: 0.024, gain: 0.55 }
          ];
          for (var gi = 0; gi < grains.length; gi++) {
            var gr = grains[gi];
            var gSrc = ctx.createBufferSource();
            gSrc.buffer = noiseBuffer;
            var gFilt = ctx.createBiquadFilter();
            gFilt.type = 'bandpass';
            gFilt.frequency.setValueAtTime(gr.freq + (seedVal || 0.5) * 280, t + gr.at);
            gFilt.Q.setValueAtTime(gr.q, t + gr.at);
            var gGain = ctx.createGain();
            gGain.gain.setValueAtTime(gr.gain, t + gr.at);
            gGain.gain.exponentialRampToValueAtTime(0.001, t + gr.at + gr.dur);
            gSrc.connect(gFilt);
            gFilt.connect(gGain);
            gGain.connect(out);
            gSrc.start(t + gr.at, gi * 0.02, gr.dur + 0.005);
            gSrc.stop(t + gr.at + gr.dur + 0.005);
          }
        }
      } else if (styleName === 'voxel-grass') {
        // Warm hollow voxel wood/grass tap
        var vOsc = ctx.createOscillator();
        var vg = ctx.createGain();
        vOsc.type = 'triangle';
        vOsc.frequency.setValueAtTime(320 * pitchRatio, t);
        vOsc.frequency.exponentialRampToValueAtTime(155 * pitchRatio, t + 0.046);
        vg.gain.setValueAtTime(0.7, t);
        vg.gain.exponentialRampToValueAtTime(0.001, t + 0.05);
        vOsc.connect(vg);
        vg.connect(out);
        vOsc.start(t);
        vOsc.stop(t + 0.054);
      } else {
        // 'pixels': tactile mechanical key-switch pop + harmonic marimba click
        var pOsc = ctx.createOscillator();
        var pg = ctx.createGain();
        pOsc.type = 'sine';
        pOsc.frequency.setValueAtTime(480 * pitchRatio, t);
        pOsc.frequency.exponentialRampToValueAtTime(210 * pitchRatio, t + 0.036);
        pg.gain.setValueAtTime(0.68, t);
        pg.gain.exponentialRampToValueAtTime(0.001, t + 0.04);
        pOsc.connect(pg);
        pg.connect(out);
        pOsc.start(t);
        pOsc.stop(t + 0.044);

        var tickOsc = ctx.createOscillator();
        var tickG = ctx.createGain();
        tickOsc.type = 'square';
        tickOsc.frequency.setValueAtTime(1600, t);
        tickG.gain.setValueAtTime(0.14, t);
        tickG.gain.exponentialRampToValueAtTime(0.001, t + 0.008);
        tickOsc.connect(tickG);
        tickG.connect(out);
        tickOsc.start(t);
        tickOsc.stop(t + 0.01);
      }
    }

    function playRingCascadeSound(styleName, normX, ringIdx, maxRings) {
      if (!soundEnabled) return;
      var ctx = ensureAudioContext(false);
      if (!ctx || ctx.state !== 'running') return;
      var falloff = Math.max(0.24, 1.0 - (ringIdx / Math.max(1, maxRings)) * 0.72);
      var count = ringIdx === 0 ? 1 : Math.min(4, 1 + Math.floor(ringIdx * 0.5));
      for (var k = 0; k < count; k++) {
        var frac = count === 1 ? 0 : (k / (count - 1) - 0.5) * 0.36;
        var panX = Math.max(0.05, Math.min(0.95, normX + frac));
        var pitchSeed = ((ringIdx + k * 2) % 6) / 6;
        playPressSound(styleName, panX, pitchSeed, 0.75 * falloff, k * 0.012, true);
      }
    }

    function routeWithPan(ctx, vol, normX, atTime) {
      var out = ctx.createGain();
      out.gain.setValueAtTime(vol, atTime);
      if (typeof ctx.createStereoPanner === 'function') {
        var pan = ctx.createStereoPanner();
        pan.pan.setValueAtTime(Math.max(-0.5, Math.min(0.5, ((normX || 0.5) - 0.5) * 0.9)), atTime);
        out.connect(pan);
        pan.connect(ctx.destination);
      } else {
        out.connect(ctx.destination);
      }
      return out;
    }

    var lastHoverSoundAt = 0;
    function playPixelHoverTick(normX, seedVal) {
      if (!soundEnabled) return;
      var nowMs = nowFn();
      if (nowMs - lastHoverSoundAt < 48) return;
      var ctx = ensureAudioContext(false);
      if (!ctx || ctx.state !== 'running') return;
      lastHoverSoundAt = nowMs;

      var t = ctx.currentTime;
      var out = routeWithPan(ctx, 0.065, normX, t);
      var freq = 860 + (seedVal || 0.5) * 340;
      var osc = ctx.createOscillator();
      var g = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(freq, t);
      osc.frequency.exponentialRampToValueAtTime(freq * 0.62, t + 0.022);
      g.gain.setValueAtTime(0.65, t);
      g.gain.exponentialRampToValueAtTime(0.001, t + 0.024);
      osc.connect(g);
      g.connect(out);
      osc.start(t);
      osc.stop(t + 0.028);
    }

    function playPixelRevealCascade(normX) {
      if (!soundEnabled) return;
      var ctx = ensureAudioContext(true);
      if (!ctx) return;
      var fire = function () {
        if (ctx.state !== 'running') return;
        var base = ctx.currentTime;
        var notes = [523.25, 587.33, 659.25, 783.99, 880.0, 1046.5, 1174.66, 1318.51];
        for (var i = 0; i < notes.length; i++) {
          var t = base + i * 0.044;
          var spread = Math.max(0.08, Math.min(0.92, (normX || 0.5) + ((i % 3) - 1) * 0.16));
          var out = routeWithPan(ctx, 0.13 - i * 0.009, spread, t);
          var osc = ctx.createOscillator();
          var g = ctx.createGain();
          osc.type = i < 2 ? 'triangle' : 'sine';
          osc.frequency.setValueAtTime(notes[i], t);
          osc.frequency.exponentialRampToValueAtTime(notes[i] * 0.72, t + 0.048);
          g.gain.setValueAtTime(0.62, t);
          g.gain.exponentialRampToValueAtTime(0.001, t + 0.052);
          osc.connect(g);
          g.connect(out);
          osc.start(t);
          osc.stop(t + 0.056);

          if (noiseBuffer) {
            var nSrc = ctx.createBufferSource();
            nSrc.buffer = noiseBuffer;
            var bp = ctx.createBiquadFilter();
            bp.type = 'bandpass';
            bp.frequency.setValueAtTime(1900 + i * 240, t);
            bp.Q.setValueAtTime(2.6, t);
            var ng = ctx.createGain();
            ng.gain.setValueAtTime(0.45, t);
            ng.gain.exponentialRampToValueAtTime(0.001, t + 0.018);
            nSrc.connect(bp);
            bp.connect(ng);
            ng.connect(out);
            nSrc.start(t, (i * 0.011) % 0.08, 0.022);
            nSrc.stop(t + 0.024);
          }
        }
      };
      if (ctx.state === 'suspended' && typeof ctx.resume === 'function') {
        ctx.resume().then(function () { updateSoundUI(); fire(); }).catch(function () {});
      } else {
        fire();
      }
    }

    function playPixelSealSound(normX) {
      if (!soundEnabled) return;
      var ctx = ensureAudioContext(true);
      if (!ctx || ctx.state !== 'running') return;
      var base = ctx.currentTime;
      var notes = [880.0, 659.25, 493.88];
      for (var i = 0; i < notes.length; i++) {
        var t = base + i * 0.036;
        var out = routeWithPan(ctx, 0.10, normX || 0.7, t);
        var osc = ctx.createOscillator();
        var g = ctx.createGain();
        osc.type = 'triangle';
        osc.frequency.setValueAtTime(notes[i], t);
        osc.frequency.exponentialRampToValueAtTime(notes[i] * 0.68, t + 0.038);
        g.gain.setValueAtTime(0.55, t);
        g.gain.exponentialRampToValueAtTime(0.001, t + 0.04);
        osc.connect(g);
        g.connect(out);
        osc.start(t);
        osc.stop(t + 0.044);
      }
    }

    var lastGlideAt = 0;
    function playGlideSwitchSound(cellIdx, totalCells, normX) {
      if (!soundEnabled) return;
      var nowMs = nowFn();
      if (nowMs - lastGlideAt < 28) return;
      var ctx = ensureAudioContext(false);
      if (!ctx || ctx.state !== 'running') return;
      lastGlideAt = nowMs;

      var t = ctx.currentTime;
      var scale = [0, 2, 4, 7, 9, 12, 14, 16];
      var deg = scale[Math.max(0, cellIdx) % scale.length];
      var freq = 392.0 * Math.pow(2, deg / 12);
      var out = routeWithPan(ctx, 0.14, normX, t);

      var osc = ctx.createOscillator();
      var g = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(freq, t);
      osc.frequency.exponentialRampToValueAtTime(freq * 0.86, t + 0.055);
      g.gain.setValueAtTime(0.62, t);
      g.gain.exponentialRampToValueAtTime(0.001, t + 0.06);
      osc.connect(g);
      g.connect(out);
      osc.start(t);
      osc.stop(t + 0.065);

      var clickOsc = ctx.createOscillator();
      var cg = ctx.createGain();
      clickOsc.type = 'triangle';
      clickOsc.frequency.setValueAtTime(1650 + (cellIdx % 4) * 140, t);
      clickOsc.frequency.exponentialRampToValueAtTime(720, t + 0.015);
      cg.gain.setValueAtTime(0.32, t);
      cg.gain.exponentialRampToValueAtTime(0.001, t + 0.018);
      clickOsc.connect(cg);
      cg.connect(out);
      clickOsc.start(t);
      clickOsc.stop(t + 0.02);
    }

    var lastAsmrAt = 0;
    function playAsmrPixelTap(normX, seedVal, strength, delaySec, bypassCooldown) {
      if (!soundEnabled) return;
      var nowMs = nowFn();
      if (!bypassCooldown && nowMs - lastAsmrAt < 28) return;
      var ctx = ensureAudioContext(false);
      if (!ctx || ctx.state !== 'running') return;
      if (!bypassCooldown) lastAsmrAt = nowMs;

      var t = ctx.currentTime + (delaySec || 0);
      var scale = [0, 2, 4, 7, 9, 12];
      var deg = scale[Math.floor((seedVal || 0.4) * scale.length) % scale.length];
      var ratio = Math.pow(2, deg / 12);
      var vol = Math.min(0.20, Math.max(0.045, 0.14 * (strength || 1)));
      var out = routeWithPan(ctx, vol, normX, t);

      // Ceramic keycap ASMR thock + gentle bell resonance
      var body = ctx.createOscillator();
      var bg = ctx.createGain();
      body.type = 'sine';
      body.frequency.setValueAtTime(360 * ratio, t);
      body.frequency.exponentialRampToValueAtTime(150 * ratio, t + 0.036);
      bg.gain.setValueAtTime(0.70, t);
      bg.gain.exponentialRampToValueAtTime(0.001, t + 0.04);
      body.connect(bg);
      bg.connect(out);
      body.start(t);
      body.stop(t + 0.044);

      if (noiseBuffer) {
        var src = ctx.createBufferSource();
        src.buffer = noiseBuffer;
        var bp = ctx.createBiquadFilter();
        bp.type = 'bandpass';
        bp.frequency.setValueAtTime(2150 * ratio, t);
        bp.Q.setValueAtTime(3.2, t);
        var ng = ctx.createGain();
        ng.gain.setValueAtTime(0.42, t);
        ng.gain.exponentialRampToValueAtTime(0.001, t + 0.015);
        src.connect(bp);
        bp.connect(ng);
        ng.connect(out);
        src.start(t);
        src.stop(t + 0.018);
      }
    }

    function playAsmrRingSound(normX, ringIdx, maxRings) {
      if (!soundEnabled) return;
      var ctx = ensureAudioContext(false);
      if (!ctx || ctx.state !== 'running') return;
      var falloff = Math.max(0.26, 1.0 - (ringIdx / Math.max(1, maxRings)) * 0.72);
      var count = ringIdx === 0 ? 1 : Math.min(3, 1 + Math.floor(ringIdx * 0.45));
      for (var k = 0; k < count; k++) {
        var frac = count === 1 ? 0 : (k / (count - 1) - 0.5) * 0.34;
        var panX = Math.max(0.06, Math.min(0.94, normX + frac));
        var pitchSeed = ((ringIdx + k * 2) % 6) / 6;
        playAsmrPixelTap(panX, pitchSeed, 0.75 * falloff, k * 0.014, true);
      }
    }

    tactileAudio = {
      arm: function () { return ensureAudioContext(true); },
      isEnabled: function () { return soundEnabled; },
      playPress: playPressSound,
      playPixelHover: playPixelHoverTick,
      playPixelReveal: playPixelRevealCascade,
      playPixelSeal: playPixelSealSound,
      playGlideStep: playGlideSwitchSound,
      playAsmrPixel: playAsmrPixelTap,
      playAsmrRing: playAsmrRingSound
    };

    if (soundBtn) {
      soundBtn.addEventListener('click', function () {
        soundEnabled = !soundEnabled;
        if (soundEnabled) {
          ensureAudioContext(true);
          playPressSound(activeStyle, 0.5, 0.5, 1.0, 0, true);
        } else {
          updateSoundUI();
        }
      });
    }
    if (typeof document.addEventListener === 'function') {
      var unlockOnce = function () {
        if (soundEnabled && (!audioCtx || audioCtx.state !== 'running')) {
          ensureAudioContext(true);
        }
      };
      document.addEventListener('pointerdown', unlockOnce, { passive: true });
      document.addEventListener('keydown', unlockOnce, { passive: true });
    }
    updateSoundUI();

    /* ---------- 2D Tactile Grid Engine (Pixels / Minecraft Grass / Lego Pieces) ---------- */
    var ctx2d = canvas2d.getContext('2d');
    var cols = 0, rows = 0, cellSize = 40, gridOffX = 0, gridOffY = 0;
    var cells = [];
    var hovered2d = -1;
    var needsDraw2d = true;
    var mcSprites = [];
    var waves2d = [];

    function hashCell(c, r) {
      var h = Math.sin(c * 127.1 + r * 311.7) * 43758.5453123;
      return h - Math.floor(h);
    }

    var PIXEL_PALETTE = [
      { top: '#D1FAE5', side: '#6EE7B7', press: '#6EE7B7' },
      { top: '#BBF7D0', side: '#4ADE80', press: '#4ADE80' },
      { top: '#A7F3D0', side: '#34D399', press: '#34D399' },
      { top: '#86EFAC', side: '#22C55E', press: '#22C55E' },
      { top: '#6EE7B7', side: '#10B981', press: '#10B981' },
      { top: '#DCFCE7', side: '#86EFAC', press: '#4ADE80' }
    ];
    var LEGO_PALETTE = [
      { top: '#22C55E', stud: '#4ADE80', side: '#15803D', rim: '#86EFAC' },
      { top: '#16A34A', stud: '#22C55E', side: '#166534', rim: '#4ADE80' },
      { top: '#4ADE80', stud: '#86EFAC', side: '#16A34A', rim: '#BBF7D0' },
      { top: '#10B981', stud: '#34D399', side: '#047857', rim: '#A7F3D0' }
    ];
    var MC_GREENS = ['#5BB530', '#4EA527', '#6EC53F', '#3F8E1E', '#7CD14B', '#54AD2B'];

    function buildMcSprites() {
      mcSprites = [];
      var pxCount = 6;
      var sub = 4;
      var inner = pxCount * sub; // exact 24x24 integer sprite, zero subpixel gaps
      for (var v = 0; v < 8; v++) {
        var off = document.createElement('canvas');
        off.width = inner;
        off.height = inner;
        var oc = off.getContext('2d');
        oc.fillStyle = '#4EA527';
        oc.fillRect(0, 0, inner, inner);
        for (var py = 0; py < pxCount; py++) {
          for (var px = 0; px < pxCount; px++) {
            var n = hashCell(px + v * 13, py + v * 29);
            oc.fillStyle = MC_GREENS[Math.floor(n * MC_GREENS.length)];
            oc.fillRect(px * sub, py * sub, sub, sub);
          }
        }
        oc.strokeStyle = 'rgba(20, 83, 45, 0.32)';
        oc.lineWidth = 1;
        oc.strokeRect(0.5, 0.5, inner - 1, inner - 1);
        mcSprites.push(off);
      }
    }

    function rebuildGrid2d() {
      var w = Math.max(1, canvas2d.clientWidth || heroStage.clientWidth);
      var h = Math.max(1, canvas2d.clientHeight || heroStage.clientHeight);
      var dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas2d.width = Math.floor(w * dpr);
      canvas2d.height = Math.floor(h * dpr);
      if (ctx2d) ctx2d.setTransform(dpr, 0, 0, dpr, 0, 0);

      cellSize = w < 640 ? 34 : 42;
      cols = Math.ceil(w / cellSize) + 1;
      rows = Math.ceil(h / cellSize) + 1;
      gridOffX = Math.floor((w - cols * cellSize) * 0.5);
      gridOffY = Math.floor((h - rows * cellSize) * 0.5);

      cells = new Array(cols * rows);
      for (var r = 0; r < rows; r++) {
        for (var c = 0; c < cols; c++) {
          var seed = hashCell(c, r);
          cells[r * cols + c] = {
            press: 0,
            vel: 0,
            seed: seed,
            variant: Math.floor(seed * 8),
            pPal: PIXEL_PALETTE[Math.floor(seed * PIXEL_PALETTE.length)],
            lPal: LEGO_PALETTE[Math.floor(seed * LEGO_PALETTE.length)]
          };
        }
      }
      buildMcSprites();
      hovered2d = -1;
      waves2d = [];
      needsDraw2d = true;
    }

    function roundRectPath(c, x, y, w, h, rad) {
      var r = Math.min(rad, w * 0.5, h * 0.5);
      c.beginPath();
      c.moveTo(x + r, y);
      c.arcTo(x + w, y, x + w, y + h, r);
      c.arcTo(x + w, y + h, x, y + h, r);
      c.arcTo(x, y + h, x, y, r);
      c.arcTo(x, y, x + w, y, r);
      c.closePath();
    }

    function draw2d() {
      if (!ctx2d || activeStyle === 'voxel-grass') return;
      var w = canvas2d.clientWidth || heroStage.clientWidth;
      var h = canvas2d.clientHeight || heroStage.clientHeight;
      ctx2d.clearRect(0, 0, w, h);

      // Calm green baseplate
      if (activeStyle === 'lego') ctx2d.fillStyle = '#DCFCE7';
      else if (activeStyle === 'mc-grass') ctx2d.fillStyle = '#2B461A';
      else ctx2d.fillStyle = '#ECFDF5';
      ctx2d.fillRect(0, 0, w, h);

      var gap = activeStyle === 'mc-grass' ? 1 : 4;
      var box = cellSize - gap;
      var maxDepth = activeStyle === 'mc-grass' ? 6 : 5;

      for (var r = 0; r < rows; r++) {
        for (var c = 0; c < cols; c++) {
          var cell = cells[r * cols + c];
          var p = Math.max(0, Math.min(1, cell.press));
          var x = gridOffX + c * cellSize + gap * 0.5;
          var y = gridOffY + r * cellSize + gap * 0.5;
          var drop = p * maxDepth;

          if (activeStyle === 'lego') {
            var lp = cell.lPal;
            roundRectPath(ctx2d, x, y + 2, box, box, 5);
            ctx2d.fillStyle = 'rgba(20, 83, 45, 0.22)';
            ctx2d.fill();

            if (maxDepth - drop > 0.4) {
              roundRectPath(ctx2d, x, y + drop, box, box + (maxDepth - drop), 5);
              ctx2d.fillStyle = lp.side;
              ctx2d.fill();
            }

            roundRectPath(ctx2d, x, y + drop, box, box, 5);
            ctx2d.fillStyle = lp.top;
            ctx2d.fill();
            ctx2d.strokeStyle = 'rgba(255, 255, 255, 0.35)';
            ctx2d.lineWidth = 1;
            ctx2d.stroke();

            var cx = x + box * 0.5;
            var cy = y + drop + box * 0.5;
            var sr = box * 0.25;
            ctx2d.beginPath();
            ctx2d.arc(cx, cy + 2.2 - p * 1.1, sr, 0, Math.PI * 2);
            ctx2d.fillStyle = lp.side;
            ctx2d.fill();

            ctx2d.beginPath();
            ctx2d.arc(cx, cy - 0.6 + p * 0.5, sr, 0, Math.PI * 2);
            ctx2d.fillStyle = lp.stud;
            ctx2d.fill();

            ctx2d.beginPath();
            ctx2d.arc(cx - sr * 0.22, cy - 0.9 + p * 0.5 - sr * 0.22, sr * 0.48, 0, Math.PI * 2);
            ctx2d.fillStyle = lp.rim;
            ctx2d.globalAlpha = 0.55;
            ctx2d.fill();
            ctx2d.globalAlpha = 1;

            if (p > 0.05) {
              roundRectPath(ctx2d, x, y + drop, box, box, 5);
              ctx2d.fillStyle = 'rgba(20, 83, 45, ' + (p * 0.18).toFixed(3) + ')';
              ctx2d.fill();
            }
          } else if (activeStyle === 'mc-grass') {
            ctx2d.fillStyle = '#5C371D';
            ctx2d.fillRect(x, y, box, box + maxDepth);
            if (p > 0.02) {
              ctx2d.fillStyle = '#7C4D2B';
              ctx2d.fillRect(x + 1, y + 1, box - 2, drop + 2);
            }
            ctx2d.fillStyle = '#7C4D2B';
            ctx2d.fillRect(x, y + drop, box, box + Math.max(0, maxDepth - drop));

            var sprite = mcSprites[cell.variant];
            if (sprite) {
              var prevSmooth = ctx2d.imageSmoothingEnabled;
              ctx2d.imageSmoothingEnabled = false;
              ctx2d.drawImage(sprite, Math.round(x), Math.round(y + drop), Math.round(box), Math.round(box));
              ctx2d.imageSmoothingEnabled = prevSmooth;
            }
            if (p > 0.04) {
              ctx2d.fillStyle = 'rgba(20, 83, 45, ' + (p * 0.24).toFixed(3) + ')';
              ctx2d.fillRect(x, y + drop, box, box);
            }
          } else {
            // 'pixels': original multi-shade emerald keycap pixels
            var pp = cell.pPal;
            roundRectPath(ctx2d, x, y + 1.5, box, box + maxDepth - 1.5, 7);
            ctx2d.fillStyle = 'rgba(5, 150, 105, 0.16)';
            ctx2d.fill();

            if (maxDepth - drop > 0.35) {
              roundRectPath(ctx2d, x, y + drop, box, box + (maxDepth - drop), 7);
              ctx2d.fillStyle = pp.side;
              ctx2d.fill();
            }

            roundRectPath(ctx2d, x, y + drop, box, box, 7);
            ctx2d.fillStyle = p > 0.12 ? pp.press : pp.top;
            ctx2d.fill();

            ctx2d.strokeStyle = p > 0.15 ? 'rgba(6, 95, 70, 0.32)' : 'rgba(255, 255, 255, 0.68)';
            ctx2d.lineWidth = 1;
            ctx2d.stroke();

            if (p > 0.05) {
              roundRectPath(ctx2d, x, y + drop, box, box, 7);
              ctx2d.fillStyle = 'rgba(6, 95, 70, ' + (p * 0.20).toFixed(3) + ')';
              ctx2d.fill();
            }
          }
        }
      }
    }

    function pressCell2d(idx, strength, playAudio) {
      if (idx < 0 || idx >= cells.length) return;
      var cell = cells[idx];
      cell.press = Math.max(cell.press, 0.32 * strength);
      cell.vel = Math.max(cell.vel, reduced ? 0 : 12 * strength);
      if (reduced) cell.press = 0.9 * strength;
      needsDraw2d = true;
      if (playAudio) {
        var c = idx % cols;
        playPressSound(activeStyle, (c + 0.5) / Math.max(1, cols), cell.seed, strength, 0, false);
      }
    }

    function spawnWave2d(col, row) {
      waves2d.push({
        cx: col,
        cy: row,
        age: 0,
        speed: 13.0,
        maxR: 9.5,
        band: 1.25,
        lastRing: -1,
        normX: (col + 0.5) / Math.max(1, cols)
      });
      if (waves2d.length > 6) waves2d.shift();
    }

    /* ---------- 3D Voxel Grass Renderer (Three.js Static Grid, Uniform Green + Click Wave) ---------- */
    var voxel = null;
    function initVoxelGrass() {
      if (voxel || !canvas3d || typeof THREE === 'undefined') return;
      var renderer;
      try {
        renderer = new THREE.WebGLRenderer({ canvas: canvas3d, antialias: true, alpha: true });
      } catch (e) { return; }
      renderer.shadowMap.enabled = true;
      renderer.shadowMap.type = THREE.PCFSoftShadowMap;

      var GRID = 27, CUBE_W = 0.921, CUBE_H = 2.8, GAP = 0.014;
      var SPACING = CUBE_W + GAP;
      var BOUNDS = GRID * SPACING;
      var count = GRID * GRID;

      var scene = new THREE.Scene();
      var camera = new THREE.PerspectiveCamera(38, 1.5, 0.1, 300);

      function fitCam() {
        var w = canvas3d.clientWidth || heroStage.clientWidth || 1200;
        var h = canvas3d.clientHeight || heroStage.clientHeight || 700;
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
        var vFov = THREE.MathUtils.degToRad(camera.fov) * 0.5;
        var hFov = Math.atan(Math.tan(vFov) * camera.aspect);
        var half = BOUNDS * 0.5;
        var dist = Math.min(half / Math.tan(vFov), half / Math.tan(hFov)) * 0.84 + CUBE_H * 0.45;
        var alpha = 0.24;
        var camY = dist * Math.cos(alpha);
        // Snap camera Z to a row center so the view ray never plunges straight down a row gap into dirtCol
        var camZ = Math.round((dist * Math.sin(alpha)) / SPACING) * SPACING;
        camera.position.set(0, camY, camZ);
        camera.up.set(0, 0, -1);
        camera.lookAt(0, CUBE_H * 0.2, 0);
      }

      scene.background = new THREE.Color('#389E46');
      scene.add(new THREE.AmbientLight(0xffffff, 0.86));
      var sun = new THREE.DirectionalLight(0xfef9c3, 1.22);
      sun.position.set(-14, 22, 10);
      sun.castShadow = true;
      sun.shadow.mapSize.width = 1024;
      sun.shadow.mapSize.height = 1024;
      sun.shadow.camera.near = 4;
      sun.shadow.camera.far = 54;
      var sCamR = BOUNDS * 0.62;
      sun.shadow.camera.left = -sCamR;
      sun.shadow.camera.right = sCamR;
      sun.shadow.camera.top = sCamR;
      sun.shadow.camera.bottom = -sCamR;
      sun.shadow.bias = -0.0012;
      sun.shadow.normalBias = 0.035;
      scene.add(sun);
      var bounce = new THREE.DirectionalLight(0x86efac, 0.52);
      bounce.position.set(12, 10, -10);
      scene.add(bounce);

      var geo = new THREE.BoxGeometry(CUBE_W, CUBE_H, CUBE_W);
      var pressArr = new Float32Array(count);
      var velArr = new Float32Array(count);
      var seedArr = new Float32Array(count);
      var pressAttr = new THREE.InstancedBufferAttribute(pressArr, 1);
      var seedAttr = new THREE.InstancedBufferAttribute(seedArr, 1);
      geo.setAttribute('aPress', pressAttr);
      geo.setAttribute('aSeed', seedAttr);

      var mat = new THREE.MeshPhongMaterial({ color: 0xffffff, shininess: 18 });
      mat.onBeforeCompile = function (shader) {
        shader.vertexShader = shader.vertexShader
          .replace('#include <common>', [
            '#include <common>',
            'attribute float aPress;',
            'attribute float aSeed;',
            'varying float vSeed;',
            'varying float vPress;',
            'varying float vLocalY;',
            'varying float vTopFace;',
            'varying vec2 vFaceUv;'
          ].join('\n'))
          .replace('#include <begin_vertex>', [
            '#include <begin_vertex>',
            'vSeed = aSeed;',
            'vPress = aPress;',
            'vLocalY = position.y;',
            'vTopFace = normal.y;',
            'vFaceUv = uv;',
            'transformed.y -= aPress * 0.88;'
          ].join('\n'));

        shader.fragmentShader = shader.fragmentShader
          .replace('#include <common>', [
            '#include <common>',
            'varying float vSeed;',
            'varying float vPress;',
            'varying float vLocalY;',
            'varying float vTopFace;',
            'varying vec2 vFaceUv;'
          ].join('\n'))
          .replace('#include <color_fragment>', [
            '#include <color_fragment>',
            'vec3 grassA = vec3(0.30, 0.78, 0.34);',
            'vec3 grassB = vec3(0.13, 0.65, 0.28);',
            'vec3 grassC = vec3(0.42, 0.85, 0.39);',
            'vec3 dirtCol = vec3(0.49, 0.30, 0.17);',
            'vec3 topCol = mix(grassA, grassB, vSeed);',
            'topCol = mix(topCol, grassC, smoothstep(0.65, 0.95, vSeed));',
            'float isGrassCap = step(0.74, vLocalY) + step(0.5, vTopFace);',
            'vec3 baseCol = mix(dirtCol, topCol, clamp(isGrassCap, 0.0, 1.0));',
            'float edgeDist = min(min(vFaceUv.x, 1.0 - vFaceUv.x), min(vFaceUv.y, 1.0 - vFaceUv.y));',
            'float edgeAo = mix(0.86, 1.0, smoothstep(0.0, 0.14, edgeDist));',
            'float sideShade = mix(0.82, 1.0, clamp(step(0.5, vTopFace) + smoothstep(0.45, 1.4, vLocalY) * 0.55, 0.0, 1.0));',
            'baseCol *= edgeAo * sideShade;',
            'diffuseColor.rgb = mix(baseCol, baseCol * 0.65, clamp(vPress, 0.0, 1.0));'
          ].join('\n'));
      };

      var depthMat = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking });
      depthMat.onBeforeCompile = function (shader) {
        shader.vertexShader = shader.vertexShader
          .replace('#include <common>', [
            '#include <common>',
            'attribute float aPress;'
          ].join('\n'))
          .replace('#include <begin_vertex>', [
            '#include <begin_vertex>',
            'transformed.y -= aPress * 0.88;'
          ].join('\n'));
      };

      var mesh = new THREE.InstancedMesh(geo, mat, count);
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      mesh.customDepthMaterial = depthMat;
      var dummy = new THREE.Object3D();
      var offset = ((GRID - 1) * SPACING) * 0.5;
      for (var i = 0; i < GRID; i++) {
        for (var j = 0; j < GRID; j++) {
          var idx = i * GRID + j;
          var x = i * SPACING - offset;
          var z = j * SPACING - offset;
          dummy.position.set(x, 0, z);
          dummy.updateMatrix();
          mesh.setMatrixAt(idx, dummy.matrix);
          seedArr[idx] = hashCell(i, j);
        }
      }
      mesh.instanceMatrix.needsUpdate = true;
      seedAttr.needsUpdate = true;
      scene.add(mesh);

      var rayPlane = new THREE.Mesh(
        new THREE.PlaneGeometry(BOUNDS * 1.4, BOUNDS * 1.4),
        new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, visible: false })
      );
      rayPlane.rotation.x = -Math.PI / 2;
      rayPlane.position.y = CUBE_H * 0.5;
      rayPlane.updateMatrixWorld(true);

      var raycaster = new THREE.Raycaster();
      var pointerNDC = new THREE.Vector2();

      function resize3d() {
        var w = Math.max(1, canvas3d.clientWidth || heroStage.clientWidth);
        var h = Math.max(1, canvas3d.clientHeight || heroStage.clientHeight);
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
        renderer.setSize(w, h, false);
        fitCam();
      }
      resize3d();

      voxel = {
        GRID: GRID,
        SPACING: SPACING,
        offset: offset,
        count: count,
        pressArr: pressArr,
        velArr: velArr,
        pressAttr: pressAttr,
        rayPlane: rayPlane,
        raycaster: raycaster,
        pointerNDC: pointerNDC,
        camera: camera,
        scene: scene,
        renderer: renderer,
        hovered: -1,
        waves: [],
        dirty: true,
        resize: resize3d
      };
    }

    function hitVoxel(e, strength, isClick) {
      if (!voxel || activeStyle !== 'voxel-grass') return;
      var rect = canvas3d.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      var nx = (e.clientX - rect.left) / rect.width;
      voxel.pointerNDC.set(nx * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
      voxel.raycaster.setFromCamera(voxel.pointerNDC, voxel.camera);
      var hits = voxel.raycaster.intersectObject(voxel.rayPlane);
      if (!hits.length) {
        voxel.hovered = -1;
        return;
      }
      var p = hits[0].point;
      var col = Math.round((p.x + voxel.offset) / voxel.SPACING);
      var row = Math.round((p.z + voxel.offset) / voxel.SPACING);
      if (col < 0 || col >= voxel.GRID || row < 0 || row >= voxel.GRID) {
        voxel.hovered = -1;
        return;
      }
      var idx = col * voxel.GRID + row;
      if (isClick) {
        voxel.hovered = idx;
        voxel.pressArr[idx] = Math.max(voxel.pressArr[idx], 0.48);
        voxel.velArr[idx] = reduced ? 0 : 14 * strength;
        voxel.waves.push({
          cx: col,
          cy: row,
          age: 0,
          speed: 12.0,
          maxR: 9.0,
          band: 1.25,
          lastRing: -1,
          normX: nx
        });
        if (voxel.waves.length > 6) voxel.waves.shift();
        voxel.dirty = true;
      } else if (idx !== voxel.hovered) {
        voxel.hovered = idx;
        voxel.pressArr[idx] = Math.max(voxel.pressArr[idx], 0.38);
        voxel.velArr[idx] = reduced ? 0 : 12 * strength;
        voxel.dirty = true;
        playPressSound('voxel-grass', nx, ((col + row) % 6) / 6, strength, 0, false);
      }
    }

    /* ---------- Unified Pointer & Style Switcher ---------- */
    function handlePointerMove(e) {
      if (activeStyle === 'voxel-grass') {
        hitVoxel(e, 1.0, false);
        return;
      }
      var rect = canvas2d.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      var px = e.clientX - rect.left;
      var py = e.clientY - rect.top;
      var col = Math.floor((px - gridOffX) / cellSize);
      var row = Math.floor((py - gridOffY) / cellSize);
      if (col < 0 || col >= cols || row < 0 || row >= rows) {
        hovered2d = -1;
        return;
      }
      var idx = row * cols + col;
      if (idx !== hovered2d) {
        hovered2d = idx;
        pressCell2d(idx, 1.0, true);
      }
    }

    heroStage.addEventListener('pointermove', handlePointerMove, { passive: true });
    heroStage.addEventListener('pointerdown', function (e) {
      ensureAudioContext(true);
      if (e.target && typeof e.target.closest === 'function' && e.target.closest('a, button')) {
        return;
      }
      if (activeStyle === 'voxel-grass') {
        hitVoxel(e, 1.25, true);
        return;
      }
      var rect = canvas2d.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      var col = Math.floor((e.clientX - rect.left - gridOffX) / cellSize);
      var row = Math.floor((e.clientY - rect.top - gridOffY) / cellSize);
      if (col >= 0 && col < cols && row >= 0 && row < rows) {
        var idx = row * cols + col;
        hovered2d = idx;
        pressCell2d(idx, 1.25, false);
        spawnWave2d(col, row);
      }
    }, { passive: true });
    heroStage.addEventListener('pointerleave', function () {
      hovered2d = -1;
      if (voxel) voxel.hovered = -1;
    });

    function setGridStyle(styleName) {
      if (!STYLES[styleName]) return;
      activeStyle = styleName;
      styleBtns.forEach(function (btn) {
        var on = btn.getAttribute('data-grid-style') === styleName;
        btn.classList.toggle('is-active', on);
        btn.setAttribute('aria-checked', String(on));
      });
      if (hintEl) hintEl.textContent = STYLES[styleName];

      if (styleName === 'voxel-grass') {
        canvas2d.hidden = true;
        if (canvas3d) {
          canvas3d.hidden = false;
          initVoxelGrass();
          if (voxel) {
            voxel.resize();
            voxel.dirty = true;
          }
        }
      } else {
        if (canvas3d) canvas3d.hidden = true;
        canvas2d.hidden = false;
        needsDraw2d = true;
      }
    }

    styleBtns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        ensureAudioContext(true);
        setGridStyle(btn.getAttribute('data-grid-style'));
        playPressSound(activeStyle, 0.5, 0.45, 1.0, 0, true);
      });
    });

    onWin('resize', function () {
      rebuildGrid2d();
      if (voxel) voxel.resize();
    });
    rebuildGrid2d();
    setGridStyle('voxel-grass');

    var inHero = true, lastNow = nowFn();
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (entries) { inHero = entries[0].isIntersecting; }, { rootMargin: '120px' }).observe(heroStage);
    }

    function stepGrid(now) {
      var dt = Math.min((now - lastNow) / 1000, 0.05);
      lastNow = now;
      if (inHero && !document.hidden) {
        if (activeStyle === 'voxel-grass' && voxel) {
          for (var w3 = voxel.waves.length - 1; w3 >= 0; w3--) {
            var wv3 = voxel.waves[w3];
            wv3.age += dt;
            var r3 = wv3.age * wv3.speed;
            var ring3 = Math.floor(r3);
            if (ring3 > wv3.lastRing && ring3 <= wv3.maxR) {
              wv3.lastRing = ring3;
              playRingCascadeSound('voxel-grass', wv3.normX, ring3, wv3.maxR);
            }
            if (r3 > wv3.maxR + wv3.band) voxel.waves.splice(w3, 1);
          }

          var moving3d = false;
          for (var vi = 0; vi < voxel.count; vi++) {
            var vt = vi === voxel.hovered ? 0.85 : 0;
            if (voxel.waves.length) {
              var vc = Math.floor(vi / voxel.GRID);
              var vr = vi % voxel.GRID;
              for (var k3 = 0; k3 < voxel.waves.length; k3++) {
                var wObj3 = voxel.waves[k3];
                var rad3 = wObj3.age * wObj3.speed;
                var d3 = Math.hypot(vc - wObj3.cx, vr - wObj3.cy);
                var diff3 = Math.abs(d3 - rad3);
                if (diff3 < wObj3.band && d3 <= wObj3.maxR) {
                  var fall3 = Math.max(0.28, 1.0 - (d3 / wObj3.maxR) * 0.65);
                  var waveT3 = Math.cos((diff3 / wObj3.band) * Math.PI * 0.5) * fall3;
                  if (waveT3 > vt) vt = waveT3;
                }
              }
            }

            if (reduced) {
              if (Math.abs(voxel.pressArr[vi] - vt) > 0.001) {
                voxel.pressArr[vi] = vt;
                moving3d = true;
              }
            } else if (voxel.pressArr[vi] > 0.001 || Math.abs(voxel.velArr[vi]) > 0.001 || vt > 0) {
              var acc3 = (vt - voxel.pressArr[vi]) * 180 - voxel.velArr[vi] * 18;
              voxel.velArr[vi] += acc3 * dt;
              voxel.pressArr[vi] = Math.max(0, Math.min(1.05, voxel.pressArr[vi] + voxel.velArr[vi] * dt));
              if (vt === 0 && voxel.pressArr[vi] < 0.002 && Math.abs(voxel.velArr[vi]) < 0.01) {
                voxel.pressArr[vi] = 0;
                voxel.velArr[vi] = 0;
              } else {
                moving3d = true;
              }
            }
          }
          if (moving3d || voxel.dirty) {
            voxel.pressAttr.needsUpdate = true;
            voxel.renderer.render(voxel.scene, voxel.camera);
            voxel.dirty = false;
          }
        } else {
          for (var w2 = waves2d.length - 1; w2 >= 0; w2--) {
            var wv2 = waves2d[w2];
            wv2.age += dt;
            var r2 = wv2.age * wv2.speed;
            var ring2 = Math.floor(r2);
            if (ring2 > wv2.lastRing && ring2 <= wv2.maxR) {
              wv2.lastRing = ring2;
              playRingCascadeSound(activeStyle, wv2.normX, ring2, wv2.maxR);
            }
            if (r2 > wv2.maxR + wv2.band) waves2d.splice(w2, 1);
          }

          var moving2d = false;
          for (var i = 0; i < cells.length; i++) {
            var cell = cells[i];
            var target = i === hovered2d ? 0.82 : 0;
            if (waves2d.length) {
              var cc = i % cols;
              var cr = Math.floor(i / cols);
              for (var k2 = 0; k2 < waves2d.length; k2++) {
                var wObj2 = waves2d[k2];
                var rad2 = wObj2.age * wObj2.speed;
                var d2 = Math.hypot(cc - wObj2.cx, cr - wObj2.cy);
                var diff2 = Math.abs(d2 - rad2);
                if (diff2 < wObj2.band && d2 <= wObj2.maxR) {
                  var fall2 = Math.max(0.28, 1.0 - (d2 / wObj2.maxR) * 0.65);
                  var waveT2 = Math.cos((diff2 / wObj2.band) * Math.PI * 0.5) * fall2;
                  if (waveT2 > target) target = waveT2;
                }
              }
            }

            if (reduced) {
              if (Math.abs(cell.press - target) > 0.001) {
                cell.press = target;
                moving2d = true;
              }
            } else if (cell.press > 0.001 || Math.abs(cell.vel) > 0.001 || target > 0) {
              var acc = (target - cell.press) * 210 - cell.vel * 20;
              cell.vel += acc * dt;
              cell.press = Math.max(0, Math.min(1.05, cell.press + cell.vel * dt));
              if (target === 0 && cell.press < 0.002 && Math.abs(cell.vel) < 0.01) {
                cell.press = 0;
                cell.vel = 0;
              } else {
                moving2d = true;
              }
            }
          }
          if (moving2d || needsDraw2d) {
            draw2d();
            needsDraw2d = false;
          }
        }
      }
      raf(stepGrid);
    }
    raf(stepGrid);
  })();

  /* 3. FlipFadeText + CursorCard Floating Previews + ElasticStack + StatsCounter */
  (function initHeroExtras() {
    var flipEl = document.getElementById('v14-flip-word');
    var words = ['ZERO EXTRA SPACE', 'TAIL-TO-HEAD', 'CRASH-SAFE', '100% OFFLINE'];
    var wi = 0;
    // Lock the pill to the widest word so the hero never reflows when words swap.
    function lockFlipWidth() {
      if (!flipEl) return;
      var cur = flipEl.textContent, max = 0, maxH = 0;
      flipEl.style.minWidth = ''; flipEl.style.minHeight = '';
      words.forEach(function (w) { flipEl.textContent = w; var r = flipEl.getBoundingClientRect(); max = Math.max(max, r.width); maxH = Math.max(maxH, r.height); });
      flipEl.textContent = cur;
      flipEl.style.minWidth = Math.ceil(max) + 'px'; flipEl.style.minHeight = Math.ceil(maxH) + 'px';
    }
    lockFlipWidth();
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(lockFlipWidth);
    window.addEventListener('resize', lockFlipWidth);
    if (flipEl && !reduced) {
      setInterval(function () {
        flipEl.classList.add('is-swapping');
        setTimeout(function () {
          wi = (wi + 1) % words.length;
          flipEl.textContent = words[wi];
          flipEl.classList.remove('is-swapping');
        }, 240);
      }, 2800);
    }

    var card = document.getElementById('v14-cursor-card');
    var cpTag = document.getElementById('cp-tag');
    var cpTitle = document.getElementById('cp-title');
    var cpDesc = document.getElementById('cp-desc');
    document.querySelectorAll('.cursor-term').forEach(function (term) {
      function show(e) {
        if (!card) return;
        if (cpTag) cpTag.textContent = term.getAttribute('data-preview-tag') || '';
        if (cpTitle) cpTitle.textContent = term.getAttribute('data-preview-title') || '';
        if (cpDesc) cpDesc.textContent = term.getAttribute('data-preview-desc') || '';
        card.hidden = false;
        if (e && e.clientX) {
          card.style.transform = 'translate(' + Math.min(window.innerWidth - 270, Math.max(12, e.clientX - 128)) + 'px,' + (e.clientY + 20) + 'px)';
        } else {
          var r = term.getBoundingClientRect();
          card.style.transform = 'translate(' + Math.min(window.innerWidth - 270, Math.max(12, r.left)) + 'px,' + (r.bottom + 8) + 'px)';
        }
      }
      term.addEventListener('pointerenter', show);
      term.addEventListener('pointermove', show);
      term.addEventListener('focus', show);
      term.addEventListener('pointerleave', function () { if (card) card.hidden = true; });
      term.addEventListener('blur', function () { if (card) card.hidden = true; });
    });

    var stackItems = document.querySelectorAll('.elastic-item');
    var stackRead = document.getElementById('v14-elastic-readout');
    stackItems.forEach(function (item) {
      function activate() {
        stackItems.forEach(function (x) { x.classList.remove('is-active'); });
        item.classList.add('is-active');
        if (stackRead) stackRead.textContent = item.getAttribute('data-es-name') || '';
      }
      item.addEventListener('mouseenter', activate);
      item.addEventListener('click', activate);
    });

    function animateCounter(el) {
      if (el.dataset.counted) return;
      el.dataset.counted = '1';
      var target = parseFloat(el.getAttribute('data-counter-target') || '0');
      var decimals = parseInt(el.getAttribute('data-counter-decimals') || '0', 10);
      var suffix = el.getAttribute('data-counter-suffix') || '';
      if (reduced) { el.textContent = target.toFixed(decimals) + suffix; return; }
      var start = performance.now();
      function step(now) {
        var p = Math.min(1, (now - start) / 1000);
        var eased = 1 - Math.pow(1 - p, 3);
        el.textContent = (target * eased).toFixed(decimals) + suffix;
        if (p < 1) requestAnimationFrame(step);
      }
      requestAnimationFrame(step);
    }
    var counters = document.querySelectorAll('[data-counter-target]');
    if ('IntersectionObserver' in window) {
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting) return;
          animateCounter(entry.target);
          io.unobserve(entry.target);
        });
      }, { threshold: 0.25 });
      counters.forEach(function (c) { io.observe(c); });
    } else {
      counters.forEach(animateCounter);
    }
  })();

  /* 4. Cinema Video + Sound Toggle + Theater Modal */
  (function initVideo() {
    var vid = document.getElementById('v14-demo-video');
    var modalVid = document.getElementById('v14-modal-video');
    var fab = document.getElementById('v14-sound-fab');
    var svg = document.getElementById('v14-sound-svg');
    var label = document.getElementById('v14-sound-label');
    var playBtn = document.getElementById('v14-play-btn');
    var muteBtn = document.getElementById('v14-mute-btn');
    var theaterBtn = document.getElementById('v14-theater-btn');
    var dialog = document.getElementById('v14-cinema-dialog');
    var modalSound = document.getElementById('v14-modal-sound');
    var modalClose = document.getElementById('v14-modal-close');

    function syncMute(muted) {
      if (vid) vid.muted = muted;
      if (modalVid) modalVid.muted = muted;
      if (svg) {
        svg.innerHTML = muted
          ? '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><line x1="23" y1="9" x2="17" y2="15"/><line x1="17" y1="9" x2="23" y2="15"/>'
          : '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/>';
      }
      if (fab) fab.classList.toggle('is-unmuted', !muted);
      if (label) label.textContent = muted ? 'Muted \u00b7 Tap for SFX' : 'SFX On \u00b7 Tap to Mute';
      if (muteBtn) { muteBtn.textContent = muted ? 'Unmute SFX' : 'Mute SFX'; muteBtn.classList.toggle('is-unmuted', !muted); }
      if (modalSound) modalSound.textContent = muted ? 'Unmute SFX' : 'Mute SFX';
    }
    function toggleMute() { syncMute(vid ? !vid.muted : false); }
    if (fab) fab.addEventListener('click', toggleMute);
    if (muteBtn) muteBtn.addEventListener('click', toggleMute);
    if (modalSound) modalSound.addEventListener('click', toggleMute);

    if (playBtn && vid) {
      playBtn.addEventListener('click', function () {
        if (vid.paused) { vid.play().catch(function () {}); playBtn.textContent = 'Pause'; }
        else { vid.pause(); playBtn.textContent = 'Play'; }
      });
    }
    if (theaterBtn && dialog && modalVid) {
      theaterBtn.addEventListener('click', function () {
        if (vid) modalVid.currentTime = vid.currentTime;
        if (typeof dialog.showModal === 'function') dialog.showModal();
        else dialog.setAttribute('open', '');
        modalVid.play().catch(function () {});
      });
    }
    if (modalClose && dialog && modalVid) {
      modalClose.addEventListener('click', function () {
        modalVid.pause();
        if (typeof dialog.close === 'function') dialog.close();
        else dialog.removeAttribute('open');
      });
    }
    if (dialog && modalVid) {
      dialog.addEventListener('click', function (e) { if (e.target === dialog) { modalVid.pause(); dialog.close(); } });
      dialog.addEventListener('close', function () { modalVid.pause(); });
    }
  })();

  /* 5. Interactive Storage Lab + Daylight 3D SSD Vault + Split Wiper */
  (function initStorageLab() {
    var archSize = 100, freeSize = 12, simMode = 'zero', simProgress = 0, simPaused = false, lastTime = nowFn();
    var zeroBtn = document.getElementById('v14-sim-zero');
    var stdBtn = document.getElementById('v14-sim-std');
    var badge = document.getElementById('v14-sim-badge');
    var fnameEl = document.getElementById('v14-sim-fname');
    var pctEl = document.getElementById('v14-sim-pct');
    var segExt = document.getElementById('v14-seg-ext');
    var segArch = document.getElementById('v14-seg-arch');
    var barErr = document.getElementById('v14-bar-err');
    var valExt = document.getElementById('v14-val-ext');
    var valArch = document.getElementById('v14-val-arch');
    var valFree = document.getElementById('v14-val-free');
    var chartRead = document.getElementById('v14-chart-readout');
    var flatArea = document.getElementById('v14-flat-area');
    var flatLine = document.getElementById('v14-flat-line');
    var flatDot = document.getElementById('v14-flat-dot');
    var archSlider = document.getElementById('v14-arch-slider');
    var freeSlider = document.getElementById('v14-free-slider');
    var archOut = document.getElementById('v14-arch-out');
    var freeOut = document.getElementById('v14-free-out');

    function setSimMode(m) {
      simMode = m; simProgress = 0;
      if (zeroBtn) { zeroBtn.classList.toggle('is-active', m === 'zero'); zeroBtn.setAttribute('aria-pressed', String(m === 'zero')); }
      if (stdBtn) { stdBtn.classList.toggle('is-active', m === 'std'); stdBtn.setAttribute('aria-pressed', String(m === 'std')); }
    }
    if (zeroBtn) zeroBtn.addEventListener('click', function () { setSimMode('zero'); });
    if (stdBtn) stdBtn.addEventListener('click', function () { setSimMode('std'); });

    document.querySelectorAll('.chip-btn[data-arch]').forEach(function (chip) {
      chip.addEventListener('click', function () {
        document.querySelectorAll('.chip-btn[data-arch]').forEach(function (c) { c.classList.remove('is-active'); });
        chip.classList.add('is-active');
        archSize = parseFloat(chip.getAttribute('data-arch'));
        freeSize = parseFloat(chip.getAttribute('data-free'));
        if (archSlider) archSlider.value = String(archSize);
        if (freeSlider) freeSlider.value = String(freeSize);
        if (archOut) archOut.textContent = archSize + ' GB';
        if (freeOut) freeOut.textContent = freeSize + ' GB';
        if (fnameEl) fnameEl.textContent = chip.getAttribute('data-name') || 'Archive.zip';
        simProgress = 0;
      });
    });

    if (archSlider) archSlider.addEventListener('input', function () { archSize = parseFloat(archSlider.value); if (archOut) archOut.textContent = archSize + ' GB'; simProgress = 0; });
    if (freeSlider) freeSlider.addEventListener('input', function () { freeSize = parseFloat(freeSlider.value); if (freeOut) freeOut.textContent = freeSize + ' GB'; simProgress = 0; });

    var pauseBtn = document.getElementById('v14-sim-pause');
    var replayBtn = document.getElementById('v14-sim-replay');
    if (pauseBtn) pauseBtn.addEventListener('click', function () { simPaused = !simPaused; pauseBtn.textContent = simPaused ? 'Resume' : 'Pause'; });
    if (replayBtn) replayBtn.addEventListener('click', function () { simProgress = 0; simPaused = false; if (pauseBtn) pauseBtn.textContent = 'Pause'; });

    function stepSim(now) {
      var dt = Math.min((now - lastTime) / 1000, 0.05);
      lastTime = now;
      if (!simPaused && !reduced) {
        simProgress += dt * 0.22;
        if (simProgress > 1.25) simProgress = 0;
      }
      var p = Math.min(1, reduced ? 0.65 : simProgress);
      var cap = archSize + freeSize;
      var ext = p * archSize;
      var archLeft = simMode === 'zero' ? (1 - p) * archSize : archSize;
      var failRatio = freeSize / Math.max(1, archSize);
      var choked = simMode === 'std' && p >= failRatio;
      var shownExt = choked ? freeSize : ext;
      var freeNow = Math.max(0, cap - shownExt - archLeft);

      if (segExt) {
        var extPct = (shownExt / cap) * 100;
        segExt.style.width = extPct.toFixed(1) + '%';
        var extLbl = segExt.querySelector('span');
        if (extLbl) extLbl.style.opacity = segExt.clientWidth < 68 ? '0' : '1';
      }
      if (segArch) {
        var archPct = (archLeft / cap) * 100;
        segArch.style.width = archPct.toFixed(1) + '%';
        var archLbl = segArch.querySelector('span');
        if (archLbl) archLbl.style.opacity = segArch.clientWidth < 60 ? '0' : '1';
      }
      if (barErr) {
        barErr.hidden = !choked;
        if (choked) barErr.textContent = 'Drive Full — Standard extractor needs ' + Math.max(1, Math.round(archSize - freeSize)) + ' GB more!';
      }
      if (pctEl) pctEl.textContent = choked ? 'Failed at ' + Math.round(failRatio * 100) + '%' : 'Unpacking ' + Math.round(p * 100) + '%';
      if (valExt) valExt.textContent = shownExt.toFixed(1) + ' GB';
      if (valArch) valArch.textContent = archLeft.toFixed(1) + ' GB';
      if (valFree) valFree.textContent = freeNow.toFixed(1) + ' GB';
      if (badge) {
        badge.className = 'status-badge ' + (choked ? 'is-danger' : 'is-safe');
        badge.textContent = choked ? 'Drive Full · 0.0 GB left' : 'Safe · ' + freeNow.toFixed(1) + ' GB flat';
      }

      if (flatLine && flatArea && flatDot && chartRead) {
        var xEnd = Math.max(4, Math.min(556, p * 556));
        if (simMode === 'zero') {
          flatLine.setAttribute('d', 'M0,24 L' + xEnd.toFixed(1) + ',24');
          flatLine.setAttribute('stroke', '#059669');
          flatArea.setAttribute('d', 'M0,24 L' + xEnd.toFixed(1) + ',24 L' + xEnd.toFixed(1) + ',68 L0,68 Z');
          flatArea.setAttribute('fill', 'rgba(5,150,105,0.18)');
          flatDot.setAttribute('cx', xEnd.toFixed(1));
          flatDot.setAttribute('cy', '24');
          flatDot.setAttribute('fill', '#059669');
          chartRead.textContent = 'Locked flat at ' + freeSize.toFixed(1) + ' GB';
        } else {
          var dropX = Math.min(xEnd, failRatio * 556);
          var dropY = 24 + (Math.min(p, failRatio) / Math.max(0.01, failRatio)) * 42;
          flatLine.setAttribute('d', 'M0,24 L' + dropX.toFixed(1) + ',' + dropY.toFixed(1));
          flatLine.setAttribute('stroke', '#DC2626');
          flatArea.setAttribute('d', 'M0,24 L' + dropX.toFixed(1) + ',' + dropY.toFixed(1) + ' L' + dropX.toFixed(1) + ',68 L0,68 Z');
          flatArea.setAttribute('fill', 'rgba(220,38,38,0.18)');
          flatDot.setAttribute('cx', dropX.toFixed(1));
          flatDot.setAttribute('cy', dropY.toFixed(1));
          flatDot.setAttribute('fill', '#DC2626');
          chartRead.textContent = choked ? 'Crashed at 0.0 GB free' : 'Draining: ' + freeNow.toFixed(1) + ' GB left';
        }
      }
      raf(stepSim);
    }
    if (zeroBtn || stdBtn || segExt || flatLine) raf(stepSim);

    /* Daylight 3D SSD Vault */
    var vaultCanvas = document.getElementById('v14-three-canvas');
    var vaultBox = document.getElementById('v14-three-box');
    var v3Zero = document.getElementById('v14-3d-zero');
    var v3Std = document.getElementById('v14-3d-std');
    var v3Pause = document.getElementById('v14-3d-pause');
    var v3Note = document.getElementById('v14-3d-note');

    if (vaultCanvas && vaultBox && typeof THREE !== 'undefined') {
      var vRenderer;
      try { vRenderer = new THREE.WebGLRenderer({ canvas: vaultCanvas, antialias: true, alpha: true }); }
      catch (e) { vRenderer = null; }
      if (vRenderer) {
        var vScene = new THREE.Scene();
        var vCam = new THREE.PerspectiveCamera(42, 1.4, 0.1, 100);
        vCam.position.set(0, 3.2, 7.6);
        vCam.lookAt(0, 0, 0);

        vScene.add(new THREE.AmbientLight(0xffffff, 1.0));
        var dLight = new THREE.DirectionalLight(0x93c5fd, 1.1);
        dLight.position.set(5, 8, 6);
        vScene.add(dLight);

        var rootGrp = new THREE.Group();
        vScene.add(rootGrp);

        var cage = new THREE.LineSegments(
          new THREE.EdgesGeometry(new THREE.BoxGeometry(4.2, 2.6, 2.6)),
          new THREE.LineBasicMaterial({ color: 0x0284c7, transparent: true, opacity: 0.65 })
        );
        rootGrp.add(cage);

        var cubes = [];
        var cGeo = new THREE.BoxGeometry(0.46, 0.46, 0.46);
        for (var ix = 0; ix < 6; ix++) {
          for (var iy = 0; iy < 3; iy++) {
            for (var iz = 0; iz < 3; iz++) {
              var cMat = new THREE.MeshStandardMaterial({ color: 0x2563eb, roughness: 0.28, metalness: 0.15 });
              var c = new THREE.Mesh(cGeo, cMat);
              var bx = -1.5 + ix * 0.6, by = -0.65 + iy * 0.65, bz = -0.65 + iz * 0.65;
              c.position.set(bx, by, bz);
              c.userData = { bx: bx, by: by, bz: bz };
              rootGrp.add(c);
              cubes.push(c);
            }
          }
        }

        var vMode = 'zero', vPaused = false, vTime = 0, dragging = false, px = 0, py = 0, rotY = 0.45, rotX = 0.18;
        vaultBox.addEventListener('pointerdown', function (e) { dragging = true; px = e.clientX; py = e.clientY; });
        window.addEventListener('pointerup', function () { dragging = false; });
        window.addEventListener('pointermove', function (e) {
          if (!dragging) return;
          rotY += (e.clientX - px) * 0.008;
          rotX = Math.max(-0.7, Math.min(0.7, rotX + (e.clientY - py) * 0.006));
          px = e.clientX; py = e.clientY;
        });

        if (v3Zero) v3Zero.addEventListener('click', function () {
          vMode = 'zero'; vTime = 0; v3Zero.classList.add('is-active'); if (v3Std) v3Std.classList.remove('is-active');
          if (v3Note) v3Note.textContent = 'Blue archive clusters transform inside the exact same drive footprint into emerald unpacked files — zero overflow.';
        });
        if (v3Std) v3Std.addEventListener('click', function () {
          vMode = 'std'; vTime = 0; v3Std.classList.add('is-active'); if (v3Zero) v3Zero.classList.remove('is-active');
          if (v3Note) v3Note.textContent = 'Standard extractors force every cube out simultaneously — overflowing the SSD chamber in red.';
        });
        if (v3Pause) v3Pause.addEventListener('click', function () { vPaused = !vPaused; v3Pause.textContent = vPaused ? 'Resume 3D' : 'Pause 3D'; });

        function resizeVault() {
          var w = Math.max(1, vaultBox.clientWidth), h = Math.max(1, vaultBox.clientHeight);
          vCam.aspect = w / h; vCam.updateProjectionMatrix();
          vRenderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
          vRenderer.setSize(w, h, false);
        }
        window.addEventListener('resize', resizeVault); resizeVault();

        function loopVault() {
          if (!vPaused && !reduced) { vTime += 0.009; if (!dragging) rotY += 0.0035; }
          var cycle = (vTime % 1.4) / 1.4, threshold = Math.floor(cycle * cubes.length);
          for (var i = 0; i < cubes.length; i++) {
            var m = cubes[i];
            if (vMode === 'zero') {
              var done = i <= threshold;
              m.material.color.setHex(done ? 0x059669 : 0x2563eb);
              m.position.set(m.userData.bx, m.userData.by, m.userData.bz);
              m.scale.setScalar(done ? 0.94 : 1.0);
            } else {
              var over = i <= threshold;
              m.material.color.setHex(over ? 0xdc2626 : 0x2563eb);
              var push = over ? 1.55 : 1.0;
              m.position.set(m.userData.bx * push, m.userData.by * push, m.userData.bz * push);
              m.scale.setScalar(1.0);
            }
          }
          cage.material.color.setHex(vMode === 'zero' ? 0x0284c7 : 0xdc2626);
          rootGrp.rotation.y = rotY; rootGrp.rotation.x = rotX;
          vRenderer.render(vScene, vCam);
          requestAnimationFrame(loopVault);
        }
        requestAnimationFrame(loopVault);
      }
    }

    var wipeRange = document.getElementById('v14-wipe-range');
    var wipeZero = document.getElementById('v14-wipe-zero');
    var wipeHandle = document.getElementById('v14-wipe-handle');
    var wipeReadout = document.getElementById('v14-wipe-readout');
    if (wipeRange && wipeZero && wipeHandle) {
      wipeRange.addEventListener('input', function () {
        var val = wipeRange.value;
        wipeZero.style.clipPath = 'inset(0 ' + (100 - val) + '% 0 0)';
        wipeHandle.style.left = val + '%';
        if (wipeReadout) wipeReadout.textContent = val + '% Split';
      });
    }
  })();

  /* 6. Interactive 3D Page-Flip Field Book */
  (function initBook() {
    var wrap = document.getElementById('v14-book-wrap');
    var cover = document.getElementById('v14-book-cover');
    var sheet1 = document.querySelector('.book-sheet[data-sheet="0"]');
    var sheet2 = document.querySelector('.book-sheet[data-sheet="1"]');
    var sheets = [sheet1, sheet2].filter(Boolean);
    var prevBtn = document.getElementById('v14-book-prev');
    var nextBtn = document.getElementById('v14-book-next');
    var resetBtn = document.getElementById('v14-book-reset');
    var closeBarBtn = document.getElementById('v14-book-close-bar');
    var statusEl = document.getElementById('v14-book-status');
    if (!wrap || !cover) return;

    // step: 0 = closed, 1 = cover open (showing page 01), 2 = page 01 flipped (showing 02), 3 = all flipped (showing 04)
    var step = 0;
    var labels = ['Cover Closed', 'Page 01 of 04', 'Page 02\u201303', 'Back Summary'];

    function sync() {
      var isOpen = step > 0;
      wrap.classList.toggle('is-open', isOpen);
      cover.classList.toggle('is-flipped', isOpen);
      cover.style.zIndex = isOpen ? '1' : '4';

      sheets.forEach(function (sh, idx) {
        var flipped = step >= idx + 2;
        sh.classList.toggle('is-flipped', flipped);
        sh.style.zIndex = flipped ? String(idx + 2) : String(3 - idx);
      });

      if (prevBtn) prevBtn.disabled = step === 0;
      if (nextBtn) {
        nextBtn.disabled = step === 3;
        nextBtn.textContent = step === 0 ? 'Open Cover \u2192' : step === 3 ? 'End of Book' : 'Next Page \u2192';
      }
      if (closeBarBtn) closeBarBtn.hidden = !isOpen;
      if (statusEl) statusEl.textContent = labels[step] || '';
    }

    cover.addEventListener('click', function () {
      step = step === 0 ? 1 : 0;
      sync();
    });
    sheets.forEach(function (sh, idx) {
      sh.addEventListener('click', function () {
        if (step === idx + 1) step = idx + 2;
        else if (step >= idx + 2) step = idx + 1;
        sync();
      });
    });
    if (prevBtn) prevBtn.addEventListener('click', function () { if (step > 0) { step--; sync(); } });
    if (nextBtn) nextBtn.addEventListener('click', function () { if (step < 3) { step++; sync(); } });
    if (resetBtn) resetBtn.addEventListener('click', function () { step = 0; sync(); });
    if (closeBarBtn) closeBarBtn.addEventListener('click', function () { step = 0; sync(); });
    sync();
  })();

  /* 7. Engine Architecture Bento */
  (function initBento() {
    var tileBg = document.getElementById('bento-tile-bg');
    if (tileBg) {
      var litSet = new Set([5, 14, 29, 41, 56, 72, 85, 99, 112, 127]);
      var html = '';
      for (var i = 0; i < 144; i++) html += '<span class="' + (litSet.has(i) ? 'is-lit' : '') + '"></span>';
      tileBg.innerHTML = html;
    }

    var formats = [
      { title: 'Tail-to-Head ZIP & ZIP64 Truncation', desc: 'Extracts members from archive tail backwards, flushes each file, then calls SetEndOfFile / ftruncate so the archive physically shrinks in lockstep.', badge: 'Built-in \u00b7 0.00 GB Extra' },
      { title: 'Crash-Safe RAR4 Store Progressive Unlink', desc: 'Streams split .part1.rar Store archives with HMAC journals, SHA-256 readback checks, and automatic deletion of completed intermediate parts.', badge: 'Built-in \u00b7 Sparse + Unlink' },
      { title: 'Conservative RAR5 Extent Scanner (v0.4.0)', desc: 'Maps conservative RAR5 member extents and verifies free space budgets upfront before extracting or reclaiming eligible blocks safely.', badge: 'v0.4.0 \u00b7 Preflight Verified' },
      { title: 'Guarded 7z Block Reclamation (v0.4.0 Beta)', desc: 'Maps validated independent 7z streams to archive files and punches sparse holes only after verified write + readback integrity checks pass.', badge: 'v0.4.0 \u00b7 Guarded Beta' },
      { title: 'Source-Preserving TAR / GZ / BZ2 / XZ', desc: 'Streams standard TAR family archives safely with upfront path-traversal checks and accurate filesystem headroom validation.', badge: 'Built-in \u00b7 Source Safe' }
    ];

    var chips = document.querySelectorAll('.bento-chip[data-bento-idx]');
    var cursor = document.getElementById('bento-cursor');
    var titleEl = document.getElementById('bento-format-title');
    var descEl = document.getElementById('bento-format-desc');
    var badgeEl = document.getElementById('bento-format-badge');
    var stops = ['15%', '32%', '50%', '68%', '84%'];

    chips.forEach(function (chip) {
      chip.addEventListener('click', function () {
        var idx = parseInt(chip.getAttribute('data-bento-idx'), 10);
        chips.forEach(function (c, i) { c.classList.toggle('is-selected', i === idx); c.setAttribute('aria-selected', String(i === idx)); });
        if (cursor) cursor.style.left = stops[idx] || '50%';
        var item = formats[idx];
        if (item) {
          if (titleEl) titleEl.textContent = item.title;
          if (descEl) descEl.textContent = item.desc;
          if (badgeEl) badgeEl.textContent = item.badge;
        }
      });
    });

    var pauseBtn = document.getElementById('bento-pause-btn');
    var pauseLbl = document.getElementById('bento-pause-label');
    var pauseDesc = document.getElementById('bento-pause-desc');
    if (pauseBtn && pauseLbl) {
      pauseBtn.addEventListener('click', function () {
        var next = pauseBtn.getAttribute('aria-pressed') !== 'true';
        pauseBtn.setAttribute('aria-pressed', String(next));
        pauseLbl.textContent = next ? 'Resume' : 'Pause';
        if (pauseDesc) {
          pauseDesc.textContent = next
            ? 'Extraction journal sealed cleanly. Reopen anytime to resume right from the verified checkpoint.'
            : 'HMAC-authenticated sidecar journals track every finished extent so power cuts never corrupt your drive.';
        }
      });
    }
  })();

  /* 8. Daylight Pixel-Dissolve TapReveal Cards */
  document.querySelectorAll('[data-tap-reveal]').forEach(function (card, cardIdx) {
    var canvas = card.querySelector('.tap-canvas');
    var hideBtn = card.querySelector('.tap-hide-btn');
    if (!canvas) return;
    var ctx = canvas.getContext('2d');
    var cell = 9, cols = 0, rows = 0, w = 0, h = 0, state = 'sealed';
    var pal = { base: '#FFFFFF', shades: ['#eff4fb', '#e5edf8', '#d9e4f4'], twinkle: '#38bdf8', flash: '#0f172a' };

    function shade(i) {
      var v = ((i * 2654435761 + cardIdx * 97) >>> 0) % 10;
      return pal.shades[v < 6 ? 0 : v < 9 ? 1 : 2];
    }
    function paintCell(i, color) {
      var x = (i % cols) * cell, y = Math.floor(i / cols) * cell;
      ctx.fillStyle = pal.base; ctx.fillRect(x, y, cell, cell);
      ctx.fillStyle = color; ctx.fillRect(x, y, cell - 1, cell - 1);
    }
    function paintAll() {
      if (state !== 'sealed') return;
      ctx.fillStyle = pal.base; ctx.fillRect(0, 0, w, h);
      for (var i = 0; i < cols * rows; i++) paintCell(i, shade(i));
    }
    function resize() {
      w = card.clientWidth || 300; h = card.clientHeight || 190;
      var dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = w * dpr; canvas.height = h * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      cols = Math.ceil(w / cell); rows = Math.ceil(h / cell);
      if (state === 'sealed') paintAll();
    }
    resize();
    window.addEventListener('resize', resize);

    function shimmer() {
      if (state === 'sealed' && !reduced && cols * rows > 0) {
        for (var k = 0; k < 2; k++) {
          var idx = Math.floor(Math.random() * cols * rows);
          paintCell(idx, Math.random() < 0.4 ? pal.twinkle : pal.shades[2]);
        }
      }
      requestAnimationFrame(shimmer);
    }
    requestAnimationFrame(shimmer);

    var lastHoverIdx = -1;
    function restoreHoverIdx() {
      if (lastHoverIdx >= 0 && lastHoverIdx < cols * rows && state === 'sealed') {
        paintCell(lastHoverIdx, shade(lastHoverIdx));
      }
      lastHoverIdx = -1;
    }

    card.addEventListener('pointermove', function (e) {
      if (state !== 'sealed' || cols <= 0 || rows <= 0) return;
      var r = card.getBoundingClientRect();
      var col = Math.floor((e.clientX - r.left) / cell);
      var row = Math.floor((e.clientY - r.top) / cell);
      if (col < 0 || col >= cols || row < 0 || row >= rows) return;
      var idx = row * cols + col;
      if (idx !== lastHoverIdx) {
        restoreHoverIdx();
        lastHoverIdx = idx;
        paintCell(idx, pal.twinkle);
        if (tactileAudio) {
          tactileAudio.playPixelHover((e.clientX - r.left) / Math.max(1, r.width), ((col + row) % 6) / 6);
        }
      }
    }, { passive: true });
    card.addEventListener('pointerleave', restoreHoverIdx);

    function revealFrom(ox, oy) {
      if (state !== 'sealed') return;
      lastHoverIdx = -1;
      state = 'revealing'; card.classList.add('is-revealed');
      if (tactileAudio) {
        tactileAudio.arm();
        tactileAudio.playPixelReveal(ox / Math.max(1, w));
      }
      if (reduced) { state = 'open'; ctx.clearRect(0, 0, w, h); return; }
      var reach = Math.max(Math.hypot(ox, oy), Math.hypot(w - ox, oy), Math.hypot(ox, h - oy), Math.hypot(w - ox, h - oy)) || 1;
      var count = cols * rows, times = new Float32Array(count), order = new Uint32Array(count);
      for (var i = 0; i < count; i++) {
        times[i] = (Math.hypot((i % cols) * cell + cell * 0.5 - ox, Math.floor(i / cols) * cell + cell * 0.5 - oy) / reach) * 440 + Math.random() * 120;
        order[i] = i;
      }
      order.sort(function (a, b) { return times[a] - times[b]; });
      var lit = 0, cleared = 0, started = -1;
      function step(now) {
        if (started < 0) started = now;
        var el = now - started;
        while (lit < count && times[order[lit]] <= el) paintCell(order[lit++], pal.flash);
        while (cleared < lit && times[order[cleared]] + 65 <= el) {
          var idx = order[cleared++];
          ctx.clearRect((idx % cols) * cell, Math.floor(idx / cols) * cell, cell, cell);
        }
        if (cleared < count) requestAnimationFrame(step);
        else { state = 'open'; ctx.clearRect(0, 0, w, h); }
      }
      requestAnimationFrame(step);
    }

    card.addEventListener('click', function (e) {
      if (state !== 'sealed') return;
      var r = card.getBoundingClientRect();
      revealFrom(e.clientX - r.left, e.clientY - r.top);
    });
    if (hideBtn) {
      hideBtn.addEventListener('click', function (e) {
        e.stopPropagation(); state = 'sealed'; card.classList.remove('is-revealed'); paintAll();
        if (tactileAudio) {
          tactileAudio.arm();
          tactileAudio.playPixelSeal(0.85);
        }
      });
    }
  });

  /* 9. HighlightGrid + TwistingRibbon */
  (function initGridAndRibbon() {
    var grid = document.getElementById('v14-highlight-grid');
    var pill = document.getElementById('v14-hg-pill');
    if (grid && pill) {
      var cells = Array.from(grid.querySelectorAll('.hg-cell'));
      var activeHgCell = cells[0] || null;
      function moveTo(cell, withSound) {
        var gr = grid.getBoundingClientRect(), cr = cell.getBoundingClientRect();
        pill.style.opacity = '1';
        pill.style.transform = 'translate(' + (cr.left - gr.left) + 'px,' + (cr.top - gr.top) + 'px)';
        pill.style.width = cr.width + 'px'; pill.style.height = cr.height + 'px';
        pill.style.backgroundColor = cell.getAttribute('data-hg-color') || '#2563EB';
        cells.forEach(function (c) { c.classList.toggle('is-active', c === cell); });
        if (withSound && cell !== activeHgCell && tactileAudio) {
          var normX = (cr.left + cr.width * 0.5 - gr.left) / Math.max(1, gr.width);
          tactileAudio.playGlideStep(cells.indexOf(cell), cells.length, normX);
        }
        activeHgCell = cell;
      }
      cells.forEach(function (c) {
        c.addEventListener('mouseenter', function () { moveTo(c, true); });
        c.addEventListener('focus', function () { moveTo(c, true); });
        c.addEventListener('pointerdown', function () {
          if (tactileAudio) tactileAudio.arm();
          moveTo(c, true);
        }, { passive: true });
      });
      window.addEventListener('resize', function () { var act = grid.querySelector('.hg-cell.is-active') || cells[0]; if (act) moveTo(act, false); });
      if (cells[0]) setTimeout(function () { moveTo(cells[0], false); }, 80);
    }

    var rCanvas = document.getElementById('v14-twisting-ribbon');
    if (rCanvas) {
      var rCtx = rCanvas.getContext('2d'), SEG = 200, t = 0;
      function resizeR() {
        var dpr = Math.min(window.devicePixelRatio || 1, 2);
        rCanvas.width = Math.max(1, rCanvas.clientWidth * dpr);
        rCanvas.height = Math.max(1, rCanvas.clientHeight * dpr);
        rCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
      }
      window.addEventListener('resize', resizeR); resizeR();
      function lerp(a, b, f) { return [Math.round(a[0] + (b[0] - a[0]) * f), Math.round(a[1] + (b[1] - a[1]) * f), Math.round(a[2] + (b[2] - a[2]) * f)]; }
      function frameR() {
        var w = rCanvas.clientWidth || 800, h = rCanvas.clientHeight || 110;
        rCtx.clearRect(0, 0, w, h);
        if (!reduced) t += 0.02;
        var pts = [], tops = [], bots = [], tws = [];
        for (var i = 0; i <= SEG; i++) {
          var pr = i / SEG;
          pts.push({ x: pr * w * 1.15 - w * 0.07, y: h * 0.5 + Math.sin(pr * Math.PI * 3.5 + t * 0.8) * 28 + Math.sin(pr * Math.PI * 7 + t * 1.2) * 8 });
        }
        for (var i = 0; i <= SEG; i++) {
          var dx = i === 0 ? pts[1].x - pts[0].x : i === SEG ? pts[SEG].x - pts[SEG - 1].x : pts[i + 1].x - pts[i - 1].x;
          var dy = i === 0 ? pts[1].y - pts[0].y : i === SEG ? pts[SEG].y - pts[SEG - 1].y : pts[i + 1].y - pts[i - 1].y;
          var len = Math.hypot(dx, dy) || 1, nx = -dy / len, ny = dx / len;
          var tw = Math.cos((i / SEG) * Math.PI * 6 + t * 0.6), rw = 10 * Math.abs(tw) * (tw >= 0 ? 1 : -1);
          tws.push(tw); tops.push({ x: pts[i].x + nx * rw, y: pts[i].y + ny * rw }); bots.push({ x: pts[i].x - nx * rw, y: pts[i].y - ny * rw });
        }
        var cA = [2, 132, 199], cB = [5, 150, 105], cC = [234, 88, 12], face = [37, 99, 235];
        for (var i = 0; i < SEG; i++) {
          var cyc = (((i / SEG) * 2 + t * 0.25) % 1 + 1) % 1;
          var fold = cyc < 1 / 3 ? lerp(cA, cB, cyc * 3) : cyc < 2 / 3 ? lerp(cB, cC, (cyc - 1 / 3) * 3) : lerp(cC, cA, (cyc - 2 / 3) * 3);
          var c = lerp(fold, face, Math.pow(Math.abs(tws[i]), 1.2));
          rCtx.fillStyle = 'rgb(' + c[0] + ',' + c[1] + ',' + c[2] + ')';
          rCtx.beginPath(); rCtx.moveTo(tops[i].x, tops[i].y); rCtx.lineTo(tops[i + 1].x, tops[i + 1].y); rCtx.lineTo(bots[i + 1].x, bots[i + 1].y); rCtx.lineTo(bots[i].x, bots[i].y); rCtx.closePath(); rCtx.fill();
        }
        requestAnimationFrame(frameR);
      }
      requestAnimationFrame(frameR);
    }
  })();

  /* 10. Plushy + OS Tabs + Copy Buttons + FaqAccordion */
  (function initDownloadFaq() {
    var pL = document.getElementById('v14-pupil-l'), pR = document.getElementById('v14-pupil-r');
    var plushyBtn = document.getElementById('v14-plushy-btn'), plushyBubble = document.getElementById('v14-plushy-bubble');
    var quotes = ['v0.4.0 \u00b7 Zero double space!', 'RAR5 & 7z block reclaim!', '100% offline & MIT!', 'Safe tail truncation!'], qi = 0;
    if (pL && pR && !reduced) {
      window.addEventListener('pointermove', function (e) {
        var r = plushyBtn ? plushyBtn.getBoundingClientRect() : null;
        if (!r) return;
        var dx = Math.max(-2.6, Math.min(2.6, (e.clientX - (r.left + r.width * 0.5)) / 90));
        var dy = Math.max(-2.2, Math.min(2.2, (e.clientY - (r.top + r.height * 0.5)) / 90));
        var tr = 'translate(' + dx.toFixed(1) + 'px,' + dy.toFixed(1) + 'px)';
        pL.style.transform = tr; pR.style.transform = tr;
      }, { passive: true });
    }
    if (plushyBtn && plushyBubble) {
      plushyBtn.addEventListener('click', function () {
        qi = (qi + 1) % quotes.length; plushyBubble.textContent = quotes[qi];
        if (tactileAudio) { tactileAudio.arm(); tactileAudio.playAsmrPixel(0.5, qi / 4, 1.0, 0, true); }
      });
    }

    /* Download Section ASMR Tactile Pixel Grid */
    (function initDownloadPixelGrid() {
      var dlSec = document.getElementById('download');
      var dlCanvas = document.getElementById('v16-dl-pixel-canvas');
      if (!dlSec || !dlCanvas) return;
      var ctx = dlCanvas.getContext('2d');
      var cellSize = 36, cols = 0, rows = 0, offX = 0, offY = 0;
      var dCells = [], waves = [], hovered = -1, dirty = true, inView = false;

      var DL_PALETTE = [
        { top: '#EFF6FF', side: '#93C5FD', press: '#BAE6FD', glow: '#38BDF8' },
        { top: '#ECFDF5', side: '#6EE7B7', press: '#A7F3D0', glow: '#10B981' },
        { top: '#F0FDF4', side: '#86EFAC', press: '#BBF7D0', glow: '#22C55E' },
        { top: '#F0F9FF', side: '#7DD3FC', press: '#BAE6FD', glow: '#0284C7' }
      ];

      function dlHash(c, r) {
        var h = Math.sin(c * 91.7 + r * 213.3) * 19583.412;
        return h - Math.floor(h);
      }

      function rebuildDlGrid() {
        var w = Math.max(1, dlCanvas.clientWidth || dlSec.clientWidth);
        var h = Math.max(1, dlCanvas.clientHeight || dlSec.clientHeight);
        var dpr = Math.min(window.devicePixelRatio || 1, 2);
        dlCanvas.width = Math.floor(w * dpr);
        dlCanvas.height = Math.floor(h * dpr);
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

        cellSize = w < 680 ? 28 : 36;
        cols = Math.ceil(w / cellSize) + 2;
        rows = Math.ceil(h / cellSize) + 2;
        offX = Math.floor((w - cols * cellSize) * 0.5);
        offY = Math.floor((h - rows * cellSize) * 0.5);

        dCells = new Array(cols * rows);
        for (var r = 0; r < rows; r++) {
          for (var c = 0; c < cols; c++) {
            var n = dlHash(c, r);
            dCells[r * cols + c] = {
              press: 0,
              vel: 0,
              seed: n,
              pal: DL_PALETTE[Math.floor(n * DL_PALETTE.length) % DL_PALETTE.length]
            };
          }
        }
        hovered = -1;
        dirty = true;
      }

      function drawDlGrid() {
        var w = dlCanvas.width / Math.min(window.devicePixelRatio || 1, 2);
        var h = dlCanvas.height / Math.min(window.devicePixelRatio || 1, 2);
        ctx.fillStyle = '#F8FAFC';
        ctx.fillRect(0, 0, w, h);

        var gap = 3, pad = 1.5;
        for (var r = 0; r < rows; r++) {
          var y0 = offY + r * cellSize;
          if (y0 > h || y0 + cellSize < 0) continue;
          for (var c = 0; c < cols; c++) {
            var x0 = offX + c * cellSize;
            if (x0 > w || x0 + cellSize < 0) continue;
            var cell = dCells[r * cols + c];
            var p = cell.press;
            var drop = p * 5.2;
            var rx = x0 + pad, ry = y0 + pad, bw = cellSize - gap, bh = cellSize - gap;
            var pal = cell.pal;

            // Subtle recessed socket & depth lip
            ctx.fillStyle = p > 0.05 ? pal.side : '#E2E8F0';
            ctx.beginPath();
            if (ctx.roundRect) ctx.roundRect(rx, ry + 2.5, bw, bh, 7);
            else ctx.rect(rx, ry + 2.5, bw, bh);
            ctx.fill();

            // Keycap top surface
            ctx.fillStyle = p > 0.16 ? pal.press : pal.top;
            ctx.beginPath();
            if (ctx.roundRect) ctx.roundRect(rx, ry + drop - (1 - p) * 1.4, bw, bh, 7);
            else ctx.rect(rx, ry + drop - (1 - p) * 1.4, bw, bh);
            ctx.fill();

            ctx.strokeStyle = p > 0.18 ? pal.glow : 'rgba(15, 23, 42, 0.07)';
            ctx.lineWidth = p > 0.18 ? 1.4 : 1;
            ctx.stroke();
          }
        }
      }

      function pressDlCell(idx, strength, playSound) {
        if (idx < 0 || idx >= dCells.length) return;
        var cell = dCells[idx];
        cell.press = Math.max(cell.press, 0.36);
        cell.vel = reduced ? 0 : 12 * (strength || 1);
        dirty = true;
        if (playSound && tactileAudio) {
          var rect = dlCanvas.getBoundingClientRect();
          var nx = ((idx % cols) * cellSize + offX) / Math.max(1, rect.width || dlCanvas.clientWidth);
          tactileAudio.playAsmrPixel(nx, ((idx % 6) / 6), strength || 0.9, 0, false);
        }
      }

      dlSec.addEventListener('pointermove', function (e) {
        var rect = dlCanvas.getBoundingClientRect();
        if (!rect.width || !rect.height) return;
        var col = Math.floor((e.clientX - rect.left - offX) / cellSize);
        var row = Math.floor((e.clientY - rect.top - offY) / cellSize);
        if (col < 0 || col >= cols || row < 0 || row >= rows) { hovered = -1; return; }
        var idx = row * cols + col;
        if (idx !== hovered) {
          hovered = idx;
          pressDlCell(idx, 0.92, true);
        }
      }, { passive: true });

      dlSec.addEventListener('pointerdown', function (e) {
        if (tactileAudio) tactileAudio.arm();
        if (e.target && typeof e.target.closest === 'function' && e.target.closest('a, button, input, code, .dl-card')) return;
        var rect = dlCanvas.getBoundingClientRect();
        if (!rect.width || !rect.height) return;
        var nx = (e.clientX - rect.left) / rect.width;
        var col = Math.floor((e.clientX - rect.left - offX) / cellSize);
        var row = Math.floor((e.clientY - rect.top - offY) / cellSize);
        if (col >= 0 && col < cols && row >= 0 && row < rows) {
          var idx = row * cols + col;
          hovered = idx;
          pressDlCell(idx, 1.2, false);
          waves.push({ cx: col, cy: row, age: 0, speed: reduced ? 24 : 13.0, maxR: 9.0, band: 1.5, lastRing: -1, normX: nx });
          if (waves.length > 5) waves.shift();
          dirty = true;
        }
      }, { passive: true });

      dlSec.addEventListener('pointerleave', function () { hovered = -1; });
      onWin('resize', rebuildDlGrid);
      rebuildDlGrid();
      drawDlGrid();

      if ('IntersectionObserver' in window) {
        new IntersectionObserver(function (entries) {
          inView = entries[0].isIntersecting;
          if (inView) dirty = true;
        }, { rootMargin: '150px' }).observe(dlSec);
      } else {
        inView = true;
      }

      var lastDlNow = nowFn();
      function stepDl(now) {
        var dt = Math.min((now - lastDlNow) / 1000, 0.05);
        lastDlNow = now;
        if ((inView || waves.length) && !document.hidden) {
          for (var wIdx = waves.length - 1; wIdx >= 0; wIdx--) {
            var wv = waves[wIdx];
            wv.age += dt;
            var rNow = wv.age * wv.speed;
            var ring = Math.floor(rNow);
            if (ring > wv.lastRing && ring <= wv.maxR) {
              wv.lastRing = ring;
              if (tactileAudio) tactileAudio.playAsmrRing(wv.normX, ring, wv.maxR);
            }
            if (rNow > wv.maxR + wv.band) waves.splice(wIdx, 1);
          }
          var moving = false;
          for (var i = 0; i < dCells.length; i++) {
            var cObj = dCells[i];
            var target = i === hovered ? 0.85 : 0;
            if (waves.length) {
              var cc = i % cols, cr = Math.floor(i / cols);
              for (var k = 0; k < waves.length; k++) {
                var wObj = waves[k];
                var d = Math.hypot(cc - wObj.cx, cr - wObj.cy);
                var diff = Math.abs(d - wObj.age * wObj.speed);
                if (diff < wObj.band && d <= wObj.maxR) {
                  var wt = Math.cos((diff / wObj.band) * Math.PI * 0.5) * Math.max(0.28, 1 - (d / wObj.maxR) * 0.65);
                  if (wt > target) target = wt;
                }
              }
            }
            if (reduced) {
              if (Math.abs(cObj.press - target) > 0.001) { cObj.press = target; moving = true; }
            } else if (cObj.press > 0.001 || Math.abs(cObj.vel) > 0.001 || target > 0) {
              var acc = (target - cObj.press) * 200 - cObj.vel * 19;
              cObj.vel += acc * dt;
              cObj.press = Math.max(0, Math.min(1.05, cObj.press + cObj.vel * dt));
              if (target === 0 && cObj.press < 0.002 && Math.abs(cObj.vel) < 0.01) {
                cObj.press = 0; cObj.vel = 0;
              } else { moving = true; }
            }
          }
          if (moving || dirty) { drawDlGrid(); dirty = false; }
        }
        raf(stepDl);
      }
      raf(stepDl);
    })();

    var dlTabs = Array.from(document.querySelectorAll('[data-dl-tab]'));
    var dlPanels = document.querySelectorAll('[data-dl-panel]');
    if (dlTabs.length) {
      var selectDownloadTab = function (tab, withSound) {
        var target = tab.getAttribute('data-dl-tab');
        dlTabs.forEach(function (candidate) {
          var selected = candidate === tab;
          candidate.classList.toggle('is-active', selected);
          candidate.setAttribute('aria-selected', String(selected));
          candidate.tabIndex = selected ? 0 : -1;
        });
        dlPanels.forEach(function (panel) {
          panel.hidden = panel.getAttribute('data-dl-panel') !== target;
        });
        if (withSound && tactileAudio) {
          tactileAudio.arm();
          tactileAudio.playAsmrPixel(0.5, dlTabs.indexOf(tab) / Math.max(1, dlTabs.length), 0.9, 0, true);
        }
      };
      dlTabs.forEach(function (tab, index) {
        tab.addEventListener('click', function () { selectDownloadTab(tab, true); });
        tab.addEventListener('keydown', function (event) {
          var next;
          if (event.key === 'ArrowRight') next = (index + 1) % dlTabs.length;
          else if (event.key === 'ArrowLeft') next = (index + dlTabs.length - 1) % dlTabs.length;
          else if (event.key === 'Home') next = 0;
          else if (event.key === 'End') next = dlTabs.length - 1;
          else return;
          if (typeof event.preventDefault === 'function') event.preventDefault();
          selectDownloadTab(dlTabs[next], true);
          dlTabs[next].focus();
        });
      });

      var platform = (typeof navigator !== 'undefined' && ((navigator.userAgentData && navigator.userAgentData.platform) || navigator.platform)) || '';
      var isMobile = typeof navigator !== 'undefined' && (/Android|iPad|iPhone|iPod/i.test(navigator.userAgent || '') || (platform === 'MacIntel' && navigator.maxTouchPoints > 1));
      if (!isMobile) {
        var platformTab = /^Mac/i.test(platform) ? 'macos' : /^Linux/i.test(platform) ? 'linux' : 'windows';
        var initialTab = dlTabs.find(function (tab) { return tab.getAttribute('data-dl-tab') === platformTab; });
        if (initialTab) selectDownloadTab(initialTab);
      } else {
        selectDownloadTab(dlTabs[0]);
      }
    }

    var dlCopyStatus = document.getElementById('dl-copy-status');
    function wireCopy(btnId, codeId, idleText) {
      var btn = document.getElementById(btnId), code = document.getElementById(codeId);
      if (!btn || !code) return;
      btn.addEventListener('click', function () {
        var text = (code.textContent || '').trim();
        if (btnId === 'copy-sha-btn' && !/^[a-f0-9]{64}$/i.test(text)) return;
        if (typeof navigator !== 'undefined' && navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
          navigator.clipboard.writeText(text).catch(function () {});
        }
        var labelSpan = btn.querySelector('.cast-copy-label');
        if (labelSpan) labelSpan.textContent = 'Copied!';
        else btn.textContent = 'Copied!';
        if (dlCopyStatus) dlCopyStatus.textContent = 'Copied to clipboard.';
        if (tactileAudio) { tactileAudio.arm(); tactileAudio.playAsmrPixel(0.7, 0.8, 0.95, 0, true); }
        setTimeout(function () {
          if (labelSpan) labelSpan.textContent = idleText;
          else btn.textContent = idleText;
          if (dlCopyStatus) dlCopyStatus.textContent = '';
        }, 1600);
      });
    }
    wireCopy('copy-sha-btn', 'release-sha256', 'Copy SHA-256');
    wireCopy('copy-dl-cli-btn', 'dl-linux-cmd', 'Copy Command');

    document.querySelectorAll('.v14-faq-trigger').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var item = btn.closest('.v14-faq-item');
        var isOpen = item.classList.contains('is-open');
        document.querySelectorAll('.v14-faq-item').forEach(function (x) {
          x.classList.remove('is-open');
          x.querySelector('.v14-faq-trigger').setAttribute('aria-expanded', 'false');
          x.querySelector('.faq-pm').textContent = '+';
        });
        if (!isOpen) {
          item.classList.add('is-open');
          btn.setAttribute('aria-expanded', 'true');
          btn.querySelector('.faq-pm').textContent = '\u2212';
        }
        if (tactileAudio) { tactileAudio.arm(); tactileAudio.playAsmrPixel(0.5, isOpen ? 0.2 : 0.65, 0.85, 0, true); }
      });
    });
  })();

  /* 11. Daylight AnimatedFooter + GlassDock Proximity Magnification */
  (function initFooterAndDock() {
    var footer = document.getElementById('v14-footer');
    var wordmark = document.getElementById('v14-footer-wordmark');
    if (wordmark) {
      'ZeroExtract'.split('').forEach(function (ch, idx) {
        var sp = document.createElement('span');
        sp.textContent = ch;
        sp.style.transitionDelay = (Math.abs(idx - 5) * 45) + 'ms';
        wordmark.appendChild(sp);
      });
    }
    if (footer && 'IntersectionObserver' in window) {
      new IntersectionObserver(function (entries) { if (entries[0].isIntersecting) footer.classList.add('is-revealed'); }, { threshold: 0.2 }).observe(footer);
    } else if (footer) {
      footer.classList.add('is-revealed');
    }

    var ramp = '....:::===++xxXX##01';
    function setupAsciiWing(canvasId, side) {
      var canvas = document.getElementById(canvasId);
      if (!canvas) return null;
      var ctx = canvas.getContext('2d'), COLS = 52, ROWS = 24, CS = 14;
      canvas.width = COLS * CS; canvas.height = ROWS * CS;
      var cells = [];
      for (var r = 0; r < ROWS; r++) {
        for (var c = 0; c < COLS; c++) {
          var nx = side < 0 ? c / COLS : 1 - c / COLS;
          var ny = (r - ROWS * 0.5) / (ROWS * 0.5);
          var wave = Math.sin(nx * 5.2 + ny * 3.1) * 0.5 + 0.5;
          var falloff = Math.max(0, 1 - nx * 0.92 - Math.abs(ny) * 0.38);
          var val = falloff * (0.4 + 0.6 * wave);
          if (val > 0.16) cells.push({ c: c, r: r, ch: ramp[Math.min(ramp.length - 1, Math.floor(val * ramp.length))], litUntil: 0 });
        }
      }
      return { canvas: canvas, ctx: ctx, cells: cells, cols: COLS, rows: ROWS, cs: CS };
    }
    var leftWing = setupAsciiWing('ascii-left-canvas', -1);
    var rightWing = setupAsciiWing('ascii-right-canvas', 1);
    var wings = [leftWing, rightWing].filter(Boolean);
    var leftWrap = document.getElementById('ascii-left-wrap'), rightWrap = document.getElementById('ascii-right-wrap');

    if (footer && wings.length) {
      footer.addEventListener('pointermove', function (e) {
        var now = Date.now(), rect = footer.getBoundingClientRect();
        var px = ((e.clientX - rect.left) / Math.max(1, rect.width) - 0.5) * 20;
        var py = ((e.clientY - rect.top) / Math.max(1, rect.height) - 0.5) * 14;
        if (leftWrap) leftWrap.style.transform = 'translate(' + px.toFixed(1) + 'px,' + (-py).toFixed(1) + 'px)';
        if (rightWrap) rightWrap.style.transform = 'translate(' + (-px).toFixed(1) + 'px,' + (-py).toFixed(1) + 'px)';
        wings.forEach(function (w) {
          var cr = w.canvas.getBoundingClientRect();
          if (!cr.width) return;
          var mc = ((e.clientX - cr.left) / cr.width) * w.cols, mr = ((e.clientY - cr.top) / cr.height) * w.rows;
          w.cells.forEach(function (cell) {
            if (Math.hypot(mc - cell.c, mr - cell.r) < 5.5 && Math.random() < 0.45) cell.litUntil = now + 340;
          });
        });
      }, { passive: true });

      function drawAscii() {
        var now = Date.now();
        wings.forEach(function (w) {
          w.ctx.clearRect(0, 0, w.cols * w.cs, w.rows * w.cs);
          w.ctx.font = '12px monospace'; w.ctx.textAlign = 'center'; w.ctx.textBaseline = 'middle';
          for (var i = 0; i < w.cells.length; i++) {
            var cell = w.cells[i], lit = cell.litUntil > now, x = cell.c * w.cs, y = cell.r * w.cs;
            if (lit) { w.ctx.fillStyle = '#0284C7'; w.ctx.fillRect(x, y, w.cs, w.cs); w.ctx.fillStyle = '#FFFFFF'; }
            else { w.ctx.fillStyle = 'rgba(2, 132, 199, 0.24)'; }
            w.ctx.fillText(cell.ch, x + w.cs * 0.5, y + w.cs * 0.5);
          }
        });
        requestAnimationFrame(drawAscii);
      }
      requestAnimationFrame(drawAscii);
    }

    // Floating GlassDock reveal on scroll + proximity magnification
    var dock = document.getElementById('v14-glass-dock');
    if (dock) {
      function updateDockVis() {
        dock.classList.toggle('is-visible', window.scrollY > 180);
      }
      window.addEventListener('scroll', updateDockVis, { passive: true });
      updateDockVis();
    }
    if (dock && !reduced) {
      var dockItems = Array.from(dock.querySelectorAll('.dock-item'));
      dock.addEventListener('mousemove', function (e) {
        dockItems.forEach(function (item) {
          var r = item.getBoundingClientRect();
          var dist = Math.abs(e.clientX - (r.left + r.width * 0.5));
          var scale = 1 + Math.max(0, 1 - dist / 110) * 0.34;
          item.style.transform = 'scale(' + scale.toFixed(3) + ') translateY(' + (-((scale - 1) * 14)).toFixed(1) + 'px)';
        });
      });
      dock.addEventListener('mouseleave', function () {
        dockItems.forEach(function (item) { item.style.transform = ''; });
      });
    }
  })();

  /* 12. Live GitHub Release Metadata Updater (Version, Size, SHA-256) */
  (function syncLatestRelease() {
    if (typeof window.fetch !== 'function') return;

    var REPO = 'yadavharshit448-png/ZeroExtract';
    var API_URL = 'https://api.github.com/repos/' + REPO + '/releases/latest';
    var ASSET_NAMES = ['zeroextract.exe', 'zeroextract-explorer.exe', 'ZeroExtract-macOS-arm64.dmg', 'ZeroExtract-macOS-x86_64.dmg'];
    var CACHE_KEY = 'zx_latest_release_v1';
    var CACHE_TTL_MS = 10 * 60 * 1000;

    function formatMegabytes(bytes) {
      return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
    }

    function parseReleaseAssets(data, tag) {
      var base = 'https://github.com/' + REPO + '/releases/download/' + tag + '/';
      var assets = {};
      data.assets.forEach(function (asset) {
        if (!asset || ASSET_NAMES.indexOf(asset.name) < 0 ||
            asset.browser_download_url !== base + asset.name ||
            !Number.isSafeInteger(asset.size) || asset.size <= 0) return;
        var digest = typeof asset.digest === 'string' && /^sha256:([a-f0-9]{64})$/i.exec(asset.digest.trim());
        assets[asset.name] = {
          url: asset.browser_download_url,
          sizeBytes: asset.size,
          sizeLabel: formatMegabytes(asset.size),
          sha256: digest ? digest[1].toLowerCase() : null
        };
      });
      return assets;
    }

    function applyReleaseData(data) {
      if (!data || typeof data.tag_name !== 'string' || !Array.isArray(data.assets)) return false;
      var tag = data.tag_name.trim();
      if (!/^v?\d+\.\d+\.\d+$/.test(tag)) return false;
      var versionTag = tag.charAt(0) === 'v' ? tag : 'v' + tag;
      var assets = parseReleaseAssets(data, tag);
      var record = assets['zeroextract.exe'];
      if (!record) return false;

      document.querySelectorAll('[data-release-download]').forEach(function (link) {
        var asset = assets[link.getAttribute('data-release-download')];
        link.hidden = !asset;
        if (asset) link.setAttribute('href', asset.url);
      });
      document.querySelectorAll('[data-release-details]').forEach(function (details) {
        details.hidden = !assets[details.getAttribute('data-release-details')];
      });
      document.querySelectorAll('[data-release-size]').forEach(function (element) {
        var asset = assets[element.getAttribute('data-release-size')];
        element.textContent = asset ? ' \u00B7 ' + asset.sizeLabel : ' \u00B7 Unavailable';
      });
      document.querySelectorAll('[data-release-digest]').forEach(function (element) {
        var asset = assets[element.getAttribute('data-release-digest')];
        element.textContent = asset && asset.sha256 ? 'SHA-256 ' + asset.sha256 : 'SHA-256 unavailable';
      });

      var versionBadges = document.querySelectorAll('[data-release-version]');
      for (var i = 0; i < versionBadges.length; i++) {
        versionBadges[i].textContent = versionTag;
      }

      var terminalEl = document.querySelector('[data-release-terminal]');
      if (terminalEl) {
        terminalEl.textContent = 'zeroextract ' + versionTag + ' \u00B7 CLI';
      }

      var warpSubEl = document.querySelector('[data-release-warp-sub]');
      if (warpSubEl) {
        warpSubEl.textContent = 'Download ZeroExtract ' + versionTag + ' for Windows, macOS, or Linux. 100% offline, zero telemetry.';
      }

      var footerSummaryEl = document.querySelector('[data-release-footer-summary]');
      if (footerSummaryEl) {
        footerSummaryEl.textContent = 'ZeroExtract ' + versionTag + ' \u00B7 Free & Open Source (MIT License) \u00B7 Windows, macOS & Linux.';
      }

      var footerLegalEl = document.querySelector('[data-release-footer-legal]');
      if (footerLegalEl) {
        footerLegalEl.textContent = 'ZeroExtract ' + versionTag + ' \u00B7 MIT License \u00B7 Copyright 2026 Harshit Yadav';
      }

      var dlBtn = document.getElementById('download-exe-btn');
      if (dlBtn) {
        dlBtn.setAttribute('href', record.url);
      }

      var dlLabel = document.getElementById('download-exe-label');
      if (dlLabel) {
        dlLabel.textContent = 'Download zeroextract.exe (' + record.sizeLabel + ')';
      }

      var assetMetaEl = document.getElementById('release-asset-meta');
      if (assetMetaEl) {
        while (assetMetaEl.firstChild) assetMetaEl.removeChild(assetMetaEl.firstChild);
        var codeEl = document.createElement('code');
        codeEl.textContent = 'zeroextract.exe';
        assetMetaEl.appendChild(codeEl);
        assetMetaEl.appendChild(
          document.createTextNode(
            ' \u00B7 ' + versionTag + ' \u00B7 ' + record.sizeLabel + ' (' + record.sizeBytes.toLocaleString('en-US') + ' bytes)'
          )
        );
      }

      var shaEl = document.getElementById('release-sha256');
      var shaCopy = document.getElementById('copy-sha-btn');
      if (shaEl) {
        if (record.sha256) {
          shaEl.textContent = record.sha256;
          if (shaCopy) {
            shaCopy.removeAttribute('hidden');
            shaCopy.disabled = false;
          }
        } else {
          shaEl.textContent = 'Unavailable for this release \u2014 verify on GitHub Releases';
          if (shaCopy) {
            shaCopy.setAttribute('hidden', '');
            shaCopy.disabled = true;
          }
        }
      }
      return true;
    }

    try {
      if (window.sessionStorage) {
        var cachedRaw = sessionStorage.getItem(CACHE_KEY);
        if (cachedRaw) {
          var cached = JSON.parse(cachedRaw);
          if (cached && cached.ts && Date.now() - cached.ts < CACHE_TTL_MS && applyReleaseData(cached.data)) {
            return;
          }
        }
      }
    } catch (_) {
      /* ignore */
    }

    window.fetch(API_URL, { headers: { Accept: 'application/vnd.github+json' } })
      .then(function (res) {
        if (!res || !res.ok) throw new Error('HTTP ' + (res ? res.status : 'err'));
        return res.json();
      })
      .then(function (data) {
        if (applyReleaseData(data)) {
          try {
            if (window.sessionStorage) {
              sessionStorage.setItem(CACHE_KEY, JSON.stringify({ ts: Date.now(), data: data }));
            }
          } catch (_) {
            /* ignore */
          }
        }
      })
      .catch(function () {
        /* keep static HTML fallback intact */
      });
  })();
})();

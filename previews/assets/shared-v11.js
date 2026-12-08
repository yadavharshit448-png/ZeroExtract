/* ZeroExtract V1-V10 Unified Enhancement Kit:
 * 1. Auto-playing muted Motionmaxxing SFX video + Unmute SFX toggle
 * 2. Continuous animated "Watch Your Free Space Stay Flat" monitor + live SVG horizon
 * 3. GitHub Repository Card (yadavharshit448-png/ZeroExtract)
 * 4. 3D card perspective depth + existing Three.js scenes preserved
 * 5. Anidoodle + Cinetic Plushy Buddy hidden under download border until scrolled into view
 */
(function () {
  'use strict';

  var m = /\/(v(?:10|[1-9]))(?:\/|$)/i.exec(window.location.pathname || '');
  var ver = m ? m[1].toLowerCase() : '';
  if (!ver) return;

  var reducedMotionQuery = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)');
  var prefersReduced = !!(reducedMotionQuery && reducedMotionQuery.matches);

  var THEMES = {
    v1:  { bg: '#F4F7FB', surface: 'rgba(255,255,255,0.88)', ink: '#0B1220', muted: '#475569', accent: '#0369A1', green: '#047857', border: 'rgba(15,23,42,0.10)', btnInk: '#FFFFFF', hasVid: false, dlCard: '.download-glass-hub', dlSection: '#download' },
    v2:  { bg: '#F4F1EA', surface: '#FAF8F3', ink: '#121212', muted: '#57534E', accent: '#C93B00', green: '#15803D', border: '#121212', btnInk: '#FFFFFF', hasVid: false, dlCard: '.dl-sheet', dlSection: '#download' },
    v3:  { bg: '#05070B', surface: 'rgba(12,18,28,0.92)', ink: '#F8FAFC', muted: '#94A3B8', accent: '#00E5FF', green: '#10B981', border: 'rgba(0,229,255,0.28)', btnInk: '#05070B', hasVid: false, dlCard: '.download-bay', dlSection: '#download' },
    v4:  { bg: '#0F1F1C', surface: 'rgba(21,40,36,0.92)', ink: '#FAF7F0', muted: '#CBD5E1', accent: '#EA580C', green: '#10B981', border: 'rgba(250,247,240,0.18)', btnInk: '#FFFFFF', hasVid: false, dlCard: '.at-dl-hub', dlSection: '#download' },
    v5:  { bg: '#141413', surface: '#1E1E1B', ink: '#F5F3EE', muted: '#A8A29E', accent: '#A3E635', green: '#22C55E', border: 'rgba(255,255,255,0.14)', btnInk: '#141413', hasVid: true, dlCard: '.download-primary-tile', dlSection: '#download' },
    v6:  { bg: '#F8FAFC', surface: '#FFFFFF', ink: '#0A2540', muted: '#475569', accent: '#0284C7', green: '#059669', border: 'rgba(10,37,64,0.16)', btnInk: '#FFFFFF', hasVid: true, dlCard: '#dwg-download .download-sheet', dlSection: '#dwg-download' },
    v7:  { bg: '#FFFFFF', surface: '#F8FAFC', ink: '#09090B', muted: '#52525B', accent: '#DC2626', green: '#059669', border: '#09090B', btnInk: '#FFFFFF', hasVid: true, dlCard: 'section.section-ink:has(.cta-banner)', dlSection: 'section.section-ink:has(.cta-banner)' },
    v8:  { bg: '#0A0D0B', surface: 'rgba(16,22,18,0.92)', ink: '#FEF3C7', muted: '#A7F3D0', accent: '#F59E0B', green: '#22C55E', border: 'rgba(245,158,11,0.32)', btnInk: '#0A0D0B', hasVid: true, dlCard: '#download .download-grid', dlSection: '#download' },
    v9:  { bg: '#EFECE6', surface: '#FAF8F5', ink: '#1C1917', muted: '#57534E', accent: '#0F766E', green: '#047857', border: 'rgba(28,25,23,0.14)', btnInk: '#FFFFFF', hasVid: true, dlCard: '.download-banner', dlSection: '.download-banner' },
    v10: { bg: '#060D1A', surface: 'rgba(15,24,42,0.92)', ink: '#F8FAFC', muted: '#94A3B8', accent: '#EAB308', green: '#10B981', border: 'rgba(234,179,8,0.28)', btnInk: '#060D1A', hasVid: true, dlCard: '.launchpad-card', dlSection: '#launchpad' }
  };

  var cfg = THEMES[ver];
  if (!cfg) return;

  var root = document.documentElement;
  root.style.setProperty('--ze-bg', cfg.bg);
  root.style.setProperty('--ze-surface', cfg.surface);
  root.style.setProperty('--ze-ink', cfg.ink);
  root.style.setProperty('--ze-muted', cfg.muted);
  root.style.setProperty('--ze-accent', cfg.accent);
  root.style.setProperty('--ze-green', cfg.green);
  root.style.setProperty('--ze-border', cfg.border);
  root.style.setProperty('--ze-btn-ink', cfg.btnInk);

  function speakerSvg(isMuted) {
    if (isMuted) {
      return '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><line x1="23" y1="9" x2="17" y2="15"/><line x1="17" y1="9" x2="23" y2="15"/></svg>';
    }
    return '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/></svg>';
  }

  /* 1. Upgrade Existing Autoplay Videos in V5-V10 with Muted Start + Unmute SFX Toggle */
  function upgradeExistingVideos() {
    var allVids = Array.prototype.slice.call(document.querySelectorAll('video'));
    var inlineVids = allVids.filter(function (v) { return !v.closest('dialog'); });
    var modalVids = allVids.filter(function (v) { return !!v.closest('dialog'); });

    allVids.forEach(function (vid) {
      if (!vid.hasAttribute('width')) vid.setAttribute('width', '1920');
      if (!vid.hasAttribute('height')) vid.setAttribute('height', '1080');
      vid.muted = true;
      vid.loop = true;
      vid.playsInline = true;
      if (!prefersReduced) {
        vid.setAttribute('autoplay', '');
        vid.play().catch(function () {});
      }
    });

    inlineVids.forEach(function (vid) {
      var host = vid.parentElement;
      if (!host || host.querySelector('.ze-sound-fab')) return;
      if (getComputedStyle(host).position === 'static') host.style.position = 'relative';

      var fab = document.createElement('button');
      fab.type = 'button';
      fab.className = 'ze-sound-fab';
      fab.innerHTML = speakerSvg(true) + '<span>Muted · Tap for SFX</span>';
      fab.setAttribute('aria-label', 'Unmute demo sound effects');
      host.appendChild(fab);

      function syncFab(muted) {
        fab.classList.toggle('is-unmuted', !muted);
        fab.innerHTML = speakerSvg(muted) + '<span>' + (muted ? 'Muted · Tap for SFX' : 'SFX On · Tap to Mute') + '</span>';
        fab.setAttribute('aria-label', muted ? 'Unmute demo sound effects' : 'Mute demo sound effects');
      }

      fab.addEventListener('click', function () {
        var nextMuted = !vid.muted;
        allVids.forEach(function (v) { v.muted = nextMuted; });
        if (vid.paused) vid.play().catch(function () {});
        syncFab(nextMuted);
      });

      vid.addEventListener('volumechange', function () {
        syncFab(vid.muted || vid.volume === 0);
      });
    });

    // Keep modal sound in sync when opened
    modalVids.forEach(function (mv) {
      var ref = inlineVids[0];
      mv.addEventListener('play', function () {
        if (ref) mv.muted = ref.muted;
      });
    });
  }

  /* 2. Inject Clean Showcase Section Before Download Target (Demo for V1-V4, Live Flat Monitor + GitHub Card for ALL V1-V10) */
  function injectEnhancementSection(dlSection) {
    if (!dlSection || document.getElementById('ze-enh-section')) return;

    var wrap = document.createElement('section');
    wrap.id = 'ze-enh-section';
    wrap.className = 'ze-enh-wrap';
    wrap.setAttribute('aria-label', 'Live extraction monitor and GitHub repository');

    var demoHtml = '';
    if (!cfg.hasVid) {
      demoHtml = '' +
        '<div class="ze-enh-card ze-tilt-active" style="margin-bottom:20px;">' +
          '<div class="ze-card-head">' +
            '<div>' +
              '<span class="ze-kicker">Synced Motion-Graphics SFX Film</span>' +
              '<h2 class="ze-title">See ZeroExtract unpack a full drive live.</h2>' +
            '</div>' +
            '<div class="ze-btn-group">' +
              '<button type="button" class="ze-pill-btn" id="ze-play-btn">Pause</button>' +
              '<button type="button" class="ze-pill-btn" id="ze-sound-btn">Unmute SFX</button>' +
              '<button type="button" class="ze-pill-btn is-primary" id="ze-theater-btn">Expand Theater</button>' +
            '</div>' +
          '</div>' +
          '<div class="ze-vid-shell">' +
            '<div class="ze-vid-box">' +
              '<video id="ze-demo-video" width="1920" height="1080" autoplay muted loop playsinline loading="lazy" preload="metadata" controls poster="../assets/zeroextract-demo-poster.jpg">' +
                '<source src="../assets/zeroextract-demo.mp4" type="video/mp4">' +
              '</video>' +
              '<button type="button" class="ze-sound-fab" id="ze-fab-sound">' + speakerSvg(true) + '<span>Muted · Tap for SFX</span></button>' +
            '</div>' +
          '</div>' +
        '</div>';
    }

    var simHtml = '' +
      '<div class="ze-enh-card ze-tilt-active">' +
        '<div class="ze-card-head">' +
          '<div>' +
            '<span class="ze-kicker">Animated Space Monitor</span>' +
            '<h3 class="ze-title">Watch your free space stay flat.</h3>' +
          '</div>' +
          '<span id="ze-sim-status" class="ze-sim-pill">Unpacking 0% · 12 GB flat</span>' +
        '</div>' +
        '<div class="ze-sim-row">' +
          '<div class="ze-btn-group">' +
            '<button type="button" class="ze-pill-btn is-primary" data-ze-mode="zeroextract">ZeroExtract</button>' +
            '<button type="button" class="ze-pill-btn" data-ze-mode="standard">Standard Unzipper</button>' +
          '</div>' +
          '<div class="ze-btn-group">' +
            '<button type="button" class="ze-pill-btn" data-ze-preset="100,12,Game_100GB.zip">100 GB</button>' +
            '<button type="button" class="ze-pill-btn" data-ze-preset="50,6,Mods_50GB.rar">50 GB</button>' +
            '<button type="button" class="ze-pill-btn" id="ze-sim-pause">Pause</button>' +
            '<button type="button" class="ze-pill-btn" id="ze-sim-replay">Replay</button>' +
          '</div>' +
        '</div>' +
        '<div class="ze-sim-bar" role="img" aria-label="Animated disk comparison bar">' +
          '<div id="ze-seg-ext" class="ze-seg ze-seg-ext" style="width:0%"><span>Extracted</span></div>' +
          '<div id="ze-seg-arch" class="ze-seg ze-seg-arch" style="width:89%"><span>Archive</span></div>' +
          '<div id="ze-seg-free" class="ze-seg ze-seg-free"><span>Free</span></div>' +
          '<div id="ze-bar-err" class="ze-bar-err" hidden>Not enough disk space — Standard extractor needs 88 GB more</div>' +
        '</div>' +
        '<div class="ze-chart-box">' +
          '<div class="ze-chart-head">' +
            '<span>Free Disk Space During Extraction</span>' +
            '<span id="ze-chart-readout" style="color:var(--ze-green);">Free space locked flat at 12.0 GB</span>' +
          '</div>' +
          '<svg class="ze-chart-svg" viewBox="0 0 500 54" preserveAspectRatio="none" aria-hidden="true">' +
            '<line x1="0" y1="18" x2="500" y2="18" stroke="rgba(148,163,184,0.35)" stroke-width="1.4" stroke-dasharray="4 4"/>' +
            '<path id="ze-flat-area" d="M0,18 L0,18 L0,50 L0,50 Z" fill="rgba(5,150,105,0.16)"/>' +
            '<path id="ze-flat-line" d="M0,18 L0,18" fill="none" stroke="#059669" stroke-width="2.6" stroke-linecap="round"/>' +
            '<circle id="ze-flat-dot" cx="0" cy="18" r="4.5" fill="#059669" stroke="#FFFFFF" stroke-width="1.8"/>' +
          '</svg>' +
        '</div>' +
        '<div class="ze-sim-stats">' +
          '<span>Extracted: <strong id="ze-val-ext">0 GB</strong></span>' +
          '<span>Archive Left: <strong id="ze-val-arch">100 GB</strong></span>' +
          '<span>Free Space: <strong id="ze-val-free">12 GB</strong></span>' +
        '</div>' +
      '</div>';

    var ghHtml = '' +
      '<div class="ze-enh-card ze-tilt-active">' +
        '<div class="ze-card-head">' +
          '<span class="ze-kicker">Open Source Repository</span>' +
          '<span class="ze-gh-meta">MIT License · Python 3.9+</span>' +
        '</div>' +
        '<div class="ze-gh-row">' +
          '<svg width="28" height="28" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path fill-rule="evenodd" clip-rule="evenodd" d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.53 1.032 1.53 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0112 6.844c.85.004 1.705.115 2.504.337 1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.019 10.019 0 0022 12.017C22 6.484 17.522 2 12 2z"/></svg>' +
          '<div>' +
            '<div class="ze-gh-slug">yadavharshit448-png / ZeroExtract</div>' +
            '<div class="ze-gh-meta">v0.3.2 · 0 Third-Party CLI Dependencies</div>' +
          '</div>' +
        '</div>' +
        '<p class="ze-sub">Verify the exact extraction source code, download standalone Windows/macOS builds from Releases, or report issues directly on GitHub.</p>' +
        '<div class="ze-gh-badges">' +
          '<a class="ze-pill-btn is-primary" href="https://github.com/yadavharshit448-png/ZeroExtract" target="_blank" rel="noopener">View Repository</a>' +
          '<a class="ze-pill-btn" href="https://github.com/yadavharshit448-png/ZeroExtract/releases" target="_blank" rel="noopener">All Releases</a>' +
          '<a class="ze-pill-btn" href="https://github.com/yadavharshit448-png/ZeroExtract/issues" target="_blank" rel="noopener">Issues</a>' +
        '</div>' +
      '</div>';

    wrap.innerHTML = demoHtml + '<div class="ze-enh-grid">' + simHtml + ghHtml + '</div>';
    dlSection.parentNode.insertBefore(wrap, dlSection);

    // Wire V1-V4 injected demo video controls + Theater modal
    var zeVid = document.getElementById('ze-demo-video');
    if (zeVid) {
      var fab = document.getElementById('ze-fab-sound');
      var btnSound = document.getElementById('ze-sound-btn');
      var btnPlay = document.getElementById('ze-play-btn');
      var btnTheater = document.getElementById('ze-theater-btn');

      var modal = document.createElement('dialog');
      modal.className = 'ze-theater-modal';
      modal.innerHTML = '<div class="ze-theater-head"><h3>ZeroExtract App Demo (13.8s · Motion SFX)</h3><div class="ze-btn-group"><button type="button" class="ze-theater-close" id="ze-m-sound">Unmute SFX</button><button type="button" class="ze-theater-close" id="ze-m-close">Close</button></div></div><div class="ze-theater-body"><video id="ze-m-video" width="1920" height="1080" controls playsinline muted loop preload="metadata" poster="../assets/zeroextract-demo-poster.jpg"><source src="../assets/zeroextract-demo.mp4" type="video/mp4"></video></div>';
      document.body.appendChild(modal);
      var mVid = document.getElementById('ze-m-video');
      var mSound = document.getElementById('ze-m-sound');
      var mClose = document.getElementById('ze-m-close');

      function syncZeAudio(isMuted) {
        if (fab) {
          fab.classList.toggle('is-unmuted', !isMuted);
          fab.innerHTML = speakerSvg(isMuted) + '<span>' + (isMuted ? 'Muted · Tap for SFX' : 'SFX On · Tap to Mute') + '</span>';
        }
        if (btnSound) {
          btnSound.textContent = isMuted ? 'Unmute SFX' : 'Mute SFX';
          btnSound.classList.toggle('is-unmuted', !isMuted);
        }
        if (mSound) mSound.textContent = isMuted ? 'Unmute SFX' : 'Mute SFX';
      }
      function toggleMute() {
        var next = !zeVid.muted;
        zeVid.muted = next;
        mVid.muted = next;
        if (zeVid.paused) zeVid.play().catch(function () {});
        syncZeAudio(next);
      }

      if (prefersReduced) { zeVid.removeAttribute('autoplay'); zeVid.pause(); btnPlay.textContent = 'Play'; }
      else zeVid.play().catch(function () {});
      syncZeAudio(true);

      if (fab) fab.addEventListener('click', toggleMute);
      if (btnSound) btnSound.addEventListener('click', toggleMute);
      if (mSound) mSound.addEventListener('click', toggleMute);
      if (btnPlay) btnPlay.addEventListener('click', function () {
        if (zeVid.paused) zeVid.play().catch(function () {}); else zeVid.pause();
      });
      zeVid.addEventListener('play', function () { btnPlay.textContent = 'Pause'; });
      zeVid.addEventListener('pause', function () { btnPlay.textContent = 'Play'; });
      zeVid.addEventListener('volumechange', function () { syncZeAudio(zeVid.muted || zeVid.volume === 0); });

      if (btnTheater) {
        btnTheater.addEventListener('click', function () {
          mVid.muted = zeVid.muted;
          mVid.currentTime = zeVid.currentTime;
          zeVid.pause();
          if (typeof modal.showModal === 'function') modal.showModal(); else modal.setAttribute('open', '');
          mVid.play().catch(function () {});
        });
      }
      function closeM() {
        mVid.pause();
        if (typeof modal.close === 'function') modal.close(); else modal.removeAttribute('open');
        if (!prefersReduced) zeVid.play().catch(function () {});
      }
      if (mClose) mClose.addEventListener('click', closeM);
      modal.addEventListener('click', function (e) { if (e.target === modal) closeM(); });
    }

    // Wire Live Flat-Space Loop Monitor
    var sMode = 'zeroextract', sArch = 100, sFree = 12, sPlay = !prefersReduced, sProg = prefersReduced ? 0.54 : 0, sLast = 0;
    var elStat = document.getElementById('ze-sim-status');
    var elExt = document.getElementById('ze-seg-ext');
    var elArch = document.getElementById('ze-seg-arch');
    var elErr = document.getElementById('ze-bar-err');
    var elLine = document.getElementById('ze-flat-line');
    var elArea = document.getElementById('ze-flat-area');
    var elDot = document.getElementById('ze-flat-dot');
    var elRead = document.getElementById('ze-chart-readout');
    var vExt = document.getElementById('ze-val-ext');
    var vArch = document.getElementById('ze-val-arch');
    var vFree = document.getElementById('ze-val-free');
    var bPause = document.getElementById('ze-sim-pause');
    var bReplay = document.getElementById('ze-sim-replay');

    function drawSim() {
      var total = sArch + sFree;
      var p = Math.min(1, Math.max(0, sProg));
      if (sMode === 'zeroextract') {
        elErr.hidden = true;
        var extG = sArch * p, archG = sArch * (1 - p);
        elExt.style.width = ((extG / total) * 100).toFixed(2) + '%';
        elArch.style.width = ((archG / total) * 100).toFixed(2) + '%';
        vExt.textContent = Math.round(extG) + ' GB';
        vArch.textContent = Math.round(archG) + ' GB';
        vFree.textContent = sFree + ' GB';
        elStat.textContent = (p >= 0.99 ? 'Complete · ' : 'Unpacking ' + Math.round(p * 100) + '% · ') + sFree + ' GB flat';
        elStat.className = 'ze-sim-pill';

        var cx = Math.max(4, p * 496);
        elLine.setAttribute('d', 'M0,18 L' + cx.toFixed(1) + ',18');
        elLine.setAttribute('stroke', cfg.green);
        elArea.setAttribute('d', 'M0,18 L' + cx.toFixed(1) + ',18 L' + cx.toFixed(1) + ',50 L0,50 Z');
        elArea.setAttribute('fill', 'rgba(5,150,105,0.16)');
        elDot.setAttribute('cx', cx.toFixed(1));
        elDot.setAttribute('cy', '18');
        elDot.setAttribute('fill', cfg.green);
        elRead.textContent = 'Free space locked flat at ' + sFree + '.0 GB';
        elRead.style.color = 'var(--ze-green)';
      } else {
        var crashR = sFree / sArch;
        var hit = p >= crashR;
        var curR = Math.min(p, crashR);
        var curE = Math.round(sArch * curR);
        var curF = Math.max(0, sFree - curE);
        if (hit) {
          elErr.hidden = false;
          elErr.textContent = 'Not enough disk space — Standard needs ' + (sArch - sFree) + ' GB more';
          vExt.textContent = sFree + ' GB (Stopped)';
          vArch.textContent = sArch + ' GB';
          vFree.textContent = '0 GB';
          elStat.textContent = 'Fails at ' + Math.round(crashR * 100) + '% · Full';
        } else {
          elErr.hidden = true;
          elExt.style.width = ((curE / total) * 100).toFixed(2) + '%';
          elArch.style.width = ((sArch / total) * 100).toFixed(2) + '%';
          vExt.textContent = curE + ' GB';
          vArch.textContent = sArch + ' GB';
          vFree.textContent = curF + ' GB';
          elStat.textContent = 'Eating free space · ' + curF + ' GB left';
        }
        elStat.className = 'ze-sim-pill is-fail';
        var wx = Math.max(10, crashR * 496);
        var kx = Math.min(wx, Math.max(4, p * 496));
        var ky = 18 + (1 - curF / Math.max(1, sFree)) * 28;
        elLine.setAttribute('d', 'M0,18 L' + kx.toFixed(1) + ',' + ky.toFixed(1));
        elLine.setAttribute('stroke', '#DC2626');
        elArea.setAttribute('d', 'M0,18 L' + kx.toFixed(1) + ',' + ky.toFixed(1) + ' L' + kx.toFixed(1) + ',50 L0,50 Z');
        elArea.setAttribute('fill', 'rgba(220,38,38,0.14)');
        elDot.setAttribute('cx', kx.toFixed(1));
        elDot.setAttribute('cy', ky.toFixed(1));
        elDot.setAttribute('fill', '#DC2626');
        elRead.textContent = hit ? 'Free space hit 0.0 GB · Stopped' : 'Dropping fast: ' + curF.toFixed(1) + ' GB left';
        elRead.style.color = '#DC2626';
      }
    }

    function loopSim(ts) {
      if (!sLast) sLast = ts;
      var dt = Math.min(0.05, (ts - sLast) / 1000);
      sLast = ts;
      if (sPlay && !prefersReduced) {
        var maxP = sMode === 'zeroextract' ? 1.24 : (sFree / sArch + 0.36);
        sProg += dt * 0.2;
        if (sProg > maxP) sProg = 0;
        drawSim();
      }
      requestAnimationFrame(loopSim);
    }
    drawSim();
    requestAnimationFrame(loopSim);

    wrap.querySelectorAll('[data-ze-mode]').forEach(function (b) {
      b.addEventListener('click', function () {
        sMode = b.getAttribute('data-ze-mode');
        wrap.querySelectorAll('[data-ze-mode]').forEach(function (x) { x.classList.toggle('is-primary', x === b); });
        sProg = prefersReduced ? 0.54 : 0;
        drawSim();
      });
    });
    wrap.querySelectorAll('[data-ze-preset]').forEach(function (b) {
      b.addEventListener('click', function () {
        var parts = b.getAttribute('data-ze-preset').split(',');
        sArch = Number(parts[0]);
        sFree = Number(parts[1]);
        sProg = prefersReduced ? 0.54 : 0;
        drawSim();
      });
    });
    if (bPause) {
      bPause.textContent = sPlay ? 'Pause' : 'Play';
      bPause.addEventListener('click', function () { sPlay = !sPlay; bPause.textContent = sPlay ? 'Pause' : 'Play'; });
    }
    if (bReplay) {
      bReplay.addEventListener('click', function () { sProg = 0; sPlay = true; bPause.textContent = 'Pause'; drawSim(); });
    }
  }

  /* 3. Subtle 3D Card Tilt Across Cards (skip interactive canvases) */
  function upgrade3DTilt() {
    if (prefersReduced) return;
    document.querySelectorAll('.ze-tilt-active, .glass-card, .bento-card, .safety-card, .step-card').forEach(function (el) {
      if (el.querySelector('canvas')) return;
      el.classList.add('ze-tilt-active');
      el.addEventListener('pointermove', function (e) {
        if (e.pointerType === 'touch') return;
        var r = el.getBoundingClientRect();
        var nx = (e.clientX - r.left) / Math.max(1, r.width) - 0.5;
        var ny = (e.clientY - r.top) / Math.max(1, r.height) - 0.5;
        el.style.setProperty('--ze-ry', (nx * 3.0).toFixed(2) + 'deg');
        el.style.setProperty('--ze-rx', (-ny * 2.6).toFixed(2) + 'deg');
      });
      el.addEventListener('pointerleave', function () {
        el.style.setProperty('--ze-rx', '0deg');
        el.style.setProperty('--ze-ry', '0deg');
      });
    });
  }

  /* 4. Attach Anidoodle + Cinetic Plushy Buddy Right On Download Card Top Line */
  function attachPlushy() {
    var dlCard = document.querySelector(cfg.dlCard);
    var dlSection = document.querySelector(cfg.dlSection) || dlCard;
    if (!dlCard || document.getElementById('ze-plushy-stage')) return;

    if (dlSection) {
      dlSection.style.scrollMarginTop = '84px';
    }

    var anchor = document.createElement('div');
    anchor.className = 'ze-plushy-anchor';
    var mt = parseFloat(window.getComputedStyle(dlCard).marginTop) || 0;
    anchor.style.marginBottom = (-mt - 10) + 'px';

    var stage = document.createElement('div');
    stage.id = 'ze-plushy-stage';
    stage.className = 'ze-plushy-stage';
    stage.setAttribute('aria-hidden', 'true');
    stage.innerHTML = '' +
      '<button type="button" id="ze-plushy-buddy" class="ze-plushy-rig" tabindex="-1" title="ZeroExtract Plushy Buddy">' +
        '<svg class="ze-plushy-svg" viewBox="0 0 180 120" width="160" height="106" fill="none">' +
          '<defs>' +
            '<linearGradient id="zeFurGrad" x1="90" y1="16" x2="90" y2="112" gradientUnits="userSpaceOnUse"><stop offset="0%" stop-color="#FFFDF9"/><stop offset="65%" stop-color="#F7EFE4"/><stop offset="100%" stop-color="#EADBC8"/></linearGradient>' +
            '<linearGradient id="zeEarGrad" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#D99B66"/><stop offset="100%" stop-color="#B87642"/></linearGradient>' +
          '</defs>' +
          '<g id="ze-plushy-head" class="ze-plushy-head">' +
            '<g><ellipse cx="47" cy="36" rx="17" ry="19" transform="rotate(-18 47 36)" fill="url(#zeEarGrad)" stroke="#231F20" stroke-width="2.5"/><ellipse cx="48" cy="38" rx="9" ry="10.5" transform="rotate(-18 48 38)" fill="#FAD2D2"/></g>' +
            '<g><ellipse cx="133" cy="36" rx="17" ry="19" transform="rotate(18 133 36)" fill="url(#zeEarGrad)" stroke="#231F20" stroke-width="2.5"/><ellipse cx="132" cy="38" rx="9" ry="10.5" transform="rotate(18 132 38)" fill="#FAD2D2"/></g>' +
            '<path d="M24,124 L26,114 C25,58 46,24 90,24 C134,24 155,58 154,114 L156,124 Z" fill="url(#zeFurGrad)" stroke="#231F20" stroke-width="2.8" stroke-linejoin="round"/>' +
            '<path d="M84,24 C86,15 92,16 90,24 C95,18 99,21 95,25" fill="none" stroke="#231F20" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"/>' +
            '<path d="M32,98 Q90,113 148,98 L151,116 Q90,126 29,116 Z" fill="' + cfg.accent + '" stroke="#231F20" stroke-width="2.3" stroke-linejoin="round"/>' +
            '<circle cx="90" cy="108" r="5" fill="#FDE68A" stroke="#231F20" stroke-width="1.8"/>' +
            '<ellipse cx="52" cy="76" rx="9" ry="5" fill="#FDA4AF" opacity="0.72"/>' +
            '<ellipse cx="128" cy="76" rx="9" ry="5" fill="#FDA4AF" opacity="0.72"/>' +
            '<g><circle cx="67" cy="64" r="9.5" fill="#FFFFFF" stroke="#231F20" stroke-width="2.2"/><g id="ze-plushy-pupil-l"><circle cx="67" cy="64" r="5.6" fill="#1E293B"/><circle cx="69" cy="61.6" r="2.1" fill="#FFFFFF"/><circle cx="65" cy="66.2" r="1.0" fill="#FFFFFF" opacity="0.8"/></g><ellipse class="ze-plushy-lid" cx="67" cy="64" rx="10" ry="0" fill="#F7EFE4"/></g>' +
            '<g><circle cx="113" cy="64" r="9.5" fill="#FFFFFF" stroke="#231F20" stroke-width="2.2"/><g id="ze-plushy-pupil-r"><circle cx="113" cy="64" r="5.6" fill="#1E293B"/><circle cx="115" cy="61.6" r="2.1" fill="#FFFFFF"/><circle cx="111" cy="66.2" r="1.0" fill="#FFFFFF" opacity="0.8"/></g><ellipse class="ze-plushy-lid" cx="113" cy="64" rx="10" ry="0" fill="#F7EFE4"/></g>' +
            '<ellipse cx="90" cy="74" rx="4.6" ry="3.3" fill="#231F20"/>' +
            '<path d="M84,81 Q87,85 90,81 Q93,85 96,81" fill="none" stroke="#231F20" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>' +
          '</g>' +
          '<g><ellipse cx="52" cy="112" rx="14" ry="8.5" fill="#FFFDF9" stroke="#231F20" stroke-width="2.4"/><ellipse cx="128" cy="112" rx="14" ry="8.5" fill="#FFFDF9" stroke="#231F20" stroke-width="2.4"/></g>' +
        '</svg>' +
      '</button>';

    anchor.appendChild(stage);
    if (ver === 'v5') {
      var wrap7 = document.createElement('div');
      wrap7.className = 'ze-v5-col7';
      dlCard.parentNode.insertBefore(wrap7, dlCard);
      wrap7.appendChild(anchor);
      wrap7.appendChild(dlCard);
      if (dlSection) dlSection.style.marginTop = '96px';
    } else {
      dlCard.parentNode.insertBefore(anchor, dlCard);
    }

    var head = document.getElementById('ze-plushy-head');
    var pupilL = document.getElementById('ze-plushy-pupil-l');
    var pupilR = document.getElementById('ze-plushy-pupil-r');
    var buddy = document.getElementById('ze-plushy-buddy');
    var popped = false;
    var pointerX = window.innerWidth * 0.5;
    var pointerY = window.innerHeight * 0.35;
    var eyeX = 0, eyeY = 0, tiltDeg = 0, nodY = 0;

    function checkPop() {
      var rect = dlCard.getBoundingClientRect();
      var shouldPop = rect.top < window.innerHeight * 0.90 && rect.bottom > 60;
      if (shouldPop !== popped) {
        popped = shouldPop;
        stage.classList.toggle('is-popped', popped);
      }
    }
    if ('IntersectionObserver' in window) {
      var obs = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            popped = true;
            stage.classList.add('is-popped');
          } else if (entry.boundingClientRect.top > window.innerHeight * 0.92) {
            popped = false;
            stage.classList.remove('is-popped');
          }
        });
      }, { threshold: 0.06 });
      obs.observe(dlCard);
    }
    window.addEventListener('scroll', checkPop, { passive: true });
    checkPop();

    window.addEventListener('pointermove', function (e) {
      pointerX = e.clientX;
      pointerY = e.clientY;
    }, { passive: true });

    if (buddy) {
      buddy.addEventListener('click', function () {
        stage.classList.remove('is-bouncing');
        void stage.offsetWidth;
        stage.classList.add('is-bouncing');
      });
    }

    setInterval(function () {
      if (!popped || prefersReduced) return;
      stage.classList.add('is-blinking');
      setTimeout(function () { stage.classList.remove('is-blinking'); }, 150);
    }, 3900);

    function trackPlushy() {
      if (popped && !prefersReduced && head && pupilL && pupilR) {
        var r = head.getBoundingClientRect();
        var cx = r.left + r.width * 0.5;
        var cy = r.top + r.height * 0.48;
        var dx = pointerX - cx;
        var dy = pointerY - cy;
        var dist = Math.hypot(dx, dy) || 1;
        var reach = Math.min(1, dist / 260);
        var ux = dx / dist, uy = dy / dist;

        eyeX += (ux * 5.6 * reach - eyeX) * 0.24;
        eyeY += (uy * 3.6 * reach - eyeY) * 0.24;
        tiltDeg += (Math.max(-1, Math.min(1, dx / 420)) * 10.5 - tiltDeg) * 0.11;
        nodY += (Math.max(-2.5, Math.min(2.5, (dy / 420) * 2.5)) - nodY) * 0.11;

        var eyeT = 'translate(' + eyeX.toFixed(2) + ' ' + eyeY.toFixed(2) + ')';
        pupilL.setAttribute('transform', eyeT);
        pupilR.setAttribute('transform', eyeT);
        head.style.transform = 'translateY(' + nodY.toFixed(2) + 'px) rotate(' + tiltDeg.toFixed(2) + 'deg)';
      }
      requestAnimationFrame(trackPlushy);
    }
    requestAnimationFrame(trackPlushy);
  }

  function boot() {
    var dlSection = document.querySelector(cfg.dlSection) || document.querySelector(cfg.dlCard);
    upgradeExistingVideos();
    injectEnhancementSection(dlSection);
    attachPlushy();
    upgrade3DTilt();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();

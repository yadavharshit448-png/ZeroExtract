/* ZeroExtract — Interactive Static Runtime (./app.js)
 * Strictly grounded in ZeroExtract v0.2.0 source modules.
 * Zero external dependencies, zero violet colors, safe DOM rendering.
 */
(function () {
  'use strict';

  var reducedMotionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
  function isReducedMotion() {
    return Boolean(reducedMotionQuery && reducedMotionQuery.matches);
  }

  /* ------------------------------------------------------------------ */
  /* 1. Announcement bar & Mobile drawer                                */
  /* ------------------------------------------------------------------ */
  var announcementBar = document.getElementById('announcement-bar');
  var dismissBtn = document.getElementById('dismiss-announcement');
  if (announcementBar && dismissBtn) {
    dismissBtn.addEventListener('click', function () {
      announcementBar.setAttribute('hidden', '');
    });
  }

  var menuToggle = document.getElementById('nav-menu-toggle');
  var mobileDrawer = document.getElementById('mobile-nav-drawer');
  function setMobileDrawer(open) {
    if (!menuToggle || !mobileDrawer) return;
    if (open) {
      mobileDrawer.removeAttribute('hidden');
      menuToggle.setAttribute('aria-expanded', 'true');
      menuToggle.setAttribute('aria-label', 'Close navigation menu');
      document.body.classList.add('drawer-open');
    } else {
      mobileDrawer.setAttribute('hidden', '');
      menuToggle.setAttribute('aria-expanded', 'false');
      menuToggle.setAttribute('aria-label', 'Open navigation menu');
      document.body.classList.remove('drawer-open');
    }
  }

  if (menuToggle && mobileDrawer) {
    menuToggle.addEventListener('click', function () {
      var expanded = menuToggle.getAttribute('aria-expanded') === 'true';
      setMobileDrawer(!expanded);
    });

    var drawerLinks = mobileDrawer.querySelectorAll('a');
    for (var i = 0; i < drawerLinks.length; i++) {
      drawerLinks[i].addEventListener('click', function () {
        setMobileDrawer(false);
      });
    }
  }

  /* ------------------------------------------------------------------ */
  /* 2. HeroField Canvas 2D (Radial Particle Vortex, Zero Violet)       */
  /* ------------------------------------------------------------------ */
  var heroCanvas = document.getElementById('hero-particles');
  var heroParticles = [];
  var HERO_COLORS = ['#3279f9', '#4285f4', '#0ea5e9', '#10b981', '#f59e0b', '#ea4335'];

  function initHeroParticles(w, h) {
    heroParticles = [];
    var count = w < 640 ? 90 : 170;
    var minR = Math.max(Math.min(w, h) * 0.34, w < 640 ? 155 : 220);
    var maxR = Math.max(w, h) * 0.64;
    for (var k = 0; k < count; k++) {
      var angle = (k / count) * Math.PI * 2 + (k % 5) * 0.13;
      var radius = minR + ((k * 37) % 100) / 100 * (maxR - minR);
      heroParticles.push({
        angle: angle,
        radius: radius,
        speed: 0.0007 + (k % 7) * 0.00018,
        len: 5 + (k % 6) * 2.2,
        width: 1.6 + (k % 3) * 0.6,
        color: HERO_COLORS[k % HERO_COLORS.length],
        alpha: 0.42 + (k % 5) * 0.11
      });
    }
  }

  function drawHeroFrame(ctx, w, h, step) {
    ctx.clearRect(0, 0, w, h);
    var cx = w * 0.5;
    var cy = h * 0.5;
    for (var k = 0; k < heroParticles.length; k++) {
      var p = heroParticles[k];
      var a = p.angle + step * p.speed;
      var x = cx + Math.cos(a) * p.radius;
      var y = cy + Math.sin(a) * p.radius * 0.82;
      var dx = Math.cos(a + 0.35) * p.len;
      var dy = Math.sin(a + 0.35) * p.len;
      ctx.save();
      ctx.globalAlpha = p.alpha;
      ctx.strokeStyle = p.color;
      ctx.lineWidth = p.width;
      ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(x + dx, y + dy);
      ctx.stroke();
      ctx.restore();
    }
    // Keep clean negative space around centered hero lockup & H1
    var clearR = w < 640 ? Math.min(w * 0.46, 170) : Math.min(w * 0.31, 340);
    var veil = ctx.createRadialGradient(cx, cy, clearR * 0.45, cx, cy, clearR * 1.15);
    veil.addColorStop(0, 'rgba(255, 255, 255, 0.96)');
    veil.addColorStop(0.7, 'rgba(255, 255, 255, 0.72)');
    veil.addColorStop(1, 'rgba(255, 255, 255, 0)');
    ctx.fillStyle = veil;
    ctx.beginPath();
    ctx.arc(cx, cy, clearR * 1.15, 0, Math.PI * 2);
    ctx.fill();
  }

  /* ------------------------------------------------------------------ */
  /* 3. ShowcaseConstellation Canvas (50 GB Example Disk Simulation)    */
  /* ------------------------------------------------------------------ */
  var showcaseCanvas = document.getElementById('showcase-constellation');
  var showcaseTelemetry = document.getElementById('showcase-telemetry');
  var pauseShowcaseBtn = document.getElementById('pause-showcase');
  var simButtons = document.querySelectorAll('[data-sim-mode]');
  var simMode = 'zeroextract';
  var showcasePaused = false;
  var simProgress = 0.58;

  function updateShowcaseTelemetry(pct) {
    if (!showcaseTelemetry) return;
    var extractedGb = (50 * pct).toFixed(1);
    if (simMode === 'zeroextract') {
      var freeGb = (5.0 + 0.2 * Math.sin(pct * Math.PI)).toFixed(1);
      showcaseTelemetry.textContent =
        '50 GB example on 55 GB free · Extracted ' + extractedGb + ' GB · Free cushion ~' + freeGb + ' GB';
    } else {
      var requiredGb = (50 + 50 * pct).toFixed(1);
      showcaseTelemetry.textContent =
        'Standard 2x extractor · Archive 50.0 GB + Output ' + extractedGb + ' GB = ' + requiredGb + ' GB needed (ENOSPC at 55 GB)';
    }
  }

  function drawShowcaseFrame(ctx, w, h, progress, tick) {
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = '#000000';
    ctx.fillRect(0, 0, w, h);

    // Subtle radial blue glow
    var grad = ctx.createRadialGradient(w * 0.5, h * 0.48, 12, w * 0.5, h * 0.48, Math.max(w, h) * 0.52);
    grad.addColorStop(0, simMode === 'zeroextract' ? 'rgba(50, 121, 249, 0.22)' : 'rgba(234, 67, 53, 0.20)');
    grad.addColorStop(0.55, 'rgba(14, 165, 233, 0.06)');
    grad.addColorStop(1, 'rgba(0, 0, 0, 0)');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);

    // Dot-matrix cluster field representing 64 KB archive blocks -> extracted payload
    var cols = w < 600 ? 22 : 38;
    var rows = w < 600 ? 10 : 14;
    var padX = w * 0.1;
    var padY = h * 0.26;
    var gridW = w - padX * 2;
    var gridH = h - padY * 2;
    var cellX = gridW / Math.max(1, cols - 1);
    var cellY = gridH / Math.max(1, rows - 1);
    var totalDots = cols * rows;
    var activeDots = Math.floor(totalDots * progress);

    for (var r = 0; r < rows; r++) {
      for (var c = 0; c < cols; c++) {
        var idx = r * cols + c;
        var px = padX + c * cellX;
        var py = padY + r * cellY + Math.sin(c * 0.35 + tick * 0.03) * 3;
        var distCenter = Math.abs(c - cols / 2) / (cols / 2);

        if (simMode === 'zeroextract') {
          if (idx < activeDots) {
            ctx.fillStyle = 'rgba(16, 185, 129, 0.86)';
          } else {
            ctx.fillStyle = 'rgba(50, 121, 249, ' + (0.28 + (1 - distCenter) * 0.52).toFixed(2) + ')';
          }
        } else {
          if (idx < activeDots) {
            ctx.fillStyle = progress > 0.1 ? 'rgba(234, 67, 53, 0.86)' : 'rgba(245, 158, 11, 0.78)';
          } else {
            ctx.fillStyle = 'rgba(178, 187, 197, 0.28)';
          }
        }

        ctx.beginPath();
        ctx.arc(px, py, w < 600 ? 2.2 : 2.8, 0, Math.PI * 2);
        ctx.fill();
      }
    }
  }

  for (var sb = 0; sb < simButtons.length; sb++) {
    simButtons[sb].addEventListener('click', function () {
      var mode = this.getAttribute('data-sim-mode');
      if (!mode) return;
      simMode = mode;
      for (var j = 0; j < simButtons.length; j++) {
        simButtons[j].setAttribute('aria-pressed', simButtons[j] === this ? 'true' : 'false');
      }
      updateShowcaseTelemetry(simProgress);
      if (showcaseCanvas) {
        var sctx = showcaseCanvas.getContext('2d');
        if (sctx) drawShowcaseFrame(sctx, showcaseCanvas.clientWidth, showcaseCanvas.clientHeight, simProgress, 0);
      }
    });
  }

  if (pauseShowcaseBtn) {
    pauseShowcaseBtn.addEventListener('click', function () {
      showcasePaused = !showcasePaused;
      pauseShowcaseBtn.setAttribute('aria-pressed', showcasePaused ? 'true' : 'false');
      pauseShowcaseBtn.setAttribute('aria-label', showcasePaused ? 'Play showcase simulation' : 'Pause showcase simulation');
      var pauseIcon = pauseShowcaseBtn.querySelector('[data-icon-pause]');
      var playIcon = pauseShowcaseBtn.querySelector('[data-icon-play]');
      if (pauseIcon && playIcon) {
        if (showcasePaused) {
          pauseIcon.setAttribute('hidden', '');
          playIcon.removeAttribute('hidden');
        } else {
          playIcon.setAttribute('hidden', '');
          pauseIcon.removeAttribute('hidden');
        }
      }
    });
  }

  /* ------------------------------------------------------------------ */
  /* 4. WarpField Canvas 2D (Bottom CTA Blue Streaks)                   */
  /* ------------------------------------------------------------------ */
  var warpCanvas = document.getElementById('warp-particles');
  var warpStars = [];
  function initWarpStars() {
    warpStars = [];
    for (var k = 0; k < 120; k++) {
      warpStars.push({
        angle: ((k * 137.5) % 360) * (Math.PI / 180),
        dist: 0.08 + ((k * 29) % 100) / 100 * 0.92,
        speed: 0.002 + (k % 5) * 0.0009,
        blue: k % 4 === 0 ? '#0ea5e9' : '#3279f9'
      });
    }
  }

  function drawWarpFrame(ctx, w, h, tick) {
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = '#000000';
    ctx.fillRect(0, 0, w, h);
    var cx = w * 0.56;
    var cy = h * 0.5;
    var maxD = Math.max(w, h) * 0.72;

    for (var k = 0; k < warpStars.length; k++) {
      var st = warpStars[k];
      var d = (st.dist + tick * st.speed) % 1;
      var r1 = d * maxD;
      var r2 = r1 + 6 + d * 18;
      ctx.strokeStyle = st.blue;
      ctx.globalAlpha = 0.25 + d * 0.7;
      ctx.lineWidth = 1.5 + d * 1.3;
      ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.moveTo(cx + Math.cos(st.angle) * r1, cy + Math.sin(st.angle) * r1);
      ctx.lineTo(cx + Math.cos(st.angle) * r2, cy + Math.sin(st.angle) * r2);
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }

  /* Canvas Resize & RAF Loop */
  function syncCanvasSize(canvas) {
    if (!canvas) return null;
    var rect = canvas.getBoundingClientRect();
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    var w = Math.max(1, Math.floor(rect.width));
    var h = Math.max(1, Math.floor(rect.height));
    if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
      canvas.width = w * dpr;
      canvas.height = h * dpr;
    }
    var ctx = canvas.getContext('2d');
    if (ctx) ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx: ctx, w: w, h: h };
  }

  initWarpStars();
  if (heroCanvas) initHeroParticles(heroCanvas.clientWidth || 1200, heroCanvas.clientHeight || 640);

  var rafId = null;
  var animTick = 0;

  function renderCanvases(animate) {
    if (heroCanvas) {
      var hc = syncCanvasSize(heroCanvas);
      if (hc && hc.ctx) drawHeroFrame(hc.ctx, hc.w, hc.h, animTick);
    }
    if (showcaseCanvas) {
      var sc = syncCanvasSize(showcaseCanvas);
      if (sc && sc.ctx) {
        if (animate && !showcasePaused) {
          simProgress += 0.0018;
          if (simProgress > 1) simProgress = 0.08;
          updateShowcaseTelemetry(simProgress);
        }
        drawShowcaseFrame(sc.ctx, sc.w, sc.h, simProgress, animTick);
      }
    }
    if (warpCanvas) {
      var wc = syncCanvasSize(warpCanvas);
      if (wc && wc.ctx) drawWarpFrame(wc.ctx, wc.w, wc.h, animTick);
    }
  }

  function startCanvasLoop() {
    if (rafId !== null) {
      window.cancelAnimationFrame(rafId);
      rafId = null;
    }
    if (isReducedMotion()) {
      renderCanvases(false);
      return;
    }
    function frame() {
      animTick += 1;
      renderCanvases(true);
      rafId = window.requestAnimationFrame(frame);
    }
    rafId = window.requestAnimationFrame(frame);
  }

  updateShowcaseTelemetry(simProgress);
  startCanvasLoop();

  window.addEventListener('resize', function () {
    if (heroCanvas) initHeroParticles(heroCanvas.clientWidth || 1200, heroCanvas.clientHeight || 640);
    if (isReducedMotion()) renderCanvases(false);
  });

  if (reducedMotionQuery && typeof reducedMotionQuery.addEventListener === 'function') {
    reducedMotionQuery.addEventListener('change', function () {
      startCanvasLoop();
    });
  }

  /* ------------------------------------------------------------------ */
  /* 5. Section 5: Format Engines & CLI Tabs + Clipboard Copy           */
  /* ------------------------------------------------------------------ */
  var engineTabs = document.querySelectorAll('[data-engine]');
  var enginePanels = document.querySelectorAll('[data-engine-panel]');
  for (var et = 0; et < engineTabs.length; et++) {
    engineTabs[et].addEventListener('click', function () {
      var key = this.getAttribute('data-engine');
      for (var i = 0; i < engineTabs.length; i++) {
        engineTabs[i].setAttribute('aria-selected', engineTabs[i] === this ? 'true' : 'false');
      }
      for (var j = 0; j < enginePanels.length; j++) {
        if (enginePanels[j].getAttribute('data-engine-panel') === key) {
          enginePanels[j].removeAttribute('hidden');
        } else {
          enginePanels[j].setAttribute('hidden', '');
        }
      }
    });
  }

  var CLI_EXAMPLES = {
    extract: {
      cmd: 'zeroextract "D:\\Downloads\\GameArchive.zip" -o "D:\\Games\\GameArchive"',
      out:
        '[INFO] Running 0-byte preflight verification on GameArchive.zip...\n' +
        '[INFO] Extracting \'GameArchive.zip\' via reverse tail-truncation + sparse hole-punching...\n' +
        '[INFO] Extraction complete for \'GameArchive.zip\'.'
    },
    'dry-run': {
      cmd: 'zeroextract "D:\\Downloads\\GameArchive.zip" --dry-run',
      out:
        '[INFO] Running 0-byte preflight verification on GameArchive.zip...\n' +
        '[INFO] [Dry-Run] Archive \'GameArchive.zip\' verified intact. Members: 142, uncompressed payload: 53687091200 bytes. Zero files written, archive untouched.'
    },
    encrypted: {
      cmd: 'zeroextract "archive.7z" -p "secret" -o "./out"',
      out:
        '[INFO] Running 0-byte preflight verification on archive.7z...\n' +
        '[INFO] Extracting 7z archive in-place with sparse hole-punching: archive.7z...\n' +
        '[INFO] Successfully extracted 24 files from \'archive.7z\' into \'./out\'.'
    },
    headroom: {
      cmd: 'zeroextract "dataset.rar" --chunk-size 1048576 --min-headroom 10485760',
      out:
        '[INFO] Running 0-byte preflight verification on dataset.rar...\n' +
        '[INFO] Extracting RAR archive in-place with sparse hole-punching: dataset.rar...\n' +
        '[INFO] Successfully extracted 18 files from \'dataset.rar\' into \'./dataset\'.'
    }
  };

  var cliTabs = document.querySelectorAll('[data-cli]');
  var cliCommandEl = document.getElementById('cli-command');
  var cliOutputEl = document.getElementById('cli-output');
  var copyCliBtn = document.getElementById('copy-cli-btn');
  var activeCliKey = 'extract';

  for (var ct = 0; ct < cliTabs.length; ct++) {
    cliTabs[ct].addEventListener('click', function () {
      var key = this.getAttribute('data-cli');
      if (!key || !CLI_EXAMPLES[key]) return;
      activeCliKey = key;
      for (var i = 0; i < cliTabs.length; i++) {
        cliTabs[i].setAttribute('aria-selected', cliTabs[i] === this ? 'true' : 'false');
      }
      if (cliCommandEl) cliCommandEl.textContent = CLI_EXAMPLES[key].cmd;
      if (cliOutputEl) cliOutputEl.textContent = CLI_EXAMPLES[key].out;
    });
  }

  function copyTextSafe(text, buttonEl, defaultLabel) {
    function showFeedback() {
      if (!buttonEl) return;
      buttonEl.textContent = 'Copied';
      window.setTimeout(function () {
        buttonEl.textContent = defaultLabel;
      }, 1500);
    }
    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
      navigator.clipboard.writeText(text).then(showFeedback, function () {
        fallbackCopy(text);
        showFeedback();
      });
    } else {
      fallbackCopy(text);
      showFeedback();
    }
  }

  function fallbackCopy(text) {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand('copy');
    } catch (e) {
      // Ignore clipboard failures in restricted environments
    }
    document.body.removeChild(ta);
  }

  var COPY_ICON_SVG = '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="5" width="9" height="9" rx="1.5"/><path d="M11 5V3.5A1.5 1.5 0 0 0 9.5 2h-6A1.5 1.5 0 0 0 2 3.5v6A1.5 1.5 0 0 0 3.5 11H5"/></svg>';
  var CHECK_ICON_SVG = '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 8.5l3.2 3.2L13 4.8"/></svg>';
  var copyFlashTimer = null;

  function runSegueCopyFlash(buttonEl) {
    if (!buttonEl) return;
    var iconEl = buttonEl.querySelector('.cast-copy-icon');
    var labelEl = buttonEl.querySelector('.cast-copy-label');
    window.clearTimeout(copyFlashTimer);
    buttonEl.classList.remove('is-flashing');
    void buttonEl.offsetWidth;
    buttonEl.classList.add('is-copied');
    if (!isReducedMotion()) {
      buttonEl.classList.add('is-flashing');
    }
    if (iconEl) iconEl.innerHTML = CHECK_ICON_SVG;
    if (labelEl) labelEl.textContent = 'Copied';
    copyFlashTimer = window.setTimeout(function () {
      buttonEl.classList.remove('is-copied', 'is-flashing');
      if (iconEl) iconEl.innerHTML = COPY_ICON_SVG;
      if (labelEl) labelEl.textContent = 'Copy Command';
    }, 1400);
  }

  if (copyCliBtn) {
    copyCliBtn.addEventListener('click', function () {
      var entry = CLI_EXAMPLES[activeCliKey] || CLI_EXAMPLES.extract;
      if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
        navigator.clipboard.writeText(entry.cmd).then(
          function () { runSegueCopyFlash(copyCliBtn); },
          function () { fallbackCopy(entry.cmd); runSegueCopyFlash(copyCliBtn); }
        );
      } else {
        fallbackCopy(entry.cmd);
        runSegueCopyFlash(copyCliBtn);
      }
    });
  }

  /* ------------------------------------------------------------------ */
  /* 6. Section 5 Card 3: Desktop GUI Pause/Resume Toggle               */
  /* ------------------------------------------------------------------ */
  var guiPauseBtn = document.getElementById('gui-pause-btn');
  var guiStatusPill = document.getElementById('gui-status-pill');
  var guiProgressFill = document.getElementById('gui-progress-fill');
  var guiPeakEl = document.getElementById('gui-peak-saved');
  var guiLogEl = document.getElementById('gui-activity-log');
  var guiPaused = false;

  if (guiPauseBtn) {
    guiPauseBtn.addEventListener('click', function () {
      guiPaused = !guiPaused;
      guiPauseBtn.setAttribute('aria-pressed', guiPaused ? 'true' : 'false');
      if (guiPaused) {
        guiPauseBtn.textContent = 'Resume Extraction';
        if (guiStatusPill) {
          guiStatusPill.textContent = 'Paused (.unpack_journal.json saved)';
          guiStatusPill.classList.add('is-paused');
        }
        if (guiProgressFill) guiProgressFill.style.transform = 'scaleX(0.68)';
        if (guiLogEl) {
          guiLogEl.textContent =
            '[INFO] Extraction paused/cancelled by user. Progress saved to .unpack_journal.json for resume.';
        }
      } else {
        guiPauseBtn.textContent = 'Pause / Cancel';
        if (guiStatusPill) {
          guiStatusPill.textContent = 'Running (In-Place)';
          guiStatusPill.classList.remove('is-paused');
        }
        if (guiProgressFill) guiProgressFill.style.transform = 'scaleX(0.74)';
        if (guiPeakEl) guiPeakEl.textContent = 'Peak Space Saved: 37.00 GB';
        if (guiLogEl) {
          guiLogEl.textContent =
            '[INFO] Extracting \'GameArchive.zip\' via reverse tail-truncation + sparse hole-punching...';
        }
      }
    });
  }

  /* ------------------------------------------------------------------ */
  /* 7. Section 6: Use-Case Carousel + Keyboard Arrows                  */
  /* ------------------------------------------------------------------ */
  var CAROUSEL_SLIDES = [
    {
      kicker: '01 / 03 · Windows NTFS & ReFS',
      title: 'PC Game Repacks on Full SSDs',
      body: 'Extract a 50 GB archive on a drive with 55 GB free. Reverse tail-truncation and 64 KB FSCTL_SET_ZERO_DATA holes reclaim archive blocks while files write out.',
      diagramTitle: '50 GB GameArchive.zip -> 55 GB Free NTFS',
      steps: [
        'PreflightShield scans Central Directory & CRC32 (0 bytes written)',
        'ZipReverseExtractor unpacks entries tail-to-head + punches 64 KB holes',
        'SetEndOfFile physically shrinks GameArchive.zip after each entry'
      ]
    },
    {
      kicker: '02 / 03 · Linux CI/CD & ML Runners',
      title: 'Dataset Shards on Constrained Volumes',
      body: 'Keep runner and container storage flat on Linux via fallocate(FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE) and os.ftruncate without provisioning double-size scratch disks.',
      diagramTitle: 'Linux fallocate() Hole Punching',
      steps: [
        'HeadroomMonitor checks free space against --min-headroom (10 MB default)',
        'AtomicWriter writes member to .unpack_part and verifies CRC32',
        'fallocate punches 64 KB blocks and os.replace commits the target file'
      ]
    },
    {
      kicker: '03 / 03 · Multi-Volume Splits',
      title: 'Progressive .z01 / .part1.rar / .001 Unlinking',
      body: 'Point ZeroExtract at the first slice or main container. MultiVolumeStreamer discovers every companion part and unlinks completed slices immediately.',
      diagramTitle: 'MultiVolumeStreamer Sequential Unlink',
      steps: [
        'Discovers .z01..zip, .part1.rar..partN.rar, or .001..00N sequence',
        'Streams member bytes across volume boundaries via .unpack_journal.json',
        'Unlinks each finished volume slice as soon as its entries complete'
      ]
    }
  ];

  var carouselIndex = 0;
  var carouselPrev = document.getElementById('carousel-prev');
  var carouselNext = document.getElementById('carousel-next');
  var carouselKicker = document.getElementById('carousel-kicker');
  var carouselTitle = document.getElementById('carousel-title');
  var carouselBody = document.getElementById('carousel-body');
  var carouselDiagramTitle = document.getElementById('carousel-diagram-title');
  var carouselSteps = document.getElementById('carousel-steps');
  var carouselCounter = document.getElementById('carousel-counter');
  var carouselCard = document.getElementById('use-case-carousel');

  function renderCarouselSlide(idx) {
    var slide = CAROUSEL_SLIDES[idx];
    if (!slide) return;
    if (carouselKicker) carouselKicker.textContent = slide.kicker;
    if (carouselTitle) carouselTitle.textContent = slide.title;
    if (carouselBody) carouselBody.textContent = slide.body;
    if (carouselDiagramTitle) carouselDiagramTitle.textContent = slide.diagramTitle;
    if (carouselCounter) carouselCounter.textContent = 'Slide ' + (idx + 1) + ' of ' + CAROUSEL_SLIDES.length;
    if (carouselSteps) {
      while (carouselSteps.firstChild) carouselSteps.removeChild(carouselSteps.firstChild);
      for (var s = 0; s < slide.steps.length; s++) {
        var li = document.createElement('li');
        li.textContent = slide.steps[s];
        carouselSteps.appendChild(li);
      }
    }
  }

  function stepCarousel(delta) {
    carouselIndex = (carouselIndex + delta + CAROUSEL_SLIDES.length) % CAROUSEL_SLIDES.length;
    renderCarouselSlide(carouselIndex);
  }

  if (carouselPrev) {
    carouselPrev.addEventListener('click', function () {
      stepCarousel(-1);
    });
  }
  if (carouselNext) {
    carouselNext.addEventListener('click', function () {
      stepCarousel(1);
    });
  }
  if (carouselCard) {
    carouselCard.addEventListener('keydown', function (ev) {
      if (ev.key === 'ArrowLeft') {
        ev.preventDefault();
        stepCarousel(-1);
      } else if (ev.key === 'ArrowRight') {
        ev.preventDefault();
        stepCarousel(1);
      }
    });
  }

  /* ------------------------------------------------------------------ */
  /* 8. Section 8: Guide Detail Drawer (Safe Allowlisted Dictionary)    */
  /* ------------------------------------------------------------------ */
  var GUIDE_DETAILS = {
    win32: {
      meta: 'zeroextract/fs/sparse.py & truncator.py · Windows',
      title: 'Win32 FSCTL_SET_ZERO_DATA & SetEndOfFile',
      paragraphs: [
        'On Windows NTFS and ReFS volumes, ZeroExtract enables sparse tracking with DeviceIoControl FSCTL_SET_SPARSE (0x000900C4) before deallocating consumed archive regions.',
        'Large monolithic entries (over the 2 MB ZIP threshold, or inside RAR/7z streams) punch 64 KB cluster-aligned holes via FSCTL_SET_ZERO_DATA (0x000980C8). As tail entries finish, SetFilePointerEx and SetEndOfFile physically truncate the archive.'
      ],
      code:
        'FSCTL_SET_SPARSE           = 0x000900C4\n' +
        'FSCTL_SET_ZERO_DATA        = 0x000980C8\n' +
        'FSCTL_QUERY_ALLOCATED_RANGES = 0x000940CF\n' +
        'SPARSE_CLUSTER_SIZE        = 65536  # 64 KB'
    },
    linux: {
      meta: 'zeroextract/fs/sparse.py · Linux POSIX',
      title: 'Linux fallocate Hole Punching & ftruncate',
      paragraphs: [
        'On Linux ext4, XFS, and Btrfs filesystems, ZeroExtract calls fallocate with FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE (0x02 | 0x01) directly on the source archive descriptor.',
        'Remaining sparse extents can be queried with lseek(SEEK_DATA / SEEK_HOLE), while reverse ZIP tail truncation frees trailing blocks immediately with os.ftruncate().'
      ],
      code:
        'fallocate(fd, FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE, offset, length)\n' +
        'os.ftruncate(fd, new_tail_offset)\n' +
        'shutil.disk_usage(target_path)'
    },
    headroom: {
      meta: 'zeroextract/fs/headroom.py & cli/main.py',
      title: 'Out of Disk Space? --dry-run & Headroom Tuning',
      paragraphs: [
        'Run --dry-run first to inspect member count and uncompressed payload bytes with zero disk writes. Minimum free disk space defaults to 10 MB (--min-headroom 10485760).',
        'Default chunk size is 1 MB (--chunk-size 1048576). If free disk space drops below --min-headroom mid-run, extraction pauses cleanly and records progress in .unpack_journal.json.'
      ],
      code:
        'zeroextract "archive.zip" --dry-run\n' +
        'zeroextract "archive.zip" --chunk-size 1048576 --min-headroom 10485760'
    },
    tests: {
      meta: 'tests/unit & tests/run_e2e_tests.py · 261 Collected Tests',
      title: '261 Automated Tests Across 4 E2E Tiers',
      paragraphs: [
        'ZeroExtract collects 261 automated tests: 86 unit tests under tests/unit and 175 end-to-end tests across Tiers 1 to 4 covering feature behaviors, boundary inputs, subsystem combinations, and real-world scenarios.',
        'All Python modules use standard-library dependencies only (dependencies = [] in pyproject.toml) with optional pyzipper AES-ZIP and tkinterdnd2 drag-and-drop support.'
      ],
      code:
        'python -m pytest tests/unit          # 86 unit tests\n' +
        'python tests/run_e2e_tests.py --tier all  # 175 E2E tests (Tiers 1-4)'
    }
  };

  var drawerBackdrop = document.getElementById('guide-drawer-backdrop');
  var drawerMeta = document.getElementById('guide-drawer-meta');
  var drawerTitle = document.getElementById('guide-drawer-title');
  var drawerBody = document.getElementById('guide-drawer-body');
  var drawerCloseBtn = document.getElementById('close-guide-drawer');
  var guideTriggers = document.querySelectorAll('[data-guide]');
  var lastFocusedGuideTrigger = null;

  function openGuideDrawer(key, triggerEl) {
    var entry = GUIDE_DETAILS[key];
    if (!entry || !drawerBackdrop || !drawerBody) return;
    lastFocusedGuideTrigger = triggerEl || null;
    if (drawerMeta) drawerMeta.textContent = entry.meta;
    if (drawerTitle) drawerTitle.textContent = entry.title;

    while (drawerBody.firstChild) drawerBody.removeChild(drawerBody.firstChild);
    for (var p = 0; p < entry.paragraphs.length; p++) {
      var para = document.createElement('p');
      para.textContent = entry.paragraphs[p];
      drawerBody.appendChild(para);
    }
    var pre = document.createElement('pre');
    pre.className = 'guide-drawer-code';
    pre.textContent = entry.code;
    drawerBody.appendChild(pre);

    drawerBackdrop.removeAttribute('hidden');
    document.body.classList.add('drawer-open');
    if (drawerCloseBtn) drawerCloseBtn.focus();
  }

  function closeGuideDrawer() {
    if (!drawerBackdrop) return;
    drawerBackdrop.setAttribute('hidden', '');
    document.body.classList.remove('drawer-open');
    if (lastFocusedGuideTrigger && typeof lastFocusedGuideTrigger.focus === 'function') {
      lastFocusedGuideTrigger.focus();
    }
  }

  for (var gt = 0; gt < guideTriggers.length; gt++) {
    guideTriggers[gt].addEventListener('click', function () {
      openGuideDrawer(this.getAttribute('data-guide'), this);
    });
  }

  if (drawerCloseBtn) {
    drawerCloseBtn.addEventListener('click', closeGuideDrawer);
  }
  if (drawerBackdrop) {
    drawerBackdrop.addEventListener('click', function (ev) {
      if (ev.target === drawerBackdrop) closeGuideDrawer();
    });
  }

  /* ------------------------------------------------------------------ */
  /* 9. Section 9: Honest Release Atom Topic Filter & Copy              */
  /* ------------------------------------------------------------------ */
  var TOPIC_NOTES = {
    all: 'Subscribe in any RSS/Atom reader to track v0.2.0 release tags, Windows .exe builds, and engine updates.',
    engines: 'Format engines track ZipReverseExtractor, RarSparseExtractor, SevenZSparseExtractor, and MultiVolumeStreamer.',
    gui: 'Desktop GUI updates track Tkinter drag-and-drop, Peak Space Saved readout, and Windows Explorer context menu scripts.',
    safety: 'Safety releases cover PreflightShield CRC32 validation, .unpack_part atomic writes, and .unpack_journal.json resume.'
  };

  var topicButtons = document.querySelectorAll('[data-topic]');
  var topicNoteEl = document.getElementById('topic-note');
  var copyAtomBtn = document.getElementById('copy-atom-btn');
  var ATOM_URL = 'https://github.com/yadavharshit448-png/ZeroExtract/releases.atom';

  for (var tb = 0; tb < topicButtons.length; tb++) {
    topicButtons[tb].addEventListener('click', function () {
      var key = this.getAttribute('data-topic');
      if (!key || !TOPIC_NOTES[key]) return;
      for (var i = 0; i < topicButtons.length; i++) {
        topicButtons[i].setAttribute('aria-pressed', topicButtons[i] === this ? 'true' : 'false');
      }
      if (topicNoteEl) topicNoteEl.textContent = TOPIC_NOTES[key];
    });
  }

  if (copyAtomBtn) {
    copyAtomBtn.addEventListener('click', function () {
      copyTextSafe(ATOM_URL, copyAtomBtn, 'Copy Atom URL');
    });
  }

  /* Global Escape handler for drawers */
  document.addEventListener('keydown', function (ev) {
    if (ev.key !== 'Escape') return;
    if (drawerBackdrop && !drawerBackdrop.hasAttribute('hidden')) {
      ev.preventDefault();
      closeGuideDrawer();
      return;
    }
    if (mobileDrawer && !mobileDrawer.hasAttribute('hidden')) {
      ev.preventDefault();
      setMobileDrawer(false);
      if (menuToggle) menuToggle.focus();
    }
  });

  /* ------------------------------------------------------------------ */
  /* 9. Cast Segues: Hero Parallax, Format Tab Reclaim, Scroll Headroom */
  /* ------------------------------------------------------------------ */
  (function initCastSegues() {
    // Segue 1: segue-tab-reclaim (hover/focus/active reclaim strategy reveal)
    var formatTablist = document.querySelector('[data-cast-ref="@cast:format-tablist"]');
    var formatTabs = document.querySelectorAll('[data-cast-ref="@cast:format-tab"]');
    var reclaimTextEl = document.getElementById('cast-reclaim-text');
    var reclaimExitTimer = null;
    var activeReclaimText = reclaimTextEl ? reclaimTextEl.textContent : '';

    function showReclaimStrategy(nextText) {
      if (!reclaimTextEl || !nextText || reclaimTextEl.textContent === nextText) return;
      window.clearTimeout(reclaimExitTimer);
      if (isReducedMotion()) {
        reclaimTextEl.classList.remove('is-exiting');
        reclaimTextEl.textContent = nextText;
        return;
      }
      reclaimTextEl.classList.add('is-exiting');
      reclaimExitTimer = window.setTimeout(function () {
        reclaimTextEl.textContent = nextText;
        reclaimTextEl.classList.remove('is-exiting');
      }, 140);
    }

    for (var ft = 0; ft < formatTabs.length; ft++) {
      (function (tabBtn) {
        var strat = tabBtn.getAttribute('data-reclaim') || '';
        tabBtn.addEventListener('mouseenter', function () {
          showReclaimStrategy(strat);
        });
        tabBtn.addEventListener('focus', function () {
          showReclaimStrategy(strat);
        });
        tabBtn.addEventListener('click', function () {
          activeReclaimText = strat;
          showReclaimStrategy(strat);
        });
      })(formatTabs[ft]);
    }

    if (formatTablist) {
      formatTablist.addEventListener('mouseleave', function () {
        showReclaimStrategy(activeReclaimText);
      });
    }

    // Segue 2 & 3: segue-hero-depth (0.12 lerp) + segue-headroom-meter (scroll-scrubbed)
    var heroSection = document.querySelector('[data-cast-ref="@cast:hero-section"]');
    var heroFg = document.querySelector('[data-cast-ref="@cast:hero-fg"]');
    var heroBg = document.querySelector('[data-cast-ref="@cast:hero-bg"]');
    var guiSurface = document.getElementById('gui-surface');
    var guiHeadroomEl = document.getElementById('gui-headroom-val');

    var heroCurrent = 0;
    var heroTarget = 0;
    var castRafId = 0;
    var scrollIdleTimer = null;
    var guiUserInteracted = false;

    if (guiPauseBtn) {
      guiPauseBtn.addEventListener('click', function () {
        guiUserInteracted = true;
      });
    }

    function computeScrollTargets() {
      var vh = window.innerHeight || 800;

      // Hero depth progress: 0 at top, 1 when hero leaves viewport
      if (heroSection) {
        var hRect = heroSection.getBoundingClientRect();
        var hSpan = Math.max(hRect.height, 1);
        heroTarget = Math.min(1, Math.max(0, -hRect.top / hSpan));
      }

      // Headroom meter progress: 0 as GUI card enters bottom, 1 when centered
      if (guiSurface && !guiUserInteracted && !guiPaused) {
        var gRect = guiSurface.getBoundingClientRect();
        var startY = vh * 0.92;
        var endY = vh * 0.30;
        var gp = Math.min(1, Math.max(0, (startY - gRect.top) / Math.max(startY - endY, 1)));
        if (isReducedMotion()) gp = 1;
        var freeGb = (5.00 + 0.12 * gp).toFixed(2);
        var savedGb = (34.00 * gp).toFixed(2);
        var scaleVal = (0.08 + 0.60 * gp).toFixed(3);
        if (guiHeadroomEl) guiHeadroomEl.textContent = 'Available Free Headroom: ' + freeGb + ' GB';
        if (guiPeakEl) guiPeakEl.textContent = 'Peak Space Saved: ' + savedGb + ' GB';
        if (guiProgressFill) guiProgressFill.style.transform = 'scaleX(' + scaleVal + ')';
      }
    }

    function stepHeroParallax() {
      if (isReducedMotion()) {
        if (heroFg) heroFg.style.transform = 'translate3d(0, 0, 0)';
        if (heroBg) heroBg.style.transform = 'translate3d(0, 0, 0)';
        castRafId = 0;
        return;
      }
      heroCurrent += (heroTarget - heroCurrent) * 0.12;
      if (Math.abs(heroTarget - heroCurrent) < 0.001) {
        heroCurrent = heroTarget;
      }
      var fgY = (-28 * heroCurrent).toFixed(2);
      var bgY = (14 * heroCurrent).toFixed(2);
      if (heroFg) heroFg.style.transform = 'translate3d(0, ' + fgY + 'px, 0)';
      if (heroBg) heroBg.style.transform = 'translate3d(0, ' + bgY + 'px, 0)';

      if (Math.abs(heroTarget - heroCurrent) > 0.001) {
        castRafId = window.requestAnimationFrame(stepHeroParallax);
      } else {
        castRafId = 0;
      }
    }

    function onScrollCast() {
      computeScrollTargets();
      if (!isReducedMotion()) {
        document.documentElement.classList.add('cast-scrolling');
        window.clearTimeout(scrollIdleTimer);
        scrollIdleTimer = window.setTimeout(function () {
          document.documentElement.classList.remove('cast-scrolling');
        }, 180);
        if (!castRafId) {
          castRafId = window.requestAnimationFrame(stepHeroParallax);
        }
      } else {
        stepHeroParallax();
      }
    }

    window.addEventListener('scroll', onScrollCast, { passive: true });
    window.addEventListener('resize', onScrollCast, { passive: true });
    if (reducedMotionQuery && typeof reducedMotionQuery.addEventListener === 'function') {
      reducedMotionQuery.addEventListener('change', onScrollCast);
    }
    computeScrollTargets();
  })();

})();

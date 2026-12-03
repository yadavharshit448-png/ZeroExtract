/* ZeroExtract — Interactive Site Behavior
 * Pure vanilla JavaScript, zero external dependencies.
 * Respects prefers-reduced-motion and pauses off-screen canvases.
 */
(function () {
  'use strict';

  var prefersReducedMotion = false;
  var motionQuery = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;
  if (motionQuery) {
    prefersReducedMotion = motionQuery.matches;
    if (typeof motionQuery.addEventListener === 'function') {
      motionQuery.addEventListener('change', function (ev) {
        prefersReducedMotion = ev.matches;
      });
    }
  }

  /* ==========================================================================
   * 1. Sticky Announcement Bar & Mobile Navigation Drawer
   * ========================================================================== */
  var announcementBar = document.getElementById('announcement-bar');
  var dismissBtn = document.getElementById('dismiss-announcement');
  if (announcementBar && dismissBtn) {
    try {
      if (window.sessionStorage && sessionStorage.getItem('zx_banner_dismissed') === '1') {
        announcementBar.setAttribute('hidden', '');
      }
    } catch (_) {
      /* ignore storage errors */
    }
    dismissBtn.addEventListener('click', function () {
      announcementBar.setAttribute('hidden', '');
      try {
        if (window.sessionStorage) sessionStorage.setItem('zx_banner_dismissed', '1');
      } catch (_) {
        /* ignore */
      }
    });
  }

  var navToggle = document.getElementById('nav-menu-toggle');
  var mobileDrawer = document.getElementById('mobile-nav-drawer');
  var lastNavFocus = null;

  function setDrawerOpen(open) {
    if (!navToggle || !mobileDrawer) return;
    if (open) {
      lastNavFocus = document.activeElement;
      mobileDrawer.removeAttribute('hidden');
      navToggle.setAttribute('aria-expanded', 'true');
      navToggle.setAttribute('aria-label', 'Close navigation menu');
      document.body.classList.add('drawer-open');
    } else {
      mobileDrawer.setAttribute('hidden', '');
      navToggle.setAttribute('aria-expanded', 'false');
      navToggle.setAttribute('aria-label', 'Open navigation menu');
      document.body.classList.remove('drawer-open');
      if (lastNavFocus && typeof lastNavFocus.focus === 'function') {
        lastNavFocus.focus();
      }
    }
  }

  if (navToggle && mobileDrawer) {
    navToggle.addEventListener('click', function () {
      var isOpen = navToggle.getAttribute('aria-expanded') === 'true';
      setDrawerOpen(!isOpen);
    });

    var drawerLinks = mobileDrawer.querySelectorAll('a');
    for (var dl = 0; dl < drawerLinks.length; dl++) {
      drawerLinks[dl].addEventListener('click', function () {
        setDrawerOpen(false);
      });
    }
  }

  /* ==========================================================================
   * 2. Ambient Particle Canvases (Hero & Bottom CTA Warp)
   *    Automatically pause when off-screen or when reduced motion is enabled.
   * ========================================================================== */
  function createParticleCanvas(canvasEl, options) {
    if (!canvasEl || !canvasEl.getContext) return;
    var ctx = canvasEl.getContext('2d');
    if (!ctx) return;

    var count = options.count || 42;
    var palette = options.palette || ['rgba(50, 121, 249, 0.28)', 'rgba(14, 165, 233, 0.22)', 'rgba(16, 185, 129, 0.2)'];
    var speed = options.speed || 0.25;
    var particles = [];
    var width = 0;
    var height = 0;
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    var isVisible = true;
    var rafId = 0;

    function resize() {
      var rect = canvasEl.getBoundingClientRect();
      width = Math.max(rect.width, 1);
      height = Math.max(rect.height, 1);
      canvasEl.width = Math.floor(width * dpr);
      canvasEl.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function initParticles() {
      particles = [];
      for (var i = 0; i < count; i++) {
        particles.push({
          x: Math.random() * width,
          y: Math.random() * height,
          r: 1.2 + Math.random() * 2.2,
          vx: (Math.random() - 0.5) * speed,
          vy: (Math.random() - 0.5) * speed,
          color: palette[i % palette.length]
        });
      }
    }

    function drawFrame(advance) {
      ctx.clearRect(0, 0, width, height);
      for (var i = 0; i < particles.length; i++) {
        var p = particles[i];
        if (advance) {
          p.x += p.vx;
          p.y += p.vy;
          if (p.x < -10) p.x = width + 10;
          if (p.x > width + 10) p.x = -10;
          if (p.y < -10) p.y = height + 10;
          if (p.y > height + 10) p.y = -10;
        }
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fillStyle = p.color;
        ctx.fill();
      }
    }

    function tick() {
      rafId = 0;
      if (!isVisible || prefersReducedMotion) {
        drawFrame(false);
        return;
      }
      drawFrame(true);
      rafId = window.requestAnimationFrame(tick);
    }

    function start() {
      if (!rafId && isVisible && !prefersReducedMotion) {
        rafId = window.requestAnimationFrame(tick);
      } else {
        drawFrame(false);
      }
    }

    function stop() {
      if (rafId) {
        window.cancelAnimationFrame(rafId);
        rafId = 0;
      }
    }

    resize();
    initParticles();
    drawFrame(false);

    if ('IntersectionObserver' in window) {
      var observer = new IntersectionObserver(function (entries) {
        for (var i = 0; i < entries.length; i++) {
          isVisible = entries[i].isIntersecting;
          if (isVisible && !prefersReducedMotion) {
            start();
          } else {
            stop();
          }
        }
      }, { threshold: 0.05 });
      observer.observe(canvasEl);
    }

    window.addEventListener('resize', function () {
      resize();
      drawFrame(false);
    });

    start();
  }

  createParticleCanvas(document.getElementById('hero-particles'), {
    count: 46,
    speed: 0.22,
    palette: ['rgba(50, 121, 249, 0.22)', 'rgba(14, 165, 233, 0.18)', 'rgba(16, 185, 129, 0.16)']
  });

  createParticleCanvas(document.getElementById('warp-particles'), {
    count: 38,
    speed: 0.28,
    palette: ['rgba(96, 165, 250, 0.28)', 'rgba(125, 211, 252, 0.22)', 'rgba(52, 211, 153, 0.18)']
  });

  /* ==========================================================================
   * 3. Interactive SSD Storage Simulator (#simulator)
   *    112 GB Partition | 100 GB Archive | 12.0 GB Free Space
   * ========================================================================== */
  var TOTAL_DISK_GB = 112.0;
  var ARCHIVE_SIZE_GB = 100.0;
  var INITIAL_FREE_GB = 12.0;

  var simModeBtns = document.querySelectorAll('[data-sim-mode]');
  var simStatusBadge = document.getElementById('sim-status-badge');
  var simHeadline = document.getElementById('sim-headline-readout');
  var segExtracted = document.getElementById('ssd-seg-extracted');
  var segArchive = document.getElementById('ssd-seg-archive');
  var segFree = document.getElementById('ssd-seg-free');
  var errorOverlay = document.getElementById('ssd-error-overlay');
  var metricExtracted = document.getElementById('metric-extracted');
  var metricArchive = document.getElementById('metric-archive');
  var metricFree = document.getElementById('metric-free');
  var metricSaved = document.getElementById('metric-saved');
  var telemetryText = document.getElementById('showcase-telemetry');
  var pauseShowcaseBtn = document.getElementById('pause-showcase');
  var simSection = document.getElementById('simulator');

  var simMode = 'zeroextract';
  var simProgress = 0.58;
  var simPaused = prefersReducedMotion;
  var simInView = true;
  var simLastTs = 0;

  function setSimButtonState(paused) {
    if (!pauseShowcaseBtn) return;
    var pauseIcon = pauseShowcaseBtn.querySelector('[data-icon-pause]');
    var playIcon = pauseShowcaseBtn.querySelector('[data-icon-play]');
    pauseShowcaseBtn.setAttribute('aria-pressed', paused ? 'true' : 'false');
    pauseShowcaseBtn.setAttribute('aria-label', paused ? 'Play simulation' : 'Pause simulation');
    if (pauseIcon) {
      if (paused) pauseIcon.setAttribute('hidden', '');
      else pauseIcon.removeAttribute('hidden');
    }
    if (playIcon) {
      if (paused) playIcon.removeAttribute('hidden');
      else playIcon.setAttribute('hidden', '');
    }
  }

  function renderSimulator() {
    if (!segExtracted || !segArchive || !segFree) return;

    var extractedGb = 0;
    var archiveGb = ARCHIVE_SIZE_GB;
    var freeGb = INITIAL_FREE_GB;
    var savedGb = 0;
    var isOutOfSpace = false;

    if (simMode === 'zeroextract') {
      extractedGb = ARCHIVE_SIZE_GB * simProgress;
      archiveGb = ARCHIVE_SIZE_GB - extractedGb;
      freeGb = INITIAL_FREE_GB;
      savedGb = extractedGb;

      if (simStatusBadge) {
        simStatusBadge.className = 'sim-status-badge is-safe';
        simStatusBadge.textContent = 'Free Space Safe \u00B7 ' + freeGb.toFixed(1) + ' GB';
      }
      if (simHeadline) {
        simHeadline.textContent = simProgress >= 0.99
          ? 'Done! Game_Backup_100GB.zip unpacked'
          : 'Unpacking Game_Backup_100GB.zip (' + Math.round(simProgress * 100) + '%)';
      }
      if (errorOverlay) errorOverlay.setAttribute('hidden', '');
      if (metricFree) {
        metricFree.className = 'ssd-metric-val is-emerald';
      }
      if (telemetryText) {
        telemetryText.textContent = 'As files unpack on the left, finished archive data clears on the right \u2014 total disk usage never doubles.';
      }
    } else {
      // Standard Extractor: archive stays 100 GB, extracted grows until disk hits 112 GB (at 12% = 12 GB extracted)
      var maxStandardProgress = INITIAL_FREE_GB / ARCHIVE_SIZE_GB; // 0.12
      var clamped = Math.min(simProgress, maxStandardProgress);
      extractedGb = ARCHIVE_SIZE_GB * clamped;
      archiveGb = ARCHIVE_SIZE_GB;
      freeGb = Math.max(0, TOTAL_DISK_GB - (extractedGb + archiveGb));
      savedGb = 0;
      isOutOfSpace = simProgress >= maxStandardProgress;

      if (simStatusBadge) {
        simStatusBadge.className = isOutOfSpace ? 'sim-status-badge is-danger' : 'sim-status-badge is-safe';
        simStatusBadge.textContent = isOutOfSpace
          ? 'Extraction Failed \u00B7 0.0 GB Free'
          : 'Free Space Dropping \u00B7 ' + freeGb.toFixed(1) + ' GB';
      }
      if (simHeadline) {
        simHeadline.textContent = isOutOfSpace
          ? 'Stopped at 12% \u2014 Out of disk space'
          : 'Standard Extract (' + Math.round(simProgress * 100) + '%)';
      }
      if (errorOverlay) {
        if (isOutOfSpace) errorOverlay.removeAttribute('hidden');
        else errorOverlay.setAttribute('hidden', '');
      }
      if (metricFree) {
        metricFree.className = isOutOfSpace ? 'ssd-metric-val is-danger' : 'ssd-metric-val';
      }
      if (telemetryText) {
        telemetryText.textContent = isOutOfSpace
          ? 'Standard extractors keep the entire 100 GB archive until the end, filling your drive at 12 GB.'
          : 'Standard extractors duplicate data on disk \u2014 watching your remaining 12 GB disappear.';
      }
    }

    var extractedPct = (extractedGb / TOTAL_DISK_GB) * 100;
    var archivePct = (archiveGb / TOTAL_DISK_GB) * 100;
    var freePct = Math.max(0, 100 - extractedPct - archivePct);

    segExtracted.style.width = extractedPct.toFixed(2) + '%';
    segArchive.style.width = archivePct.toFixed(2) + '%';
    segFree.style.width = freePct.toFixed(2) + '%';

    if (metricExtracted) metricExtracted.textContent = extractedGb.toFixed(1) + ' GB';
    if (metricArchive) metricArchive.textContent = archiveGb.toFixed(1) + ' GB';
    if (metricFree) metricFree.textContent = freeGb.toFixed(1) + ' GB';
    if (metricSaved) metricSaved.textContent = savedGb.toFixed(1) + ' GB';
  }

  function simLoop(ts) {
    if (!simLastTs) simLastTs = ts;
    var dt = Math.min((ts - simLastTs) / 1000, 0.1);
    simLastTs = ts;

    if (!simPaused && simInView && !prefersReducedMotion) {
      var speed = simMode === 'zeroextract' ? 0.14 : 0.11;
      simProgress += dt * speed;
      if (simMode === 'zeroextract' && simProgress > 1.08) {
        simProgress = 0.04;
      } else if (simMode === 'standard' && simProgress > 0.36) {
        simProgress = 0.02;
      }
      renderSimulator();
    }
    window.requestAnimationFrame(simLoop);
  }

  for (var sm = 0; sm < simModeBtns.length; sm++) {
    simModeBtns[sm].addEventListener('click', function () {
      var mode = this.getAttribute('data-sim-mode');
      if (!mode) return;
      simMode = mode;
      for (var j = 0; j < simModeBtns.length; j++) {
        simModeBtns[j].setAttribute('aria-pressed', simModeBtns[j] === this ? 'true' : 'false');
      }
      simProgress = simMode === 'zeroextract' ? (prefersReducedMotion ? 0.58 : 0.08) : (prefersReducedMotion ? 0.18 : 0.03);
      renderSimulator();
    });
  }

  if (pauseShowcaseBtn) {
    setSimButtonState(simPaused);
    pauseShowcaseBtn.addEventListener('click', function () {
      simPaused = !simPaused;
      setSimButtonState(simPaused);
    });
  }

  if (simSection && 'IntersectionObserver' in window) {
    var simObs = new IntersectionObserver(function (entries) {
      for (var i = 0; i < entries.length; i++) {
        simInView = entries[i].isIntersecting;
      }
    }, { threshold: 0.08 });
    simObs.observe(simSection);
  }

  renderSimulator();
  window.requestAnimationFrame(simLoop);

  /* ==========================================================================
   * 4. Interactive Desktop GUI Preview (#gui-surface)
   * ========================================================================== */
  var guiPauseBtn = document.getElementById('gui-pause-btn');
  var guiStatusPill = document.getElementById('gui-status-pill');
  var guiProgressFill = document.getElementById('gui-progress-fill');
  var guiPeakSaved = document.getElementById('gui-peak-saved');
  var guiActivityLog = document.getElementById('gui-activity-log');

  var guiPaused = false;
  var guiProgress = 68;

  if (guiPauseBtn) {
    guiPauseBtn.addEventListener('click', function () {
      guiPaused = !guiPaused;
      guiPauseBtn.setAttribute('aria-pressed', guiPaused ? 'true' : 'false');
      guiPauseBtn.textContent = guiPaused ? 'Resume Extraction' : 'Pause Extraction';

      if (guiStatusPill) {
        guiStatusPill.textContent = guiPaused ? 'Paused' : 'Running';
        if (guiPaused) guiStatusPill.classList.add('is-paused');
        else guiStatusPill.classList.remove('is-paused');
      }

      if (guiActivityLog) {
        guiActivityLog.textContent = guiPaused
          ? 'Extraction paused safely. Progress saved \u2014 resume anytime.'
          : 'Archive verified. Unpacking files and freeing disk space automatically...';
      }
    });

    window.setInterval(function () {
      if (guiPaused || prefersReducedMotion) return;
      guiProgress += 0.4;
      if (guiProgress > 96) guiProgress = 34;
      if (guiProgressFill) guiProgressFill.style.width = guiProgress.toFixed(1) + '%';
      if (guiPeakSaved) {
        var saved = (guiProgress * 0.5).toFixed(2);
        guiPeakSaved.textContent = 'Space Saved: ' + saved + ' GB';
      }
    }, 650);
  }

  /* ==========================================================================
   * 5. Universal Format Support Tabs (#features)
   * ========================================================================== */
  var engineTabs = document.querySelectorAll('[data-engine]');
  var enginePanels = document.querySelectorAll('[data-engine-panel]');
  var reclaimTextEl = document.getElementById('cast-reclaim-text');

  for (var et = 0; et < engineTabs.length; et++) {
    engineTabs[et].addEventListener('click', function () {
      var target = this.getAttribute('data-engine');
      var reclaim = this.getAttribute('data-reclaim');
      if (!target) return;

      for (var i = 0; i < engineTabs.length; i++) {
        engineTabs[i].setAttribute('aria-selected', engineTabs[i] === this ? 'true' : 'false');
      }
      for (var p = 0; p < enginePanels.length; p++) {
        var panelKey = enginePanels[p].getAttribute('data-engine-panel');
        if (panelKey === target) enginePanels[p].removeAttribute('hidden');
        else enginePanels[p].setAttribute('hidden', '');
      }
      if (reclaimTextEl && reclaim) {
        reclaimTextEl.textContent = reclaim;
      }
    });
  }

  /* ==========================================================================
   * 6. Developer Corner CLI Presets & Clipboard Copy (#cli-surface)
   * ========================================================================== */
  var CLI_PRESETS = {
    extract: {
      cmd: 'zeroextract GameArchive.zip -o D:\\Games',
      out: '[INFO] Checking archive integrity...\n[OK] 142 files verified (0.00 GB extra space needed).\n[INFO] Extracting \'GameArchive.zip\' while freeing space...\n[OK] Extracted 142 files. Space saved: 47.8 GB.'
    },
    'dry-run': {
      cmd: 'zeroextract GameArchive.zip --dry-run',
      out: '[DRY-RUN] Checking archive & disk space...\n[OK] Archive integrity passed (142 files, 48.2 GB).\n[OK] Drive D: has 12.0 GB free (>= 256 MB safety cushion).\n[DRY-RUN] Ready to extract. No files were modified.'
    },
    encrypted: {
      cmd: 'zeroextract EncryptedBackup.rar -p "my-secret" -o D:\\Restore',
      out: '[INFO] Verifying encrypted RAR5 headers...\n[OK] Password accepted and archive verified.\n[INFO] Streaming files and reclaiming space in-place...\n[OK] Extracted 64 files cleanly.'
    },
    headroom: {
      cmd: 'zeroextract BigDataset.7z --min-headroom 512MB -o D:\\Data',
      out: '[INFO] Safety cushion set to 512 MB.\n[OK] Archive preflight passed (38.4 GB).\n[INFO] Reclaiming completed 7z blocks on disk...\n[OK] Extraction complete. Free space preserved.'
    }
  };

  var cliTabs = document.querySelectorAll('[data-cli]');
  var cliCommandEl = document.getElementById('cli-command');
  var cliOutputEl = document.getElementById('cli-output');
  var copyCliBtn = document.getElementById('copy-cli-btn');

  for (var ct = 0; ct < cliTabs.length; ct++) {
    cliTabs[ct].addEventListener('click', function () {
      var key = this.getAttribute('data-cli');
      var preset = key && CLI_PRESETS[key];
      if (!preset) return;
      for (var i = 0; i < cliTabs.length; i++) {
        cliTabs[i].setAttribute('aria-selected', cliTabs[i] === this ? 'true' : 'false');
      }
      if (cliCommandEl) cliCommandEl.textContent = preset.cmd;
      if (cliOutputEl) cliOutputEl.textContent = preset.out;
    });
  }

  function copyTextSafe(text, btn) {
    if (!text) return;
    function flashCopied() {
      if (!btn) return;
      var labelSpan = btn.querySelector('span');
      var orig = labelSpan ? labelSpan.textContent : btn.textContent;
      btn.classList.add('is-copied');
      if (labelSpan) labelSpan.textContent = 'Copied!';
      window.setTimeout(function () {
        btn.classList.remove('is-copied');
        if (labelSpan) labelSpan.textContent = orig;
      }, 1500);
    }

    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
      navigator.clipboard.writeText(text).then(flashCopied, function () {
        fallbackCopy(text, flashCopied);
      });
    } else {
      fallbackCopy(text, flashCopied);
    }
  }

  function fallbackCopy(text, onSuccess) {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand('copy');
      onSuccess();
    } catch (_) {
      /* ignore */
    }
    document.body.removeChild(ta);
  }

  if (copyCliBtn && cliCommandEl) {
    copyCliBtn.addEventListener('click', function () {
      copyTextSafe(cliCommandEl.textContent, copyCliBtn);
    });
  }

  /* ==========================================================================
   * 7. Technical Spec Slide-Over Drawer (#guide-drawer)
   * ========================================================================== */
  var TECH_GUIDES = {
    win32: {
      meta: 'Windows NTFS & ReFS',
      title: 'Win32 Sparse Files & Tail Truncation',
      paragraphs: [
        'On Windows, ZeroExtract opens the source archive with FSCTL_SET_SPARSE via DeviceIoControl, enabling sparse range deallocation on NTFS and ReFS volumes.',
        'For ZIP/ZIP64 archives, entries are extracted in reverse physical offset order so the file tail can be truncated immediately after each entry completes. For RAR and 7z streams, completed byte ranges are zeroed with FSCTL_SET_ZERO_DATA so Windows reclaims physical clusters immediately.'
      ],
      code: 'DeviceIoControl(handle, FSCTL_SET_SPARSE, ...)\nDeviceIoControl(handle, FSCTL_SET_ZERO_DATA, &range, ...)\nSetEndOfFile(handle) // shrinks archive tail on disk'
    },
    linux: {
      meta: 'Linux ext4, XFS & Btrfs',
      title: 'Linux fallocate(PUNCH_HOLE)',
      paragraphs: [
        'On Linux, ZeroExtract uses fallocate(2) with FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE to deallocate filesystem extents in-place without shifting remaining offsets.',
        'For reverse-order ZIP extraction, ftruncate(2) shrinks the archive tail after every completed entry, returning blocks to the kernel allocator immediately.'
      ],
      code: 'fallocate(fd, FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE, offset, length);\nftruncate(fd, new_tail_offset);'
    },
    headroom: {
      meta: 'Preflight & Crash Recovery',
      title: 'CLI Safety Flags & Journaling',
      paragraphs: [
        'Before modifying any archive bytes, PreflightShield performs a 0-byte CRC32 and password verification pass. If corruption or a bad password is detected, extraction aborts cleanly.',
        'During extraction, HeadroomMonitor enforces a configurable safety cushion (--min-headroom, default 256 MB), AtomicWriter stages files via temporary .unpack_part names, and TransactionJournal persists resume checkpoints.'
      ],
      code: 'zeroextract archive.zip --dry-run\nzeroextract archive.zip --min-headroom 512MB --journal'
    },
    tests: {
      meta: 'CI Matrix · Windows & Ubuntu',
      title: '261 Automated Unit & E2E Tests',
      paragraphs: [
        'ZeroExtract is verified on Python 3.12 across both windows-latest and ubuntu-latest on every push and release tag.',
        'The suite covers unit tests for sparse IOCTLs, fallocate hole punching, headroom calculations, path-traversal protection, and 4 tiers of end-to-end extraction tests including crash-recovery resume.'
      ],
      code: 'python -m pytest tests/unit\npython tests/run_e2e_tests.py --tier all'
    }
  };

  var guideTriggers = document.querySelectorAll('[data-guide]');
  var drawerBackdrop = document.getElementById('guide-drawer-backdrop');
  var drawerEl = document.getElementById('guide-drawer');
  var drawerMeta = document.getElementById('guide-drawer-meta');
  var drawerTitle = document.getElementById('guide-drawer-title');
  var drawerBody = document.getElementById('guide-drawer-body');
  var drawerCloseBtn = document.getElementById('close-guide-drawer');
  var lastGuideTrigger = null;

  function openGuideDrawer(key, triggerEl) {
    var guide = TECH_GUIDES[key];
    if (!guide || !drawerBackdrop || !drawerEl) return;
    lastGuideTrigger = triggerEl || document.activeElement;

    if (drawerMeta) drawerMeta.textContent = guide.meta;
    if (drawerTitle) drawerTitle.textContent = guide.title;
    if (drawerBody) {
      while (drawerBody.firstChild) drawerBody.removeChild(drawerBody.firstChild);
      for (var i = 0; i < guide.paragraphs.length; i++) {
        var p = document.createElement('p');
        p.textContent = guide.paragraphs[i];
        drawerBody.appendChild(p);
      }
      if (guide.code) {
        var pre = document.createElement('pre');
        pre.className = 'guide-drawer-code';
        pre.textContent = guide.code;
        drawerBody.appendChild(pre);
      }
    }

    drawerBackdrop.removeAttribute('hidden');
    document.body.classList.add('drawer-open');
    if (drawerCloseBtn && typeof drawerCloseBtn.focus === 'function') {
      drawerCloseBtn.focus();
    }
  }

  function closeGuideDrawer() {
    if (!drawerBackdrop) return;
    drawerBackdrop.setAttribute('hidden', '');
    document.body.classList.remove('drawer-open');
    if (lastGuideTrigger && typeof lastGuideTrigger.focus === 'function') {
      lastGuideTrigger.focus();
    }
  }

  for (var gt = 0; gt < guideTriggers.length; gt++) {
    guideTriggers[gt].addEventListener('click', function () {
      var key = this.getAttribute('data-guide');
      if (key) openGuideDrawer(key, this);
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
      setDrawerOpen(false);
    }
  });
})();

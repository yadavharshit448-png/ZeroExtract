/* ZeroExtract — Interactive Site Behavior
 * Pure vanilla JavaScript, zero external dependencies.
 * Respects prefers-reduced-motion and pauses off-screen canvases.
 */
(function () {
  'use strict';

  var prefersReducedMotion = false;
  var motionListeners = [];
  var motionQuery = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;
  if (motionQuery) {
    prefersReducedMotion = motionQuery.matches;
    if (typeof motionQuery.addEventListener === 'function') {
      motionQuery.addEventListener('change', function (ev) {
        prefersReducedMotion = ev.matches;
        for (var ml = 0; ml < motionListeners.length; ml++) {
          motionListeners[ml](prefersReducedMotion);
        }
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

    motionListeners.push(function (reduced) {
      if (reduced) stop();
      else if (isVisible) start();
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
   *    Dynamic Archive Size & Free Space + Scenario Presets
   * ========================================================================== */
  var ARCHIVE_SIZE_GB = 100.0;
  var INITIAL_FREE_GB = 12.0;
  var TOTAL_DISK_GB = ARCHIVE_SIZE_GB + INITIAL_FREE_GB;
  var ACTIVE_FILENAME = 'Game_Backup_100GB.zip';

  var simModeBtns = document.querySelectorAll('[data-sim-mode]');
  var simPresetBtns = document.querySelectorAll('[data-preset-archive]');
  var simArchiveSlider = document.getElementById('sim-archive-slider');
  var simFreeSlider = document.getElementById('sim-free-slider');
  var simArchiveReadout = document.getElementById('sim-archive-readout');
  var simFreeReadout = document.getElementById('sim-free-readout');
  var simDriveTitle = document.getElementById('sim-drive-title');
  var simStatusBadge = document.getElementById('sim-status-badge');
  var simHeadline = document.getElementById('sim-headline-readout');
  var segExtracted = document.getElementById('ssd-seg-extracted');
  var segArchive = document.getElementById('ssd-seg-archive');
  var segFree = document.getElementById('ssd-seg-free');
  var errorOverlay = document.getElementById('ssd-error-overlay');
  var errorTextEl = document.getElementById('ssd-error-text');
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

  motionListeners.push(function (reduced) {
    if (reduced) {
      simPaused = true;
      setSimButtonState(true);
    }
  });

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

  function updateSegLabelVisibility(segEl, pct) {
    if (!segEl) return;
    var label = segEl.querySelector('.ssd-seg-label');
    if (!label) return;
    if (pct < 14) label.classList.add('is-hidden');
    else label.classList.remove('is-hidden');
  }

  function syncScenarioControls() {
    TOTAL_DISK_GB = ARCHIVE_SIZE_GB + INITIAL_FREE_GB;
    if (simArchiveSlider) simArchiveSlider.value = String(ARCHIVE_SIZE_GB);
    if (simFreeSlider) simFreeSlider.value = String(INITIAL_FREE_GB);
    if (simArchiveReadout) simArchiveReadout.textContent = ARCHIVE_SIZE_GB.toFixed(0) + ' GB';
    if (simFreeReadout) simFreeReadout.textContent = INITIAL_FREE_GB.toFixed(0) + ' GB';
    if (simDriveTitle) {
      simDriveTitle.textContent = 'Local Disk (D:) \u2014 ' + TOTAL_DISK_GB.toFixed(0) + ' GB Partition';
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
      extractedGb = ARCHIVE_SIZE_GB * Math.min(simProgress, 1);
      archiveGb = ARCHIVE_SIZE_GB - extractedGb;
      freeGb = INITIAL_FREE_GB;
      savedGb = extractedGb;

      segExtracted.classList.remove('is-overflow');

      if (simStatusBadge) {
        simStatusBadge.className = 'sim-status-badge is-safe';
        simStatusBadge.textContent = 'Free Space Safe \u00B7 ' + freeGb.toFixed(1) + ' GB';
      }
      if (simHeadline) {
        simHeadline.textContent = simProgress >= 0.99
          ? 'Done! ' + ACTIVE_FILENAME + ' unpacked'
          : 'Unpacking ' + ACTIVE_FILENAME + ' (' + Math.round(Math.min(simProgress, 1) * 100) + '%)';
      }
      if (errorOverlay) errorOverlay.setAttribute('hidden', '');
      if (metricFree) {
        metricFree.className = 'ssd-metric-val is-emerald';
      }
      if (telemetryText) {
        telemetryText.textContent = 'As files unpack on the left, finished archive data clears on the right \u2014 total disk usage never doubles.';
      }
    } else {
      var maxStandardProgress = Math.min(1, INITIAL_FREE_GB / ARCHIVE_SIZE_GB);
      var clamped = Math.min(simProgress, maxStandardProgress);
      extractedGb = ARCHIVE_SIZE_GB * clamped;
      archiveGb = ARCHIVE_SIZE_GB;
      freeGb = Math.max(0, TOTAL_DISK_GB - (extractedGb + archiveGb));
      savedGb = 0;
      isOutOfSpace = INITIAL_FREE_GB < ARCHIVE_SIZE_GB && simProgress >= maxStandardProgress;

      if (isOutOfSpace) segExtracted.classList.add('is-overflow');
      else segExtracted.classList.remove('is-overflow');

      if (simStatusBadge) {
        simStatusBadge.className = isOutOfSpace ? 'sim-status-badge is-danger' : 'sim-status-badge is-safe';
        simStatusBadge.textContent = isOutOfSpace
          ? 'Extraction Failed \u00B7 0.0 GB Free'
          : 'Free Space Dropping \u00B7 ' + freeGb.toFixed(1) + ' GB';
      }
      if (simHeadline) {
        simHeadline.textContent = isOutOfSpace
          ? 'Stopped at ' + Math.round(maxStandardProgress * 100) + '% \u2014 Out of disk space'
          : 'Standard Extract (' + Math.round(Math.min(simProgress, 1) * 100) + '%)';
      }
      if (errorOverlay) {
        if (isOutOfSpace) {
          if (errorTextEl) {
            var deficitGb = Math.max(0, ARCHIVE_SIZE_GB - INITIAL_FREE_GB);
            errorTextEl.textContent = 'Not enough disk space \u2014 Standard extractor needs ' + deficitGb.toFixed(0) + ' GB more';
          }
          errorOverlay.removeAttribute('hidden');
        } else {
          errorOverlay.setAttribute('hidden', '');
        }
      }
      if (metricFree) {
        metricFree.className = isOutOfSpace ? 'ssd-metric-val is-danger' : 'ssd-metric-val';
      }
      if (telemetryText) {
        telemetryText.textContent = isOutOfSpace
          ? 'Standard extractors keep the entire ' + ARCHIVE_SIZE_GB.toFixed(0) + ' GB archive until the end, filling your drive at ' + INITIAL_FREE_GB.toFixed(0) + ' GB.'
          : 'Standard extractors duplicate data on disk \u2014 watching your remaining ' + INITIAL_FREE_GB.toFixed(0) + ' GB disappear.';
      }
    }

    var extractedPct = (extractedGb / TOTAL_DISK_GB) * 100;
    var archivePct = (archiveGb / TOTAL_DISK_GB) * 100;
    var freePct = Math.max(0, 100 - extractedPct - archivePct);

    segExtracted.style.width = extractedPct.toFixed(2) + '%';
    segArchive.style.width = archivePct.toFixed(2) + '%';
    segFree.style.width = freePct.toFixed(2) + '%';

    updateSegLabelVisibility(segExtracted, extractedPct);
    updateSegLabelVisibility(segArchive, archivePct);
    updateSegLabelVisibility(segFree, freePct);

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
      var maxStdLoop = Math.min(1, INITIAL_FREE_GB / ARCHIVE_SIZE_GB) + 0.24;
      if (simMode === 'zeroextract' && simProgress > 1.08) {
        simProgress = 0.04;
      } else if (simMode === 'standard' && simProgress > maxStdLoop) {
        simProgress = 0.02;
      }
      renderSimulator();
    }
    window.requestAnimationFrame(simLoop);
  }

  for (var sp = 0; sp < simPresetBtns.length; sp++) {
    simPresetBtns[sp].addEventListener('click', function () {
      var arch = parseFloat(this.getAttribute('data-preset-archive') || '100');
      var free = parseFloat(this.getAttribute('data-preset-free') || '12');
      var file = this.getAttribute('data-preset-file') || 'Archive.zip';
      ARCHIVE_SIZE_GB = arch;
      INITIAL_FREE_GB = free;
      ACTIVE_FILENAME = file;
      for (var j = 0; j < simPresetBtns.length; j++) {
        var active = simPresetBtns[j] === this;
        simPresetBtns[j].classList.toggle('is-active', active);
        simPresetBtns[j].setAttribute('aria-pressed', active ? 'true' : 'false');
      }
      syncScenarioControls();
      simProgress = simMode === 'zeroextract' ? (prefersReducedMotion ? 0.58 : 0.08) : (prefersReducedMotion ? Math.min(0.9, (INITIAL_FREE_GB / ARCHIVE_SIZE_GB) + 0.04) : 0.03);
      renderSimulator();
    });
  }

  function handleCustomSliderInput() {
    if (simArchiveSlider) ARCHIVE_SIZE_GB = parseFloat(simArchiveSlider.value || '100');
    if (simFreeSlider) INITIAL_FREE_GB = parseFloat(simFreeSlider.value || '12');
    ACTIVE_FILENAME = 'Custom_' + ARCHIVE_SIZE_GB.toFixed(0) + 'GB.zip';
    for (var j = 0; j < simPresetBtns.length; j++) {
      simPresetBtns[j].classList.remove('is-active');
      simPresetBtns[j].setAttribute('aria-pressed', 'false');
    }
    syncScenarioControls();
    renderSimulator();
  }

  if (simArchiveSlider) simArchiveSlider.addEventListener('input', handleCustomSliderInput);
  if (simFreeSlider) simFreeSlider.addEventListener('input', handleCustomSliderInput);

  for (var sm = 0; sm < simModeBtns.length; sm++) {
    simModeBtns[sm].addEventListener('click', function () {
      var mode = this.getAttribute('data-sim-mode');
      if (!mode) return;
      simMode = mode;
      for (var j = 0; j < simModeBtns.length; j++) {
        simModeBtns[j].setAttribute('aria-pressed', simModeBtns[j] === this ? 'true' : 'false');
      }
      simProgress = simMode === 'zeroextract' ? (prefersReducedMotion ? 0.58 : 0.08) : (prefersReducedMotion ? Math.min(0.9, (INITIAL_FREE_GB / ARCHIVE_SIZE_GB) + 0.04) : 0.03);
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

  syncScenarioControls();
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
      out: '[INFO] [Preflight] GameArchive.zip | Strategy: zip_reverse (tail_truncate+sparse) | Members: 142 | Verified: ZIP EOCD & Central Directory; all member stream decompression & CRC32 checks | Budget: within budget\n[INFO] Zero files written, archive untouched.'
    },
    encrypted: {
      cmd: 'zeroextract EncryptedBackup.rar -p "my-secret" -o D:\\Restore',
      out: '[INFO] Running 0-byte preflight verification on EncryptedBackup.rar...\n[INFO] Extracting RAR archive with source retention: EncryptedBackup.rar...\n[INFO] Successfully extracted 64 files from \'EncryptedBackup.rar\' into \'D:\\Restore\'.'
    },
    headroom: {
      cmd: 'zeroextract BigDataset.7z --min-headroom 536870912 -o D:\\Data',
      out: '[INFO] Running 0-byte preflight verification on BigDataset.7z...\n[INFO] Extracting 7z archive with source retention: BigDataset.7z...\n[INFO] Successfully extracted 18 files from \'BigDataset.7z\' into \'D:\\Data\'.'
    }
  };

  var cliTabs = document.querySelectorAll('[data-cli]');
  var cliCommandEl = document.getElementById('cli-command');
  var cliOutputEl = document.getElementById('cli-output');
  var copyCliBtn = document.getElementById('copy-cli-btn');
  var cliCopyStatus = document.getElementById('cli-copy-status');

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

  function copyTextSafe(text, btn, statusEl) {
    if (!text) return;
    function flashCopied() {
      if (statusEl) statusEl.textContent = 'Copied to clipboard.';
      if (!btn) return;
      var labelSpan = btn.querySelector('.cast-copy-label');
      var orig = labelSpan ? labelSpan.getAttribute('data-orig-label') || labelSpan.textContent : btn.textContent;
      if (labelSpan && !labelSpan.getAttribute('data-orig-label')) {
        labelSpan.setAttribute('data-orig-label', orig);
      }
      btn.classList.add('is-copied');
      if (labelSpan) labelSpan.textContent = 'Copied!';
      window.setTimeout(function () {
        btn.classList.remove('is-copied');
        if (labelSpan) labelSpan.textContent = orig;
        if (statusEl) statusEl.textContent = '';
      }, 2000);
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
      copyTextSafe(cliCommandEl.textContent, copyCliBtn, cliCopyStatus);
    });
  }

  /* ==========================================================================
   * 6b. FAQ Accordions (#faq) & Download Platform Tabs (#download)
   * ========================================================================== */
  var faqButtons = document.querySelectorAll('.faq-question');
  for (var fb = 0; fb < faqButtons.length; fb++) {
    faqButtons[fb].addEventListener('click', function () {
      var expanded = this.getAttribute('aria-expanded') === 'true';
      var panelId = this.getAttribute('aria-controls');
      var panel = panelId ? document.getElementById(panelId) : null;
      var item = this.closest('.faq-item');
      this.setAttribute('aria-expanded', expanded ? 'false' : 'true');
      if (panel) {
        if (expanded) panel.setAttribute('hidden', '');
        else panel.removeAttribute('hidden');
      }
      if (item) item.classList.toggle('is-open', !expanded);
    });
  }

  var dlTabs = Array.from(document.querySelectorAll('[data-dl-tab]'));
  var dlPanels = document.querySelectorAll('[data-dl-panel]');
  function selectDownloadTab(tab) {
    var target = tab.getAttribute('data-dl-tab');
    dlTabs.forEach(function (candidate) {
      var selected = candidate === tab;
      candidate.setAttribute('aria-selected', String(selected));
      candidate.tabIndex = selected ? 0 : -1;
    });
    dlPanels.forEach(function (panel) {
      panel.hidden = panel.getAttribute('data-dl-panel') !== target;
    });
  }
  dlTabs.forEach(function (tab, index) {
    tab.addEventListener('click', function () { selectDownloadTab(tab); });
    tab.addEventListener('keydown', function (event) {
      var next = index;
      if (event.key === 'ArrowRight') next = (index + 1) % dlTabs.length;
      else if (event.key === 'ArrowLeft') next = (index + dlTabs.length - 1) % dlTabs.length;
      else if (event.key === 'Home') next = 0;
      else if (event.key === 'End') next = dlTabs.length - 1;
      else return;
      event.preventDefault();
      selectDownloadTab(dlTabs[next]);
      dlTabs[next].focus();
    });
  });

  var platform = (navigator.userAgentData && navigator.userAgentData.platform) || navigator.platform || '';
  var isMobile = /Android|iPad|iPhone|iPod/i.test(navigator.userAgent || '') ||
    (platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  if (!isMobile) {
    var platformTab = /^Mac/i.test(platform) ? 'macos' : /^Linux/i.test(platform) ? 'linux' : 'windows';
    var initialTab = dlTabs.find(function (tab) { return tab.getAttribute('data-dl-tab') === platformTab; });
    if (initialTab) selectDownloadTab(initialTab);
  }

  var copyShaBtn = document.getElementById('copy-sha-btn');
  var releaseShaEl = document.getElementById('release-sha256');
  var dlCopyStatus = document.getElementById('dl-copy-status');
  if (copyShaBtn && releaseShaEl) {
    copyShaBtn.addEventListener('click', function () {
      var shaText = (releaseShaEl.textContent || '').trim();
      if (!/^[a-f0-9]{64}$/i.test(shaText)) return;
      copyTextSafe(shaText, copyShaBtn, dlCopyStatus);
    });
  }

  var copyDlCliBtn = document.getElementById('copy-dl-cli-btn');
  var dlLinuxCmdEl = document.getElementById('dl-linux-cmd');
  if (copyDlCliBtn && dlLinuxCmdEl) {
    copyDlCliBtn.addEventListener('click', function () {
      copyTextSafe(dlLinuxCmdEl.textContent, copyDlCliBtn, dlCopyStatus);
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
        'On Windows, ZeroExtract uses FSCTL_SET_SPARSE and FSCTL_SET_ZERO_DATA via DeviceIoControl on NTFS and ReFS volumes, plus SetEndOfFile for tail truncation.',
        'Single ZIP/ZIP64 archives extract tail-to-head with reverse tail truncation after durable member completion; multipart RAR4 Store (-m0) archives punch 64 KB-aligned holes and progressively unlink finished volumes; compressed RAR/RAR5 and 7z archives retain sources via external decoders.'
      ],
      code: 'DeviceIoControl(handle, FSCTL_SET_SPARSE, ...)\nDeviceIoControl(handle, FSCTL_SET_ZERO_DATA, &range, ...)\nSetEndOfFile(handle) // shrinks ZIP tail on disk'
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
      title: 'Unified Preflight, Flags & Journaling',
      paragraphs: [
        'CLI extraction, CLI --dry-run, GUI extraction, GUI dry-run, and the GUI Test button all share run_preflight(): validating integrity, selecting strategy, simulating per-filesystem budgets, and identifying any first over-budget step before mutating disk.',
        'During extraction, --min-headroom enforces a safety cushion (default 10 MiB), --extract-here unpacks directly to the archive parent folder, and sidecar journals (.zeroextract-journal.json, .rar-store-journal.json, .zip-multi-journal.json) enable crash recovery.'
      ],
      code: 'zeroextract archive.zip --dry-run\nzeroextract archive.zip --extract-here --min-headroom 536870912'
    },
    tests: {
      meta: 'CI Matrix · Windows, macOS & Ubuntu',
      title: 'Automated Unit, GUI & E2E Tests',
      paragraphs: [
        'Release CI runs on Python 3.9, 3.12, and 3.13 across Windows, Ubuntu, and macOS 15 on Apple silicon and Intel.',
        'The tests include offscreen desktop interactions and low-space extraction and recovery on APFS disk images.'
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

  /* ==========================================================================
   * 8. Live GitHub Release Metadata Updater (Version, Size, SHA-256)
   *    Falls back silently to the static HTML values on network/rate-limit errors.
   * ========================================================================== */
  (function syncLatestRelease() {
    if (typeof window.fetch !== 'function') return;

    var API_URL = 'https://api.github.com/repos/yadavharshit448-png/ZeroExtract/releases/latest';
    var CACHE_KEY = 'zx_latest_release_v1';
    var CACHE_TTL_MS = 10 * 60 * 1000;

    function formatMegabytes(bytes) {
      return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
    }

    function parseReleaseRecord(data) {
      if (!data || typeof data.tag_name !== 'string' || !data.tag_name.trim()) return null;
      var rawTag = data.tag_name.trim();
      var versionTag = rawTag.charAt(0) === 'v' ? rawTag : 'v' + rawTag;
      var assets = Array.isArray(data.assets) ? data.assets : [];
      var exeAsset = null;
      for (var a = 0; a < assets.length; a++) {
        if (assets[a] && assets[a].name === 'zeroextract.exe') {
          exeAsset = assets[a];
          break;
        }
      }
      if (!exeAsset) return null;
      if (typeof exeAsset.browser_download_url !== 'string' ||
          exeAsset.browser_download_url.indexOf('https://github.com/') !== 0) {
        return null;
      }
      var sizeBytes = typeof exeAsset.size === 'number' && exeAsset.size > 0 ? exeAsset.size : 0;
      if (!sizeBytes) return null;

      var sha256 = null;
      if (typeof exeAsset.digest === 'string') {
        var digest = exeAsset.digest.trim();
        if (digest.indexOf('sha256:') === 0) {
          var hex = digest.slice(7).toLowerCase();
          if (/^[a-f0-9]{64}$/.test(hex)) {
            sha256 = hex;
          }
        }
      }

      return {
        versionTag: versionTag,
        assetUrl: exeAsset.browser_download_url,
        sizeBytes: sizeBytes,
        sizeLabel: formatMegabytes(sizeBytes),
        sha256: sha256
      };
    }

    function applyReleaseData(data) {
      var record = parseReleaseRecord(data);
      if (!record) return false;

      var versionBadges = document.querySelectorAll('[data-release-version]');
      for (var i = 0; i < versionBadges.length; i++) {
        versionBadges[i].textContent = record.versionTag;
      }

      var terminalEl = document.querySelector('[data-release-terminal]');
      if (terminalEl) {
        terminalEl.textContent = 'zeroextract ' + record.versionTag + ' \u00B7 CLI';
      }

      var warpSubEl = document.querySelector('[data-release-warp-sub]');
      if (warpSubEl) {
        warpSubEl.textContent = 'Download ZeroExtract ' + record.versionTag + ' for Windows, macOS, or Linux. 100% offline, zero telemetry.';
      }

      var footerSummaryEl = document.querySelector('[data-release-footer-summary]');
      if (footerSummaryEl) {
        footerSummaryEl.textContent = 'ZeroExtract ' + record.versionTag + ' \u00B7 Free & Open Source (MIT License) \u00B7 Windows, macOS & Linux.';
      }

      var footerLegalEl = document.querySelector('[data-release-footer-legal]');
      if (footerLegalEl) {
        footerLegalEl.textContent = 'ZeroExtract ' + record.versionTag + ' \u00B7 MIT License \u00B7 Copyright 2026 Harshit Yadav';
      }

      var dlBtn = document.getElementById('download-exe-btn');
      if (dlBtn) {
        dlBtn.setAttribute('href', record.assetUrl);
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
            ' \u00B7 ' + record.versionTag + ' \u00B7 ' + record.sizeLabel + ' (' + record.sizeBytes.toLocaleString('en-US') + ' bytes)'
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
          if (cached && typeof cached.ts === 'number' && (Date.now() - cached.ts) < CACHE_TTL_MS &&
              applyReleaseData(cached.data)) {
            return;
          }
        }
      }
    } catch (_) {
      /* ignore storage errors */
    }

    window.fetch(API_URL, { headers: { Accept: 'application/vnd.github+json' } })
      .then(function (resp) {
        if (!resp || !resp.ok) return null;
        return resp.json();
      })
      .then(function (data) {
        if (!applyReleaseData(data)) return;
        try {
          if (window.sessionStorage) {
            sessionStorage.setItem(CACHE_KEY, JSON.stringify({ ts: Date.now(), data: data }));
          }
        } catch (_) {
          /* ignore storage errors */
        }
      })
      .catch(function () {
        /* keep static HTML fallback values */
      });
  })();
})();

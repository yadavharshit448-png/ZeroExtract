(function () {
  'use strict';

  var SHA256_DIGEST = '6c88e056ab18ca520b16a0501b347b5d75b0a397576bb7560e5536458de5ad50';
  var REDUCED_MOTION = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function showToast(msg) {
    var toast = document.getElementById('toast-live');
    if (!toast) return;
    toast.textContent = msg;
    toast.hidden = false;
    window.clearTimeout(showToast._timer);
    showToast._timer = window.setTimeout(function () {
      toast.hidden = true;
    }, 2400);
  }

  function copyText(text, successMsg) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () {
        showToast(successMsg);
      }).catch(function () {
        fallbackCopy(text, successMsg);
      });
    } else {
      fallbackCopy(text, successMsg);
    }
  }

  function fallbackCopy(text, successMsg) {
    var area = document.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.appendChild(area);
    area.select();
    try {
      document.execCommand('copy');
      showToast(successMsg);
    } catch (_err) {
      showToast('Copy failed — select text manually');
    }
    document.body.removeChild(area);
  }

  /* 1. Mobile Drawer */
  function initMobileNav() {
    var toggle = document.getElementById('mobile-nav-toggle');
    var drawer = document.getElementById('mobile-drawer');
    if (!toggle || !drawer) return;

    function setOpen(open) {
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
      drawer.hidden = !open;
    }

    toggle.addEventListener('click', function () {
      var isOpen = toggle.getAttribute('aria-expanded') === 'true';
      setOpen(!isOpen);
    });

    drawer.querySelectorAll('a, button').forEach(function (el) {
      el.addEventListener('click', function () {
        setOpen(false);
      });
    });
  }

  /* 2. Hero Launch Film Stage & Synchronized Story Beats */
  function initLaunchFilm() {
    var video = document.getElementById('hero-film-video');
    var modalVideo = document.getElementById('modal-film-video');
    var centerPlay = document.getElementById('video-center-play');
    var playToggle = document.getElementById('film-play-toggle');
    var playLabel = document.getElementById('film-play-label');
    var playIcon = playToggle ? playToggle.querySelector('.icon-play-sm') : null;
    var pauseIcon = playToggle ? playToggle.querySelector('.icon-pause-sm') : null;
    var scrubber = document.getElementById('film-scrubber');
    var timecode = document.getElementById('film-timecode');
    var restartBtn = document.getElementById('film-restart-btn');
    var beats = Array.prototype.slice.call(document.querySelectorAll('.beat-card'));
    var cinemaDialog = document.getElementById('cinema-dialog');

    if (!video) return;

    var beatThresholds = [0, 2.2, 5.2, 10.8];
    var pendingSeek = null;

    function formatTime(sec) {
      var safe = isFinite(sec) ? Math.max(0, sec) : 0;
      var whole = Math.floor(safe);
      var tenths = Math.floor((safe - whole) * 10);
      var mins = String(Math.floor(whole / 60)).padStart(2, '0');
      var secs = String(whole % 60).padStart(2, '0');
      return mins + ':' + secs + '.' + tenths;
    }

    function syncPlayUI() {
      var playing = !video.paused && !video.ended;
      if (centerPlay) centerPlay.classList.toggle('is-playing', playing);
      if (playLabel) playLabel.textContent = playing ? 'Pause' : 'Play';
      if (playIcon) playIcon.hidden = playing;
      if (pauseIcon) pauseIcon.hidden = !playing;
    }

    function updateBeatHighlight(curTime) {
      var activeIdx = 0;
      for (var i = 0; i < beatThresholds.length; i++) {
        if (curTime >= beatThresholds[i]) activeIdx = i;
      }
      beats.forEach(function (btn, idx) {
        var isMatch = idx === activeIdx;
        btn.classList.toggle('is-active', isMatch);
        btn.setAttribute('aria-selected', isMatch ? 'true' : 'false');
      });
    }

    function togglePlay() {
      if (video.paused || video.ended) {
        var p = video.play();
        if (p && typeof p.catch === 'function') {
          p.catch(function () {});
        }
      } else {
        video.pause();
      }
    }

    function seekTo(sec) {
      var maxDur = isFinite(video.duration) && video.duration > 0 ? video.duration : 13.2;
      var target = Math.max(0, Math.min(sec, maxDur));
      if (video.readyState >= 1) {
        video.currentTime = target;
        pendingSeek = null;
      } else {
        pendingSeek = target;
      }
      if (scrubber) scrubber.value = String(target.toFixed(1));
      updateBeatHighlight(target);
      if (timecode) {
        timecode.textContent = formatTime(target) + ' / ' + formatTime(maxDur);
      }
    }

    video.addEventListener('loadedmetadata', function () {
      var dur = isFinite(video.duration) && video.duration > 0 ? video.duration : 13.2;
      if (scrubber) scrubber.max = String(dur.toFixed(1));
      if (pendingSeek !== null) {
        video.currentTime = Math.max(0, Math.min(pendingSeek, dur));
        pendingSeek = null;
      }
      if (timecode) timecode.textContent = formatTime(video.currentTime) + ' / ' + formatTime(dur);
    });

    video.addEventListener('timeupdate', function () {
      var dur = isFinite(video.duration) && video.duration > 0 ? video.duration : 13.2;
      if (scrubber) scrubber.value = String(video.currentTime.toFixed(1));
      if (timecode) timecode.textContent = formatTime(video.currentTime) + ' / ' + formatTime(dur);
      updateBeatHighlight(video.currentTime);
    });

    video.addEventListener('play', syncPlayUI);
    video.addEventListener('pause', syncPlayUI);

    if (centerPlay) centerPlay.addEventListener('click', togglePlay);
    if (playToggle) playToggle.addEventListener('click', togglePlay);

    if (restartBtn) {
      restartBtn.addEventListener('click', function () {
        seekTo(0);
        var p = video.play();
        if (p && typeof p.catch === 'function') p.catch(function () {});
      });
    }

    if (scrubber) {
      scrubber.addEventListener('input', function () {
        seekTo(parseFloat(scrubber.value));
      });
    }

    beats.forEach(function (btn) {
      btn.addEventListener('click', function () {
        var t = parseFloat(btn.getAttribute('data-time') || '0');
        seekTo(t);
        var p = video.play();
        if (p && typeof p.catch === 'function') p.catch(function () {});
      });
    });

    /* Sync Cinema Modal Video */
    if (cinemaDialog && modalVideo) {
      document.querySelectorAll('[data-open-dialog="cinema-dialog"]').forEach(function (trigger) {
        trigger.addEventListener('click', function () {
          modalVideo.currentTime = video.currentTime || 0;
          video.pause();
          var p = modalVideo.play();
          if (p && typeof p.catch === 'function') p.catch(function () {});
        });
      });

      cinemaDialog.addEventListener('close', function () {
        if (!modalVideo.paused) modalVideo.pause();
        seekTo(modalVideo.currentTime || 0);
      });

      document.querySelectorAll('[data-modal-seek]').forEach(function (pill) {
        pill.addEventListener('click', function () {
          var t = parseFloat(pill.getAttribute('data-modal-seek') || '0');
          modalVideo.currentTime = t;
          var p = modalVideo.play();
          if (p && typeof p.catch === 'function') p.catch(function () {});
        });
      });
    }

    syncPlayUI();
  }

  /* 3. Three.js r128 3D Orbital Storage Decompressor */
  function initOrbitalDecompressor() {
    var canvas = document.getElementById('orbital-canvas');
    var host = document.getElementById('orbital-canvas-host');
    var fallback = document.getElementById('orbital-fallback');
    var scrubber = document.getElementById('orbital-scrubber');
    var pctBadge = document.getElementById('orbital-pct-badge');
    var phaseName = document.getElementById('orbital-phase-name');
    var sourceGb = document.getElementById('t-source-gb');
    var extractedGb = document.getElementById('t-extracted-gb');
    var deltaMb = document.getElementById('t-delta-mb');
    var syscallEl = document.getElementById('t-syscall');
    var scrollSyncToggle = document.getElementById('orbital-scroll-sync');
    var presetBtns = Array.prototype.slice.call(document.querySelectorAll('[data-orbital-preset]'));

    var currentPct = 38;

    function updateTelemetryReadout(pct) {
      currentPct = Math.max(0, Math.min(100, Math.round(pct)));
      if (scrubber) scrubber.value = String(currentPct);
      if (pctBadge) pctBadge.textContent = currentPct + '%';

      var srcVal = (100 - currentPct).toFixed(1);
      var extVal = currentPct.toFixed(1);
      if (sourceGb) sourceGb.textContent = srcVal + ' GB';
      if (extractedGb) extractedGb.textContent = extVal + ' GB';

      if (currentPct === 0) {
        if (phaseName) phaseName.textContent = 'Preflight Guard Armed';
        if (deltaMb) deltaMb.textContent = '0.0 MiB';
        if (syscallEl) syscallEl.textContent = 'run_preflight() 0-byte verify';
      } else if (currentPct < 100) {
        if (phaseName) phaseName.textContent = 'Tail Truncate Active';
        if (deltaMb) deltaMb.textContent = '10.0 MiB';
        if (syscallEl) syscallEl.textContent = 'SetEndOfFile / ftruncate';
      } else {
        if (phaseName) phaseName.textContent = 'Source Fully Reclaimed';
        if (deltaMb) deltaMb.textContent = '0.0 MiB';
        if (syscallEl) syscallEl.textContent = 'durable_replace complete';
      }

      presetBtns.forEach(function (b) {
        var pVal = parseInt(b.getAttribute('data-orbital-preset') || '-1', 10);
        b.classList.toggle('is-active', Math.abs(currentPct - pVal) <= 10);
      });
    }

    if (scrubber) {
      scrubber.addEventListener('input', function () {
        if (scrollSyncToggle) scrollSyncToggle.checked = false;
        updateTelemetryReadout(parseFloat(scrubber.value));
      });
    }

    presetBtns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        if (scrollSyncToggle) scrollSyncToggle.checked = false;
        var target = parseFloat(btn.getAttribute('data-orbital-preset') || '0');
        updateTelemetryReadout(target);
      });
    });

    /* Scroll sync with Orbital Engine section */
    var orbitalSection = document.getElementById('orbital-engine');
    if (orbitalSection && scrollSyncToggle) {
      var ticking = false;
      window.addEventListener('scroll', function () {
        if (!scrollSyncToggle.checked || ticking) return;
        ticking = true;
        window.requestAnimationFrame(function () {
          ticking = false;
          var rect = orbitalSection.getBoundingClientRect();
          var vh = window.innerHeight || 800;
          var raw = (vh - rect.top) / (rect.height + vh * 0.45);
          var clamped = Math.max(0, Math.min(1, raw));
          updateTelemetryReadout(clamped * 100);
        });
      }, { passive: true });
    }

    updateTelemetryReadout(currentPct);

    /* Initialize Three.js r128 safely */
    if (!canvas || !host || typeof window.THREE === 'undefined') {
      if (fallback) fallback.hidden = false;
      return;
    }

    try {
      var THREE = window.THREE;
      var renderer = new THREE.WebGLRenderer({
        canvas: canvas,
        antialias: true,
        alpha: true,
        powerPreference: 'high-performance'
      });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

      var scene = new THREE.Scene();
      var camera = new THREE.PerspectiveCamera(42, 1, 0.1, 100);
      camera.position.set(0, 3.2, 6.6);
      camera.lookAt(0, 0, 0);

      var root = new THREE.Group();
      scene.add(root);

      /* Central 10 MiB Headroom Core */
      var coreGeo = new THREE.IcosahedronGeometry(0.62, 1);
      var coreMat = new THREE.MeshBasicMaterial({
        color: 0xF8FAFC,
        wireframe: true,
        transparent: true,
        opacity: 0.38
      });
      var coreMesh = new THREE.Mesh(coreGeo, coreMat);
      root.add(coreMesh);

      /* Outer Gold Source Ring */
      var sourceRingGeo = new THREE.TorusGeometry(2.65, 0.045, 14, 96);
      var sourceRingMat = new THREE.MeshBasicMaterial({
        color: 0xEAB308,
        transparent: true,
        opacity: 0.88
      });
      var sourceRing = new THREE.Mesh(sourceRingGeo, sourceRingMat);
      sourceRing.rotation.x = Math.PI / 2;
      root.add(sourceRing);

      /* Inner Sky Extracted Ring */
      var extRingGeo = new THREE.TorusGeometry(1.42, 0.045, 14, 96);
      var extRingMat = new THREE.MeshBasicMaterial({
        color: 0x0EA5E9,
        transparent: true,
        opacity: 0.92
      });
      var extRing = new THREE.Mesh(extRingGeo, extRingMat);
      extRing.rotation.x = Math.PI / 2;
      root.add(extRing);

      /* Transfer Trajectory Guide Ring */
      var midRingGeo = new THREE.RingGeometry(2.0, 2.03, 72);
      var midRingMat = new THREE.MeshBasicMaterial({
        color: 0x94A3B8,
        side: THREE.DoubleSide,
        transparent: true,
        opacity: 0.2
      });
      var midRing = new THREE.Mesh(midRingGeo, midRingMat);
      midRing.rotation.x = Math.PI / 2;
      root.add(midRing);

      /* 64 Orbital Mass Nodes migrating Gold Source Ring -> Sky Extracted Ring */
      var NODE_COUNT = 64;
      var nodeGeo = new THREE.OctahedronGeometry(0.085, 0);
      var goldColor = new THREE.Color(0xEAB308);
      var skyColor = new THREE.Color(0x0EA5E9);
      var nodes = [];

      for (var i = 0; i < NODE_COUNT; i++) {
        var mat = new THREE.MeshBasicMaterial({ color: 0xEAB308 });
        var mesh = new THREE.Mesh(nodeGeo, mat);
        var angle = (i / NODE_COUNT) * Math.PI * 2;
        var yJitter = ((i % 5) - 2) * 0.065;
        nodes.push({
          mesh: mesh,
          mat: mat,
          baseAngle: angle,
          yJitter: yJitter,
          threshold: i / NODE_COUNT
        });
        root.add(mesh);
      }

      /* Pointer Drag Orbit */
      var isDragging = false;
      var prevX = 0;
      var prevY = 0;
      var targetRotY = 0.25;
      var targetRotX = 0.2;

      canvas.addEventListener('pointerdown', function (e) {
        isDragging = true;
        prevX = e.clientX;
        prevY = e.clientY;
        if (canvas.setPointerCapture) {
          try { canvas.setPointerCapture(e.pointerId); } catch (_err) {}
        }
      });

      canvas.addEventListener('pointermove', function (e) {
        if (!isDragging) return;
        var dx = e.clientX - prevX;
        var dy = e.clientY - prevY;
        prevX = e.clientX;
        prevY = e.clientY;
        targetRotY += dx * 0.008;
        targetRotX = Math.max(-0.65, Math.min(0.85, targetRotX + dy * 0.006));
      });

      function stopDrag() {
        isDragging = false;
      }
      canvas.addEventListener('pointerup', stopDrag);
      canvas.addEventListener('pointercancel', stopDrag);

      function resizeScene() {
        var w = host.clientWidth || 600;
        var h = host.clientHeight || 380;
        if (w <= 0 || h <= 0) return;
        renderer.setSize(w, h, false);
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
      }

      if (fallback) {
        fallback.hidden = true;
        fallback.style.display = 'none';
      }

      resizeScene();
      if (typeof ResizeObserver !== 'undefined') {
        var resizeRaf = 0;
        new ResizeObserver(function () {
          if (resizeRaf) return;
          resizeRaf = window.requestAnimationFrame(function () {
            resizeRaf = 0;
            resizeScene();
          });
        }).observe(host);
      } else {
        window.addEventListener('resize', resizeScene);
      }

      var clock = 0;
      var tempColor = new THREE.Color();

      function renderFrame() {
        var progress = currentPct / 100;
        if (!REDUCED_MOTION) {
          clock += 0.012;
          if (!isDragging) targetRotY += 0.0022;
        }

        root.rotation.y += (targetRotY - root.rotation.y) * 0.08;
        root.rotation.x += (targetRotX - root.rotation.x) * 0.08;

        sourceRing.scale.setScalar(1 - progress * 0.14);
        sourceRingMat.opacity = Math.max(0.18, 0.9 - progress * 0.68);
        extRing.scale.setScalar(0.84 + progress * 0.24);
        extRingMat.opacity = 0.3 + progress * 0.68;
        coreMesh.rotation.y = clock * 0.8;

        for (var j = 0; j < nodes.length; j++) {
          var n = nodes[j];
          /* Smooth per-node transition band */
          var localT = Math.max(0, Math.min(1, (progress - n.threshold * 0.86) / 0.14));
          var radius = 2.65 * (1 - progress * 0.14) * (1 - localT) + 1.42 * (0.84 + progress * 0.24) * localT;
          var orbitSpeed = n.baseAngle + clock * (0.32 + localT * 0.45);
          var lift = Math.sin(localT * Math.PI) * 0.55 + n.yJitter * (1 - localT * 0.5);

          n.mesh.position.set(
            Math.cos(orbitSpeed) * radius,
            lift,
            Math.sin(orbitSpeed) * radius
          );
          n.mesh.rotation.y = orbitSpeed;
          tempColor.copy(goldColor).lerp(skyColor, localT);
          n.mat.color.copy(tempColor);
          var nodeScale = 0.85 + Math.sin(localT * Math.PI) * 0.35;
          n.mesh.scale.setScalar(nodeScale);
        }

        renderer.render(scene, camera);
        window.requestAnimationFrame(renderFrame);
      }

      window.requestAnimationFrame(renderFrame);
    } catch (_err) {
      if (fallback) fallback.hidden = false;
    }
  }

  /* 4. Scroll-Choreographed Narrative Observer Fallback */
  function initScrollReveal() {
    var beats = Array.prototype.slice.call(document.querySelectorAll('.reveal-beat'));
    if (!beats.length) return;

    if (REDUCED_MOTION || typeof IntersectionObserver === 'undefined') {
      beats.forEach(function (el) { el.classList.add('is-visible'); });
      return;
    }

    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
        }
      });
    }, { threshold: 0.2 });

    beats.forEach(function (el) { io.observe(el); });
  }

  /* 5. Live Disk Budget Calculator */
  function initBudgetCalculator() {
    var archiveSlider = document.getElementById('calc-archive-gb');
    var freeSlider = document.getElementById('calc-free-gb');
    var archiveVal = document.getElementById('calc-archive-val');
    var freeVal = document.getElementById('calc-free-val');
    var legacyBar = document.getElementById('calc-legacy-bar');
    var zxBar = document.getElementById('calc-zx-bar');
    var legacyNeed = document.getElementById('calc-legacy-need');
    var legacyBadge = document.getElementById('calc-legacy-badge');
    var zxNeed = document.getElementById('calc-zx-need');
    var zxBadge = document.getElementById('calc-zx-badge');
    var honestNote = document.getElementById('calc-honest-note');
    var fmtBtns = Array.prototype.slice.call(document.querySelectorAll('[data-fmt]'));

    if (!archiveSlider || !freeSlider) return;

    var activeFmt = 'zip';

    var fmtConfig = {
      zip: {
        extraFactor: 0.04,
        minFloorGb: 0.01,
        needLabel: 'Needs largest single file + 10 MiB headroom',
        note: '<strong>Engine behavior:</strong> Single ZIP / ZIP64 extracts tail-to-head via <code>zip_reverse.py</code>, truncating with <code>SetEndOfFile</code> / <code>ftruncate</code> after each verified entry.'
      },
      'rar-store': {
        extraFactor: 0.06,
        minFloorGb: 0.02,
        needLabel: 'Needs active volume buffer + 10 MiB headroom',
        note: '<strong>Engine behavior:</strong> Split RAR4 <code>-m0</code> (Store) flushes 16 MiB batches, punches 64 KiB sparse holes via <code>FSCTL_SET_ZERO_DATA</code> / <code>fallocate</code>, and unlinks completed parts.'
      },
      'multi-zip': {
        extraFactor: 0.08,
        minFloorGb: 0.02,
        needLabel: 'Needs dependent span cushion + 10 MiB headroom',
        note: '<strong>Engine behavior:</strong> Multipart <code>.z01</code> / <code>.zip.001</code> sets progressively unlink finished slices using HMAC-signed restart journals (falling back to source retention on unsafe bit-3 layouts).'
      },
      compressed: {
        extraFactor: 1.05,
        minFloorGb: 0.5,
        needLabel: 'Source kept intact — needs full output + 10 MiB',
        note: '<strong>Honest compression note:</strong> Compressed RAR5 and solid <code>.7z</code> streams cannot drop mid-stream blocks safely. ZeroExtract keeps the source archive untouched, verifies exact space via <code>run_preflight()</code>, and delegates to UnRAR / 7-Zip.'
      }
    };

    function recalc() {
      var archGb = parseFloat(archiveSlider.value);
      var freeGb = parseFloat(freeSlider.value);
      var cfg = fmtConfig[activeFmt] || fmtConfig.zip;

      if (archiveVal) archiveVal.textContent = archGb + ' GB';
      if (freeVal) freeVal.textContent = freeGb + ' GB';

      /* Legacy extractor always needs at least 1x archive size free beyond the archive */
      var legacyReq = archGb;
      var legacyDelta = freeGb - legacyReq;
      var legacyPass = legacyDelta >= 0;

      if (legacyNeed) legacyNeed.textContent = 'Needs ' + legacyReq.toFixed(1) + ' GB free';
      if (legacyBadge) {
        legacyBadge.textContent = legacyPass
          ? 'PASSES (+' + legacyDelta.toFixed(1) + ' GB)'
          : 'FAILS (' + legacyDelta.toFixed(1) + ' GB)';
        legacyBadge.className = 'status-pill ' + (legacyPass ? 'is-pass' : 'is-fail');
      }
      if (legacyBar) {
        var legRatio = Math.min(100, Math.max(12, (legacyReq / Math.max(freeGb, 1)) * 55));
        legacyBar.style.width = legRatio.toFixed(0) + '%';
        legacyBar.className = 'calc-meter-fill ' + (legacyPass ? 'is-sky' : 'is-danger');
      }

      /* ZeroExtract calculation */
      var zxReq = Math.max(cfg.minFloorGb, Math.min(archGb * cfg.extraFactor, activeFmt === 'compressed' ? archGb * 1.05 : 4.0));
      var zxDelta = freeGb - zxReq;
      var zxPass = zxDelta >= 0;

      if (zxNeed) zxNeed.textContent = cfg.needLabel + ' (~' + zxReq.toFixed(2) + ' GB)';
      if (zxBadge) {
        zxBadge.textContent = zxPass
          ? (activeFmt === 'compressed' ? 'PASSES (SOURCE KEPT)' : 'PASSES IN-PLACE')
          : 'BLOCKED BY PREFLIGHT';
        zxBadge.className = 'status-pill ' + (zxPass ? 'is-pass' : 'is-fail');
      }
      if (zxBar) {
        var zxRatio = Math.min(100, Math.max(8, (zxReq / Math.max(archGb, 1)) * 75));
        zxBar.style.width = zxRatio.toFixed(0) + '%';
        zxBar.className = 'calc-meter-fill ' + (zxPass ? 'is-sky' : 'is-danger');
      }

      if (honestNote) honestNote.innerHTML = cfg.note;
    }

    fmtBtns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        activeFmt = btn.getAttribute('data-fmt') || 'zip';
        fmtBtns.forEach(function (b) {
          var active = b === btn;
          b.classList.toggle('is-active', active);
          b.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        recalc();
      });
    });

    archiveSlider.addEventListener('input', recalc);
    freeSlider.addEventListener('input', recalc);
    recalc();
  }

  /* 6. Windows Explorer 5-Command Right-Click Launcher Preview */
  function initExplorerPreview() {
    var items = Array.prototype.slice.call(document.querySelectorAll('.ctx-item'));
    var titleEl = document.getElementById('ctx-title');
    var descEl = document.getElementById('ctx-desc');
    var cliEl = document.getElementById('ctx-cli');
    var exitEl = document.getElementById('ctx-exit-badge');
    var copyBtn = document.getElementById('copy-ctx-cmd');

    var commands = {
      open: {
        title: 'Open with ZeroExtract',
        desc: 'Launches the PySide6 desktop window preloaded with the selected archive, or coalesces additional Explorer selections into the running single-instance session over a SID-restricted named pipe.',
        cli: 'zeroextract-explorer.exe --action open "D:\\Downloads\\GameBuilds\\Starship_Build_v4.zip"',
        exit: 'Exit 0 on complete'
      },
      dialog: {
        title: 'Extract files...',
        desc: 'Opens ZeroExtract directly into the Choose Where to Extract dialog (--extract-dialog) so you can inspect destination headroom before confirming.',
        cli: 'zeroextract-explorer.exe --action extract-dialog "D:\\Downloads\\GameBuilds\\Starship_Build_v4.zip"',
        exit: 'Exit 0 or 130 on cancel'
      },
      folder: {
        title: 'Extract to archive folder (No Extra Space)',
        desc: 'Runs run_preflight() and immediately unpacks into D:\\Downloads\\GameBuilds\\Starship_Build_v4\\ while truncating or sparse-punching finished bytes in-place.',
        cli: 'zeroextract "D:\\Downloads\\GameBuilds\\Starship_Build_v4.zip" -o "D:\\Downloads\\GameBuilds\\Starship_Build_v4" --min-headroom 10485760 --chunk-size 1048576',
        exit: 'Exit 0 (1 if preflight fails)'
      },
      here: {
        title: 'Extract Here (No Extra Space)',
        desc: 'Extracts entries directly into the archive parent directory (--extract-here) with Zip Slip traversal protection and 1 MiB streaming chunks.',
        cli: 'zeroextract "D:\\Downloads\\GameBuilds\\Starship_Build_v4.zip" --extract-here --min-headroom 10485760',
        exit: 'Exit 0 (1 on collision)'
      },
      dryrun: {
        title: 'Test archive (Dry-Run)',
        desc: 'Executes full 0-byte CRC32 header verification, password check, and per-filesystem disk budget simulation without touching a single file on disk.',
        cli: 'zeroextract "D:\\Downloads\\GameBuilds\\Starship_Build_v4.zip" --dry-run',
        exit: '0 Pass · 1 Fail · 2 Bad Args'
      }
    };

    items.forEach(function (btn) {
      btn.addEventListener('click', function () {
        var key = btn.getAttribute('data-cmd') || 'open';
        var info = commands[key] || commands.open;
        items.forEach(function (x) {
          var active = x === btn;
          x.classList.toggle('is-active', active);
          x.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        if (titleEl) titleEl.textContent = info.title;
        if (descEl) descEl.textContent = info.desc;
        if (cliEl) cliEl.textContent = info.cli;
        if (exitEl) exitEl.textContent = info.exit;
      });
    });

    if (copyBtn && cliEl) {
      copyBtn.addEventListener('click', function () {
        copyText(cliEl.textContent || '', 'Launcher command copied');
      });
    }
  }

  /* 7. Native <dialog closedby="any"> Modals + SHA-256 Copy */
  function initDialogsAndCopy() {
    document.querySelectorAll('[data-open-dialog]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var id = btn.getAttribute('data-open-dialog');
        var dlg = id ? document.getElementById(id) : null;
        if (!dlg) return;
        if (typeof dlg.showModal === 'function') {
          if (!dlg.open) dlg.showModal();
        } else {
          dlg.setAttribute('open', '');
        }
      });
    });

    document.querySelectorAll('[data-close-dialog]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var id = btn.getAttribute('data-close-dialog');
        var dlg = id ? document.getElementById(id) : null;
        if (!dlg) return;
        if (typeof dlg.close === 'function') {
          dlg.close();
        } else {
          dlg.removeAttribute('open');
        }
      });
    });

    /* Backdrop click fallback for browsers without native closedby="any" */
    document.querySelectorAll('dialog.vx-dialog').forEach(function (dlg) {
      dlg.addEventListener('click', function (e) {
        if (e.target === dlg && typeof dlg.close === 'function') {
          dlg.close();
        }
      });
    });

    document.querySelectorAll('[data-copy-sha]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        copyText(SHA256_DIGEST, 'SHA-256 copied to clipboard');
      });
    });
  }

  document.addEventListener('DOMContentLoaded', function () {
    initMobileNav();
    initLaunchFilm();
    initOrbitalDecompressor();
    initScrollReveal();
    initBudgetCalculator();
    initExplorerPreview();
    initDialogsAndCopy();
  });
})();

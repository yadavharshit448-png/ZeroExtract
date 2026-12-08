(function () {
  'use strict';

  var prefersReducedMotion = false;
  try {
    prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  } catch (e) {
    prefersReducedMotion = false;
  }

  /* =========================================================
     1. SCROLL-DRIVEN REVEAL FALLBACK
     ========================================================= */
  function initScrollReveals() {
    var nodes = document.querySelectorAll('.reveal-on-scroll');
    if (!nodes.length) return;

    var supportsViewTimeline = false;
    try {
      supportsViewTimeline = CSS && CSS.supports && CSS.supports('animation-timeline', 'view()');
    } catch (e) {
      supportsViewTimeline = false;
    }

    if (supportsViewTimeline || prefersReducedMotion || !('IntersectionObserver' in window)) {
      nodes.forEach(function (el) { el.classList.add('is-visible'); });
      return;
    }

    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
          io.unobserve(entry.target);
        }
      });
    }, { threshold: 0.08 });

    nodes.forEach(function (el) { io.observe(el); });
  }

  /* =========================================================
     2. LIVE CLI CONSOLE & EXTRACTION TELEMETRY SIMULATOR
     ========================================================= */
  var CLI_SCENARIOS = {
    zip: {
      command: 'zeroextract game.zip --min-headroom 10M --chunk-size 1M',
      engine: 'ZIP_REVERSE',
      headroom: '10.0 MiB OK',
      exitCode: 0,
      steps: [
        { t: '[00:00.012]', cls: 'log-info', text: 'run_preflight() -> scanning EOCD @ 0x0C80000000 (50.00 GiB)', free: '5.00 GiB', archive: '50.00 GiB', pct: 6 },
        { t: '[00:00.084]', cls: 'log-ok', text: 'PREFLIGHT OK :: CRC32 table verified (1,482 members, 0 Zip-Slip)', free: '5.00 GiB', archive: '50.00 GiB', pct: 14 },
        { t: '[00:00.140]', cls: 'log-hex', text: 'LFH @ 0x0C74A10000 -> assets/pak04.pak -> .unpack_part -> fsync OK', free: '11.84 GiB', archive: '43.16 GiB', pct: 32 },
        { t: '[00:00.215]', cls: 'log-hex', text: 'durable_replace() -> SetEndOfFile(0x0C74A10000) freed 6.84 GiB', free: '18.92 GiB', archive: '36.08 GiB', pct: 50 },
        { t: '[00:00.310]', cls: 'log-hex', text: 'LFH @ 0x0520040000 -> bin/engine64.dll -> CRC32 0x9F4B21E8 OK', free: '34.50 GiB', archive: '20.50 GiB', pct: 74 },
        { t: '[00:00.402]', cls: 'log-hex', text: 'SetEndOfFile(0x0000000000) -> tail truncated to 0 B; unlinking game.zip', free: '55.00 GiB', archive: '0.00 GiB', pct: 96 },
        { t: '[00:00.448]', cls: 'log-ok', text: 'DONE :: 1,482 files extracted in-place | peak overhead <= 1 MiB | exit 0', free: '55.00 GiB', archive: '0.00 GiB', pct: 100 }
      ]
    },
    dryrun: {
      command: 'zeroextract game.zip --dry-run --min-headroom 10M',
      engine: 'DRY_RUN_SIM',
      headroom: '10.0 MiB SIM',
      exitCode: 0,
      steps: [
        { t: '[00:00.010]', cls: 'log-info', text: 'PreflightShield.inspect(mutate=False) -> reading Central Directory', free: '5.00 GiB', archive: '50.00 GiB', pct: 15 },
        { t: '[00:00.055]', cls: 'log-hex', text: 'FS probe [NTFS D:\\] :: min_headroom=10,485,760 B | chunk=1,048,576 B', free: '5.00 GiB', archive: '50.00 GiB', pct: 35 },
        { t: '[00:00.112]', cls: 'log-ok', text: 'CRC32 dry pass :: 1,482 / 1,482 headers intact; 0 path collisions', free: '5.00 GiB', archive: '50.00 GiB', pct: 62 },
        { t: '[00:00.168]', cls: 'log-info', text: 'Budget step max delta :: +1.00 MiB at LFH 0x091A0020 (headroom OK)', free: '5.00 GiB', archive: '50.00 GiB', pct: 84 },
        { t: '[00:00.205]', cls: 'log-ok', text: 'DRY-RUN COMPLETE :: 0 bytes written, archive untouched | exit 0', free: '5.00 GiB', archive: '50.00 GiB', pct: 100 }
      ]
    },
    rarstore: {
      command: 'zeroextract split.r00 -o D:\\Games\\Title --min-headroom 10M',
      engine: 'RAR4_STORE',
      headroom: '10.0 MiB OK',
      exitCode: 0,
      steps: [
        { t: '[00:00.015]', cls: 'log-info', text: 'Detected RAR4 Store (-m0) volume set: split.rar, split.r00..split.r31', free: '5.00 GiB', archive: '32.00 GiB', pct: 10 },
        { t: '[00:00.064]', cls: 'log-hex', text: 'FSCTL_SET_SPARSE(0x000900C4) verified on target volume (64 KiB align)', free: '5.00 GiB', archive: '32.00 GiB', pct: 25 },
        { t: '[00:00.130]', cls: 'log-hex', text: '16 MiB batch flushed -> SHA-256 readback OK -> dual-slot .cursor saved', free: '13.40 GiB', archive: '23.60 GiB', pct: 48 },
        { t: '[00:00.218]', cls: 'log-hex', text: 'FSCTL_SET_ZERO_DATA(0x000980C8) @ [0x00010000..0x3FF00000] -> unlink .r00-.r15', free: '26.20 GiB', archive: '10.80 GiB', pct: 76 },
        { t: '[00:00.312]', cls: 'log-ok', text: 'All 32 store volumes reclaimed & journaled cleanly | exit 0', free: '37.00 GiB', archive: '0.00 GiB', pct: 100 }
      ]
    },
    recover: {
      command: 'zeroextract damaged_download.zip --recover --min-headroom 10M',
      engine: 'LFH_RECOVER',
      headroom: '10.0 MiB OK',
      exitCode: 0,
      steps: [
        { t: '[00:00.016]', cls: 'log-info', text: 'EOCD signature missing -> --recover scanning Local File Headers', free: '5.00 GiB', archive: '18.40 GiB', pct: 14 },
        { t: '[00:00.078]', cls: 'log-hex', text: 'LFH 0x00000000 PK0304 -> data/level01.bin (Deflate, CRC32 valid)', free: '5.00 GiB', archive: '18.40 GiB', pct: 36 },
        { t: '[00:00.145]', cls: 'log-hex', text: 'Rejected encrypted/bit-3 ambiguous tail @ 0x0489E0200 (safe boundary)', free: '5.00 GiB', archive: '18.40 GiB', pct: 58 },
        { t: '[00:00.220]', cls: 'log-hex', text: 'In-memory CRC32 verified 412 intact entries -> extracting tail-to-head', free: '17.90 GiB', archive: '5.50 GiB', pct: 84 },
        { t: '[00:00.295]', cls: 'log-ok', text: 'RECOVERY COMPLETE :: 412 intact files restored safely | exit 0', free: '23.40 GiB', archive: '0.00 GiB', pct: 100 }
      ]
    },
    exit1: {
      command: 'zeroextract game.zip --min-headroom 10M',
      engine: 'PREFLIGHT_ABORT',
      headroom: '2.4 MiB LOW',
      exitCode: 1,
      steps: [
        { t: '[00:00.011]', cls: 'log-info', text: 'run_preflight() -> inspecting D:\\ archive & filesystem budget', free: '2.40 MiB', archive: '50.00 GiB', pct: 22 },
        { t: '[00:00.049]', cls: 'log-err', text: 'ABORT :: free space (2.40 MiB) < --min-headroom (10.00 MiB) at step #1', free: '2.40 MiB', archive: '50.00 GiB', pct: 45 },
        { t: '[00:00.072]', cls: 'log-info', text: 'No files written. Source archive left 100% intact.', free: '2.40 MiB', archive: '50.00 GiB', pct: 100 },
        { t: '[00:00.080]', cls: 'log-err', text: 'Runtime/preflight failure -> exiting with code 1', free: '2.40 MiB', archive: '50.00 GiB', pct: 100 }
      ]
    },
    exit2: {
      command: 'zeroextract game.zip --min-headroom -500',
      engine: 'ARGPARSE_ERR',
      headroom: 'INVALID ARG',
      exitCode: 2,
      steps: [
        { t: '[00:00.004]', cls: 'log-err', text: 'usage: zeroextract [archive ...] [-o DIR] [--dry-run] [--recover]', free: '5.00 GiB', archive: '50.00 GiB', pct: 35 },
        { t: '[00:00.009]', cls: 'log-err', text: 'zeroextract: error: --min-headroom must be >= 0 bytes (got -500)', free: '5.00 GiB', archive: '50.00 GiB', pct: 100 },
        { t: '[00:00.011]', cls: 'log-err', text: 'Invalid CLI arguments -> exiting with code 2', free: '5.00 GiB', archive: '50.00 GiB', pct: 100 }
      ]
    },
    exit130: {
      command: 'zeroextract game.zip --min-headroom 10M',
      engine: 'SIGINT_SAFE',
      headroom: '10.0 MiB OK',
      exitCode: 130,
      steps: [
        { t: '[00:00.014]', cls: 'log-info', text: 'run_preflight() OK -> extracting tail-to-head', free: '5.00 GiB', archive: '50.00 GiB', pct: 20 },
        { t: '[00:00.095]', cls: 'log-hex', text: 'Committed LFH @ 0x0C10200000 -> SetEndOfFile() OK -> journal flushed', free: '11.20 GiB', archive: '43.80 GiB', pct: 52 },
        { t: '[00:00.150]', cls: 'log-err', text: '^C SIGINT received -> finishing atomic .unpack_part flush & saving journal', free: '11.20 GiB', archive: '43.80 GiB', pct: 68 },
        { t: '[00:00.192]', cls: 'log-hex', text: 'Resume state saved (.game.zip.zeroextract-journal.json). Re-run to resume.', free: '11.20 GiB', archive: '43.80 GiB', pct: 100 },
        { t: '[00:00.201]', cls: 'log-err', text: 'Interrupted by user (Ctrl+C) -> exiting with code 130', free: '11.20 GiB', archive: '43.80 GiB', pct: 100 }
      ]
    }
  };

  function initCliSimulator() {
    var cmdEcho = document.getElementById('cli-command-echo');
    var logOut = document.getElementById('cli-log-output');
    var freeEl = document.getElementById('tele-free');
    var archiveEl = document.getElementById('tele-archive');
    var headroomEl = document.getElementById('tele-headroom');
    var engineEl = document.getElementById('tele-engine');
    var exitBadge = document.getElementById('cli-exit-badge');
    var progressFill = document.getElementById('cli-progress-fill');
    var replayBtn = document.getElementById('cli-replay-btn');
    var presetBtns = document.querySelectorAll('.preset-btn, .fault-btn');

    if (!cmdEcho || !logOut) return;

    var activeKey = 'zip';
    var timers = [];

    function clearTimers() {
      timers.forEach(function (id) { clearTimeout(id); });
      timers = [];
    }

    function appendLogLine(step) {
      var div = document.createElement('div');
      div.className = 'log-line';

      var tSpan = document.createElement('span');
      tSpan.className = 'log-time';
      tSpan.textContent = step.t + ' ';

      var msgSpan = document.createElement('span');
      msgSpan.className = step.cls;
      msgSpan.textContent = step.text;

      div.appendChild(tSpan);
      div.appendChild(msgSpan);
      logOut.appendChild(div);
      logOut.parentElement.scrollTop = logOut.parentElement.scrollHeight;
    }

    function runScenario(key) {
      var scenario = CLI_SCENARIOS[key];
      if (!scenario) return;
      activeKey = key;
      clearTimers();

      presetBtns.forEach(function (btn) {
        btn.classList.toggle('is-active', btn.getAttribute('data-preset') === key);
      });

      cmdEcho.textContent = scenario.command;
      engineEl.textContent = scenario.engine;
      headroomEl.textContent = scenario.headroom;
      exitBadge.className = 'exit-badge';
      exitBadge.textContent = 'RUNNING';
      progressFill.style.width = '0%';
      logOut.innerHTML = '';

      if (prefersReducedMotion) {
        scenario.steps.forEach(function (step) {
          appendLogLine(step);
          freeEl.textContent = step.free;
          archiveEl.textContent = step.archive;
          progressFill.style.width = step.pct + '%';
        });
        exitBadge.className = 'exit-badge exit-' + scenario.exitCode;
        exitBadge.textContent = 'EXIT ' + scenario.exitCode;
        return;
      }

      scenario.steps.forEach(function (step, idx) {
        var id = setTimeout(function () {
          appendLogLine(step);
          freeEl.textContent = step.free;
          archiveEl.textContent = step.archive;
          progressFill.style.width = step.pct + '%';

          if (idx === scenario.steps.length - 1) {
            exitBadge.className = 'exit-badge exit-' + scenario.exitCode;
            exitBadge.textContent = 'EXIT ' + scenario.exitCode;
          }
        }, idx * 210);
        timers.push(id);
      });
    }

    presetBtns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        runScenario(btn.getAttribute('data-preset'));
      });
    });

    if (replayBtn) {
      replayBtn.addEventListener('click', function () {
        runScenario(activeKey);
      });
    }

    runScenario('zip');
  }

  /* =========================================================
     3. CRT MONITOR VIDEO + POP-OUT CINEMA DIALOG
     ========================================================= */
  function formatTime(sec) {
    if (!isFinite(sec) || sec < 0) sec = 0;
    var mins = Math.floor(sec / 60);
    var rem = sec - mins * 60;
    var mm = mins < 10 ? '0' + mins : String(mins);
    var ss = rem < 10 ? '0' + rem.toFixed(1) : rem.toFixed(1);
    return mm + ':' + ss;
  }

  function initCrtMonitor() {
    var video = document.getElementById('crt-video');
    var playBtn = document.getElementById('crt-play-btn');
    var restartBtn = document.getElementById('crt-restart-btn');
    var timecodeEl = document.getElementById('crt-timecode');
    var chapterBtns = document.querySelectorAll('.chapter-btn');

    var cinemaDialog = document.getElementById('cinema-dialog');
    var openCinemaBtn = document.getElementById('open-cinema-btn');
    var cinemaVideo = document.getElementById('cinema-video');
    var cinemaSeekBtns = document.querySelectorAll('.cinema-seek-btn');

    if (!video) return;

    function updateTimecode() {
      var dur = isFinite(video.duration) && video.duration > 0 ? video.duration : 13.2;
      if (timecodeEl) {
        timecodeEl.textContent = formatTime(video.currentTime) + ' / ' + formatTime(dur);
      }

      var cur = video.currentTime;
      var activeIdx = 0;
      if (cur >= 9.6) activeIdx = 3;
      else if (cur >= 6.0) activeIdx = 2;
      else if (cur >= 2.8) activeIdx = 1;

      chapterBtns.forEach(function (btn, idx) {
        btn.classList.toggle('is-active', idx === activeIdx);
      });
    }

    function updatePlayLabel() {
      if (!playBtn) return;
      playBtn.textContent = video.paused ? 'Play Monitor' : 'Pause Monitor';
    }

    if (playBtn) {
      playBtn.addEventListener('click', function () {
        if (video.paused) {
          var p = video.play();
          if (p && typeof p.catch === 'function') p.catch(function () {});
        } else {
          video.pause();
        }
        updatePlayLabel();
      });
    }

    if (restartBtn) {
      restartBtn.addEventListener('click', function () {
        video.currentTime = 0;
        var p = video.play();
        if (p && typeof p.catch === 'function') p.catch(function () {});
        updatePlayLabel();
        updateTimecode();
      });
    }

    chapterBtns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        var seek = parseFloat(btn.getAttribute('data-seek') || '0');
        video.currentTime = seek;
        var p = video.play();
        if (p && typeof p.catch === 'function') p.catch(function () {});
        updatePlayLabel();
        updateTimecode();
      });
    });

    video.addEventListener('timeupdate', updateTimecode);
    video.addEventListener('loadedmetadata', updateTimecode);
    video.addEventListener('play', updatePlayLabel);
    video.addEventListener('pause', updatePlayLabel);

    if (openCinemaBtn && cinemaDialog && cinemaVideo) {
      openCinemaBtn.addEventListener('click', function () {
        var t = video.currentTime || 0;
        video.pause();
        cinemaVideo.currentTime = t;
        if (typeof cinemaDialog.showModal === 'function') {
          cinemaDialog.showModal();
        } else {
          cinemaDialog.setAttribute('open', 'open');
        }
        var p = cinemaVideo.play();
        if (p && typeof p.catch === 'function') p.catch(function () {});
      });

      cinemaDialog.addEventListener('close', function () {
        cinemaVideo.pause();
        video.currentTime = cinemaVideo.currentTime || 0;
        updateTimecode();
        updatePlayLabel();
      });

      cinemaSeekBtns.forEach(function (btn) {
        btn.addEventListener('click', function () {
          var seek = parseFloat(btn.getAttribute('data-seek') || '0');
          cinemaVideo.currentTime = seek;
          var p = cinemaVideo.play();
          if (p && typeof p.catch === 'function') p.catch(function () {});
        });
      });
    }
  }

  /* =========================================================
     4. THREE.JS R128 3D AMBER VOXEL CLUSTER BANK + FALLBACK
     ========================================================= */
  function initVoxelClusterBank() {
    var stage = document.getElementById('voxel-stage');
    var slider = document.getElementById('voxel-progress');
    var pctLabel = document.getElementById('voxel-pct-label');
    var autoBtn = document.getElementById('voxel-auto-btn');
    var modeBtns = document.querySelectorAll('.voxel-mode-btn');
    var amberCountEl = document.getElementById('voxel-amber-count');
    var emeraldCountEl = document.getElementById('voxel-emerald-count');
    var freedGbEl = document.getElementById('voxel-freed-gb');
    var syscallNoteEl = document.getElementById('voxel-syscall-note');
    var rendererLabelEl = document.getElementById('voxel-renderer-label');

    if (!stage || !slider) return;

    var totalVoxels = 128; // 8 x 4 x 4
    var progress = parseInt(slider.value, 10) / 100;
    var autoCycle = !prefersReducedMotion;
    var mode = 'reverse'; // 'reverse' | 'sparse'

    function updateAutoBtn() {
      if (!autoBtn) return;
      autoBtn.textContent = autoCycle ? 'Auto-Cycle: On' : 'Auto-Cycle: Off';
    }
    updateAutoBtn();

    function updateTelemetry() {
      var pct = Math.round(progress * 100);
      var extracted = Math.round(progress * totalVoxels);
      var remaining = totalVoxels - extracted;
      var freedGiB = (progress * 50.0).toFixed(2);

      if (pctLabel) pctLabel.textContent = pct + '%';
      if (amberCountEl) amberCountEl.textContent = remaining + ' / ' + totalVoxels;
      if (emeraldCountEl) emeraldCountEl.textContent = extracted + ' / ' + totalVoxels;
      if (freedGbEl) freedGbEl.textContent = freedGiB + ' GiB';
      if (syscallNoteEl) {
        syscallNoteEl.textContent = mode === 'reverse'
          ? 'Active Call: Win32 SetEndOfFile / POSIX ftruncate'
          : 'Active Call: Win32 FSCTL_SET_ZERO_DATA / Linux fallocate';
      }
    }

    modeBtns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        mode = btn.getAttribute('data-vmode') || 'reverse';
        modeBtns.forEach(function (b) { b.classList.toggle('is-active', b === btn); });
        updateTelemetry();
      });
    });

    slider.addEventListener('input', function () {
      autoCycle = false;
      updateAutoBtn();
      progress = parseInt(slider.value, 10) / 100;
      updateTelemetry();
    });

    if (autoBtn) {
      autoBtn.addEventListener('click', function () {
        autoCycle = !autoCycle;
        updateAutoBtn();
      });
    }

    updateTelemetry();

    // Try Three.js WebGL first, cleanly fall back to 2D Canvas if unavailable
    try {
      if (typeof window.THREE === 'undefined') {
        throw new Error('Three.js not available');
      }

      var THREE = window.THREE;
      var width = stage.clientWidth || 560;
      var height = stage.clientHeight || 360;

      var renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      renderer.setSize(width, height);
      stage.appendChild(renderer.domElement);

      var scene = new THREE.Scene();
      var camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 100);
      camera.position.set(7.4, 5.1, 8.6);
      camera.lookAt(0, 0, 0);

      var ambient = new THREE.AmbientLight(0xffffff, 0.55);
      scene.add(ambient);

      var keyLight = new THREE.DirectionalLight(0xf59e0b, 1.15);
      keyLight.position.set(6, 10, 8);
      scene.add(keyLight);

      var fillLight = new THREE.DirectionalLight(0x22c55e, 0.9);
      fillLight.position.set(-7, -4, 6);
      scene.add(fillLight);

      var rootGroup = new THREE.Group();
      scene.add(rootGroup);

      // Two clustered banks: left/back = Amber Archive Voxels, right/front = Emerald Locked Voxels
      var archiveGroup = new THREE.Group();
      archiveGroup.position.set(-2.0, 0, 0);
      rootGroup.add(archiveGroup);

      var extractedGroup = new THREE.Group();
      extractedGroup.position.set(2.0, 0, 0);
      rootGroup.add(extractedGroup);

      var boxGeo = new THREE.BoxGeometry(0.46, 0.46, 0.46);
      var archiveVoxels = [];
      var extractedVoxels = [];

      var cols = 4;
      var rows = 4;
      var layers = 8;
      var idx = 0;

      for (var z = 0; z < layers; z++) {
        for (var y = 0; y < rows; y++) {
          for (var x = 0; x < cols; x++) {
            var px = (x - (cols - 1) / 2) * 0.58;
            var py = (y - (rows - 1) / 2) * 0.58;
            var pz = (z - (layers - 1) / 2) * 0.58;

            var aMat = new THREE.MeshStandardMaterial({
              color: 0xf59e0b,
              emissive: 0x78350f,
              emissiveIntensity: 0.45,
              roughness: 0.35,
              metalness: 0.25,
              transparent: true,
              opacity: 0.95
            });
            var aMesh = new THREE.Mesh(boxGeo, aMat);
            aMesh.position.set(px, py, pz);
            archiveGroup.add(aMesh);

            var eMat = new THREE.MeshStandardMaterial({
              color: 0x22c55e,
              emissive: 0x14532d,
              emissiveIntensity: 0.42,
              roughness: 0.3,
              metalness: 0.3,
              transparent: true,
              opacity: 0.95
            });
            var eMesh = new THREE.Mesh(boxGeo, eMat);
            eMesh.position.set(px, py, pz);
            extractedGroup.add(eMesh);

            // Deterministic sparse index for RAR4 -m0 mode
            var sparseOrder = ((idx * 37) + (z * 11)) % totalVoxels;
            archiveVoxels.push({ mesh: aMesh, mat: aMat, order: idx, sparseOrder: sparseOrder });
            extractedVoxels.push({ mesh: eMesh, mat: eMat, order: idx, sparseOrder: sparseOrder });
            idx++;
          }
        }
      }

      // Wireframe rack bounds
      var rackGeo = new THREE.BoxGeometry(2.65, 2.65, 5.0);
      var rackEdges = new THREE.EdgesGeometry(rackGeo);
      var rackLineMat = new THREE.LineBasicMaterial({ color: 0x9ca3af, transparent: true, opacity: 0.35 });
      var rackA = new THREE.LineSegments(rackEdges, rackLineMat);
      var rackE = new THREE.LineSegments(rackEdges, rackLineMat);
      archiveGroup.add(rackA);
      extractedGroup.add(rackE);

      var rotY = -0.38;
      var rotX = 0.22;
      var isDragging = false;
      var lastX = 0;
      var lastY = 0;

      stage.addEventListener('pointerdown', function (e) {
        isDragging = true;
        lastX = e.clientX;
        lastY = e.clientY;
        if (stage.setPointerCapture) {
          try { stage.setPointerCapture(e.pointerId); } catch (err) {}
        }
      });

      stage.addEventListener('pointermove', function (e) {
        if (!isDragging) return;
        var dx = e.clientX - lastX;
        var dy = e.clientY - lastY;
        lastX = e.clientX;
        lastY = e.clientY;
        rotY += dx * 0.008;
        rotX = Math.max(-0.75, Math.min(0.85, rotX + dy * 0.006));
      });

      window.addEventListener('pointerup', function () {
        isDragging = false;
      });

      function handleResize() {
        var w = stage.clientWidth || 560;
        var h = stage.clientHeight || 360;
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
        renderer.setSize(w, h);
      }

      if ('ResizeObserver' in window) {
        var ro = new ResizeObserver(handleResize);
        ro.observe(stage);
      } else {
        window.addEventListener('resize', handleResize);
      }

      var lastFrameTime = performance.now();

      function animate(now) {
        requestAnimationFrame(animate);
        var dt = Math.min(0.05, (now - lastFrameTime) / 1000);
        lastFrameTime = now;

        if (autoCycle) {
          progress += dt * 0.14;
          if (progress > 1) progress = 0;
          slider.value = String(Math.round(progress * 100));
          updateTelemetry();
        }

        if (!isDragging && !prefersReducedMotion) {
          rotY += dt * 0.22;
        }

        rootGroup.rotation.y = rotY;
        rootGroup.rotation.x = rotX;

        var activeCut = progress * totalVoxels;

        for (var i = 0; i < totalVoxels; i++) {
          var av = archiveVoxels[i];
          var ev = extractedVoxels[i];

          // Tail-to-head index for ZIP reverse vs pseudo-interleaved for sparse RAR4
          var aMetric = mode === 'reverse' ? (totalVoxels - 1 - av.order) : av.sparseOrder;
          var eMetric = mode === 'reverse' ? ev.order : ev.sparseOrder;

          var freedRatio = Math.max(0, Math.min(1, activeCut - aMetric));
          var aScale = Math.max(0.04, 1 - freedRatio * 0.96);
          av.mesh.scale.setScalar(aScale);
          av.mat.opacity = Math.max(0.05, 0.96 - freedRatio * 0.91);
          av.mesh.visible = freedRatio < 0.98;

          var lockRatio = Math.max(0, Math.min(1, activeCut - eMetric));
          var eScale = lockRatio > 0.02 ? (0.4 + 0.6 * lockRatio) : 0.001;
          ev.mesh.scale.setScalar(eScale);
          ev.mat.opacity = 0.2 + lockRatio * 0.78;
          ev.mesh.visible = lockRatio > 0.02;
        }

        renderer.render(scene, camera);
      }

      requestAnimationFrame(animate);
    } catch (err) {
      if (rendererLabelEl) rendererLabelEl.textContent = '2D FALLBACK // CLUSTER MATRIX';
      initCanvas2DFallback(stage, slider, function () { return progress; }, function () { return mode; }, function (nextP) {
        progress = nextP;
        slider.value = String(Math.round(progress * 100));
        updateTelemetry();
      }, function () { return autoCycle; });
    }
  }

  function initCanvas2DFallback(stage, slider, getProgress, getMode, setProgress, getAutoCycle) {
    var canvas = document.createElement('canvas');
    stage.appendChild(canvas);
    var ctx = canvas.getContext('2d');
    if (!ctx) return;

    function draw() {
      var w = stage.clientWidth || 560;
      var h = stage.clientHeight || 360;
      canvas.width = w;
      canvas.height = h;

      ctx.clearRect(0, 0, w, h);
      var p = getProgress();
      var cut = Math.round(p * 128);
      var mode = getMode();

      var cols = 16;
      var rows = 8;
      var padX = 24;
      var padY = 34;
      var cellW = Math.floor((w - padX * 2) / cols);
      var cellH = Math.floor((h - padY * 2) / rows);
      var size = Math.max(8, Math.min(cellW, cellH) - 6);

      for (var i = 0; i < 128; i++) {
        var r = Math.floor(i / cols);
        var c = i % cols;
        var x = padX + c * cellW + (cellW - size) / 2;
        var y = padY + r * cellH + (cellH - size) / 2;

        var metric = mode === 'reverse' ? (127 - i) : ((i * 37) % 128);
        var isExtracted = i < cut;
        var isFreed = metric < cut;

        if (isExtracted) {
          ctx.fillStyle = '#22C55E';
          ctx.fillRect(x, y, size, size);
        } else if (!isFreed) {
          ctx.fillStyle = '#F59E0B';
          ctx.fillRect(x, y, size, size);
        } else {
          ctx.strokeStyle = 'rgba(156, 163, 175, 0.3)';
          ctx.strokeRect(x, y, size, size);
        }
      }

      if (getAutoCycle()) {
        var next = p + 0.004;
        if (next > 1) next = 0;
        setProgress(next);
      }
      requestAnimationFrame(draw);
    }

    requestAnimationFrame(draw);
  }

  /* =========================================================
     5. WINDOWS CONTEXT MENU EMULATOR (EXACT 5 ENTRIES)
     ========================================================= */
  var CTX_DETAILS = {
    open: {
      cli: 'zeroextract --gui "D:\\Games\\CyberWorld_Build_032.zip"',
      ipc: 'Coalesced via current-user SID pipe (FILE_FLAG_FIRST_PIPE_INSTANCE, mutual HMAC).',
      desc: 'Opens the desktop GUI preloaded with the selected archive so you can inspect members or run a check.'
    },
    'extract-dialog': {
      cli: 'zeroextract --gui --extract-dialog "D:\\Games\\CyberWorld_Build_032.zip"',
      ipc: 'Single-instance Explorer helper forwards file paths over named pipe; opens destination picker immediately.',
      desc: 'Launches the Choose Where to Extract dialog right away for custom target drives or passwords.'
    },
    'extract-folder': {
      cli: 'zeroextract "D:\\Games\\CyberWorld_Build_032.zip" -o "D:\\Games\\CyberWorld_Build_032"',
      ipc: 'Dispatches direct in-place extraction into a matching subfolder via zeroextract-explorer.exe.',
      desc: 'Runs preflight checks, unpacks into ./CyberWorld_Build_032/, and frees finished archive blocks as it goes.'
    },
    'extract-here': {
      cli: 'zeroextract "D:\\Games\\CyberWorld_Build_032.zip" --extract-here',
      ipc: 'Invokes zeroextract with --extract-here flag after verifying Zip-Slip and output path safety.',
      desc: 'Unpacks directly into the archive parent directory without creating an extra subfolder or 2x disk spike.'
    },
    'dry-run': {
      cli: 'zeroextract "D:\\Games\\CyberWorld_Build_032.zip" --dry-run',
      ipc: 'Executes unified run_preflight() simulation in read-only mode (0 bytes mutated).',
      desc: 'Verifies archive headers, CRC32 checksums, and per-filesystem 10 MiB headroom without touching disk.'
    }
  };

  function initContextMenuEmulator() {
    var items = document.querySelectorAll('.ctx-item');
    var cliEl = document.getElementById('ctx-cli');
    var ipcEl = document.getElementById('ctx-ipc');
    var descEl = document.getElementById('ctx-desc');

    if (!items.length) return;

    items.forEach(function (btn) {
      btn.addEventListener('click', function () {
        var key = btn.getAttribute('data-ctx');
        var data = CTX_DETAILS[key];
        if (!data) return;

        items.forEach(function (x) { x.classList.toggle('is-active', x === btn); });
        if (cliEl) cliEl.textContent = data.cli;
        if (ipcEl) ipcEl.textContent = data.ipc;
        if (descEl) descEl.textContent = data.desc;
      });
    });
  }

  /* =========================================================
     6. FORMAT FILTER
     ========================================================= */
  function initFormatFilter() {
    var btns = document.querySelectorAll('.filter-btn');
    var rows = document.querySelectorAll('.format-row');
    if (!btns.length || !rows.length) return;

    btns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        var filter = btn.getAttribute('data-fmt-filter');
        btns.forEach(function (b) { b.classList.toggle('is-active', b === btn); });
        rows.forEach(function (row) {
          var kind = row.getAttribute('data-fmt-kind');
          var show = filter === 'all' || kind === filter;
          row.classList.toggle('is-hidden', !show);
        });
      });
    });
  }

  /* =========================================================
     7. SYSTEM CALLS & EXIT CODES MANUAL DIALOG + DIALOG CONTROLS
     ========================================================= */
  var MANUAL_TOPICS = {
    setendoffile: {
      title: 'Win32 // SetFilePointerEx + SetEndOfFile',
      summary: 'Used by ReverseTruncator (zeroextract/fs/truncator.py) on Windows NTFS/exFAT/FAT32 to shrink single .zip and .zip64 archives from tail to head after each durably committed member.',
      code:
        'BOOL ok = SetFilePointerEx(handle, new_eof_offset, NULL, FILE_BEGIN);\n' +
        'if (ok) ok = SetEndOfFile(handle);\n' +
        '// Trailing physical clusters are returned to Windows immediately.\n' +
        '// Raises TruncateError (with win_error) if handle lacks write access.',
      notes: 'Requires no sparse filesystem support and works on virtually every local Windows volume.'
    },
    fsctl: {
      title: 'Win32 // FSCTL_SET_ZERO_DATA (0x000980C8)',
      summary: 'Used by SparsePuncher (zeroextract/fs/sparse.py) for uncompressed split RAR4 (-m0) volumes where interior bytes finish before EOF is reached.',
      code:
        'FSCTL_SET_SPARSE            = 0x000900C4  // Mark file sparse on NTFS\n' +
        'FSCTL_SET_ZERO_DATA         = 0x000980C8  // Punch 64 KiB aligned zero holes\n' +
        'FSCTL_QUERY_ALLOCATED_RANGES = 0x000940CF // Verify physical deallocation',
      notes: 'SparsePuncher tests a disposable probe file on the target volume before budgeting sparse space savings.'
    },
    ftruncate: {
      title: 'POSIX // ftruncate() / f.truncate()',
      summary: 'Cross-platform POSIX tail truncation used on Linux and macOS for single .zip and .zip64 reverse extraction.',
      code:
        'os.fsync(extracted_fd)                   # Flush .unpack_part first\n' +
        'durable_replace(part_path, final_path)   # Atomic rename / MoveFileExW\n' +
        'archive_file.truncate(member_header_off) # POSIX ftruncate() at EOF',
      notes: 'Archive tail is only truncated after CRC32 verification and durable promotion of the extracted file.'
    },
    fallocate: {
      title: 'Linux fallocate() & macOS F_PUNCHHOLE',
      summary: 'Interior hole-punching syscalls used on Linux (ext4/XFS/Btrfs) and macOS (APFS) for RAR4 Store (-m0) volumes.',
      code:
        '# Linux (zeroextract/fs/sparse.py)\n' +
        'FALLOC_FL_KEEP_SIZE  = 0x01\n' +
        'FALLOC_FL_PUNCH_HOLE = 0x02\n' +
        'fallocate(fd, FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE, offset, length)\n\n' +
        '# macOS APFS (zeroextract/fs/_macos.py)\n' +
        'fcntl(fd, F_PUNCHHOLE, fpunchhole_t{fp_offset, fp_length})',
      notes: 'All ranges are 64 KiB aligned and verified with SEEK_DATA / SEEK_HOLE support on the target mount.'
    },
    exitcodes: {
      title: 'CLI Exit Codes & Recovery Contract',
      isTable: true
    }
  };

  function renderManualTopic(topicKey) {
    var body = document.getElementById('manual-body');
    if (!body) return;
    var topic = MANUAL_TOPICS[topicKey];
    if (!topic) return;

    body.innerHTML = '';
    var h3 = document.createElement('h3');
    h3.textContent = topic.title;
    body.appendChild(h3);

    if (topic.isTable) {
      var p = document.createElement('p');
      p.textContent = 'Every ZeroExtract CLI invocation returns deterministic exit codes for scripts, CI pipelines, and recovery workflows:';
      body.appendChild(p);

      var table = document.createElement('table');
      table.className = 'manual-table';
      table.innerHTML =
        '<thead><tr><th>Code</th><th>Meaning</th><th>Disk &amp; Archive State</th></tr></thead>' +
        '<tbody>' +
        '<tr><td class="phosphor-emerald">0</td><td>Success</td><td>All files verified, extracted, and reclaimed per format policy.</td></tr>' +
        '<tr><td class="phosphor-amber">1</td><td>Runtime / Preflight Failure</td><td>Aborted before mutation on low headroom, bad CRC, or Zip-Slip.</td></tr>' +
        '<tr><td class="phosphor-amber">2</td><td>Invalid Arguments</td><td>argparse validation error (unknown flag or invalid numeric bound).</td></tr>' +
        '<tr><td class="phosphor-amber">130</td><td>Interrupted (Ctrl+C / SIGINT)</td><td>Current .unpack_part flushed; authenticated journal saved for resume.</td></tr>' +
        '</tbody>';
      body.appendChild(table);
      return;
    }

    var pSummary = document.createElement('p');
    pSummary.textContent = topic.summary;
    body.appendChild(pSummary);

    var pre = document.createElement('pre');
    var code = document.createElement('code');
    code.textContent = topic.code;
    pre.appendChild(code);
    body.appendChild(pre);

    var pNotes = document.createElement('p');
    pNotes.textContent = topic.notes;
    body.appendChild(pNotes);
  }

  function initDialogs() {
    var openBtns = document.querySelectorAll('[data-open-dialog]');
    var closeBtns = document.querySelectorAll('[data-close-dialog]');
    var manualTabs = document.querySelectorAll('[data-manual-tab]');

    openBtns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        var id = btn.getAttribute('data-open-dialog');
        var dlg = document.getElementById(id);
        if (!dlg) return;
        if (typeof dlg.showModal === 'function') {
          dlg.showModal();
        } else {
          dlg.setAttribute('open', 'open');
        }
      });
    });

    closeBtns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        var id = btn.getAttribute('data-close-dialog');
        var dlg = document.getElementById(id);
        if (!dlg) return;
        if (typeof dlg.close === 'function') {
          dlg.close();
        } else {
          dlg.removeAttribute('open');
        }
      });
    });

    // Backdrop click fallback for browsers that do not yet support closedby="any"
    document.querySelectorAll('dialog.crt-dialog').forEach(function (dlg) {
      dlg.addEventListener('click', function (e) {
        if (e.target === dlg && typeof dlg.close === 'function') {
          dlg.close();
        }
      });
    });

    manualTabs.forEach(function (tab) {
      tab.addEventListener('click', function () {
        var key = tab.getAttribute('data-manual-tab');
        manualTabs.forEach(function (t) {
          var active = t === tab;
          t.classList.toggle('is-active', active);
          t.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        renderManualTopic(key);
      });
    });

    renderManualTopic('setendoffile');
  }

  /* =========================================================
     8. SHA-256 CLIPBOARD COPY
     ========================================================= */
  function initCopyHash() {
    var btn = document.getElementById('copy-hash-btn');
    var hashEl = document.getElementById('sha256-value');
    if (!btn || !hashEl) return;

    btn.addEventListener('click', function () {
      var text = hashEl.textContent.trim();
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () {
          btn.textContent = 'Copied';
          setTimeout(function () { btn.textContent = 'Copy SHA-256'; }, 1800);
        }).catch(function () {});
      } else {
        btn.textContent = 'Select & Copy';
        setTimeout(function () { btn.textContent = 'Copy SHA-256'; }, 1800);
      }
    });
  }

  /* =========================================================
     BOOT
     ========================================================= */
  document.addEventListener('DOMContentLoaded', function () {
    initScrollReveals();
    initCliSimulator();
    initCrtMonitor();
    initVoxelClusterBank();
    initContextMenuEmulator();
    initFormatFilter();
    initDialogs();
    initCopyHash();
  });
})();

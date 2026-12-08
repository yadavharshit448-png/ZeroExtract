/* ZeroExtract V11 — Autoplay Muted Video w/ Unmute, Live Flat-Space Animation, Interactive 3D Vault & Cinetic Plushy */
(function () {
  'use strict';

  var reducedMotionQuery = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)');
  var prefersReducedMotion = !!(reducedMotionQuery && reducedMotionQuery.matches);

  /* 1. Mobile Menu Drawer */
  var menuBtn = document.getElementById('mobile-menu-btn');
  var drawer = document.getElementById('mobile-drawer');
  if (menuBtn && drawer) {
    menuBtn.addEventListener('click', function () {
      var open = menuBtn.getAttribute('aria-expanded') === 'true';
      menuBtn.setAttribute('aria-expanded', String(!open));
      drawer.hidden = open;
    });
    drawer.querySelectorAll('a').forEach(function (a) {
      a.addEventListener('click', function () {
        drawer.hidden = true;
        menuBtn.setAttribute('aria-expanded', 'false');
      });
    });
  }

  /* 2. Progressive Scroll Reveal Fallback */
  if (!CSS.supports || !CSS.supports('(animation-timeline: view()) and (animation-range: entry)')) {
    var revealEls = document.querySelectorAll('.scroll-reveal');
    if ('IntersectionObserver' in window && !prefersReducedMotion) {
      var ioReveal = new IntersectionObserver(function (entries) {
        entries.forEach(function (e) {
          if (e.isIntersecting) {
            e.target.classList.add('is-visible');
            ioReveal.unobserve(e.target);
          }
        });
      }, { threshold: 0.12 });
      revealEls.forEach(function (el) { ioReveal.observe(el); });
    } else {
      revealEls.forEach(function (el) { el.classList.add('is-visible'); });
    }
  }

  /* 3. Subtle 3D Card Perspective Tilt */
  if (!prefersReducedMotion) {
    document.querySelectorAll('.tilt-card').forEach(function (card) {
      card.addEventListener('pointermove', function (e) {
        if (e.pointerType === 'touch') return;
        var r = card.getBoundingClientRect();
        var nx = (e.clientX - r.left) / Math.max(1, r.width) - 0.5;
        var ny = (e.clientY - r.top) / Math.max(1, r.height) - 0.5;
        card.style.setProperty('--ry', (nx * 3.2).toFixed(2) + 'deg');
        card.style.setProperty('--rx', (-ny * 2.8).toFixed(2) + 'deg');
      });
      card.addEventListener('pointerleave', function () {
        card.style.setProperty('--rx', '0deg');
        card.style.setProperty('--ry', '0deg');
      });
    });
  }

  /* 4. Demo Video Autoplay (Muted First) + Unmute SFX + Theater Modal */
  var mainVid = document.getElementById('demo-video');
  var modalVid = document.getElementById('modal-video');
  var fabUnmute = document.getElementById('fab-unmute-btn');
  var fabLabel = document.getElementById('fab-sound-label');
  var fabIcon = document.getElementById('fab-sound-icon');
  var toggleSoundBtn = document.getElementById('toggle-sound-btn');
  var togglePlayBtn = document.getElementById('toggle-play-btn');
  var cinema = document.getElementById('cinema-dialog');
  var openCinema = document.getElementById('open-cinema-btn');
  var closeCinema = document.getElementById('close-cinema-btn');
  var modalSoundBtn = document.getElementById('modal-sound-btn');

  function setSpeakerSvg(isMuted) {
    if (!fabIcon) return;
    if (isMuted) {
      fabIcon.innerHTML = '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><line x1="23" y1="9" x2="17" y2="15"/><line x1="17" y1="9" x2="23" y2="15"/>';
    } else {
      fabIcon.innerHTML = '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/>';
    }
  }

  function syncAudioUI(isMuted) {
    setSpeakerSvg(isMuted);
    if (fabUnmute) {
      fabUnmute.classList.toggle('is-unmuted', !isMuted);
      fabUnmute.setAttribute('aria-label', isMuted ? 'Unmute demo sound effects' : 'Mute demo sound effects');
    }
    if (fabLabel) fabLabel.textContent = isMuted ? 'Muted · Tap for SFX' : 'SFX On · Tap to Mute';
    if (toggleSoundBtn) {
      toggleSoundBtn.textContent = isMuted ? 'Unmute SFX' : 'Mute SFX';
      toggleSoundBtn.classList.toggle('is-unmuted', !isMuted);
    }
    if (modalSoundBtn) {
      modalSoundBtn.textContent = isMuted ? 'Unmute SFX' : 'Mute SFX';
    }
  }

  function setSoundMuted(nextMuted) {
    if (mainVid) mainVid.muted = nextMuted;
    if (modalVid) modalVid.muted = nextMuted;
    syncAudioUI(nextMuted);
  }

  if (mainVid) {
    mainVid.muted = true;
    syncAudioUI(true);

    if (prefersReducedMotion) {
      mainVid.removeAttribute('autoplay');
      mainVid.pause();
      if (togglePlayBtn) togglePlayBtn.textContent = 'Play';
    } else {
      mainVid.play().catch(function () {});
    }

    mainVid.addEventListener('play', function () {
      if (togglePlayBtn) togglePlayBtn.textContent = 'Pause';
    });
    mainVid.addEventListener('pause', function () {
      if (togglePlayBtn) togglePlayBtn.textContent = 'Play';
    });
    mainVid.addEventListener('volumechange', function () {
      syncAudioUI(mainVid.muted || mainVid.volume === 0);
    });
  }

  if (fabUnmute) {
    fabUnmute.addEventListener('click', function () {
      var currentlyMuted = mainVid ? mainVid.muted : true;
      setSoundMuted(!currentlyMuted);
      if (mainVid && mainVid.paused) mainVid.play().catch(function () {});
    });
  }
  if (toggleSoundBtn) {
    toggleSoundBtn.addEventListener('click', function () {
      var currentlyMuted = mainVid ? mainVid.muted : true;
      setSoundMuted(!currentlyMuted);
      if (mainVid && mainVid.paused) mainVid.play().catch(function () {});
    });
  }
  if (togglePlayBtn && mainVid) {
    togglePlayBtn.addEventListener('click', function () {
      if (mainVid.paused) {
        mainVid.play().catch(function () {});
      } else {
        mainVid.pause();
      }
    });
  }
  if (modalSoundBtn && modalVid) {
    modalSoundBtn.addEventListener('click', function () {
      setSoundMuted(!modalVid.muted);
    });
  }

  if (cinema && openCinema && closeCinema && modalVid) {
    openCinema.addEventListener('click', function () {
      var curMuted = mainVid ? mainVid.muted : true;
      modalVid.muted = curMuted;
      syncAudioUI(curMuted);
      if (mainVid) mainVid.pause();
      if (typeof cinema.showModal === 'function') cinema.showModal();
      else cinema.setAttribute('open', '');
      modalVid.currentTime = mainVid ? mainVid.currentTime : 0;
      modalVid.play().catch(function () {});
    });
    function doCloseCinema() {
      modalVid.pause();
      if (typeof cinema.close === 'function') cinema.close();
      else cinema.removeAttribute('open');
      if (mainVid && !prefersReducedMotion) mainVid.play().catch(function () {});
    }
    closeCinema.addEventListener('click', doCloseCinema);
    cinema.addEventListener('click', function (e) { if (e.target === cinema) doCloseCinema(); });
    cinema.addEventListener('close', function () {
      modalVid.pause();
      if (mainVid && !prefersReducedMotion) mainVid.play().catch(function () {});
    });
  }

  if (reducedMotionQuery && reducedMotionQuery.addEventListener) {
    reducedMotionQuery.addEventListener('change', function (ev) {
      prefersReducedMotion = ev.matches;
      if (ev.matches && mainVid) {
        mainVid.removeAttribute('autoplay');
        mainVid.pause();
      }
    });
  }

  /* 5. Continuous Animated "Watch Your Free Space Stay Flat" Simulator */
  var mode = 'zeroextract';
  var archiveSize = 100;
  var freeSpace = 12;
  var fileName = 'Game_Backup_100GB.zip';
  var simPlaying = !prefersReducedMotion;
  var simProgress = prefersReducedMotion ? 0.54 : 0.0; // 0 .. 1.24 (0..1 active unpack, 1..1.24 hold)
  var simLastTs = 0;

  var modeBtns = document.querySelectorAll('[data-sim-mode]');
  var presetBtns = document.querySelectorAll('.preset-chip');
  var statusEl = document.getElementById('sim-status');
  var fileLabel = document.getElementById('sim-file-label');
  var partLabel = document.getElementById('sim-partition-label');
  var segExtracted = document.getElementById('seg-extracted');
  var segArchive = document.getElementById('seg-archive');
  var barErr = document.getElementById('bar-error');
  var valExtracted = document.getElementById('val-extracted');
  var valArchive = document.getElementById('val-archive');
  var valFree = document.getElementById('val-free');
  var simPlayBtn = document.getElementById('sim-play-toggle');
  var simReplayBtn = document.getElementById('sim-replay-btn');
  var flatLine = document.getElementById('flat-line');
  var flatArea = document.getElementById('flat-area');
  var flatDot = document.getElementById('flat-dot');
  var flatReadout = document.getElementById('flat-chart-readout');

  function updateSimVisuals() {
    var totalDrive = archiveSize + freeSpace;
    var p = Math.min(1, Math.max(0, simProgress));
    var pctText = Math.round(p * 100) + '%';
    if (fileLabel) fileLabel.textContent = fileName;
    if (partLabel) partLabel.innerHTML = totalDrive + ' GB SSD Partition · <strong id="sim-pct-label">' + pctText + '</strong>';

    if (mode === 'zeroextract') {
      barErr.hidden = true;
      var extGB = archiveSize * p;
      var archGB = archiveSize * (1 - p);
      var extPct = (extGB / totalDrive) * 100;
      var archPct = (archGB / totalDrive) * 100;
      segExtracted.style.width = extPct.toFixed(2) + '%';
      segArchive.style.width = archPct.toFixed(2) + '%';
      valExtracted.textContent = Math.round(extGB) + ' GB';
      valArchive.textContent = Math.round(archGB) + ' GB';
      valFree.textContent = freeSpace + ' GB';
      statusEl.textContent = (p >= 0.995 ? 'Complete · ' : 'Unpacking ' + Math.round(p * 100) + '% · ') + freeSpace + ' GB stays flat';
      statusEl.className = 'status-pill is-safe';

      // Flat-horizon SVG path across x: 0 -> 600 at constant y=24
      var cx = Math.max(4, p * 596);
      if (flatLine && flatArea && flatDot && flatReadout) {
        flatLine.setAttribute('d', 'M0,24 L' + cx.toFixed(1) + ',24');
        flatLine.setAttribute('stroke', '#059669');
        flatArea.setAttribute('d', 'M0,24 L' + cx.toFixed(1) + ',24 L' + cx.toFixed(1) + ',64 L0,64 Z');
        flatArea.setAttribute('fill', 'rgba(5,150,105,0.14)');
        flatDot.setAttribute('cx', cx.toFixed(1));
        flatDot.setAttribute('cy', '24');
        flatDot.setAttribute('fill', '#059669');
        flatReadout.textContent = 'Free space locked flat at ' + freeSpace + '.0 GB';
        flatReadout.classList.remove('is-fail');
      }
    } else {
      // Standard unzipper fills up quickly until extracted == freeSpace (crashRatio = freeSpace / archiveSize)
      var crashRatio = freeSpace / archiveSize;
      var hitWall = p >= crashRatio;
      var curRatio = Math.min(p, crashRatio);
      var curExt = Math.round(archiveSize * curRatio);
      var curFree = Math.max(0, freeSpace - curExt);
      var curFreeNorm = curFree / Math.max(1, freeSpace);

      if (hitWall) {
        barErr.hidden = false;
        barErr.textContent = 'Not enough disk space — Standard extractor needs ' + (archiveSize - freeSpace) + ' GB more';
        valExtracted.textContent = freeSpace + ' GB (Stopped)';
        valArchive.textContent = archiveSize + ' GB';
        valFree.textContent = '0 GB';
        statusEl.textContent = 'Fails at ' + Math.round(crashRatio * 100) + '% · Out of space';
        statusEl.className = 'status-pill is-fail';
      } else {
        barErr.hidden = true;
        segExtracted.style.width = ((curExt / totalDrive) * 100).toFixed(2) + '%';
        segArchive.style.width = ((archiveSize / totalDrive) * 100).toFixed(2) + '%';
        valExtracted.textContent = curExt + ' GB';
        valArchive.textContent = archiveSize + ' GB';
        valFree.textContent = Math.round(curFree) + ' GB';
        statusEl.textContent = 'Standard eating free space · ' + Math.round(curFree) + ' GB left';
        statusEl.className = 'status-pill is-fail';
      }

      if (flatLine && flatArea && flatDot && flatReadout) {
        var wallX = Math.max(12, crashRatio * 596);
        var curX = Math.min(wallX, Math.max(4, p * 596));
        var curY = 24 + (1 - curFreeNorm) * 34; // Plummets from 24 down to 58
        flatLine.setAttribute('d', 'M0,24 L' + curX.toFixed(1) + ',' + curY.toFixed(1));
        flatLine.setAttribute('stroke', '#DC2626');
        flatArea.setAttribute('d', 'M0,24 L' + curX.toFixed(1) + ',' + curY.toFixed(1) + ' L' + curX.toFixed(1) + ',64 L0,64 Z');
        flatArea.setAttribute('fill', 'rgba(220,38,38,0.12)');
        flatDot.setAttribute('cx', curX.toFixed(1));
        flatDot.setAttribute('cy', curY.toFixed(1));
        flatDot.setAttribute('fill', '#DC2626');
        flatReadout.textContent = hitWall ? 'Free space hit 0.0 GB · Stopped' : 'Dropping fast: ' + curFree.toFixed(1) + ' GB left';
        flatReadout.classList.add('is-fail');
      }
    }
  }

  function stepSimulator(ts) {
    if (!simLastTs) simLastTs = ts;
    var dt = Math.min(0.05, (ts - simLastTs) / 1000);
    simLastTs = ts;

    if (simPlaying && !prefersReducedMotion) {
      var crashRatio = freeSpace / archiveSize;
      var maxPhase = (mode === 'zeroextract') ? 1.25 : (crashRatio + 0.36);
      simProgress += dt * 0.19;
      if (simProgress > maxPhase) simProgress = 0;
      updateSimVisuals();
    }
    requestAnimationFrame(stepSimulator);
  }
  updateSimVisuals();
  requestAnimationFrame(stepSimulator);

  if (simPlayBtn) {
    simPlayBtn.textContent = simPlaying ? 'Pause' : 'Play';
    simPlayBtn.addEventListener('click', function () {
      simPlaying = !simPlaying;
      simPlayBtn.textContent = simPlaying ? 'Pause' : 'Play';
    });
  }
  if (simReplayBtn) {
    simReplayBtn.addEventListener('click', function () {
      simProgress = 0;
      simPlaying = true;
      if (simPlayBtn) simPlayBtn.textContent = 'Pause';
      updateSimVisuals();
    });
  }

  modeBtns.forEach(function (b) {
    b.addEventListener('click', function () {
      mode = b.getAttribute('data-sim-mode');
      modeBtns.forEach(function (x) {
        var on = x === b;
        x.classList.toggle('is-active', on);
        x.setAttribute('aria-pressed', String(on));
      });
      simProgress = prefersReducedMotion ? 0.54 : 0.0;
      updateSimVisuals();
    });
  });

  presetBtns.forEach(function (b) {
    b.addEventListener('click', function () {
      archiveSize = Number(b.getAttribute('data-archive'));
      freeSpace = Number(b.getAttribute('data-free'));
      fileName = b.getAttribute('data-name');
      presetBtns.forEach(function (x) { x.classList.toggle('is-active', x === b); });
      simProgress = prefersReducedMotion ? 0.54 : 0.0;
      updateSimVisuals();
    });
  });

  /* 6. Interactive 3D Space-Unpack Vault (Three.js r128 + Clean 2D Canvas 3D Fallback) */
  (function init3DSpaceVault() {
    var box = document.getElementById('three-viewport');
    var canvas = document.getElementById('space-cube-canvas');
    var btnZero = document.getElementById('three-mode-zero');
    var btnStd = document.getElementById('three-mode-std');
    var btnMotion = document.getElementById('three-motion-btn');
    var captionEl = document.getElementById('three-caption');
    if (!box || !canvas) return;

    var mode3d = 'zero'; // 'zero' | 'standard'
    var playing3d = !prefersReducedMotion;
    var yaw = 0.62;
    var pitch = 0.42;
    var dragging = false;
    var lastX = 0;
    var lastY = 0;

    function sync3dButtons() {
      if (btnZero && btnStd) {
        btnZero.className = mode3d === 'zero' ? 'btn btn-primary btn-sm' : 'btn btn-glass btn-sm';
        btnStd.className = mode3d === 'standard' ? 'btn btn-primary btn-sm' : 'btn btn-glass btn-sm';
      }
      if (captionEl) {
        captionEl.textContent = mode3d === 'zero'
          ? 'Safe inside your drive: blue blocks shrink while green game files take their place.'
          : 'Drive overflow: normal unzippers keep old archive blocks while writing new copies.';
        captionEl.classList.toggle('is-fail', mode3d !== 'zero');
      }
      if (btnMotion) btnMotion.textContent = playing3d ? 'Pause 3D' : 'Play 3D';
    }
    sync3dButtons();

    if (btnZero) btnZero.addEventListener('click', function () { mode3d = 'zero'; sync3dButtons(); });
    if (btnStd) btnStd.addEventListener('click', function () { mode3d = 'standard'; sync3dButtons(); });
    if (btnMotion) btnMotion.addEventListener('click', function () { playing3d = !playing3d; sync3dButtons(); });

    box.addEventListener('pointerdown', function (e) {
      dragging = true;
      lastX = e.clientX;
      lastY = e.clientY;
      box.setPointerCapture(e.pointerId);
    });
    box.addEventListener('pointermove', function (e) {
      if (!dragging) return;
      yaw += (e.clientX - lastX) * 0.008;
      pitch = Math.max(-0.55, Math.min(1.05, pitch + (e.clientY - lastY) * 0.007));
      lastX = e.clientX;
      lastY = e.clientY;
    });
    box.addEventListener('pointerup', function () { dragging = false; });
    box.addEventListener('pointercancel', function () { dragging = false; });

    var renderer = null;
    if (typeof window.THREE !== 'undefined') {
      try {
        renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true });
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      } catch (_) {
        renderer = null;
      }
    }

    if (renderer) {
      var scene = new THREE.Scene();
      var camera = new THREE.PerspectiveCamera(42, box.clientWidth / Math.max(1, box.clientHeight), 0.1, 100);
      camera.position.set(0, 0.2, 6.4);

      scene.add(new THREE.AmbientLight(0xffffff, 0.78));
      var keyLight = new THREE.DirectionalLight(0xe0f2fe, 0.9);
      keyLight.position.set(4, 6, 5);
      scene.add(keyLight);
      var rimLight = new THREE.DirectionalLight(0xa7f3d0, 0.55);
      rimLight.position.set(-5, 2, -4);
      scene.add(rimLight);

      var vaultGroup = new THREE.Group();
      scene.add(vaultGroup);

      // Outer wireframe SSD Drive Boundary Box
      var boxGeo = new THREE.BoxGeometry(2.85, 2.35, 2.85);
      var edgeGeo = new THREE.EdgesGeometry(boxGeo);
      var edgeMat = new THREE.LineBasicMaterial({ color: 0x0369a1, transparent: true, opacity: 0.55 });
      var wireframe = new THREE.LineSegments(edgeGeo, edgeMat);
      vaultGroup.add(wireframe);

      // Ambient Three.js floating particles
      var ptArr = new Float32Array(50 * 3);
      for (var pi = 0; pi < 50; pi++) {
        ptArr[pi * 3] = (Math.random() - 0.5) * 4.4;
        ptArr[pi * 3 + 1] = (Math.random() - 0.5) * 3.8;
        ptArr[pi * 3 + 2] = (Math.random() - 0.5) * 4.4;
      }
      var ptGeo = new THREE.BufferGeometry();
      ptGeo.setAttribute('position', new THREE.BufferAttribute(ptArr, 3));
      vaultGroup.add(new THREE.Points(ptGeo, new THREE.PointsMaterial({ color: 0x0284c7, size: 0.055, transparent: true, opacity: 0.55 })));

      var cubes = [];
      var cubeGeo = new THREE.BoxGeometry(0.54, 0.44, 0.54);
      var n = 0;
      for (var gy = 0; gy < 3; gy++) {
        for (var gx = 0; gx < 3; gx++) {
          for (var gz = 0; gz < 2; gz++) {
            var mat = new THREE.MeshStandardMaterial({
              color: 0x0284c7,
              roughness: 0.28,
              metalness: 0.08,
              transparent: true,
              opacity: 0.92
            });
            var m = new THREE.Mesh(cubeGeo, mat);
            var bx = (gx - 1) * 0.78;
            var by = (gy - 1) * 0.64;
            var bz = (gz - 0.5) * 0.82;
            m.position.set(bx, by, bz);
            m.userData = { idx: n++, bx: bx, by: by, bz: bz };
            vaultGroup.add(m);
            cubes.push(m);
          }
        }
      }

      // Overflow cubes visible only in Normal Unzipper 3D mode
      var overflowCubes = [];
      for (var k = 0; k < 6; k++) {
        var oMat = new THREE.MeshStandardMaterial({ color: 0xdc2626, roughness: 0.3, transparent: true, opacity: 0.88 });
        var om = new THREE.Mesh(cubeGeo, oMat);
        om.position.set(((k % 3) - 1) * 0.78, 1.68 + Math.floor(k / 3) * 0.54, (k % 2 === 0 ? -0.42 : 0.42));
        om.visible = false;
        vaultGroup.add(om);
        overflowCubes.push(om);
      }

      function resizeGL() {
        var w = Math.max(1, box.clientWidth);
        var h = Math.max(1, box.clientHeight);
        renderer.setSize(w, h, false);
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
      }
      window.addEventListener('resize', resizeGL);
      resizeGL();

      var clockT = 0;
      function tick3D() {
        if (playing3d) {
          clockT += 0.014;
          if (!dragging) yaw += 0.0045;
        }
        vaultGroup.rotation.y = yaw;
        vaultGroup.rotation.x = pitch;

        var wave = (Math.sin(clockT) + 1) * 0.5; // 0 .. 1 sweep
        cubes.forEach(function (c) {
          var d = c.userData;
          var threshold = d.idx / cubes.length;
          if (mode3d === 'zero') {
            var isUnpacked = wave > threshold;
            var targetColor = isUnpacked ? 0x059669 : 0x0284c7;
            c.material.color.setHex(targetColor);
            var lift = (Math.abs(wave - threshold) < 0.08 && playing3d) ? 0.18 : 0;
            c.position.y = d.by + lift;
            var s = isUnpacked ? 0.96 : 1.0;
            c.scale.set(s, s, s);
          } else {
            c.material.color.setHex(d.idx % 2 === 0 ? 0x0284c7 : 0xf59e0b);
            c.position.y = d.by;
            c.scale.set(1.04, 1.04, 1.04);
          }
        });
        edgeMat.color.setHex(mode3d === 'zero' ? 0x0369a1 : 0xdc2626);
        overflowCubes.forEach(function (om, idx) {
          om.visible = mode3d === 'standard';
          if (om.visible && playing3d) {
            om.position.y = 1.62 + Math.floor(idx / 3) * 0.52 + Math.sin(clockT * 2.2 + idx) * 0.08;
          }
        });
        renderer.render(scene, camera);
        requestAnimationFrame(tick3D);
      }
      requestAnimationFrame(tick3D);
    } else {
      // Zero-dependency 2D Canvas 3D Projection Fallback
      var ctx = canvas.getContext('2d');
      var t2 = 0;
      function drawFallback3D() {
        var w = canvas.width = Math.max(1, box.clientWidth);
        var h = canvas.height = Math.max(1, box.clientHeight);
        ctx.clearRect(0, 0, w, h);
        if (playing3d) {
          t2 += 0.018;
          if (!dragging) yaw += 0.005;
        }
        var wave = (Math.sin(t2) + 1) * 0.5;
        var cosY = Math.cos(yaw);
        var sinY = Math.sin(yaw);
        var cx = w * 0.5;
        var cy = h * 0.54;
        for (var idx = 0; idx < 12; idx++) {
          var gx = (idx % 3) - 1;
          var gy = Math.floor(idx / 3) - 1.4;
          var rx = gx * 56 * cosY - sinY * 26;
          var rz = gx * 56 * sinY + cosY * 26;
          var px = cx + rx;
          var py = cy + gy * 44 + rz * 0.25 + (mode3d === 'standard' && idx < 3 ? -38 : 0);
          var done = wave > idx / 12;
          ctx.fillStyle = mode3d === 'zero' ? (done ? '#059669' : '#0284C7') : (idx < 3 ? '#DC2626' : '#0284C7');
          ctx.beginPath();
          ctx.roundRect(px - 20, py - 16, 40, 32, 8);
          ctx.fill();
        }
        requestAnimationFrame(drawFallback3D);
      }
      requestAnimationFrame(drawFallback3D);
    }
  })();

  /* 7. Download Platform Tabs + Copy Helpers */
  var dlTabs = document.querySelectorAll('[data-dl]');
  var dlPanes = document.querySelectorAll('[data-pane]');
  dlTabs.forEach(function (t) {
    t.addEventListener('click', function () {
      var target = t.getAttribute('data-dl');
      dlTabs.forEach(function (x) {
        var on = x === t;
        x.classList.toggle('is-active', on);
        x.setAttribute('aria-selected', String(on));
      });
      dlPanes.forEach(function (p) { p.hidden = p.getAttribute('data-pane') !== target; });
    });
  });

  function hookCopy(btnId, textId) {
    var btn = document.getElementById(btnId);
    var src = document.getElementById(textId);
    if (!btn || !src) return;
    btn.addEventListener('click', function () {
      var val = src.textContent.trim();
      var done = function () {
        btn.textContent = 'Copied';
        setTimeout(function () { btn.textContent = 'Copy'; }, 1800);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(val).then(done).catch(done);
      } else {
        done();
      }
    });
  }
  hookCopy('copy-sha', 'sha-text');
  hookCopy('copy-cli', 'cli-install-text');

  /* 8. Anidoodle + Cinetic Plushy Mascot (Hidden under Download line -> Pops out on Scroll -> Cursor Eye & Tilt Tracking) */
  (function initPlushyMascot() {
    var dlSection = document.getElementById('download');
    var stage = document.getElementById('plushy-stage');
    var buddy = document.getElementById('plushy-buddy');
    var head = document.getElementById('plushy-head');
    var pupilL = document.getElementById('plushy-pupil-l');
    var pupilR = document.getElementById('plushy-pupil-r');
    if (!dlSection || !stage || !head || !pupilL || !pupilR) return;

    var popped = false;
    var pointerX = window.innerWidth * 0.5;
    var pointerY = window.innerHeight * 0.35;
    var eyeX = 0, eyeY = 0;
    var tiltDeg = 0, nodY = 0;

    function checkPopVisibility() {
      var rect = dlSection.getBoundingClientRect();
      // Reveal when download section approaches/enters viewport; re-hide if scrolled far back above it
      var shouldPop = rect.top < window.innerHeight * 0.88 && rect.bottom > 80;
      if (shouldPop !== popped) {
        popped = shouldPop;
        stage.classList.toggle('is-popped', popped);
      }
    }

    if ('IntersectionObserver' in window) {
      var popObs = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            popped = true;
            stage.classList.add('is-popped');
          } else if (entry.boundingClientRect.top > window.innerHeight * 0.92) {
            popped = false;
            stage.classList.remove('is-popped');
          }
        });
      }, { threshold: 0.08 });
      popObs.observe(dlSection);
    }
    window.addEventListener('scroll', checkPopVisibility, { passive: true });
    if (window.location.hash === '#download') {
      popped = true;
      stage.classList.add('is-popped');
    } else {
      checkPopVisibility();
    }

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

    // Subtle natural periodic blink
    setInterval(function () {
      if (!popped || prefersReducedMotion) return;
      stage.classList.add('is-blinking');
      setTimeout(function () { stage.classList.remove('is-blinking'); }, 150);
    }, 3900);

    // Coupled two-speed Cinetic spring loop (eyes react fast, plushy head tilts softly)
    function trackLoop() {
      if (popped && !prefersReducedMotion) {
        var r = head.getBoundingClientRect();
        var cx = r.left + r.width * 0.5;
        var cy = r.top + r.height * 0.48;
        var dx = pointerX - cx;
        var dy = pointerY - cy;
        var dist = Math.hypot(dx, dy) || 1;
        var reach = Math.min(1, dist / 260);
        var ux = dx / dist;
        var uy = dy / dist;

        var targetEyeX = ux * 5.6 * reach;
        var targetEyeY = uy * 3.6 * reach;
        var clampedX = Math.max(-1, Math.min(1, dx / 420));
        var targetTilt = clampedX * 10.5; // gentle rotation anchored at base line
        var targetNod = Math.max(-2.5, Math.min(2.5, (dy / 420) * 2.5));

        eyeX += (targetEyeX - eyeX) * 0.24;
        eyeY += (targetEyeY - eyeY) * 0.24;
        tiltDeg += (targetTilt - tiltDeg) * 0.11;
        nodY += (targetNod - nodY) * 0.11;

        var eyeTransform = 'translate(' + eyeX.toFixed(2) + ' ' + eyeY.toFixed(2) + ')';
        pupilL.setAttribute('transform', eyeTransform);
        pupilR.setAttribute('transform', eyeTransform);
        head.style.transform = 'translateY(' + nodY.toFixed(2) + 'px) rotate(' + tiltDeg.toFixed(2) + 'deg)';
      } else if (prefersReducedMotion) {
        pupilL.removeAttribute('transform');
        pupilR.removeAttribute('transform');
        head.style.transform = '';
      }
      requestAnimationFrame(trackLoop);
    }
    requestAnimationFrame(trackLoop);
  })();

  /* 9. Awwwards Magnetic Buttons & Godly Card Spotlight Glint */
  if (!prefersReducedMotion) {
    document.querySelectorAll('.btn-lg').forEach(function (btn) {
      btn.addEventListener('pointermove', function (e) {
        if (e.pointerType === 'touch') return;
        var r = btn.getBoundingClientRect();
        btn.style.setProperty('--mag-x', (((e.clientX - r.left) / Math.max(1, r.width) - 0.5) * 12).toFixed(1) + 'px');
        btn.style.setProperty('--mag-y', (((e.clientY - r.top) / Math.max(1, r.height) - 0.5) * 8).toFixed(1) + 'px');
      });
      btn.addEventListener('pointerleave', function () {
        btn.style.setProperty('--mag-x', '0px');
        btn.style.setProperty('--mag-y', '0px');
      });
    });
    document.querySelectorAll('.tilt-card').forEach(function (card) {
      card.addEventListener('pointermove', function (e) {
        var r = card.getBoundingClientRect();
        card.style.setProperty('--mx', (e.clientX - r.left) + 'px');
        card.style.setProperty('--my', (e.clientY - r.top) + 'px');
      });
    });
    var v11Bubble = document.getElementById('v11-plushy-bubble');
    var v11Buddy = document.getElementById('plushy-buddy');
    if (v11Buddy && v11Bubble) {
      var msgs = ['12 GB stays free!', 'Zero double space!', 'Boop! Ready to play!'];
      var mi = 0;
      v11Buddy.addEventListener('click', function () {
        mi = (mi + 1) % msgs.length;
        v11Bubble.textContent = msgs[mi];
        v11Bubble.classList.add('is-shown');
        clearTimeout(v11Bubble._tid);
        v11Bubble._tid = setTimeout(function () { v11Bubble.classList.remove('is-shown'); }, 2200);
      });
    }
  }
})();

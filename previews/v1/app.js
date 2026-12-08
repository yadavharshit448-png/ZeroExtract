/* ZeroExtract V1 — Spatial Glass Studio Logic & Three.js r128 Monolith */
(function () {
  'use strict';

  var reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* 1. Scroll Progress, Scroll Reveals & Mobile Drawer */
  var progressFill = document.getElementById('nav-progress-fill');
  function updateScrollProgress() {
    if (!progressFill) return;
    var max = document.documentElement.scrollHeight - window.innerHeight;
    var pct = max > 0 ? Math.min(100, Math.max(0, (window.scrollY / max) * 100)) : 0;
    progressFill.style.width = pct.toFixed(1) + '%';
  }
  window.addEventListener('scroll', updateScrollProgress, { passive: true });
  updateScrollProgress();

  var revealEls = document.querySelectorAll('.scroll-reveal');
  if (!reducedMotion && 'IntersectionObserver' in window) {
    var revealObs = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-revealed');
          revealObs.unobserve(entry.target);
        }
      });
    }, { threshold: 0.12 });
    revealEls.forEach(function (el) { revealObs.observe(el); });
  } else {
    revealEls.forEach(function (el) { el.classList.add('is-revealed'); });
  }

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
        menuBtn.setAttribute('aria-expanded', 'false');
        drawer.hidden = true;
      });
    });
  }

  document.querySelectorAll('.bento-card').forEach(function (card) {
    card.addEventListener('pointermove', function (e) {
      var r = card.getBoundingClientRect();
      card.style.setProperty('--mx', (e.clientX - r.left) + 'px');
      card.style.setProperty('--my', (e.clientY - r.top) + 'px');
    });
  });

  /* 2. Three.js r128 Interactive 3D Storage Monolith */
  (function initMonolith3D() {
    var viewport = document.getElementById('three-viewport');
    var canvas = document.getElementById('monolith-canvas');
    var fallback = document.getElementById('three-fallback');
    var tooltip = document.getElementById('sector-tooltip');
    var hudExtracted = document.getElementById('hud-extracted');
    var hudArchive = document.getElementById('hud-archive');
    var hudFree = document.getElementById('hud-free');
    var playBtn = document.getElementById('monolith-play-btn');
    var scrub = document.getElementById('monolith-scrub');
    var modeBtns = document.querySelectorAll('[data-3d-mode]');
    var camBtns = document.querySelectorAll('[data-cam]');

    if (!viewport || !canvas || typeof window.THREE === 'undefined' || reducedMotion) {
      if (fallback) fallback.hidden = false;
      if (canvas) canvas.style.display = 'none';
      return;
    }

    var renderer;
    try {
      renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true });
    } catch (_) {
      if (fallback) fallback.hidden = false;
      canvas.style.display = 'none';
      return;
    }

    var scene = new THREE.Scene();
    var w = viewport.clientWidth || 520;
    var h = viewport.clientHeight || 360;
    var camera = new THREE.PerspectiveCamera(42, w / h, 0.1, 100);
    camera.position.set(0, 2.35, 7.6);
    camera.lookAt(0, 0, 0);

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(w, h, false);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.08;

    scene.add(new THREE.AmbientLight(0xffffff, 0.82));
    var dirLight = new THREE.DirectionalLight(0xffffff, 1.0);
    dirLight.position.set(5, 8, 6);
    scene.add(dirLight);
    var rimLight = new THREE.DirectionalLight(0x38bdf8, 0.6);
    rimLight.position.set(-6, 3, -4);
    scene.add(rimLight);

    var rig = new THREE.Group();
    scene.add(rig);

    /* NVMe Storage Bay Base + Flush Gold M.2 Contact Pins */
    var baseMesh = new THREE.Mesh(
      new THREE.BoxGeometry(6.0, 0.24, 2.55),
      new THREE.MeshStandardMaterial({ color: 0xdbeafe, metalness: 0.35, roughness: 0.18, transparent: true, opacity: 0.92 })
    );
    baseMesh.position.y = -0.88;
    rig.add(baseMesh);

    var pinGeo = new THREE.BoxGeometry(0.16, 0.09, 0.24);
    var pinMat = new THREE.MeshStandardMaterial({ color: 0xf59e0b, metalness: 0.85, roughness: 0.2 });
    for (var pin = 0; pin < 5; pin++) {
      var pinMesh = new THREE.Mesh(pinGeo, pinMat);
      pinMesh.position.set(-2.98, -0.88, -0.76 + pin * 0.38);
      rig.add(pinMesh);
    }

    /* Wireframe Chamber Outline */
    var frameLines = new THREE.LineSegments(
      new THREE.EdgesGeometry(new THREE.BoxGeometry(5.85, 1.9, 2.4)),
      new THREE.LineBasicMaterial({ color: 0x0369a1, transparent: true, opacity: 0.32 })
    );
    frameLines.position.y = 0.22;
    rig.add(frameLines);

    /* 12 Columns x 2 Rows:
     * ZeroExtract: Left cols = Extracted (Emerald), Mid cols = Archive (Cerulean), Right 2 cols = Freed Headroom slots!
     * Standard 2x: All 12 Archive cols stay Cerulean + Upper Overflow Coral blocks stack above the chamber!
     */
    var blocks = [];
    var overflowBlocks = [];
    var blockGeo = new THREE.BoxGeometry(0.34, 1.05, 0.85);
    var overGeo = new THREE.BoxGeometry(0.34, 0.82, 0.85);

    for (var col = 0; col < 12; col++) {
      for (var row = 0; row < 2; row++) {
        var mat = new THREE.MeshStandardMaterial({
          color: 0x0369a1, metalness: 0.16, roughness: 0.22, transparent: true, opacity: 0.95
        });
        var mesh = new THREE.Mesh(blockGeo, mat);
        var xPos = -2.35 + col * 0.42;
        var zPos = row === 0 ? -0.5 : 0.5;
        mesh.position.set(xPos, -0.18, zPos);
        mesh.userData = {
          col: col,
          file: 'Chunk_' + String(col * 2 + row + 1).padStart(2, '0') + '.pak',
          hoverScale: 1
        };
        rig.add(mesh);
        blocks.push(mesh);

        var oMat = new THREE.MeshStandardMaterial({
          color: 0xdc2626, metalness: 0.15, roughness: 0.25, transparent: true, opacity: 0.0
        });
        var oMesh = new THREE.Mesh(overGeo, oMat);
        oMesh.position.set(xPos, 0.95, zPos);
        oMesh.visible = false;
        rig.add(oMesh);
        overflowBlocks.push({ mesh: oMesh, col: col });
      }
    }

    var scanRing = new THREE.Mesh(
      new THREE.TorusGeometry(1.18, 0.036, 12, 48),
      new THREE.MeshBasicMaterial({ color: 0x0ea5e9, transparent: true, opacity: 0.9 })
    );
    scanRing.rotation.y = Math.PI / 2;
    rig.add(scanRing);

    var haloRing = new THREE.Mesh(
      new THREE.TorusGeometry(1.34, 0.015, 8, 48),
      new THREE.MeshBasicMaterial({ color: 0x059669, transparent: true, opacity: 0.5 })
    );
    haloRing.rotation.y = Math.PI / 2;
    rig.add(haloRing);

    var pCount = 140;
    var pGeo = new THREE.BufferGeometry();
    var pPos = new Float32Array(pCount * 3);
    for (var i = 0; i < pCount; i++) {
      pPos[i * 3] = (Math.random() - 0.5) * 5.4;
      pPos[i * 3 + 1] = Math.random() * 2.2 - 0.4;
      pPos[i * 3 + 2] = (Math.random() - 0.5) * 2.2;
    }
    pGeo.setAttribute('position', new THREE.BufferAttribute(pPos, 3));
    var particles = new THREE.Points(
      pGeo,
      new THREE.PointsMaterial({ color: 0x10b981, size: 0.055, transparent: true, opacity: 0.65 })
    );
    rig.add(particles);

    var mode = 'zeroextract';
    var progress = 0.58;
    var isPlaying = true;
    var isDragging = false;
    var prevMouse = { x: 0, y: 0 };
    var targetRotY = -0.35;
    var targetRotX = 0.14;
    var autoOrbit = true;
    var raycaster = new THREE.Raycaster();
    var pointer = new THREE.Vector2(-99, -99);
    var hovered = null;

    modeBtns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        mode = btn.getAttribute('data-3d-mode');
        modeBtns.forEach(function (b) {
          var active = b === btn;
          b.classList.toggle('is-active', active);
          b.setAttribute('aria-pressed', String(active));
        });
      });
    });

    camBtns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        var cam = btn.getAttribute('data-cam');
        camBtns.forEach(function (b) {
          var on = b === btn;
          b.classList.toggle('is-active', on);
          b.setAttribute('aria-pressed', String(on));
        });
        autoOrbit = false;
        if (cam === 'iso') { targetRotY = -0.38; targetRotX = 0.18; autoOrbit = true; }
        else if (cam === 'front') { targetRotY = 0; targetRotX = 0.04; }
        else if (cam === 'top') { targetRotY = 0; targetRotX = 0.92; }
      });
    });

    if (playBtn) {
      playBtn.addEventListener('click', function () {
        isPlaying = !isPlaying;
        playBtn.setAttribute('aria-pressed', String(!isPlaying));
        playBtn.querySelector('.icon-pause').hidden = !isPlaying;
        playBtn.querySelector('.icon-play').hidden = isPlaying;
      });
    }
    if (scrub) {
      scrub.addEventListener('input', function () {
        progress = Number(scrub.value) / 100;
        isPlaying = false;
        if (playBtn) {
          playBtn.setAttribute('aria-pressed', 'true');
          playBtn.querySelector('.icon-pause').hidden = true;
          playBtn.querySelector('.icon-play').hidden = false;
        }
      });
    }

    viewport.addEventListener('pointerdown', function (e) {
      isDragging = true;
      autoOrbit = false;
      prevMouse = { x: e.clientX, y: e.clientY };
      if (viewport.setPointerCapture) viewport.setPointerCapture(e.pointerId);
    });
    viewport.addEventListener('pointerup', function () { isDragging = false; });
    viewport.addEventListener('pointercancel', function () { isDragging = false; });
    viewport.addEventListener('pointermove', function (e) {
      var rect = viewport.getBoundingClientRect();
      pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      if (isDragging) {
        targetRotY += (e.clientX - prevMouse.x) * 0.008;
        targetRotX = Math.max(-0.35, Math.min(1.0, targetRotX + (e.clientY - prevMouse.y) * 0.006));
        prevMouse = { x: e.clientX, y: e.clientY };
      }
    });
    viewport.addEventListener('pointerleave', function () {
      pointer.set(-99, -99);
      if (tooltip) tooltip.hidden = true;
    });

    function updateScene(dt) {
      if (isPlaying) {
        progress += dt * 0.13;
        if (progress > 1) progress = 0.06;
        if (scrub) scrub.value = String(Math.round(progress * 100));
      }

      var extractedGB = Math.round(progress * 100);
      var archiveGB = mode === 'zeroextract' ? Math.max(0, 100 - extractedGB) : 100;
      var freeGB = mode === 'zeroextract' ? 12.0 : Math.max(-88, 12.0 - extractedGB);

      if (hudExtracted) hudExtracted.textContent = extractedGB + ' GB';
      if (hudArchive) hudArchive.textContent = archiveGB + ' GB';
      if (hudFree) {
        hudFree.textContent = freeGB >= 0 ? freeGB.toFixed(1) + ' GB' : 'OVERFLOW';
        hudFree.className = 'stat-v ' + (freeGB >= 0 ? 'text-emerald' : 'text-coral');
      }

      /* In ZeroExtract mode: 10 archive columns total, 2 trailing headroom columns stay open!
       * Extracted grows 0..10 in emerald; Archive shrinks from tail so total used <= 10!
       */
      var splitCol = progress * 10;
      scanRing.position.x = -2.35 + splitCol * 0.42;
      haloRing.position.x = scanRing.position.x;
      haloRing.rotation.x += dt * 1.4;
      scanRing.material.color.setHex(mode === 'zeroextract' ? 0x0ea5e9 : 0xdc2626);
      haloRing.material.color.setHex(mode === 'zeroextract' ? 0x10b981 : 0xf59e0b);

      blocks.forEach(function (b) {
        var c = b.userData.col;
        if (mode === 'zeroextract') {
          if (c < splitCol) {
            b.material.color.setHex(0x059669);
            b.scale.y += (1.0 - b.scale.y) * 0.16;
            b.position.y = -0.18;
            b.material.opacity = 0.96;
          } else if (c < 10) {
            b.material.color.setHex(0x0369a1);
            b.scale.y += (0.88 - b.scale.y) * 0.16;
            b.position.y = -0.24;
            b.material.opacity = 0.85;
          } else {
            /* Freed headroom slots stay low & translucent */
            b.material.color.setHex(0x94a3b8);
            b.scale.y += (0.14 - b.scale.y) * 0.16;
            b.position.y = -0.62;
            b.material.opacity = 0.25;
          }
        } else {
          if (c < 10) {
            b.material.color.setHex(0x0369a1);
            b.scale.y += (1.0 - b.scale.y) * 0.16;
            b.position.y = -0.18;
            b.material.opacity = 0.95;
          } else {
            b.material.color.setHex(0xdc2626);
            b.scale.y += (1.0 - b.scale.y) * 0.16;
            b.position.y = -0.18;
            b.material.opacity = 0.85;
          }
        }
        var s = b.userData.hoverScale || 1;
        b.scale.x += (s - b.scale.x) * 0.2;
        b.scale.z += (s - b.scale.z) * 0.2;
      });

      overflowBlocks.forEach(function (item) {
        if (mode === 'standard' && item.col < splitCol) {
          item.mesh.visible = true;
          item.mesh.material.opacity += (0.92 - item.mesh.material.opacity) * 0.16;
        } else {
          item.mesh.visible = false;
          item.mesh.material.opacity = 0;
        }
      });

      var posArr = pGeo.attributes.position.array;
      for (var j = 0; j < pCount; j++) {
        posArr[j * 3 + 1] += dt * 0.45;
        if (posArr[j * 3 + 1] > 1.8) posArr[j * 3 + 1] = -0.6;
      }
      pGeo.attributes.position.needsUpdate = true;

      raycaster.setFromCamera(pointer, camera);
      var hits = raycaster.intersectObjects(blocks);
      if (hovered && (!hits.length || hits[0].object !== hovered)) {
        hovered.userData.hoverScale = 1;
        hovered = null;
      }
      if (hits.length > 0) {
        hovered = hits[0].object;
        hovered.userData.hoverScale = 1.18;
        if (tooltip) {
          tooltip.hidden = false;
          var colIdx = hovered.userData.col;
          var label = colIdx >= 10
            ? (mode === 'zeroextract' ? 'Free Headroom (12 GB Safe)' : 'Overflow Zone!')
            : hovered.userData.file + ' · ' + (colIdx < splitCol ? (mode === 'zeroextract' ? 'Extracted & Tail Freed' : 'Doubled on Disk!') : 'Queued in Archive');
          tooltip.textContent = label;
        }
      } else if (tooltip) {
        tooltip.hidden = true;
      }

      if (autoOrbit && !isDragging) targetRotY += dt * 0.08;
      rig.rotation.y += (targetRotY - rig.rotation.y) * 0.08;
      rig.rotation.x += (targetRotX - rig.rotation.x) * 0.08;
    }

    var lastTime = performance.now();
    var inView = true;
    function tick(now) {
      var dt = Math.min(0.05, (now - lastTime) / 1000);
      lastTime = now;
      if (inView) {
        updateScene(dt);
        renderer.render(scene, camera);
      }
      requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);

    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (entries) {
        inView = entries[0].isIntersecting;
      }, { threshold: 0.05 }).observe(viewport);
    }

    window.addEventListener('resize', function () {
      var nw = viewport.clientWidth || 520;
      var nh = viewport.clientHeight || 360;
      camera.aspect = nw / nh;
      camera.updateProjectionMatrix();
      renderer.setSize(nw, nh, false);
    });
  })();

  /* 3. Storage Sandbox & SVG Radial Dial (pauses offscreen, state-only aria-live) */
  (function initSandbox() {
    var sandboxEl = document.getElementById('sandbox');
    var archiveSlider = document.getElementById('sim-archive-slider');
    var freeSlider = document.getElementById('sim-free-slider');
    var archiveVal = document.getElementById('sim-archive-val');
    var freeVal = document.getElementById('sim-free-val');
    var driveName = document.getElementById('sim-drive-name');
    var fileName = document.getElementById('sim-file-name');
    var barExt = document.getElementById('bar-extracted');
    var barArc = document.getElementById('bar-archive');
    var barAlert = document.getElementById('bar-overflow-alert');
    var barAlertMsg = document.getElementById('bar-overflow-msg');
    var mExt = document.getElementById('m-extracted');
    var mArc = document.getElementById('m-archive');
    var mFree = document.getElementById('m-free');
    var gaugeFill = document.getElementById('gauge-progress');
    var gaugeSaved = document.getElementById('gauge-saved');
    var gaugeStatus = document.getElementById('gauge-status');
    var telemetry = document.getElementById('sim-telemetry-line');
    var pauseBtn = document.getElementById('sim-pause-btn');
    var resetBtn = document.getElementById('sim-reset-btn');

    var simMode = 'zeroextract';
    var archiveGB = 100;
    var freeGB = 12;
    var progress = 0.58;
    var paused = reducedMotion;
    var inView = true;
    var lastTelemetryMsg = '';

    function setTelemetry(msg) {
      if (msg !== lastTelemetryMsg) {
        lastTelemetryMsg = msg;
        telemetry.textContent = msg;
      }
    }

    function render() {
      var total = archiveGB + freeGB;
      var extGB = archiveGB * progress;
      var remArcGB = simMode === 'zeroextract' ? Math.max(0, archiveGB - extGB) : archiveGB;
      var remFreeGB = simMode === 'zeroextract' ? freeGB : freeGB - extGB;

      archiveVal.textContent = archiveGB + ' GB';
      freeVal.textContent = freeGB + ' GB';
      driveName.textContent = 'Local SSD (D:) · ' + total + ' GB Partition';

      var extPct = Math.min(100, (extGB / total) * 100);
      var arcPct = Math.min(100 - extPct, (remArcGB / total) * 100);
      barExt.style.width = extPct.toFixed(1) + '%';
      barArc.style.width = arcPct.toFixed(1) + '%';

      mExt.textContent = extGB.toFixed(1) + ' GB';
      mArc.textContent = remArcGB.toFixed(1) + ' GB';

      if (remFreeGB < 0) {
        mFree.textContent = '0.0 GB';
        barAlert.hidden = false;
        barAlertMsg.textContent = 'Not enough disk space — Standard needs ' + Math.ceil(archiveGB - freeGB) + ' GB more';
        gaugeSaved.textContent = '0.0 GB';
        gaugeStatus.textContent = 'Extraction blocked';
        gaugeStatus.className = 'gauge-note is-danger';
        gaugeFill.style.stroke = '#DC2626';
        gaugeFill.style.strokeDashoffset = '301.59';
        setTelemetry('Standard extractors keep the entire archive until the end, hitting a disk-full error.');
      } else {
        mFree.textContent = remFreeGB.toFixed(1) + ' GB';
        barAlert.hidden = true;
        var saved = simMode === 'zeroextract' ? extGB : 0;
        gaugeSaved.textContent = saved.toFixed(1) + ' GB';
        gaugeStatus.textContent = 'Headroom safe · ' + remFreeGB.toFixed(1) + ' GB';
        gaugeStatus.className = 'gauge-note is-safe';
        gaugeFill.style.stroke = '#047857';
        gaugeFill.style.strokeDashoffset = (301.59 * (1 - (simMode === 'zeroextract' ? progress : 0))).toFixed(1);
        setTelemetry(simMode === 'zeroextract'
          ? 'Tail blocks shrink immediately after each file passes CRC32 verification.'
          : 'Standard extraction succeeds only when free space exceeds the full archive size.');
      }
    }

    document.querySelectorAll('.preset-chip').forEach(function (chip) {
      chip.addEventListener('click', function () {
        document.querySelectorAll('.preset-chip').forEach(function (c) {
          c.classList.toggle('is-active', c === chip);
          c.setAttribute('aria-pressed', String(c === chip));
        });
        archiveGB = Number(chip.getAttribute('data-preset-archive'));
        freeGB = Number(chip.getAttribute('data-preset-free'));
        fileName.textContent = chip.getAttribute('data-preset-name');
        archiveSlider.value = String(archiveGB);
        freeSlider.value = String(freeGB);
        progress = 0.2;
        render();
      });
    });

    function clearPresetToCustom() {
      document.querySelectorAll('.preset-chip').forEach(function (c) {
        c.classList.remove('is-active');
        c.setAttribute('aria-pressed', 'false');
      });
      fileName.textContent = 'Custom_Archive_' + archiveGB + 'GB.zip';
    }

    document.querySelectorAll('.compare-btn').forEach(function (btn) {
      btn.addEventListener('click', function () {
        simMode = btn.getAttribute('data-sim-mode');
        document.querySelectorAll('.compare-btn').forEach(function (b) {
          b.classList.toggle('is-active', b === btn);
          b.setAttribute('aria-pressed', String(b === btn));
        });
        render();
      });
    });

    archiveSlider.addEventListener('input', function () { archiveGB = Number(archiveSlider.value); clearPresetToCustom(); render(); });
    freeSlider.addEventListener('input', function () { freeGB = Number(freeSlider.value); clearPresetToCustom(); render(); });
    if (resetBtn) resetBtn.addEventListener('click', function () { progress = 0.05; render(); });
    pauseBtn.addEventListener('click', function () {
      paused = !paused;
      pauseBtn.textContent = paused ? 'Resume' : 'Pause';
      pauseBtn.setAttribute('aria-pressed', String(paused));
    });

    if ('IntersectionObserver' in window && sandboxEl) {
      new IntersectionObserver(function (entries) {
        inView = entries[0].isIntersecting;
      }, { threshold: 0.05 }).observe(sandboxEl);
    }

    setInterval(function () {
      if (paused || !inView) return;
      progress += 0.012;
      if (progress > 1) progress = 0.08;
      render();
    }, 90);
    render();
  })();

  /* 4. Interactive SVG Pipeline Stages (Click & Keyboard on Both Nodes and Cards) */
  (function initPipeline() {
    var stageNotes = {
      '1': 'Stage 01: Inspects headers, passwords, Zip Slip paths, and disk headroom before touching a single byte.',
      '2': 'Stage 02: Writes verified files to temporary .unpack_part files, flushes to disk, then swaps atomically.',
      '3': 'Stage 03: Shrinks completed ZIP tails with SetEndOfFile / ftruncate, or punches sparse holes in RAR4 Store.'
    };
    var packet = document.getElementById('svg-packet');
    var pathEls = [document.getElementById('flow-1'), document.getElementById('flow-2'), document.getElementById('flow-3')];
    var activeStage = 1;

    function selectStage(id) {
      activeStage = Number(id);
      document.querySelectorAll('.stage-step').forEach(function (b) {
        var on = b.getAttribute('data-stage') === String(id);
        b.classList.toggle('is-active', on);
        b.setAttribute('aria-pressed', String(on));
      });
      document.querySelectorAll('.svg-node').forEach(function (n) {
        n.classList.toggle('is-node-active', n.getAttribute('data-stage-node') === String(id));
      });
      pathEls.forEach(function (f, idx) {
        if (f) f.classList.toggle('is-active', (idx + 1) <= activeStage);
      });
      document.getElementById('pipeline-live-note').textContent = stageNotes[String(id)];
    }

    document.querySelectorAll('.stage-step').forEach(function (btn) {
      btn.addEventListener('click', function () { selectStage(btn.getAttribute('data-stage')); });
    });
    document.querySelectorAll('[data-stage-node]').forEach(function (node) {
      node.addEventListener('click', function () { selectStage(node.getAttribute('data-stage-node')); });
      node.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          selectStage(node.getAttribute('data-stage-node'));
        }
      });
    });

    if (packet && !reducedMotion) {
      var t = 0;
      var pipeInView = true;
      var pipeCard = document.querySelector('.pipeline-diagram-card');
      if ('IntersectionObserver' in window && pipeCard) {
        new IntersectionObserver(function (entries) { pipeInView = entries[0].isIntersecting; }, { threshold: 0.05 }).observe(pipeCard);
      }
      setInterval(function () {
        if (!pipeInView) return;
        var targetPath = pathEls[Math.min(activeStage - 1, pathEls.length - 1)];
        if (!targetPath || !targetPath.getTotalLength) return;
        t = (t + 0.03) % 1;
        var pt = targetPath.getPointAtLength(t * targetPath.getTotalLength());
        packet.setAttribute('cx', pt.x.toFixed(1));
        packet.setAttribute('cy', pt.y.toFixed(1));
      }, 30);
    }
  })();

  /* 5. Desktop GUI Mock (Pauses Offscreen) & Format Tabs */
  var guiPct = 68;
  var guiPaused = reducedMotion;
  var guiInView = true;
  var guiCard = document.querySelector('.desktop-mock');
  var guiFill = document.getElementById('gui-fill');
  var guiFree = document.getElementById('gui-free-text');
  var guiSaved = document.getElementById('gui-saved-text');
  var guiPill = document.getElementById('gui-pill');
  var guiLog = document.getElementById('gui-log');
  var guiPauseBtn = document.getElementById('gui-pause-btn');
  var guiCheckBtn = document.getElementById('gui-check-btn');

  if (guiPauseBtn) {
    guiPauseBtn.addEventListener('click', function () {
      guiPaused = !guiPaused;
      guiPauseBtn.textContent = guiPaused ? 'Resume' : 'Pause';
      guiPauseBtn.setAttribute('aria-pressed', String(guiPaused));
      guiPill.textContent = guiPaused ? 'Paused (Journal Saved)' : 'Extracting in place';
      guiLog.textContent = guiPaused ? 'Progress saved to .zeroextract-journal.json. Safe to close or resume later.' : 'Resuming extraction and reclaiming tail blocks...';
    });
  }
  if (guiCheckBtn) {
    guiCheckBtn.addEventListener('click', function () {
      guiPill.textContent = 'Preflight Passed';
      guiLog.textContent = '0-byte preflight check passed: 412 entries, CRC32 valid, 5.12 GB headroom verified.';
    });
  }
  if ('IntersectionObserver' in window && guiCard) {
    new IntersectionObserver(function (entries) { guiInView = entries[0].isIntersecting; }, { threshold: 0.05 }).observe(guiCard);
  }
  setInterval(function () {
    if (guiPaused || !guiInView || !guiFill) return;
    guiPct = guiPct >= 100 ? 14 : guiPct + 1;
    guiFill.style.width = guiPct + '%';
    guiSaved.textContent = 'Space Saved: ' + ((guiPct / 100) * 50).toFixed(2) + ' GB';
    guiFree.textContent = 'Free Disk Space: 5.12 GB';
  }, 150);

  function wireTablistKeyboard(selector) {
    var tabs = Array.prototype.slice.call(document.querySelectorAll(selector));
    tabs.forEach(function (tab, idx) {
      tab.addEventListener('keydown', function (e) {
        if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
          e.preventDefault();
          var next = e.key === 'ArrowRight' ? (idx + 1) % tabs.length : (idx - 1 + tabs.length) % tabs.length;
          tabs[next].focus();
          tabs[next].click();
        }
      });
    });
  }
  wireTablistKeyboard('.fmt-tab');
  wireTablistKeyboard('.cli-tab');
  wireTablistKeyboard('.dl-tab');

  var FORMAT_DATA = {
    zip: {
      title: 'Single ZIP & ZIP64 (> 4 GB)',
      mode: 'In-Place Tail Truncation',
      reclaim: true,
      desc: 'Extracts members strictly tail-to-head and truncates completed data from the ZIP tail after every verified file. Supports Standard and AES-encrypted ZIPs.',
      tools: 'None (built in)',
      orig: 'Reclaimed progressively as files unpack'
    },
    rar: {
      title: 'RAR4 & RAR5 Archives',
      mode: 'Store (-m0) Reclaim / Compressed Retain',
      reclaim: true,
      desc: 'Multipart RAR4 Store (-m0) archives stream with sparse hole-punching and volume unlinking. Compressed RAR4/RAR5 archives retain sources and decode safely via UnRAR.',
      tools: 'None for RAR4 Store; UnRAR for compressed',
      orig: 'Reclaimed on Store (-m0); retained on compressed'
    },
    '7z': {
      title: '7z Solid & Multi-Block Archives',
      mode: 'Budget Verified + Source Retained',
      reclaim: false,
      desc: 'Verifies sizes and per-filesystem headroom upfront, then extracts via 7-Zip with atomic staging while keeping your original archive untouched.',
      tools: '7-Zip (7z / 7zz)',
      orig: 'Original .7z archive kept intact'
    },
    split: {
      title: 'Multi-Part Split Downloads',
      mode: 'Progressive Volume Cleanup',
      reclaim: true,
      desc: 'Supports .part1.rar, .z01, .zip.001, and .7z.001. Verified RAR4 Store and safe multi-part ZIP sets unlink finished slices progressively with crash-safe journals.',
      tools: 'Built in (UnRAR/7-Zip for compressed splits)',
      orig: 'Finished slices unlinked when layout allows'
    }
  };

  document.querySelectorAll('.fmt-tab').forEach(function (tab) {
    tab.addEventListener('click', function () {
      var d = FORMAT_DATA[tab.getAttribute('data-fmt')];
      document.querySelectorAll('.fmt-tab').forEach(function (t) {
        var on = t === tab;
        t.classList.toggle('is-active', on);
        t.setAttribute('aria-selected', String(on));
        t.setAttribute('tabindex', on ? '0' : '-1');
      });
      document.getElementById('fmt-panel').setAttribute('aria-labelledby', tab.id);
      document.getElementById('fmt-title').textContent = d.title;
      var m = document.getElementById('fmt-mode');
      m.textContent = d.mode;
      m.className = 'fmt-mode-pill ' + (d.reclaim ? 'is-reclaim' : 'is-retain');
      document.getElementById('fmt-desc').textContent = d.desc;
      document.getElementById('fmt-tools').textContent = d.tools;
      document.getElementById('fmt-orig').textContent = d.orig;
    });
  });

  /* 6. CLI Tabs & Copy + Technical Drawer with Prev/Next & Escape */
  var CLI_EXAMPLES = {
    extract: {
      cmd: 'zeroextract "D:\\Downloads\\GameArchive.zip" -o "D:\\Games\\GameArchive"',
      out: '[INFO] Running 0-byte preflight verification on GameArchive.zip...\n[INFO] Extracting \'GameArchive.zip\' via reverse tail-truncation...\n[INFO] Extraction complete for \'GameArchive.zip\'.'
    },
    'dry-run': {
      cmd: 'zeroextract GameArchive.zip --dry-run',
      out: '[INFO] [Preflight] GameArchive.zip | Budget: within budget\n[INFO] Zero files written, archive untouched.'
    },
    password: {
      cmd: 'zeroextract EncryptedBackup.rar -p "my-secret" -o Restore',
      out: '[INFO] Running 0-byte preflight verification on EncryptedBackup.rar...\n[INFO] Extracting RAR archive with source retention: EncryptedBackup.rar...\n[INFO] Successfully extracted 64 files into \'Restore\'.'
    },
    recover: {
      cmd: 'zeroextract CutOffDownload.zip --recover -o Recovered',
      out: '[INFO] Scanning unambiguous Local File Headers...\n[INFO] Validated 18 intact entries in memory. Extracting...'
    }
  };
  document.querySelectorAll('.cli-tab').forEach(function (tab) {
    tab.addEventListener('click', function () {
      var ex = CLI_EXAMPLES[tab.getAttribute('data-cli')];
      document.querySelectorAll('.cli-tab').forEach(function (t) {
        var on = t === tab;
        t.classList.toggle('is-active', on);
        t.setAttribute('aria-selected', String(on));
        t.setAttribute('tabindex', on ? '0' : '-1');
      });
      document.getElementById('cli-panel').setAttribute('aria-labelledby', tab.id);
      document.getElementById('cli-cmd').textContent = ex.cmd;
      document.getElementById('cli-out').textContent = ex.out;
    });
  });

  function wireCopy(btnId, sourceId, label) {
    var btn = document.getElementById(btnId);
    var src = document.getElementById(sourceId);
    if (!btn || !src) return;
    btn.addEventListener('click', function () {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(src.textContent.trim()).catch(function () {});
      }
      var orig = btn.textContent;
      btn.textContent = 'Copied!';
      setTimeout(function () { btn.textContent = label || orig; }, 1600);
    });
  }
  wireCopy('copy-cli-btn', 'cli-cmd', 'Copy command');
  wireCopy('copy-linux-btn', 'linux-cmd-text', 'Copy');
  wireCopy('copy-sha-btn', 'release-sha256', 'Copy');

  var GUIDE_KEYS = ['win32', 'linux', 'headroom', 'tests'];
  var GUIDES = {
    win32: {
      meta: 'Windows NTFS & ReFS',
      title: 'Win32 FSCTL_SET_ZERO_DATA & SetEndOfFile',
      body: 'On Windows, single ZIP extraction moves tail-to-head and calls SetEndOfFile after each verified member. Uncompressed multipart RAR4 Store (-m0) volumes punch 64 KiB-aligned sparse holes via FSCTL_SET_ZERO_DATA before unlinking finished slices.',
      code: 'DeviceIoControl(handle, FSCTL_SET_SPARSE, ...);\nDeviceIoControl(handle, FSCTL_SET_ZERO_DATA, &range, ...);\nSetEndOfFile(handle);'
    },
    linux: {
      meta: 'Linux ext4, XFS & Btrfs',
      title: 'POSIX fallocate(PUNCH_HOLE) & ftruncate',
      body: 'On Linux and macOS APFS, ZeroExtract punches deallocated extents via fallocate(FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE) or fcntl F_PUNCHHOLE, and shrinks single ZIP tails via ftruncate(2).',
      code: 'fallocate(fd, FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE, offset, length);\nftruncate(fd, new_tail_offset);'
    },
    headroom: {
      meta: 'Unified Preflight & Flags',
      title: '--dry-run, --min-headroom & --recover',
      body: 'Every CLI and GUI invocation executes run_preflight() upfront to validate integrity, PathTraversalError guards, and per-filesystem budgets before writing any output.',
      code: 'zeroextract archive.zip --dry-run\nzeroextract archive.zip --min-headroom 536870912'
    },
    tests: {
      meta: 'CI Matrix · Windows, macOS & Linux',
      title: 'Automated Unit, GUI & 4-Tier E2E Suite',
      body: 'Verified with 165 unit tests, offscreen PySide6 GUI interaction tests, and a 4-tier E2E suite covering low-space reclamation, crash recovery, and APFS disk images.',
      code: 'python -m pytest tests/unit\npython tests/run_e2e_tests.py --tier all'
    }
  };
  var backdrop = document.getElementById('guide-backdrop');
  var drawerTitle = document.getElementById('drawer-title');
  var drawerMeta = document.getElementById('drawer-meta');
  var drawerBody = document.getElementById('drawer-body');
  var drawerClose = document.getElementById('drawer-close');
  var drawerPrev = document.getElementById('drawer-prev');
  var drawerNext = document.getElementById('drawer-next');
  var currentGuideKey = 'win32';
  var lastTrigger = null;

  function renderGuide(key) {
    var g = GUIDES[key];
    if (!g) return;
    currentGuideKey = key;
    drawerMeta.textContent = g.meta;
    drawerTitle.textContent = g.title;
    drawerBody.innerHTML = '';
    var p = document.createElement('p');
    p.textContent = g.body;
    var pre = document.createElement('pre');
    pre.textContent = g.code;
    drawerBody.appendChild(p);
    drawerBody.appendChild(pre);
  }
  function closeGuide() {
    backdrop.hidden = true;
    if (lastTrigger && lastTrigger.focus) lastTrigger.focus();
  }

  document.querySelectorAll('[data-guide]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      lastTrigger = btn;
      renderGuide(btn.getAttribute('data-guide'));
      backdrop.hidden = false;
      drawerClose.focus();
    });
  });
  if (drawerClose) drawerClose.addEventListener('click', closeGuide);
  if (backdrop) backdrop.addEventListener('click', function (e) { if (e.target === backdrop) closeGuide(); });
  if (drawerPrev) drawerPrev.addEventListener('click', function () {
    var i = GUIDE_KEYS.indexOf(currentGuideKey);
    renderGuide(GUIDE_KEYS[(i - 1 + GUIDE_KEYS.length) % GUIDE_KEYS.length]);
  });
  if (drawerNext) drawerNext.addEventListener('click', function () {
    var i = GUIDE_KEYS.indexOf(currentGuideKey);
    renderGuide(GUIDE_KEYS[(i + 1) % GUIDE_KEYS.length]);
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') {
      if (backdrop && !backdrop.hidden) { closeGuide(); return; }
      if (drawer && !drawer.hidden && menuBtn) {
        drawer.hidden = true;
        menuBtn.setAttribute('aria-expanded', 'false');
        menuBtn.focus();
      }
    }
    if (e.key === 'Tab' && backdrop && !backdrop.hidden) {
      var focusables = backdrop.querySelectorAll('button:not([disabled]), a[href]');
      if (!focusables.length) return;
      var first = focusables[0], last = focusables[focusables.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });

  /* 7. Download Platform Tabs & FAQ */
  var OS_TRUST_META = {
    windows: '<code>zeroextract.exe</code> · v0.3.2 · 40.1 MB (42,008,366 bytes)',
    macos: '<code>ZeroExtract-macOS-arm64.dmg</code> / <code>x86_64.dmg</code> · Ad-hoc signed preview',
    linux: '<code>pipx install git+https://github.com/yadavharshit448-png/ZeroExtract.git</code> · Python 3.9+'
  };
  document.querySelectorAll('.dl-tab').forEach(function (tab) {
    tab.addEventListener('click', function () {
      var os = tab.getAttribute('data-dl');
      document.querySelectorAll('.dl-tab').forEach(function (t) {
        var on = t === tab;
        t.classList.toggle('is-active', on);
        t.setAttribute('aria-selected', String(on));
        t.setAttribute('tabindex', on ? '0' : '-1');
      });
      ['windows', 'macos', 'linux'].forEach(function (p) {
        var el = document.getElementById('dl-panel-' + p);
        if (el) el.hidden = p !== os;
      });
      var metaEl = document.getElementById('release-asset-meta');
      if (metaEl && OS_TRUST_META[os]) metaEl.innerHTML = OS_TRUST_META[os];
    });
  });

  document.querySelectorAll('.faq-q').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var item = btn.closest('.faq-item');
      var ans = item.querySelector('.faq-a');
      var open = item.classList.toggle('is-open');
      btn.setAttribute('aria-expanded', String(open));
      ans.hidden = !open;
    });
  });

  /* 8. Full Atomic Live GitHub Release Metadata Sync */
  if (typeof window.fetch === 'function') {
    var REPO = 'yadavharshit448-png/ZeroExtract';
    fetch('https://api.github.com/repos/' + REPO + '/releases/latest', {
      headers: { Accept: 'application/vnd.github+json' }
    }).then(function (r) { return r && r.ok ? r.json() : null; }).then(function (data) {
      if (!data || typeof data.tag_name !== 'string' || !Array.isArray(data.assets)) return;
      var tag = data.tag_name.trim();
      if (!/^v?\d+\.\d+\.\d+$/.test(tag)) return;
      var vTag = tag.charAt(0) === 'v' ? tag : 'v' + tag;
      var base = 'https://github.com/' + REPO + '/releases/download/' + tag + '/';
      var assets = {};
      data.assets.forEach(function (a) {
        if (!a || a.browser_download_url !== base + a.name || !Number.isSafeInteger(a.size)) return;
        var m = typeof a.digest === 'string' && /^sha256:([a-f0-9]{64})$/i.exec(a.digest.trim());
        assets[a.name] = { url: a.browser_download_url, bytes: a.size, mb: (a.size / 1048576).toFixed(1) + ' MB', sha: m ? m[1].toLowerCase() : null };
      });
      var exe = assets['zeroextract.exe'];
      if (!exe) return;
      document.querySelectorAll('[data-release-version]').forEach(function (el) { el.textContent = vTag; });
      document.querySelectorAll('[data-release-download]').forEach(function (a) {
        var rec = assets[a.getAttribute('data-release-download')];
        if (rec) a.setAttribute('href', rec.url);
        a.hidden = !rec;
      });
      document.querySelectorAll('[data-release-details]').forEach(function (d) {
        d.hidden = !assets[d.getAttribute('data-release-details')];
      });
      var lbl = document.getElementById('download-exe-label');
      if (lbl) lbl.textContent = 'Download zeroextract.exe (' + exe.mb + ')';
      var meta = document.getElementById('release-asset-meta');
      if (meta) meta.innerHTML = '<code>zeroextract.exe</code> · ' + vTag + ' · ' + exe.mb + ' (' + exe.bytes.toLocaleString('en-US') + ' bytes)';
      var shaEl = document.getElementById('release-sha256');
      var shaBtn = document.getElementById('copy-sha-btn');
      if (shaEl) {
        if (exe.sha) { shaEl.textContent = exe.sha; if (shaBtn) shaBtn.hidden = false; }
        else { shaEl.textContent = 'Verify SHA-256 on GitHub Releases'; if (shaBtn) shaBtn.hidden = true; }
      }
      var term = document.querySelector('[data-release-terminal]');
      if (term) term.textContent = 'zeroextract ' + vTag + ' · CLI';
      var sub = document.querySelector('[data-release-warp-sub]');
      if (sub) sub.textContent = 'Download ZeroExtract ' + vTag + ' for Windows, macOS, or Linux. 100% offline, zero telemetry.';
      var leg = document.querySelector('[data-release-footer-legal]');
      if (leg) leg.textContent = 'ZeroExtract ' + vTag + ' · MIT License · Copyright 2026 Harshit Yadav';
    }).catch(function () {});
  }
})();

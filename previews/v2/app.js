/* ZeroExtract V2 — Kinetic Swiss Editorial Logic & Three.js r128 Wireframe Byte-Slicer */
(function () {
  'use strict';

  var reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* 1. Masthead Chapter Tracker, Scroll Reveals, Watermark Scroll & Mobile Menu */
  var readout = document.getElementById('chapter-readout');
  var watermark = document.getElementById('watermark-bg');
  var chapters = document.querySelectorAll('[data-chapter]');

  if (readout && 'IntersectionObserver' in window) {
    var chapObs = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) readout.textContent = entry.target.getAttribute('data-chapter');
      });
    }, { threshold: 0.25 });
    chapters.forEach(function (c) { chapObs.observe(c); });
  }

  var reveals = document.querySelectorAll('.swiss-reveal');
  if (!reducedMotion && 'IntersectionObserver' in window) {
    var revObs = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-revealed');
          revObs.unobserve(entry.target);
        }
      });
    }, { threshold: 0.1 });
    reveals.forEach(function (el) { revObs.observe(el); });
  } else {
    reveals.forEach(function (el) { el.classList.add('is-revealed'); });
  }

  if (watermark && !reducedMotion) {
    window.addEventListener('scroll', function () {
      watermark.style.transform = 'translateX(' + Math.max(-180, -window.scrollY * 0.14) + 'px)';
    }, { passive: true });
  }

  var menuBtn = document.getElementById('mast-menu-btn');
  var drawer = document.getElementById('mast-drawer');
  function closeMastDrawer() {
    if (!menuBtn || !drawer) return;
    menuBtn.setAttribute('aria-expanded', 'false');
    drawer.hidden = true;
  }
  if (menuBtn && drawer) {
    menuBtn.addEventListener('click', function () {
      var open = menuBtn.getAttribute('aria-expanded') === 'true';
      menuBtn.setAttribute('aria-expanded', String(!open));
      drawer.hidden = open;
    });
    drawer.querySelectorAll('a').forEach(function (a) {
      a.addEventListener('click', closeMastDrawer);
    });
  }

  /* 2. Three.js r128 Isometric Tail-to-Head Wireframe Byte-Slicer */
  (function initCad3D() {
    var viewport = document.getElementById('cad-viewport');
    var canvas = document.getElementById('cad-canvas');
    var fallback = document.getElementById('cad-fallback');
    var inspector = document.getElementById('cad-inspector');
    var scrubber = document.getElementById('cad-scrubber');
    var pctLabel = document.getElementById('cad-pct');
    var playBtn = document.getElementById('cad-play-btn');
    var resetBtn = document.getElementById('cad-reset-btn');
    var camBtns = document.querySelectorAll('[data-cad-cam]');
    var engineBtns = document.querySelectorAll('[data-cad-engine]');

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
    var w = viewport.clientWidth || 480;
    var h = viewport.clientHeight || 340;
    var camera = new THREE.PerspectiveCamera(38, w / h, 0.1, 100);
    camera.position.set(0, 2.5, 7.4);
    camera.lookAt(0, 0, 0);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(w, h, false);

    scene.add(new THREE.AmbientLight(0xffffff, 0.88));
    var dir = new THREE.DirectionalLight(0xffffff, 0.78);
    dir.position.set(4, 8, 5);
    scene.add(dir);

    var rig = new THREE.Group();
    scene.add(rig);

    /* Precision Datum Base Rail & Tick Marks */
    var datumRail = new THREE.Mesh(
      new THREE.BoxGeometry(5.6, 0.12, 2.3),
      new THREE.MeshStandardMaterial({ color: 0xeae5da, roughness: 0.7, metalness: 0.05 })
    );
    datumRail.position.y = -0.82;
    rig.add(datumRail);
    rig.add(new THREE.LineSegments(
      new THREE.EdgesGeometry(new THREE.BoxGeometry(5.6, 0.12, 2.3)),
      new THREE.LineBasicMaterial({ color: 0x121212 })
    )).position.y = -0.82;

    /* 16 Archive Byte Slices (Index 15 = Tail -> sweeps tail-to-head to 0!) */
    var slices = [];
    var sliceGeo = new THREE.BoxGeometry(0.24, 1.4, 1.85);
    var edgeGeo = new THREE.EdgesGeometry(sliceGeo);

    for (var i = 0; i < 16; i++) {
      var mat = new THREE.MeshStandardMaterial({
        color: 0xc93b00, roughness: 0.45, metalness: 0.05, transparent: true, opacity: 0.92
      });
      var box = new THREE.Mesh(sliceGeo, mat);
      box.position.set(-2.48 + i * 0.33, 0, 0);
      var edges = new THREE.LineSegments(edgeGeo, new THREE.LineBasicMaterial({ color: 0x121212 }));
      box.add(edges);
      var hexOff = '0x' + (i * 0x10000000).toString(16).toUpperCase().padStart(8, '0');
      var crc = '0x' + ((0x8F4C21B0 + i * 0x112347) >>> 0).toString(16).toUpperCase();
      box.userData = { idx: i, offset: hexOff, crc: crc, hoverBoost: 0 };
      rig.add(box);
      slices.push(box);
    }

    /* Clean Laser-Blade Cutter Frame (Perimeter LineLoop, NO diagonal X!) */
    var bladePts = [
      new THREE.Vector3(0, -0.9, -1.1),
      new THREE.Vector3(0, 1.05, -1.1),
      new THREE.Vector3(0, 1.05, 1.1),
      new THREE.Vector3(0, -0.9, 1.1)
    ];
    var bladeGeo = new THREE.BufferGeometry().setFromPoints(bladePts);
    var cutterBlade = new THREE.LineLoop(
      bladeGeo,
      new THREE.LineBasicMaterial({ color: 0xc93b00 })
    );
    rig.add(cutterBlade);

    var progress = 0.5;
    var playing = true;
    var cadEngine = 'truncate';
    var activeCam = 'iso';
    var dragging = false;
    var prev = { x: 0, y: 0 };
    var rotY = -0.45;
    var rotX = 0.22;
    var raycaster = new THREE.Raycaster();
    var pointer = new THREE.Vector2(-99, -99);
    var hoveredSlice = null;

    engineBtns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        cadEngine = btn.getAttribute('data-cad-engine');
        engineBtns.forEach(function (b) {
          var on = b === btn;
          b.classList.toggle('is-active', on);
          b.setAttribute('aria-pressed', String(on));
        });
        var rulerLabel = document.querySelector('.cad-ruler label');
        if (rulerLabel) rulerLabel.textContent = cadEngine === 'truncate' ? 'TAIL SWEEP' : 'SPARSE PUNCH';
        inspector.textContent = cadEngine === 'truncate'
          ? 'TAIL-TO-HEAD SWEEP · HOVER ANY SLICE FOR BYTE OFFSET & CRC32'
          : 'SPARSE HOLE-PUNCHING (-M0) · HOVER ANY SLICE FOR BYTE OFFSET & CRC32';
      });
    });

    camBtns.forEach(function (btn) {
      btn.addEventListener('pointerdown', function (e) { e.stopPropagation(); });
      btn.addEventListener('click', function () {
        var cam = btn.getAttribute('data-cad-cam');
        activeCam = cam;
        camBtns.forEach(function (b) {
          var on = b === btn;
          b.classList.toggle('is-active', on);
          b.setAttribute('aria-pressed', String(on));
        });
        if (cam === 'iso') { rotY = -0.45; rotX = 0.22; }
        else if (cam === 'front') { rotY = 0; rotX = 0.02; }
        else if (cam === 'top') { rotY = 0; rotX = 0.98; }
      });
    });

    scrubber.addEventListener('input', function () {
      progress = Number(scrubber.value) / 100;
      pctLabel.textContent = scrubber.value + '%';
      playing = false;
      playBtn.textContent = 'PLAY';
      playBtn.setAttribute('aria-pressed', 'true');
    });
    playBtn.addEventListener('click', function () {
      playing = !playing;
      playBtn.textContent = playing ? 'PAUSE' : 'PLAY';
      playBtn.setAttribute('aria-pressed', String(!playing));
    });
    resetBtn.addEventListener('click', function () {
      activeCam = 'iso';
      rotY = -0.45; rotX = 0.22;
      camBtns.forEach(function (b) {
        var on = b.getAttribute('data-cad-cam') === 'iso';
        b.classList.toggle('is-active', on);
        b.setAttribute('aria-pressed', String(on));
      });
    });

    viewport.addEventListener('pointerdown', function (e) {
      if (e.target && e.target.closest && e.target.closest('.cad-cam-bar')) return;
      dragging = true;
      prev = { x: e.clientX, y: e.clientY };
      if (viewport.setPointerCapture) viewport.setPointerCapture(e.pointerId);
    });
    viewport.addEventListener('pointerup', function () { dragging = false; });
    viewport.addEventListener('pointercancel', function () { dragging = false; });
    viewport.addEventListener('pointermove', function (e) {
      var r = viewport.getBoundingClientRect();
      pointer.x = ((e.clientX - r.left) / r.width) * 2 - 1;
      pointer.y = -((e.clientY - r.top) / r.height) * 2 + 1;
      if (dragging) {
        rotY += (e.clientX - prev.x) * 0.008;
        rotX = Math.max(-0.35, Math.min(1.05, rotX + (e.clientY - prev.y) * 0.006));
        prev = { x: e.clientX, y: e.clientY };
      }
    });
    viewport.addEventListener('pointerleave', function () {
      pointer.set(-99, -99);
      inspector.textContent = cadEngine === 'truncate'
        ? 'TAIL-TO-HEAD SWEEP · HOVER ANY SLICE FOR BYTE OFFSET & CRC32'
        : 'SPARSE HOLE-PUNCHING (-M0) · HOVER ANY SLICE FOR BYTE OFFSET & CRC32';
    });

    var last = performance.now();
    var inView = true;
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (entries) { inView = entries[0].isIntersecting; }, { threshold: 0.05 }).observe(viewport);
    }

    function frame(now) {
      var dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      if (inView) {
        if (playing) {
          progress += dt * 0.12;
          if (progress > 1) progress = 0.05;
          var pInt = Math.round(progress * 100);
          scrubber.value = String(pInt);
          pctLabel.textContent = pInt + '%';
        }

        /* Tail-to-head sweep (truncate) or head-to-tail sparse punch (sparse) */
        var completedCount = Math.floor(progress * 16);
        var activeIdx = Math.max(0, 15 - completedCount);
        var bladeCol = cadEngine === 'truncate' ? activeIdx : Math.min(15, completedCount);
        cutterBlade.position.x = -2.48 + bladeCol * 0.33;

        slices.forEach(function (s) {
          var idx = s.userData.idx;
          var targetScaleY = 0.92;
          var targetY = 0;
          var targetOp = 0.92;

          if (cadEngine === 'truncate') {
            /* Tail-to-head: idx > activeIdx are unpacked & truncated into low ghosted datum outlines;
             * idx === activeIdx lifts slightly as CRC32 verifies; idx < activeIdx remain orange archive tail.
             */
            if (idx > activeIdx) {
              s.material.color.setHex(0x047857);
              targetScaleY = 0.18;
              targetY = -0.62;
              targetOp = 0.32;
            } else if (idx === activeIdx) {
              s.material.color.setHex(0x047857);
              targetScaleY = 1.08;
              targetY = 0.14;
              targetOp = 0.98;
            } else {
              s.material.color.setHex(0xc93b00);
              targetScaleY = 0.92;
              targetY = 0;
              targetOp = 0.92;
            }
          } else {
            /* Sparse-Punch mode: alternating punched holes in RAR4 Store volumes */
            if (idx < completedCount) {
              s.material.color.setHex(0x047857);
              targetScaleY = 0.25;
              targetY = -0.55;
              targetOp = 0.35;
            } else if (idx === completedCount) {
              s.material.color.setHex(0x047857);
              targetScaleY = 1.05;
              targetY = 0.12;
              targetOp = 0.98;
            } else {
              s.material.color.setHex(0xc93b00);
            }
          }

          var boost = s.userData.hoverBoost || 0;
          s.scale.y += (targetScaleY + boost - s.scale.y) * 0.18;
          s.position.y += (targetY - s.position.y) * 0.18;
          s.material.opacity += (targetOp - s.material.opacity) * 0.18;
        });

        raycaster.setFromCamera(pointer, camera);
        var hits = raycaster.intersectObjects(slices);
        if (hoveredSlice && (!hits.length || hits[0].object !== hoveredSlice)) {
          hoveredSlice.userData.hoverBoost = 0;
          hoveredSlice = null;
        }
        if (hits.length > 0) {
          hoveredSlice = hits[0].object;
          hoveredSlice.userData.hoverBoost = 0.24;
          var d = hoveredSlice.userData;
          var st = cadEngine === 'truncate'
            ? (d.idx > activeIdx ? 'EXTRACTED & TAIL TRUNCATED' : (d.idx === activeIdx ? 'CRC32 VERIFYING' : 'ARCHIVE QUEUED'))
            : (d.idx < completedCount ? 'SPARSE HOLE PUNCHED' : 'VOLUME STREAMING');
          inspector.textContent = 'SLICE #' + String(d.idx + 1).padStart(2, '0') + ' · OFFSET ' + d.offset + ' · CRC32 ' + d.crc + ' · ' + st;
        }

        if (playing && activeCam === 'iso' && !dragging) rotY += dt * 0.05;
        rig.rotation.y += (rotY - rig.rotation.y) * 0.12;
        rig.rotation.x += (rotX - rig.rotation.x) * 0.12;
        renderer.render(scene, camera);
      }
      requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);

    window.addEventListener('resize', function () {
      var nw = viewport.clientWidth || 480;
      var nh = viewport.clientHeight || 340;
      camera.aspect = nw / nh;
      camera.updateProjectionMatrix();
      renderer.setSize(nw, nh, false);
    });
  })();

  /* 3. Split Diff Playground + Interactive 64-Cluster Grid */
  (function initDiffLab() {
    var clusterGrid = document.getElementById('cluster-grid');
    var clusterReadout = document.getElementById('cluster-readout');
    var engineBadge = document.getElementById('cluster-engine-badge');
    var cells = [];
    var arcGB = 100, freeGB = 12, pct = 56;
    var activeName = 'Game_Backup_100GB.zip';
    var activeReclaimVerb = 'reclaimed from archive tail';
    var activeArcLabel = 'REMAINING ARCHIVE TAIL';

    function describeCell(idx) {
      var total = arcGB + freeGB;
      var gbPerCell = total / 64;
      var start = (idx * gbPerCell).toFixed(1);
      var end = ((idx + 1) * gbPerCell).toFixed(1);
      var cls = cells[idx].className;
      var state = cls.indexOf('is-ext') >= 0 ? 'EXTRACTED OUTPUT (VERIFIED)' : (cls.indexOf('is-arc') >= 0 ? activeArcLabel : 'FREE HEADROOM');
      clusterReadout.textContent = 'CLUSTER #' + String(idx + 1).padStart(2, '0') + ' · ' + start + '–' + end + ' GB · ' + state;
    }

    for (var i = 0; i < 64; i++) {
      (function (idx) {
        var c = document.createElement('button');
        c.type = 'button';
        c.className = 'cluster-cell';
        c.setAttribute('aria-label', 'Cluster ' + (idx + 1));
        c.addEventListener('mouseenter', function () { describeCell(idx); });
        c.addEventListener('focus', function () { describeCell(idx); });
        clusterGrid.appendChild(c);
        cells.push(c);
      })(i);
    }

    var arcSlider = document.getElementById('diff-arc-slider');
    var freeSlider = document.getElementById('diff-free-slider');
    var progSlider = document.getElementById('diff-prog-slider');
    var arcVal = document.getElementById('diff-arc-val');
    var freeVal = document.getElementById('diff-free-val');
    var progVal = document.getElementById('diff-prog-val');
    var fileLabel = document.getElementById('cluster-file-label');

    function renderDiff() {
      var total = arcGB + freeGB;
      var extGB = (arcGB * pct) / 100;
      var remArcGB = Math.max(0, arcGB - extGB);
      var failPct = Math.min(100, Math.round((freeGB / arcGB) * 100));

      arcVal.textContent = arcGB + ' GB';
      freeVal.textContent = freeGB + ' GB';
      progVal.textContent = pct + '%';
      fileLabel.textContent = 'DISK CLUSTER MAP · ' + activeName;

      var writtenBeforeCrash = Math.min(extGB, freeGB);
      var deficit = Math.max(0, extGB - freeGB);

      document.getElementById('std-arc-gb').textContent = arcGB.toFixed(1) + ' GB';
      document.getElementById('std-ext-gb').textContent = writtenBeforeCrash.toFixed(1) + ' GB / ' + extGB.toFixed(1) + ' GB';
      document.getElementById('std-arc-fill').style.width = ((arcGB / total) * 100).toFixed(1) + '%';
      document.getElementById('std-ext-fill').style.width = ((writtenBeforeCrash / total) * 100).toFixed(1) + '%';
      document.getElementById('std-deficit-fill').style.width = ((deficit / total) * 100).toFixed(1) + '%';

      var stdFail = extGB > freeGB;
      var stdBadge = document.getElementById('std-badge');
      var stdVerdict = document.getElementById('std-verdict');
      if (stdFail) {
        stdBadge.textContent = 'CRASHED AT ' + failPct + '%';
        stdBadge.className = 'status-tag tag-fail';
        stdVerdict.textContent = 'DISK FULL ERROR at ' + freeGB.toFixed(1) + ' GB: Needs ' + Math.max(1, Math.ceil(arcGB - freeGB)) + ' GB extra space before deleting original archive.';
        stdVerdict.className = 'diff-verdict verdict-fail';
      } else {
        stdBadge.textContent = 'WITHIN FREE';
        stdBadge.className = 'status-tag tag-ok';
        stdVerdict.textContent = 'Currently fits because output (' + extGB.toFixed(1) + ' GB) has not exceeded ' + freeGB + ' GB free space yet.';
        stdVerdict.className = 'diff-verdict verdict-ok';
      }

      document.getElementById('zx-arc-gb').textContent = remArcGB.toFixed(1) + ' GB';
      document.getElementById('zx-ext-gb').textContent = extGB.toFixed(1) + ' GB';
      document.getElementById('zx-arc-fill').style.width = ((remArcGB / total) * 100).toFixed(1) + '%';
      document.getElementById('zx-ext-fill').style.width = ((extGB / total) * 100).toFixed(1) + '%';
      document.getElementById('zx-verdict').textContent = freeGB.toFixed(1) + ' GB free space preserved continuously. ' + extGB.toFixed(1) + ' GB ' + activeReclaimVerb + '.';

      var usedClusters = Math.round((arcGB / total) * 64);
      var extClusters = Math.round((extGB / total) * 64);
      for (var k = 0; k < 64; k++) {
        cells[k].className = 'cluster-cell' + (k < extClusters ? ' is-ext' : (k < usedClusters ? ' is-arc' : ''));
      }
    }

    document.querySelectorAll('.chip-swiss').forEach(function (chip) {
      chip.addEventListener('click', function () {
        document.querySelectorAll('.chip-swiss').forEach(function (c) {
          c.classList.toggle('is-active', c === chip);
          c.setAttribute('aria-pressed', String(c === chip));
        });
        arcGB = Number(chip.getAttribute('data-sc-arc'));
        freeGB = Number(chip.getAttribute('data-sc-free'));
        activeName = chip.getAttribute('data-sc-name');
        var eng = chip.getAttribute('data-sc-engine');
        engineBadge.textContent = eng;
        if (eng.indexOf('SPARSE') >= 0) {
          activeReclaimVerb = 'punched & unlinked across RAR4 Store parts';
          activeArcLabel = 'REMAINING RAR4 STORE SLICES';
        } else if (eng.indexOf('SLICE') >= 0) {
          activeReclaimVerb = 'freed by unlinking finished split ZIP volumes';
          activeArcLabel = 'REMAINING SPLIT VOLUMES';
        } else {
          activeReclaimVerb = 'reclaimed from archive tail';
          activeArcLabel = 'REMAINING ARCHIVE TAIL';
        }
        arcSlider.value = String(arcGB);
        freeSlider.value = String(freeGB);
        renderDiff();
      });
    });

    function onManualSlide() {
      document.querySelectorAll('.chip-swiss').forEach(function (c) {
        c.classList.remove('is-active');
        c.setAttribute('aria-pressed', 'false');
      });
      activeName = 'Custom_Archive_' + arcGB + 'GB.zip';
      engineBadge.textContent = 'ZIP64 · TAIL TRUNCATE';
      activeReclaimVerb = 'reclaimed from archive tail';
      activeArcLabel = 'REMAINING ARCHIVE TAIL';
      renderDiff();
    }
    arcSlider.addEventListener('input', function () { arcGB = Number(arcSlider.value); onManualSlide(); });
    freeSlider.addEventListener('input', function () { freeGB = Number(freeSlider.value); onManualSlide(); });
    progSlider.addEventListener('input', function () { pct = Number(progSlider.value); renderDiff(); });
    renderDiff();
  })();

  /* 4. Blueprint GUI Ticker, Interactive Context Menu, CLI Tabs, Drawer, OS Tabs, FAQ & Live Sync */
  var bpPct = 63;
  var bpPaused = reducedMotion;
  var bpDryMode = false;
  var bpFill = document.getElementById('bp-gui-fill');
  var bpSavedVal = document.getElementById('bp-gui-saved-val');
  var bpStatus = document.getElementById('bp-gui-status');
  var bpTarget = document.getElementById('bp-gui-target');
  var bpToggle = document.getElementById('bp-gui-toggle');
  var bpCard = document.querySelector('.bp-card');
  var bpInView = true;

  var CTX_PREVIEW = {
    open: { status: 'DESKTOP APP · ARCHIVE LOADED', target: 'D:\\Games\\Game_Backup', dry: false },
    dialog: { status: 'DESKTOP APP · CHOOSE DESTINATION DIALOG', target: 'Select output folder...', dry: false },
    folder: { status: 'DESKTOP APP · EXTRACTING IN PLACE', target: 'D:\\Downloads\\Game_Backup_50GB\\', dry: false },
    here: { status: 'DESKTOP APP · EXTRACT HERE (NO EXTRA SPACE)', target: 'D:\\Downloads\\', dry: false },
    dry: { status: 'PREFLIGHT DRY-RUN · 0 BYTES WRITTEN', target: 'Simulation only (archive untouched)', dry: true }
  };
  document.querySelectorAll('.ctx-btn').forEach(function (btn) {
    btn.addEventListener('click', function () {
      document.querySelectorAll('.ctx-btn').forEach(function (b) { b.classList.toggle('is-hi', b === btn); });
      var info = CTX_PREVIEW[btn.getAttribute('data-ctx')];
      if (info && bpStatus && bpTarget) {
        bpStatus.textContent = info.status;
        bpTarget.textContent = info.target;
        bpDryMode = info.dry;
        if (bpDryMode) {
          if (bpFill) bpFill.style.width = '0%';
          if (bpSavedVal) bpSavedVal.textContent = '0.00 GB (Dry-Run)';
        } else if (bpFill && bpSavedVal) {
          bpFill.style.width = bpPct + '%';
          bpSavedVal.textContent = ((bpPct / 100) * 50).toFixed(2) + ' GB';
        }
      }
    });
  });

  if (bpToggle) {
    bpToggle.addEventListener('click', function () {
      bpPaused = !bpPaused;
      bpToggle.textContent = bpPaused ? 'RESUME' : 'PAUSE';
      bpToggle.setAttribute('aria-pressed', String(bpPaused));
    });
  }
  if ('IntersectionObserver' in window && bpCard) {
    new IntersectionObserver(function (e) { bpInView = e[0].isIntersecting; }, { threshold: 0.05 }).observe(bpCard);
  }
  setInterval(function () {
    if (bpPaused || bpDryMode || !bpInView || !bpFill || !bpSavedVal) return;
    bpPct = bpPct >= 100 ? 12 : bpPct + 1;
    bpFill.style.width = bpPct + '%';
    bpSavedVal.textContent = ((bpPct / 100) * 50).toFixed(2) + ' GB';
  }, 150);

  function wireTablistKeys(sel) {
    var tabs = Array.prototype.slice.call(document.querySelectorAll(sel));
    tabs.forEach(function (t, i) {
      t.addEventListener('keydown', function (e) {
        if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
          e.preventDefault();
          var next = e.key === 'ArrowRight' ? (i + 1) % tabs.length : (i - 1 + tabs.length) % tabs.length;
          tabs[next].focus();
          tabs[next].click();
        }
      });
    });
  }
  wireTablistKeys('.cli-s-tab');
  wireTablistKeys('.os-s-tab');

  var SCLI = {
    extract: {
      cmd: 'zeroextract "D:\\Downloads\\GameArchive.zip" -o "D:\\Games\\GameArchive"',
      out: '[INFO] Running 0-byte preflight verification...\n[INFO] Extracting via reverse tail-truncation...\n[INFO] Extraction complete. Exit code: 0'
    },
    dry: {
      cmd: 'zeroextract GameArchive.zip --dry-run',
      out: '[INFO] [Preflight] GameArchive.zip | Budget: within budget\n[INFO] Zero files written, archive untouched.'
    },
    pw: {
      cmd: 'zeroextract EncryptedBackup.rar -p "my-secret" -o Restore',
      out: '[INFO] Preflight passed. Extracting RAR with source retention...\n[INFO] Extracted 64 files cleanly.'
    },
    rec: {
      cmd: 'zeroextract CutOffDownload.zip --recover -o Recovered',
      out: '[INFO] Scanning unambiguous Local File Headers...\n[INFO] Verified 18 intact entries in memory.'
    }
  };
  document.querySelectorAll('.cli-s-tab').forEach(function (tab) {
    tab.addEventListener('click', function () {
      var d = SCLI[tab.getAttribute('data-scli')];
      document.querySelectorAll('.cli-s-tab').forEach(function (t) {
        var on = t === tab;
        t.classList.toggle('is-active', on);
        t.setAttribute('aria-selected', String(on));
        t.setAttribute('tabindex', on ? '0' : '-1');
      });
      document.getElementById('bp-cli-cmd').textContent = d.cmd;
      document.getElementById('bp-cli-out').textContent = d.out;
    });
  });

  function wireCopy(btnId, srcId, def) {
    var b = document.getElementById(btnId), s = document.getElementById(srcId);
    if (!b || !s) return;
    b.addEventListener('click', function () {
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(s.textContent.trim()).catch(function () {});
      b.textContent = 'COPIED';
      setTimeout(function () { b.textContent = def; }, 1400);
    });
  }
  wireCopy('bp-copy-cli', 'bp-cli-cmd', 'COPY');
  wireCopy('copy-sha-btn', 'release-sha256', 'COPY SHA-256');
  wireCopy('copy-linux-btn', 'linux-cmd-text', 'COPY');

  var SPECS = {
    win32: {
      title: 'Win32 FSCTL_SET_ZERO_DATA & SetEndOfFile',
      body: 'Truncates single ZIP tails with SetEndOfFile after CRC32 verification and punches 64 KiB-aligned NTFS/ReFS sparse holes on RAR4 Store volumes.',
      code: 'DeviceIoControl(handle, FSCTL_SET_ZERO_DATA, &range, ...);\nSetEndOfFile(handle);'
    },
    linux: {
      title: 'POSIX fallocate(PUNCH_HOLE) & ftruncate',
      body: 'Deallocates ext4/XFS/Btrfs extents via fallocate(FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE) or macOS F_PUNCHHOLE, and shrinks single ZIP tails via ftruncate(2).',
      code: 'fallocate(fd, FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE, off, len);\nftruncate(fd, new_tail);'
    },
    tests: {
      title: 'Automated Unit, Offscreen GUI & 4-Tier E2E Suite',
      body: 'Automated unit test suite + offscreen PySide6 GUI tests + 4-tier E2E coverage across Windows, Ubuntu, and macOS 15 APFS.',
      code: 'python -m pytest tests/unit\npython tests/run_e2e_tests.py --tier all'
    }
  };
  var sBackdrop = document.getElementById('spec-backdrop');
  var sTitle = document.getElementById('spec-title');
  var sBody = document.getElementById('spec-body');
  var sClose = document.getElementById('spec-close');
  var sLast = null;

  document.querySelectorAll('[data-spec]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var d = SPECS[btn.getAttribute('data-spec')];
      if (!d) return;
      sLast = btn;
      sTitle.textContent = d.title;
      sBody.innerHTML = '';
      var p = document.createElement('p'); p.textContent = d.body;
      var pre = document.createElement('pre'); pre.textContent = d.code;
      sBody.appendChild(p); sBody.appendChild(pre);
      sBackdrop.hidden = false;
      document.body.classList.add('drawer-locked');
      sClose.focus();
    });
  });
  function closeSpec() {
    sBackdrop.hidden = true;
    document.body.classList.remove('drawer-locked');
    if (sLast && sLast.focus) sLast.focus();
  }
  if (sClose) sClose.addEventListener('click', closeSpec);
  if (sBackdrop) sBackdrop.addEventListener('click', function (e) { if (e.target === sBackdrop) closeSpec(); });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') {
      if (!sBackdrop.hidden) { closeSpec(); return; }
      if (drawer && !drawer.hidden && menuBtn) { closeMastDrawer(); menuBtn.focus(); }
    }
    if (e.key === 'Tab' && !sBackdrop.hidden) {
      var f = sBackdrop.querySelectorAll('button:not([disabled]), a[href]');
      if (!f.length) return;
      if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
      else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
    }
  });

  document.querySelectorAll('.faq-s-btn').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var item = btn.closest('.faq-s-item');
      var ans = item.querySelector('.faq-s-ans');
      var open = item.classList.toggle('is-open');
      btn.setAttribute('aria-expanded', String(open));
      ans.hidden = !open;
      btn.querySelector('.faq-plus').textContent = open ? '-' : '+';
    });
  });

  document.querySelectorAll('.os-s-tab').forEach(function (tab) {
    tab.addEventListener('click', function () {
      var os = tab.getAttribute('data-os');
      document.querySelectorAll('.os-s-tab').forEach(function (t) {
        var on = t === tab;
        t.classList.toggle('is-active', on);
        t.setAttribute('aria-selected', String(on));
        t.setAttribute('tabindex', on ? '0' : '-1');
      });
      ['windows', 'macos', 'linux'].forEach(function (p) {
        document.getElementById('os-panel-' + p).hidden = p !== os;
      });
    });
  });

  /* Full Atomic Live GitHub Release Metadata Sync */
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
      document.querySelectorAll('[data-release-size]').forEach(function (el) {
        var rec = assets[el.getAttribute('data-release-size')];
        el.textContent = rec ? ' · ' + rec.mb : '';
      });
      document.querySelectorAll('[data-release-digest]').forEach(function (el) {
        var rec = assets[el.getAttribute('data-release-digest')];
        el.textContent = rec && rec.sha ? 'SHA-256 ' + rec.sha : 'Verify SHA-256 on GitHub Releases';
      });
      var lbl = document.getElementById('download-exe-label');
      if (lbl) lbl.textContent = 'DOWNLOAD ZEROEXTRACT.EXE (' + exe.mb + ')';
      var meta = document.getElementById('release-asset-meta');
      if (meta) meta.innerHTML = '<code>zeroextract.exe</code> · ' + vTag + ' · ' + exe.mb + ' (' + exe.bytes.toLocaleString('en-US') + ' bytes)';
      var shaEl = document.getElementById('release-sha256');
      if (shaEl) shaEl.textContent = exe.sha || 'Verify SHA-256 on GitHub Releases';
      var term = document.querySelector('[data-release-terminal]');
      if (term) term.textContent = 'ZEROEXTRACT ' + vTag + ' · CLI';
      var leg = document.querySelector('[data-release-footer-legal]');
      if (leg) leg.textContent = 'ZeroExtract ' + vTag + ' · MIT License · Copyright 2026 Harshit Yadav';
    }).catch(function () {});
  }
})();

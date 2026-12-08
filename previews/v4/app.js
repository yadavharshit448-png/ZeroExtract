/* ZeroExtract V4 — Tactile Atelier Logic & Three.js r128 Dual-Layer Storage Platter */
(function () {
  'use strict';

  var reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* 1. Sliding Capsule Nav Pill, Mobile Drawer & Scroll Reveals */
  var nav = document.getElementById('at-nav');
  var slider = document.getElementById('nav-pill-slider');
  if (nav && slider) {
    nav.querySelectorAll('a').forEach(function (link) {
      link.addEventListener('mouseenter', function () {
        slider.style.width = link.offsetWidth + 'px';
        slider.style.transform = 'translateX(' + (link.offsetLeft - 4) + 'px)';
        slider.style.opacity = '1';
      });
    });
    nav.addEventListener('mouseleave', function () { slider.style.opacity = '0'; });
  }

  var menuBtn = document.getElementById('at-menu-btn');
  var drawer = document.getElementById('at-drawer');
  function closeAtDrawer() {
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
    drawer.querySelectorAll('a').forEach(function (a) { a.addEventListener('click', closeAtDrawer); });
  }

  var reveals = document.querySelectorAll('.at-reveal');
  if (!reducedMotion && 'IntersectionObserver' in window) {
    var obs = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { e.target.classList.add('is-revealed'); obs.unobserve(e.target); }
      });
    }, { threshold: 0.08 });
    reveals.forEach(function (el) { obs.observe(el); });
  } else {
    reveals.forEach(function (el) { el.classList.add('is-revealed'); });
  }

  /* 2. Three.js r128 Dual-Layer Tactile Storage Capsule Platter */
  (function initPlatter3D() {
    var viewport = document.getElementById('platter-viewport');
    var canvas = document.getElementById('platter-canvas');
    var fallback = document.getElementById('platter-fallback');
    var tooltip = document.getElementById('platter-tooltip');
    var pExt = document.getElementById('p-ext');
    var pArc = document.getElementById('p-arc');
    var pFree = document.getElementById('p-free');
    var unpackBtn = document.getElementById('p-unpack-btn');
    var scrub = document.getElementById('p-scrub');
    var camBtns = document.querySelectorAll('[data-pcam]');

    if (!viewport || !canvas || typeof window.THREE === 'undefined') {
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
    var w = viewport.clientWidth || 500;
    var h = viewport.clientHeight || 340;
    var camera = new THREE.PerspectiveCamera(40, w / h, 0.1, 100);
    var camTargetPos = new THREE.Vector3(0, 3.2, 6.2);
    camera.position.copy(camTargetPos);
    camera.lookAt(0, 0, 0);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(w, h, false);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;

    scene.add(new THREE.HemisphereLight(0xfaf7f0, 0x0f1f1c, 0.9));
    var keyLight = new THREE.DirectionalLight(0xfff7ed, 1.05);
    keyLight.position.set(4, 7, 5);
    scene.add(keyLight);
    var mintRim = new THREE.DirectionalLight(0x10b981, 0.65);
    mintRim.position.set(-5, 3, -4);
    scene.add(mintRim);

    var rig = new THREE.Group();
    scene.add(rig);

    /* Chamfered Metallic Platter Disc + Jade Halo Rim */
    var disc = new THREE.Mesh(
      new THREE.CylinderGeometry(2.7, 2.82, 0.24, 48),
      new THREE.MeshStandardMaterial({ color: 0x1e3832, metalness: 0.5, roughness: 0.32 })
    );
    disc.position.y = -0.68;
    rig.add(disc);

    var rimRing = new THREE.Mesh(
      new THREE.TorusGeometry(2.74, 0.04, 12, 64),
      new THREE.MeshStandardMaterial({ color: 0x10b981, emissive: 0x064e3b, metalness: 0.3, roughness: 0.2 })
    );
    rimRing.rotation.x = Math.PI / 2;
    rimRing.position.y = -0.55;
    rig.add(rimRing);

    /* Central SSD Controller Core + Rotating Telemetry Ring */
    var hubGroup = new THREE.Group();
    var hubBase = new THREE.Mesh(
      new THREE.CylinderGeometry(0.68, 0.78, 0.32, 32),
      new THREE.MeshStandardMaterial({ color: 0xfaf7f0, roughness: 0.25, metalness: 0.25 })
    );
    hubBase.position.y = -0.4;
    hubGroup.add(hubBase);

    var hubCap = new THREE.Mesh(
      new THREE.CylinderGeometry(0.45, 0.62, 0.16, 32),
      new THREE.MeshStandardMaterial({ color: 0x10b981, emissive: 0x047857, emissiveIntensity: 0.5, roughness: 0.2 })
    );
    hubCap.position.y = -0.18;
    hubGroup.add(hubCap);

    var hubRing = new THREE.Mesh(
      new THREE.TorusGeometry(0.88, 0.025, 8, 48),
      new THREE.MeshBasicMaterial({ color: 0xfb923c, transparent: true, opacity: 0.75 })
    );
    hubRing.rotation.x = Math.PI / 2;
    hubRing.position.y = -0.35;
    hubGroup.add(hubRing);
    rig.add(hubGroup);

    /* Helper: r128-safe capsule (Cylinder + 2 Spheres) */
    function makeCapsule(colorHex, radius, bodyH, transparent) {
      var g = new THREE.Group();
      var mat = new THREE.MeshStandardMaterial({
        color: colorHex, roughness: 0.22, metalness: 0.16,
        transparent: Boolean(transparent), opacity: transparent ? 0.9 : 1
      });
      var cyl = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius, bodyH, 18), mat);
      var topS = new THREE.Mesh(new THREE.SphereGeometry(radius, 18, 12), mat);
      topS.position.y = bodyH * 0.5;
      var botS = new THREE.Mesh(new THREE.SphereGeometry(radius, 18, 12), mat);
      botS.position.y = -bodyH * 0.5;
      g.add(cyl, topS, botS);
      return { group: g, mat: mat, meshes: [cyl, topS, botS] };
    }

    /* 12 Dual-Layer Stations:
     * Outer Translucent Archive Block (tangerine) shrinks & sinks away as chunk finishes,
     * while Inner Mint Jade Unpacked Core rises smoothly into place!
     */
    var stations = [];
    var hitTargets = [];
    for (var i = 0; i < 12; i++) {
      var angle = (i / 12) * Math.PI * 2;
      var rad = 1.72;
      var station = new THREE.Group();
      station.position.set(Math.cos(angle) * rad, -0.04, Math.sin(angle) * rad);

      var archiveCap = makeCapsule(0xea580c, 0.27, 0.62, true);
      var unpackedCap = makeCapsule(0x10b981, 0.19, 0.66, false);
      unpackedCap.group.scale.setScalar(0.01);

      station.add(archiveCap.group);
      station.add(unpackedCap.group);
      station.userData = {
        idx: i,
        name: 'Game_Part_' + String(i + 1).padStart(2, '0') + '.pak',
        archiveCap: archiveCap,
        unpackedCap: unpackedCap
      };
      rig.add(station);
      stations.push(station);

      archiveCap.meshes.concat(unpackedCap.meshes).forEach(function (m) {
        m.userData.station = station;
        hitTargets.push(m);
      });
    }

    /* 90 Ambient Golden/Mint Motes */
    var mCount = 90;
    var mGeo = new THREE.BufferGeometry();
    var mPos = new Float32Array(mCount * 3);
    for (var m = 0; m < mCount; m++) {
      var r = 0.8 + Math.random() * 2.2;
      var a = Math.random() * Math.PI * 2;
      mPos[m * 3] = Math.cos(a) * r;
      mPos[m * 3 + 1] = -0.2 + Math.random() * 1.6;
      mPos[m * 3 + 2] = Math.sin(a) * r;
    }
    mGeo.setAttribute('position', new THREE.BufferAttribute(mPos, 3));
    var motes = new THREE.Points(mGeo, new THREE.PointsMaterial({ color: 0x6ee7b7, size: 0.045, transparent: true, opacity: 0.6 }));
    rig.add(motes);

    var progress = 0.48;
    var unpacking = false;
    var activeCam = 'iso';
    var dragging = false;
    var prev = { x: 0, y: 0 };
    var rotY = 0.25;
    var rotX = 0.08;
    var targetRotX = 0.08;
    var raycaster = new THREE.Raycaster();
    var pointer = new THREE.Vector2(-99, -99);

    function syncReadouts() {
      var ext = Math.round(progress * 100);
      var rem = Math.max(0, 100 - ext);
      pExt.textContent = ext + ' GB';
      pArc.textContent = rem + ' GB';
      pFree.textContent = '12.0 GB';
      scrub.value = String(ext);
      scrub.setAttribute('aria-valuetext', ext + '% unpacked');
    }

    camBtns.forEach(function (btn) {
      btn.addEventListener('pointerdown', function (e) { e.stopPropagation(); });
      btn.addEventListener('click', function () {
        activeCam = btn.getAttribute('data-pcam');
        camBtns.forEach(function (b) {
          var on = b === btn;
          b.classList.toggle('is-active', on);
          b.setAttribute('aria-pressed', String(on));
        });
        if (activeCam === 'iso') { camTargetPos.set(0, 3.2, 6.2); targetRotX = 0.08; }
        else if (activeCam === 'side') { camTargetPos.set(0, 1.15, 6.7); targetRotX = 0.02; }
        else if (activeCam === 'top') { camTargetPos.set(0, 6.5, 0.9); targetRotX = 0; }
        if (reducedMotion) {
          camera.position.copy(camTargetPos);
          camera.lookAt(0, 0, 0);
          renderer.render(scene, camera);
        }
      });
    });

    unpackBtn.addEventListener('click', function () {
      if (unpacking) return;
      unpacking = true;
      progress = 0;
      unpackBtn.textContent = 'Unpacking...';
    });

    scrub.addEventListener('input', function () {
      unpacking = false;
      unpackBtn.textContent = 'Simulate 100 GB Unpack';
      progress = Number(scrub.value) / 100;
      syncReadouts();
    });

    viewport.addEventListener('pointerdown', function (e) {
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
        rotY += (e.clientX - prev.x) * 0.009;
        targetRotX = Math.max(-0.3, Math.min(0.6, targetRotX + (e.clientY - prev.y) * 0.005));
        prev = { x: e.clientX, y: e.clientY };
      }
    });
    viewport.addEventListener('pointerleave', function () {
      pointer.set(-99, -99);
      tooltip.hidden = true;
    });

    var last = performance.now();
    var inView = true;
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (e) { inView = e[0].isIntersecting; }, { threshold: 0.05 }).observe(viewport);
    }

    function updateStations(dt) {
      if (unpacking) {
        progress += dt * 0.28;
        if (progress >= 1) {
          progress = 1;
          unpacking = false;
          unpackBtn.textContent = 'Simulate 100 GB Unpack';
        }
        syncReadouts();
      }

      var splitIdx = progress * 12;
      hubRing.rotation.z += dt * 1.2;
      hubCap.scale.y = 0.6 + progress * 0.8;

      stations.forEach(function (st) {
        var idx = st.userData.idx;
        var done = idx < splitIdx;
        var arc = st.userData.archiveCap;
        var unp = st.userData.unpackedCap;

        /* Archive shell shrinks & fades into a faint floor ring when reclaimed */
        var targetArcScaleY = done ? 0.08 : 1.0;
        var targetArcY = done ? -0.45 : 0;
        var targetArcOp = done ? 0.18 : 0.92;
        arc.group.scale.y += (targetArcScaleY - arc.group.scale.y) * 0.16;
        arc.group.position.y += (targetArcY - arc.group.position.y) * 0.16;
        arc.mat.opacity += (targetArcOp - arc.mat.opacity) * 0.16;

        /* Unpacked mint core rises smoothly when done */
        var targetUnpScale = done ? 1.0 : 0.02;
        var targetUnpY = done ? 0.08 + Math.sin(performance.now() * 0.003 + idx) * 0.05 : -0.4;
        var s = unp.group.scale.x + (targetUnpScale - unp.group.scale.x) * 0.16;
        unp.group.scale.setScalar(s);
        unp.group.position.y += (targetUnpY - unp.group.position.y) * 0.16;
      });

      var mArr = mGeo.attributes.position.array;
      for (var k = 0; k < mCount; k++) {
        mArr[k * 3 + 1] += dt * 0.35;
        if (mArr[k * 3 + 1] > 1.5) mArr[k * 3 + 1] = -0.35;
      }
      mGeo.attributes.position.needsUpdate = true;

      raycaster.setFromCamera(pointer, camera);
      var hits = raycaster.intersectObjects(hitTargets);
      if (hits.length > 0) {
        var stHit = hits[0].object.userData.station;
        var isDone = stHit.userData.idx < splitIdx;
        tooltip.hidden = false;
        tooltip.textContent = stHit.userData.name + ' · ' + (isDone ? 'Unpacked & Archive Freed' : 'Archive Queued');
      } else {
        tooltip.hidden = true;
      }
    }

    updateStations(0);
    renderer.render(scene, camera);

    function loop(now) {
      var dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      if (inView && !reducedMotion) {
        updateStations(dt);
        if (!dragging) rotY += dt * 0.16;
        rotX += (targetRotX - rotX) * 0.12;
        rig.rotation.y += (rotY - rig.rotation.y) * 0.12;
        rig.rotation.x = rotX;
        camera.position.lerp(camTargetPos, 0.1);
        camera.lookAt(0, 0, 0);
        renderer.render(scene, camera);
      }
      requestAnimationFrame(loop);
    }
    if (!reducedMotion) requestAnimationFrame(loop);

    function resizePlatter() {
      var nw = viewport.clientWidth || 500;
      var nh = viewport.clientHeight || 340;
      camera.aspect = nw / nh;
      camera.updateProjectionMatrix();
      renderer.setSize(nw, nh, false);
      if (reducedMotion) renderer.render(scene, camera);
    }
    window.addEventListener('resize', resizePlatter);
    if ('ResizeObserver' in window) new ResizeObserver(resizePlatter).observe(viewport);
    syncReadouts();
  })();

  /* 3. Interactive File Diagnostic Wizard (Factual Bars + Clean Replay) */
  var WIZ_DATA = {
    zip: {
      reclaim: true,
      badge: 'Frees Space In-Place',
      demoName: 'Example: 80 GB Download on 10 GB Free',
      title: 'Single .ZIP & Large ZIP64 (> 4 GB)',
      desc: 'ZeroExtract starts at the end of your ZIP and unpacks backwards, shrinking the original file after every completed item so your free disk space stays flat.',
      tools: 'None (built in)',
      orig: 'Shrunk & cleared as it unpacks',
      backup: 'Copy to another drive first if you want a backup',
      resume: 'Sidecar journal remembers completed files',
      zxLbl: '10 GB free stays safe',
      stdLbl: 'Needs 80 GB extra free space',
      zxExt: '55%', zxArc: '34%', stdArc: '89%', stdNeed: '11%'
    },
    rarstore: {
      reclaim: true,
      badge: 'Sparse Hole-Punch + Unlink',
      demoName: 'Example: 80 GB Store Split on 10 GB Free',
      title: 'Split .part1.rar (RAR4 Store -m0)',
      desc: 'Uncompressed RAR4 multi-part downloads flush 16 MiB SHA-256 verified batches, punch 64 KiB sparse holes inside active parts, and delete finished slices automatically.',
      tools: 'None (built in)',
      orig: 'Finished .partN.rar slices deleted progressively',
      backup: 'Back up volume set first if you want to keep it',
      resume: 'Dual-slot .cursor checkpoints & journal',
      zxLbl: '10 GB free stays safe',
      stdLbl: 'Needs 80 GB extra free space',
      zxExt: '62%', zxArc: '27%', stdArc: '89%', stdNeed: '11%'
    },
    splitzip: {
      reclaim: true,
      badge: 'Progressive Slice Cleanup',
      demoName: 'Example: 80 GB Multi-Part ZIP on 10 GB Free',
      title: 'Split .z01 & .zip.001 Sets',
      desc: 'Maps Central Directory spans across multi-part ZIP volumes and unlinks finished slices as soon as dependent entries complete (retaining sources on unsafe layouts).',
      tools: 'None (built in)',
      orig: 'Finished slices unlinked when layout permits',
      backup: 'Copy split parts first if you need an archive copy',
      resume: 'HMAC-signed .zip-multi-journal.json',
      zxLbl: '10 GB free stays safe',
      stdLbl: 'Needs 80 GB extra free space',
      zxExt: '58%', zxArc: '31%', stdArc: '89%', stdNeed: '11%'
    },
    rarcomp: {
      reclaim: false,
      badge: 'Source Kept + Budget Verified',
      demoName: 'Example: 80 GB Compressed RAR (Source Kept)',
      title: 'Compressed RAR4 / RAR5 (.rar)',
      desc: 'Compressed RAR streams cannot safely drop mid-stream slices. ZeroExtract verifies your full disk budget upfront before writing 1 byte and extracts safely via UnRAR while keeping your .rar file intact.',
      tools: 'WinRAR / UnRAR (unrar)',
      orig: 'Kept untouched on disk',
      backup: 'Original archive stays safe automatically',
      resume: 'Atomic .unpack_part staging & journal',
      zxLbl: 'Full 80 GB budget verified upfront',
      stdLbl: 'Fails mid-way without upfront budget check',
      zxExt: '48%', zxArc: '48%', stdArc: '48%', stdNeed: '22%'
    },
    '7z': {
      reclaim: false,
      badge: 'Source Kept + Budget Verified',
      demoName: 'Example: 80 GB Solid 7z (Source Kept)',
      title: 'Solid & Multi-Block .7z Archives',
      desc: 'Solid 7z blocks compress multiple files together. ZeroExtract checks your full drive budget upfront and extracts via 7-Zip with atomic writes while keeping your .7z file safe.',
      tools: '7-Zip (7z / 7zz / 7za)',
      orig: 'Kept untouched on disk',
      backup: 'Original .7z stays safe automatically',
      resume: 'Sidecar journal & atomic rename',
      zxLbl: 'Full 80 GB budget verified upfront',
      stdLbl: 'Fails mid-way without upfront budget check',
      zxExt: '48%', zxArc: '48%', stdArc: '48%', stdNeed: '22%'
    }
  };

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
  wireTablistKeys('.wiz-pill');
  wireTablistKeys('.p-tab');
  wireTablistKeys('.at-os-tab');

  var currentWizKey = 'zip';
  function applyWizard(key) {
    var d = WIZ_DATA[key];
    if (!d) return;
    currentWizKey = key;
    var badge = document.getElementById('wiz-badge');
    badge.textContent = d.badge;
    badge.className = 'wiz-badge ' + (d.reclaim ? 'badge-mint' : 'badge-warm');
    document.getElementById('wiz-demo-name').textContent = d.demoName;
    document.getElementById('wiz-title').textContent = d.title;
    document.getElementById('wiz-desc').textContent = d.desc;
    document.getElementById('wiz-tools').textContent = d.tools;
    document.getElementById('wiz-orig').textContent = d.orig;
    document.getElementById('wiz-backup').textContent = d.backup;
    document.getElementById('wiz-resume').textContent = d.resume;
    document.getElementById('wiz-zx-lbl').textContent = d.zxLbl;
    document.getElementById('wiz-std-lbl').textContent = d.stdLbl;
    document.getElementById('wiz-zx-ext').style.width = d.zxExt;
    document.getElementById('wiz-zx-arc').style.width = d.zxArc;
    document.getElementById('wiz-std-arc').style.width = d.stdArc;
    document.getElementById('wiz-std-need').style.width = d.stdNeed;
  }

  document.querySelectorAll('.wiz-pill').forEach(function (tab) {
    tab.addEventListener('click', function () {
      document.querySelectorAll('.wiz-pill').forEach(function (t) {
        var on = t === tab;
        t.classList.toggle('is-active', on);
        t.setAttribute('aria-selected', String(on));
        t.setAttribute('tabindex', on ? '0' : '-1');
      });
      document.getElementById('wiz-panel').setAttribute('aria-labelledby', tab.id);
      applyWizard(tab.getAttribute('data-wiz'));
    });
  });

  var replayBtn = document.getElementById('wiz-replay-btn');
  if (replayBtn) {
    replayBtn.addEventListener('click', function () {
      var d = WIZ_DATA[currentWizKey];
      var zxExt = document.getElementById('wiz-zx-ext');
      var zxArc = document.getElementById('wiz-zx-arc');
      zxExt.style.transition = 'none';
      zxArc.style.transition = 'none';
      zxExt.style.width = '0%';
      zxArc.style.width = d.reclaim ? '89%' : d.zxArc;
      void zxExt.offsetWidth;
      zxExt.style.transition = '';
      zxArc.style.transition = '';
      requestAnimationFrame(function () { applyWizard(currentWizKey); });
    });
  }

  /* 4. Desktop GUI Preview, Developer CLI, Spec Drawer, Download Hub & FAQ */
  var atPct = 64;
  var atPaused = reducedMotion;
  var atInView = true;
  var atCard = document.querySelector('.at-gui-card');
  var atFill = document.getElementById('at-gui-fill');
  var atSaved = document.getElementById('at-gui-saved');
  var atLog = document.getElementById('at-gui-log');
  var atPauseBtn = document.getElementById('at-pause-btn');
  var atCheckBtn = document.getElementById('at-check-btn');

  if (atPauseBtn) {
    atPauseBtn.addEventListener('click', function () {
      atPaused = !atPaused;
      atPauseBtn.textContent = atPaused ? 'Resume' : 'Pause';
      atPauseBtn.setAttribute('aria-pressed', String(atPaused));
      atLog.textContent = atPaused ? 'Progress saved to sidecar journal. Safe to close or resume later.' : 'Resuming extraction and shrinking archive tail...';
    });
  }
  if (atCheckBtn) {
    atCheckBtn.addEventListener('click', function () {
      atLog.textContent = '0-byte preflight check passed: 412 entries, CRC32 verified, 5.12 GB free headroom OK.';
    });
  }
  if ('IntersectionObserver' in window && atCard) {
    new IntersectionObserver(function (e) { atInView = e[0].isIntersecting; }, { threshold: 0.05 }).observe(atCard);
  }
  setInterval(function () {
    if (atPaused || !atInView || !atFill) return;
    atPct = atPct >= 100 ? 12 : atPct + 1;
    atFill.style.width = atPct + '%';
    atSaved.textContent = ((atPct / 100) * 50).toFixed(2) + ' GB';
  }, 150);

  var PCLI = {
    extract: {
      cmd: 'zeroextract "D:\\Downloads\\GameArchive.zip" -o "D:\\Games\\GameArchive"',
      out: '[INFO] Running 0-byte preflight verification on GameArchive.zip...\n[INFO] Extracting \'GameArchive.zip\' via reverse tail-truncation...\n[INFO] Extraction complete. Exit code: 0'
    },
    dry: {
      cmd: 'zeroextract GameArchive.zip --dry-run',
      out: '[INFO] [Preflight] GameArchive.zip | Budget: within budget\n[INFO] Zero files written, archive untouched.'
    },
    pw: {
      cmd: 'zeroextract EncryptedBackup.rar -p "my-secret" -o Restore',
      out: '[INFO] Preflight verified. Extracting RAR with source retention...\n[INFO] Extracted 64 files cleanly.'
    },
    rec: {
      cmd: 'zeroextract CutOffDownload.zip --recover -o Recovered',
      out: '[INFO] Scanning unambiguous Local File Headers...\n[INFO] Validated 18 intact entries in memory.'
    }
  };
  document.querySelectorAll('.p-tab').forEach(function (tab) {
    tab.addEventListener('click', function () {
      var d = PCLI[tab.getAttribute('data-pcli')];
      document.querySelectorAll('.p-tab').forEach(function (t) {
        var on = t === tab;
        t.classList.toggle('is-active', on);
        t.setAttribute('aria-selected', String(on));
        t.setAttribute('tabindex', on ? '0' : '-1');
      });
      document.getElementById('pcli-panel').setAttribute('aria-labelledby', tab.id);
      document.getElementById('at-cli-cmd').textContent = d.cmd;
      document.getElementById('at-cli-out').textContent = d.out;
    });
  });

  var copyStatus = document.getElementById('at-copy-status');
  function wireCopy(btnId, srcId, def) {
    var b = document.getElementById(btnId), s = document.getElementById(srcId);
    if (!b || !s) return;
    b.addEventListener('click', function () {
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(s.textContent.trim()).catch(function () {});
      b.textContent = 'Copied!';
      if (copyStatus) copyStatus.textContent = 'Copied to clipboard.';
      setTimeout(function () { b.textContent = def; }, 1400);
    });
  }
  wireCopy('at-copy-cli', 'at-cli-cmd', 'Copy');
  wireCopy('at-copy-linux', 'at-linux-cmd', 'Copy');
  wireCopy('at-copy-sha', 'release-sha256', 'Copy');

  var PSPECS = {
    win32: {
      eyebrow: 'Windows NTFS & ReFS',
      title: 'Win32 FSCTL_SET_ZERO_DATA & SetEndOfFile',
      chips: ['NTFS / ReFS', '64 KiB Sparse Align', 'Win32 IOCTL'],
      body: 'Single ZIPs shrink via SetEndOfFile after CRC32 verification. Multipart RAR4 Store (-m0) sets FSCTL_SET_SPARSE and punches 64 KiB-aligned holes via FSCTL_SET_ZERO_DATA.',
      code: 'DeviceIoControl(handle, FSCTL_SET_ZERO_DATA, &range, ...);\nSetEndOfFile(handle);'
    },
    linux: {
      eyebrow: 'Linux & macOS APFS',
      title: 'POSIX fallocate(PUNCH_HOLE) & F_PUNCHHOLE',
      chips: ['ext4 / XFS / Btrfs', 'macOS APFS', 'POSIX ftruncate'],
      body: 'Linux ext4/XFS/Btrfs punch holes via fallocate(FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE); macOS APFS uses fcntl F_PUNCHHOLE; single ZIPs use ftruncate(2).',
      code: 'fallocate(fd, FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE, off, len);\nftruncate(fd, new_tail_offset);'
    },
    tests: {
      eyebrow: 'CI Verification Matrix',
      title: 'Unit, Offscreen GUI & 4-Tier E2E Coverage',
      chips: ['Python 3.9–3.13', 'Offscreen PySide6', '4-Tier E2E'],
      body: 'Automated unit suite + offscreen PySide6 GUI tests + 4-tier E2E testing across Windows, Ubuntu, and macOS 15 APFS.',
      code: 'python -m pytest tests/unit\npython tests/run_e2e_tests.py --tier all'
    }
  };
  var sBackdrop = document.getElementById('at-spec-backdrop');
  var sEyebrow = document.getElementById('at-spec-eyebrow');
  var sTitle = document.getElementById('at-spec-title');
  var sBody = document.getElementById('at-spec-body');
  var sClose = document.getElementById('at-spec-close');
  var sCopy = document.getElementById('at-spec-copy');
  var sLast = null;
  var currentSpecCode = '';

  document.querySelectorAll('[data-pspec]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var d = PSPECS[btn.getAttribute('data-pspec')];
      if (!d) return;
      sLast = btn;
      sEyebrow.textContent = d.eyebrow;
      sTitle.textContent = d.title;
      currentSpecCode = d.code;
      sBody.innerHTML = '';
      var chipWrap = document.createElement('div');
      chipWrap.className = 'at-spec-chips';
      d.chips.forEach(function (c) {
        var span = document.createElement('span');
        span.className = 'at-spec-chip';
        span.textContent = c;
        chipWrap.appendChild(span);
      });
      var p = document.createElement('p'); p.textContent = d.body;
      var pre = document.createElement('pre'); pre.textContent = d.code;
      sBody.appendChild(chipWrap); sBody.appendChild(p); sBody.appendChild(pre);
      sBackdrop.hidden = false;
      document.body.classList.add('at-locked');
      sClose.focus();
    });
  });
  if (sCopy) {
    sCopy.addEventListener('click', function () {
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(currentSpecCode).catch(function () {});
      sCopy.textContent = 'Copied!';
      setTimeout(function () { sCopy.textContent = 'Copy Snippet'; }, 1400);
    });
  }
  function closeSpec() {
    sBackdrop.hidden = true;
    document.body.classList.remove('at-locked');
    if (sLast && sLast.focus) sLast.focus();
  }
  if (sClose) sClose.addEventListener('click', closeSpec);
  if (sBackdrop) sBackdrop.addEventListener('click', function (e) { if (e.target === sBackdrop) closeSpec(); });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') {
      if (!sBackdrop.hidden) { closeSpec(); return; }
      if (drawer && !drawer.hidden && menuBtn) { closeAtDrawer(); menuBtn.focus(); }
    }
    if (e.key === 'Tab' && !sBackdrop.hidden) {
      var f = sBackdrop.querySelectorAll('button:not([disabled]), a[href]');
      if (!f.length) return;
      if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
      else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
    }
  });

  document.querySelectorAll('.at-os-tab').forEach(function (tab) {
    tab.addEventListener('click', function () {
      var os = tab.getAttribute('data-atos');
      document.querySelectorAll('.at-os-tab').forEach(function (t) {
        var on = t === tab;
        t.classList.toggle('is-active', on);
        t.setAttribute('aria-selected', String(on));
        t.setAttribute('tabindex', on ? '0' : '-1');
      });
      ['windows', 'macos', 'linux'].forEach(function (p) {
        document.getElementById('at-panel-' + p).hidden = p !== os;
        document.getElementById('at-verify-' + p).hidden = p !== os;
      });
    });
  });

  document.querySelectorAll('.at-faq-q').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var item = btn.closest('.at-faq');
      var ans = item.querySelector('.at-faq-a');
      var open = item.classList.toggle('is-open');
      btn.setAttribute('aria-expanded', String(open));
      ans.hidden = !open;
      btn.querySelector('span:last-child').textContent = open ? '-' : '+';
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
      document.querySelectorAll('[data-release-details]').forEach(function (d) {
        d.hidden = !assets[d.getAttribute('data-release-details')];
      });
      document.querySelectorAll('[data-release-size]').forEach(function (el) {
        var rec = assets[el.getAttribute('data-release-size')];
        el.textContent = rec ? '· ' + rec.mb : '';
      });
      document.querySelectorAll('[data-release-digest]').forEach(function (el) {
        var rec = assets[el.getAttribute('data-release-digest')];
        el.textContent = rec && rec.sha ? 'SHA-256 ' + rec.sha : 'Verify SHA-256 on GitHub Releases';
      });
      var lbl = document.getElementById('download-exe-label');
      if (lbl) lbl.textContent = 'Download zeroextract.exe (' + exe.mb + ')';
      var meta = document.getElementById('release-asset-meta');
      if (meta) meta.innerHTML = '<code>zeroextract.exe</code> · ' + vTag + ' · ' + exe.mb + ' (' + exe.bytes.toLocaleString('en-US') + ' bytes)';
      var shaEl = document.getElementById('release-sha256');
      if (shaEl) shaEl.textContent = exe.sha || 'Verify SHA-256 on GitHub Releases';
      var term = document.querySelector('[data-release-terminal]');
      if (term) term.textContent = '# zeroextract ' + vTag + ' · CLI';
      var leg = document.querySelector('[data-release-footer-legal]');
      if (leg) leg.textContent = 'ZeroExtract ' + vTag + ' · MIT License · Copyright 2026 Harshit Yadav';
    }).catch(function () {});
  }
})();

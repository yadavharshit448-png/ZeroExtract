/* ZeroExtract V3 — Cyber-Forge Command Deck Logic & Three.js r128 GLSL Shader Core */
(function () {
  'use strict';

  var reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* 1. HUD Scroll Bar, Mobile Drawer & Scroll Reveals */
  var scrollFill = document.getElementById('hud-scroll-fill');
  function updateHudScroll() {
    if (!scrollFill) return;
    var max = document.documentElement.scrollHeight - window.innerHeight;
    scrollFill.style.width = (max > 0 ? Math.min(100, (window.scrollY / max) * 100) : 0).toFixed(1) + '%';
  }
  window.addEventListener('scroll', updateHudScroll, { passive: true });
  updateHudScroll();

  var menuBtn = document.getElementById('hud-menu-btn');
  var drawer = document.getElementById('hud-drawer');
  function closeHudDrawer() {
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
    drawer.querySelectorAll('a').forEach(function (a) { a.addEventListener('click', closeHudDrawer); });
  }

  var reveals = document.querySelectorAll('.forge-reveal');
  if (!reducedMotion && 'IntersectionObserver' in window) {
    var obs = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) {
          e.target.classList.add('is-revealed');
          obs.unobserve(e.target);
        }
      });
    }, { threshold: 0.1 });
    reveals.forEach(function (el) { obs.observe(el); });
  } else {
    reveals.forEach(function (el) { el.classList.add('is-revealed'); });
  }

  /* 2. Three.js r128 Custom GLSL Shader Data Vortex + Archive Core (with static reduced-motion frame & pulse shockwave) */
  (function initShaderCore() {
    var viewport = document.getElementById('core-viewport');
    var canvas = document.getElementById('core-canvas');
    var fallback = document.getElementById('core-fallback');
    var hudTag = document.getElementById('core-hud-tag');
    var stateVal = document.getElementById('core-state-val');
    var extraVal = document.getElementById('core-extra-val');
    var pauseBtn = document.getElementById('core-pause-btn');
    var modeBtns = document.querySelectorAll('[data-core]');
    var camBtns = document.querySelectorAll('[data-core-cam]');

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
    var w = viewport.clientWidth || 540;
    var h = viewport.clientHeight || 370;
    var camera = new THREE.PerspectiveCamera(45, w / h, 0.1, 100);
    camera.position.set(0, 1.5, 6.4);
    camera.lookAt(0, 0, 0);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(w, h, false);

    scene.add(new THREE.HemisphereLight(0x38bdf8, 0x0f172a, 0.85));
    var cyanLight = new THREE.PointLight(0x00e5ff, 2.4, 20);
    cyanLight.position.set(3, 3, 4);
    scene.add(cyanLight);
    var emLight = new THREE.PointLight(0x10b981, 2.0, 20);
    emLight.position.set(-3, -2, 3);
    scene.add(emLight);

    var rig = new THREE.Group();
    scene.add(rig);

    var uniforms = {
      uTime: { value: 0 },
      uMode: { value: 0 },
      uPulse: { value: 0 }
    };
    var shaderMat = new THREE.ShaderMaterial({
      uniforms: uniforms,
      transparent: true,
      wireframe: true,
      vertexShader: [
        'uniform float uTime;',
        'uniform float uMode;',
        'uniform float uPulse;',
        'varying float vHeight;',
        'void main() {',
        '  vec3 p = position;',
        '  float d = length(p.xy);',
        '  float amp = uMode > 1.5 ? 0.42 : 0.22;',
        '  float spd = uMode > 1.5 ? 4.0 : 2.2;',
        '  float wave = sin(d * 2.4 - uTime * spd) * amp;',
        '  float shock = sin(d * 5.0 - uPulse * 12.0) * exp(-uPulse * 2.5) * 0.65;',
        '  p.z += wave + (uPulse > 0.01 ? shock : 0.0);',
        '  vHeight = p.z;',
        '  gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);',
        '}'
      ].join('\n'),
      fragmentShader: [
        'uniform float uMode;',
        'varying float vHeight;',
        'void main() {',
        '  vec3 cSafe = vec3(0.0, 0.9, 1.0);',
        '  vec3 cRar = vec3(0.06, 0.72, 0.5);',
        '  vec3 cOver = vec3(1.0, 0.35, 0.37);',
        '  vec3 col = uMode < 0.5 ? cSafe : (uMode < 1.5 ? cRar : cOver);',
        '  float alpha = clamp(0.2 + abs(vHeight) * 1.4, 0.14, 0.78);',
        '  gl_FragColor = vec4(col, alpha);',
        '}'
      ].join('\n')
    });
    var shaderPlane = new THREE.Mesh(new THREE.PlaneGeometry(11, 11, 36, 36), shaderMat);
    shaderPlane.rotation.x = -Math.PI / 2;
    shaderPlane.position.y = -1.65;
    rig.add(shaderPlane);

    var coreMat = new THREE.MeshStandardMaterial({
      color: 0x00e5ff, emissive: 0x024554, emissiveIntensity: 0.45,
      roughness: 0.22, metalness: 0.7, flatShading: true
    });
    var coreMesh = new THREE.Mesh(new THREE.IcosahedronGeometry(1.05, 1), coreMat);
    rig.add(coreMesh);

    var cageMesh = new THREE.Mesh(
      new THREE.IcosahedronGeometry(1.42, 1),
      new THREE.MeshBasicMaterial({ color: 0x10b981, wireframe: true, transparent: true, opacity: 0.5 })
    );
    rig.add(cageMesh);

    var ringA = new THREE.Mesh(
      new THREE.TorusGeometry(2.05, 0.026, 8, 64),
      new THREE.MeshBasicMaterial({ color: 0x00e5ff, transparent: true, opacity: 0.7 })
    );
    ringA.rotation.x = 1.1;
    rig.add(ringA);

    var ringB = new THREE.Mesh(
      new THREE.TorusGeometry(2.45, 0.02, 8, 64),
      new THREE.MeshBasicMaterial({ color: 0x10b981, transparent: true, opacity: 0.48 })
    );
    ringB.rotation.y = 0.8;
    rig.add(ringB);

    var pCount = 1500;
    var pGeo = new THREE.BufferGeometry();
    var pPos = new Float32Array(pCount * 3);
    var pRadii = new Float32Array(pCount);
    var pAngles = new Float32Array(pCount);
    for (var i = 0; i < pCount; i++) {
      var r = 1.6 + Math.random() * 2.8;
      var theta = Math.random() * Math.PI * 2;
      pRadii[i] = r;
      pAngles[i] = theta;
      pPos[i * 3] = Math.cos(theta) * r;
      pPos[i * 3 + 1] = (Math.random() - 0.5) * 2.4;
      pPos[i * 3 + 2] = Math.sin(theta) * r;
    }
    pGeo.setAttribute('position', new THREE.BufferAttribute(pPos, 3));
    var pMat = new THREE.PointsMaterial({ color: 0x00e5ff, size: 0.042, transparent: true, opacity: 0.78 });
    var particleCloud = new THREE.Points(pGeo, pMat);
    rig.add(particleCloud);

    var mode = 'zip';
    var paused = reducedMotion;
    var activeCam = 'orbit';
    var dragging = false;
    var dragDistance = 0;
    var prev = { x: 0, y: 0 };
    var rotY = 0.3;
    var rotX = 0.15;
    var pulseActive = 0;
    var raycaster = new THREE.Raycaster();
    var pointer = new THREE.Vector2(-99, -99);

    if (reducedMotion && pauseBtn) {
      pauseBtn.textContent = 'Static (Reduced Motion)';
      pauseBtn.disabled = true;
      hudTag.textContent = 'STATIC 3D PREVIEW (REDUCED MOTION)';
    }

    function applyMode(m) {
      mode = m;
      if (mode === 'zip') {
        uniforms.uMode.value = 0;
        coreMat.color.setHex(0x00e5ff); coreMat.emissive.setHex(0x024554);
        cageMesh.material.color.setHex(0x10b981);
        pMat.color.setHex(0x00e5ff);
        hudTag.textContent = 'ZIP64 TAIL-TRUNCATE · FREE SPACE STEADY';
        stateVal.textContent = 'IN-PLACE ACTIVE'; stateVal.className = 'text-emerald';
        extraVal.textContent = '0.0 GB DOUBLED'; extraVal.className = 'text-cyan';
      } else if (mode === 'rar') {
        uniforms.uMode.value = 1;
        coreMat.color.setHex(0x10b981); coreMat.emissive.setHex(0x064e3b);
        cageMesh.material.color.setHex(0xf59e0b);
        pMat.color.setHex(0x10b981);
        hudTag.textContent = 'RAR4 STORE (-M0) · 64 KiB SPARSE PUNCHING';
        stateVal.textContent = 'SPARSE EXTENTS'; stateVal.className = 'text-emerald';
        extraVal.textContent = 'VOLUMES UNLINKED'; extraVal.className = 'text-cyan';
      } else {
        uniforms.uMode.value = 2;
        coreMat.color.setHex(0xff5a5f); coreMat.emissive.setHex(0x6b1116);
        cageMesh.material.color.setHex(0xff5a5f);
        pMat.color.setHex(0xff5a5f);
        hudTag.textContent = 'STANDARD EXTRACTOR · 2× DISK OVERFLOW';
        stateVal.textContent = 'BUDGET EXCEEDED'; stateVal.className = 'text-coral';
        extraVal.textContent = '+100.0 GB NEEDED'; extraVal.className = 'text-coral';
      }
      if (reducedMotion) renderer.render(scene, camera);
    }

    modeBtns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        modeBtns.forEach(function (b) {
          var on = b === btn;
          b.classList.toggle('is-active', on);
          b.setAttribute('aria-pressed', String(on));
        });
        applyMode(btn.getAttribute('data-core'));
      });
    });

    camBtns.forEach(function (btn) {
      btn.addEventListener('pointerdown', function (e) { e.stopPropagation(); });
      btn.addEventListener('click', function () {
        activeCam = btn.getAttribute('data-core-cam');
        camBtns.forEach(function (b) {
          var on = b === btn;
          b.classList.toggle('is-active', on);
          b.setAttribute('aria-pressed', String(on));
        });
        if (activeCam === 'orbit') rotX = 0.15;
        else if (activeCam === 'top') { rotX = 1.05; rotY = 0; }
        else if (activeCam === 'front') { rotX = 0.0; rotY = 0; }
        if (reducedMotion) { rig.rotation.set(rotX, rotY, 0); renderer.render(scene, camera); }
      });
    });

    if (pauseBtn && !reducedMotion) {
      pauseBtn.addEventListener('click', function () {
        paused = !paused;
        pauseBtn.textContent = paused ? 'Resume 3D' : 'Pause 3D';
        pauseBtn.setAttribute('aria-pressed', String(paused));
      });
    }

    viewport.addEventListener('pointerdown', function (e) {
      if (e.target && e.target.closest && e.target.closest('.core-cam-group')) return;
      dragging = true;
      dragDistance = 0;
      prev = { x: e.clientX, y: e.clientY };
      if (viewport.setPointerCapture) viewport.setPointerCapture(e.pointerId);
    });
    viewport.addEventListener('pointerup', function () {
      if (dragging && dragDistance < 6) {
        raycaster.setFromCamera(pointer, camera);
        if (raycaster.intersectObject(coreMesh).length > 0 || raycaster.intersectObject(cageMesh).length > 0) {
          pulseActive = 1;
          uniforms.uPulse.value = 0.02;
        }
      }
      dragging = false;
    });
    viewport.addEventListener('pointercancel', function () { dragging = false; });
    viewport.addEventListener('pointermove', function (e) {
      var r = viewport.getBoundingClientRect();
      pointer.x = ((e.clientX - r.left) / r.width) * 2 - 1;
      pointer.y = -((e.clientY - r.top) / r.height) * 2 + 1;
      if (dragging) {
        var dx = e.clientX - prev.x, dy = e.clientY - prev.y;
        dragDistance += Math.abs(dx) + Math.abs(dy);
        rotY += dx * 0.008;
        rotX = Math.max(-0.4, Math.min(1.15, rotX + dy * 0.006));
        prev = { x: e.clientX, y: e.clientY };
      }
    });

    var last = performance.now();
    var inView = true;
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (e) { inView = e[0].isIntersecting; }, { threshold: 0.05 }).observe(viewport);
    }

    /* Render 1 clean frame immediately (covers reduced-motion too) */
    rig.rotation.set(rotX, rotY, 0);
    renderer.render(scene, camera);

    function loop(now) {
      var dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      if (inView && !reducedMotion) {
        if (!paused) {
          uniforms.uTime.value += dt;
          if (pulseActive) {
            uniforms.uPulse.value += dt * 1.4;
            if (uniforms.uPulse.value > 2.2) { pulseActive = 0; uniforms.uPulse.value = 0; }
          }
          coreMesh.rotation.y += dt * 0.45;
          coreMesh.rotation.x += dt * 0.25;
          cageMesh.rotation.y -= dt * 0.3;
          ringA.rotation.z += dt * 0.4;
          ringB.rotation.z -= dt * 0.35;

          var posArr = pGeo.attributes.position.array;
          for (var k = 0; k < pCount; k++) {
            pAngles[k] += dt * (mode === 'overflow' ? 0.55 : 0.28);
            if (mode === 'overflow') {
              pRadii[k] += dt * 0.55;
              if (pRadii[k] > 4.6) pRadii[k] = 1.5;
            } else {
              pRadii[k] -= dt * 0.35;
              if (pRadii[k] < 1.35) pRadii[k] = 4.4;
            }
            posArr[k * 3] = Math.cos(pAngles[k]) * pRadii[k];
            posArr[k * 3 + 2] = Math.sin(pAngles[k]) * pRadii[k];
          }
          pGeo.attributes.position.needsUpdate = true;

          raycaster.setFromCamera(pointer, camera);
          var coreHit = raycaster.intersectObject(coreMesh).length > 0;
          var baseScale = mode === 'overflow' ? 1.28 + Math.sin(uniforms.uTime.value * 5) * 0.06 : (coreHit ? 1.12 : 1.0);
          coreMesh.scale.setScalar(baseScale);
          if (activeCam === 'orbit' && !dragging) rotY += dt * 0.12;
        }
        rig.rotation.y += (rotY - rig.rotation.y) * 0.12;
        rig.rotation.x += (rotX - rig.rotation.x) * 0.12;
        renderer.render(scene, camera);
      }
      requestAnimationFrame(loop);
    }
    if (!reducedMotion) requestAnimationFrame(loop);

    function resizeCore() {
      var nw = viewport.clientWidth || 540;
      var nh = viewport.clientHeight || 370;
      camera.aspect = nw / nh;
      camera.updateProjectionMatrix();
      renderer.setSize(nw, nh, false);
      if (reducedMotion) renderer.render(scene, camera);
    }
    window.addEventListener('resize', resizeCore);
    if ('ResizeObserver' in window) new ResizeObserver(resizeCore).observe(viewport);
  })();

  /* 3. Gamified SSD Budget Simulator (rAF + Cancelable Animation + 2x Overflow Track) */
  (function initBudgetSim() {
    var arcSlider = document.getElementById('f-arc-slider');
    var freeSlider = document.getElementById('f-free-slider');
    var arcOut = document.getElementById('f-arc-out');
    var freeOut = document.getElementById('f-free-out');
    var runBtn = document.getElementById('f-run-btn');
    var resetBtn = document.getElementById('f-reset-btn');
    var engNote = document.getElementById('f-engine-note');
    var ring = document.getElementById('r-arc-ring');
    var rPct = document.getElementById('r-pct');
    var zxStatus = document.getElementById('f-zx-status');
    var stdStatus = document.getElementById('f-std-status');
    var zxExt = document.getElementById('f-zx-ext');
    var zxArc = document.getElementById('f-zx-arc');
    var zxLimit = document.getElementById('f-zx-limit');
    var stdArc = document.getElementById('f-std-arc');
    var stdCap = document.getElementById('f-std-cap');
    var stdOver = document.getElementById('f-std-over');
    var stdLimit = document.getElementById('f-std-limit');
    var liveLog = document.getElementById('f-live-log');

    var arc = 120, free = 14, pct = 64;
    var activeFile = 'OpenWorld_RPG_120GB.zip';
    var animRaf = 0;

    function cancelRun() {
      if (animRaf) { cancelAnimationFrame(animRaf); animRaf = 0; }
      runBtn.textContent = 'Run Extraction Test';
    }

    function renderSim() {
      var ssdCap = arc + free;
      var scaleMax = Math.max(ssdCap, arc * 2);
      var limitLeftPct = ((ssdCap / scaleMax) * 100).toFixed(1) + '%';
      zxLimit.style.left = limitLeftPct;
      stdLimit.style.left = limitLeftPct;

      var extGB = (arc * pct) / 100;
      var remArcGB = Math.max(0, arc - extGB);

      arcOut.textContent = arc + ' GB';
      freeOut.textContent = free + ' GB';
      rPct.textContent = Math.round(pct) + '%';
      ring.style.strokeDashoffset = (351.86 * (1 - pct / 100)).toFixed(1);

      zxExt.style.width = ((extGB / scaleMax) * 100).toFixed(1) + '%';
      zxArc.style.width = ((remArcGB / scaleMax) * 100).toFixed(1) + '%';
      zxStatus.textContent = 'SAFE · ' + free.toFixed(1) + ' GB FREE';

      stdArc.style.width = ((arc / scaleMax) * 100).toFixed(1) + '%';
      var writtenCap = Math.min(extGB, free);
      var overNeeded = Math.max(0, extGB - free);
      stdCap.style.width = ((writtenCap / scaleMax) * 100).toFixed(1) + '%';
      stdOver.style.width = ((overNeeded / scaleMax) * 100).toFixed(1) + '%';

      if (arc > free) {
        stdCap.className = 'lane-fill fill-coral';
        stdStatus.textContent = 'BLOCKED · NEEDS ' + Math.ceil(arc - free) + ' GB MORE';
        stdStatus.className = 'text-coral';
      } else {
        stdCap.className = 'lane-fill fill-emerald';
        stdStatus.textContent = 'FITS (' + free + ' GB FREE)';
        stdStatus.className = 'text-emerald';
      }
      liveLog.textContent = pct >= 100
        ? 'Completed ' + activeFile + ': ' + arc + ' GB unpacked with ' + free.toFixed(1) + ' GB headroom intact.'
        : 'Unpacking ' + activeFile + ': ' + extGB.toFixed(1) + ' GB extracted, ' + remArcGB.toFixed(1) + ' GB archive remaining.';
    }

    document.querySelectorAll('.sc-card').forEach(function (card) {
      card.addEventListener('click', function () {
        cancelRun();
        document.querySelectorAll('.sc-card').forEach(function (c) {
          c.classList.toggle('is-active', c === card);
          c.setAttribute('aria-pressed', String(c === card));
        });
        arc = Number(card.getAttribute('data-sc-arc'));
        free = Number(card.getAttribute('data-sc-free'));
        activeFile = card.getAttribute('data-sc-label');
        engNote.textContent = 'Engine: ' + card.getAttribute('data-sc-engine');
        arcSlider.value = String(arc);
        freeSlider.value = String(free);
        pct = 35;
        renderSim();
      });
    });

    function onCustom() {
      cancelRun();
      document.querySelectorAll('.sc-card').forEach(function (c) {
        c.classList.remove('is-active');
        c.setAttribute('aria-pressed', 'false');
      });
      activeFile = 'Custom_Archive_' + arc + 'GB.zip';
      engNote.textContent = 'Engine: ZIP64 Reverse Tail-Truncate';
      renderSim();
    }
    arcSlider.addEventListener('input', function () { arc = Number(arcSlider.value); onCustom(); });
    freeSlider.addEventListener('input', function () { free = Number(freeSlider.value); onCustom(); });

    runBtn.addEventListener('click', function () {
      if (animRaf) return;
      pct = 0;
      runBtn.textContent = 'Running...';
      var startTs = performance.now();
      var duration = reducedMotion ? 100 : 1800;
      function step(now) {
        var t = Math.min(1, (now - startTs) / duration);
        pct = t * 100;
        renderSim();
        if (t < 1) {
          animRaf = requestAnimationFrame(step);
        } else {
          animRaf = 0;
          runBtn.textContent = 'Run Extraction Test';
        }
      }
      animRaf = requestAnimationFrame(step);
    });
    resetBtn.addEventListener('click', function () { cancelRun(); pct = 64; renderSim(); });
    renderSim();
  })();

  /* 4. Windows Explorer Right-Click Simulator (Smooth rAF Progress Interpolation) */
  var ACTIONS = {
    open: { pill: 'Archive Loaded', dst: 'D:\\Games\\Game_Backup_50GB', log: 'Archive opened in ZeroExtract GUI. Click Check Archive or Extract Files.', pct: 0, dry: false },
    'extract-dlg': { pill: 'Choose Folder', dst: 'Select output directory...', log: 'Opened destination picker via single-instance Windows named-pipe IPC.', pct: 0, dry: false },
    'extract-folder': { pill: 'Extracting in place', dst: 'D:\\Downloads\\Game_Backup_50GB\\', log: 'CRC32 preflight passed. Unpacking tail-to-head and truncating finished ZIP blocks...', pct: 68, dry: false },
    'extract-here': { pill: 'Extracting Here', dst: 'D:\\Downloads\\', log: 'Extracting directly into parent directory with 10 MiB minimum headroom.', pct: 82, dry: false },
    'dry-run': { pill: 'Preflight Passed (0 Bytes Written)', dst: 'Dry-Run Simulation', log: '0-byte verification passed: 412 entries, CRC32 OK, budget within headroom. Archive untouched.', pct: 0, dry: true }
  };
  var deckRaf = 0;
  var currentDeckPct = 68;
  document.querySelectorAll('.ctx-action').forEach(function (btn) {
    btn.addEventListener('click', function () {
      document.querySelectorAll('.ctx-action').forEach(function (b) {
        var on = b === btn;
        b.classList.toggle('is-active', on);
        b.setAttribute('aria-pressed', String(on));
      });
      var d = ACTIONS[btn.getAttribute('data-action')];
      if (!d) return;
      document.getElementById('deck-gui-pill').textContent = d.pill;
      document.getElementById('deck-dst').textContent = d.dst;
      document.getElementById('deck-log').textContent = d.log;
      if (deckRaf) cancelAnimationFrame(deckRaf);
      var from = currentDeckPct;
      var to = d.pct;
      var start = performance.now();
      var dur = reducedMotion ? 10 : 420;
      function animDeck(now) {
        var t = Math.min(1, (now - start) / dur);
        var ease = 1 - Math.pow(1 - t, 3);
        currentDeckPct = from + (to - from) * ease;
        document.getElementById('deck-fill').style.width = currentDeckPct.toFixed(1) + '%';
        document.getElementById('deck-saved').textContent = d.dry
          ? '0.00 GB (Dry-Run)'
          : ((currentDeckPct / 100) * 50).toFixed(2) + ' GB';
        if (t < 1) deckRaf = requestAnimationFrame(animDeck);
      }
      deckRaf = requestAnimationFrame(animDeck);
    });
  });

  /* 5. Keyboard Tablists, CLI Tabs, Syscall Drawer Focus Trap, Download Bay, FAQ & Live Sync */
  function wireTabKeys(sel) {
    var tabs = Array.prototype.slice.call(document.querySelectorAll(sel));
    tabs.forEach(function (t, idx) {
      t.addEventListener('keydown', function (e) {
        if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
          e.preventDefault();
          var next = e.key === 'ArrowRight' ? (idx + 1) % tabs.length : (idx - 1 + tabs.length) % tabs.length;
          tabs[next].focus();
          tabs[next].click();
        }
      });
    });
  }
  wireTabKeys('.t-tab');
  wireTabKeys('.bay-tab');

  var V3_CLI = {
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
      out: '[INFO] Running 0-byte preflight verification...\n[INFO] Extracting RAR archive with source retention...\n[INFO] Successfully extracted 64 files into \'Restore\'.'
    },
    rec: {
      cmd: 'zeroextract CutOffDownload.zip --recover -o Recovered',
      out: '[INFO] Scanning unambiguous Local File Headers...\n[INFO] Validated 18 intact entries in memory. Extracting...'
    }
  };
  document.querySelectorAll('.t-tab').forEach(function (tab) {
    tab.addEventListener('click', function () {
      var d = V3_CLI[tab.getAttribute('data-tcli')];
      document.querySelectorAll('.t-tab').forEach(function (t) {
        var on = t === tab;
        t.classList.toggle('is-active', on);
        t.setAttribute('aria-selected', String(on));
        t.setAttribute('tabindex', on ? '0' : '-1');
      });
      document.getElementById('v3-cli-panel').setAttribute('aria-labelledby', tab.id);
      document.getElementById('v3-cli-cmd').textContent = d.cmd;
      document.getElementById('v3-cli-out').textContent = d.out;
    });
  });

  var copyStatus = document.getElementById('v3-copy-status');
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
  wireCopy('v3-copy-cli', 'v3-cli-cmd', 'Copy');
  wireCopy('v3-copy-linux', 'v3-linux-cmd', 'Copy');
  wireCopy('v3-copy-sha', 'release-sha256', 'Copy');

  var SYS_INFO = {
    win32: {
      title: 'Win32 FSCTL_SET_ZERO_DATA & SetEndOfFile',
      body: 'Single ZIPs shrink via SetEndOfFile after CRC32 verification. Multipart RAR4 Store (-m0) sets FSCTL_SET_SPARSE and punches 64 KiB-aligned holes via FSCTL_SET_ZERO_DATA.',
      code: 'DeviceIoControl(handle, FSCTL_SET_SPARSE, ...);\nDeviceIoControl(handle, FSCTL_SET_ZERO_DATA, &range, ...);\nSetEndOfFile(handle);'
    },
    linux: {
      title: 'POSIX fallocate(PUNCH_HOLE) & APFS F_PUNCHHOLE',
      body: 'Linux ext4/XFS/Btrfs punch holes via fallocate(FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE); macOS APFS uses fcntl F_PUNCHHOLE; single ZIPs use ftruncate(2).',
      code: 'fallocate(fd, FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE, off, len);\nftruncate(fd, new_tail_offset);'
    },
    crash: {
      title: 'Crash-Safe Journals & Zip Slip Shield',
      body: 'Atomic sidecar journals (.zeroextract-journal.json, .rar-store-journal.json, .zip-multi-journal.json) track progress while PathTraversalError blocks unsafe paths upfront.',
      code: 'zeroextract archive.zip --dry-run\nzeroextract archive.zip --min-headroom 536870912'
    }
  };
  var sBackdrop = document.getElementById('sys-backdrop');
  var sTitle = document.getElementById('sys-title');
  var sBody = document.getElementById('sys-body');
  var sClose = document.getElementById('sys-close');
  var sLast = null;

  document.querySelectorAll('[data-sys]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var d = SYS_INFO[btn.getAttribute('data-sys')];
      if (!d) return;
      sLast = btn;
      sTitle.textContent = d.title;
      sBody.innerHTML = '';
      var p = document.createElement('p'); p.textContent = d.body;
      var pre = document.createElement('pre'); pre.textContent = d.code;
      sBody.appendChild(p); sBody.appendChild(pre);
      sBackdrop.hidden = false;
      document.body.classList.add('modal-locked');
      sClose.focus();
    });
  });
  function closeSys() {
    sBackdrop.hidden = true;
    document.body.classList.remove('modal-locked');
    if (sLast && sLast.focus) sLast.focus();
  }
  if (sClose) sClose.addEventListener('click', closeSys);
  if (sBackdrop) sBackdrop.addEventListener('click', function (e) { if (e.target === sBackdrop) closeSys(); });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') {
      if (!sBackdrop.hidden) { closeSys(); return; }
      if (drawer && !drawer.hidden && menuBtn) { closeHudDrawer(); menuBtn.focus(); }
    }
    if (e.key === 'Tab' && !sBackdrop.hidden) {
      var f = sBackdrop.querySelectorAll('button:not([disabled]), a[href]');
      if (!f.length) return;
      if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
      else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
    }
  });

  document.querySelectorAll('.bay-tab').forEach(function (tab) {
    tab.addEventListener('click', function () {
      var os = tab.getAttribute('data-bay');
      document.querySelectorAll('.bay-tab').forEach(function (t) {
        var on = t === tab;
        t.classList.toggle('is-active', on);
        t.setAttribute('aria-selected', String(on));
        t.setAttribute('tabindex', on ? '0' : '-1');
      });
      ['windows', 'macos', 'linux'].forEach(function (p) {
        document.getElementById('bay-' + p).hidden = p !== os;
        var vEl = document.getElementById('verify-' + p);
        if (vEl) vEl.hidden = p !== os;
      });
    });
  });

  document.querySelectorAll('.v3-faq-q').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var item = btn.closest('.v3-faq');
      var ans = item.querySelector('.v3-faq-a');
      var open = item.classList.toggle('is-open');
      btn.setAttribute('aria-expanded', String(open));
      ans.hidden = !open;
      btn.querySelector('span:last-child').textContent = open ? '-' : '+';
    });
  });

  /* Full Atomic Live GitHub Release Sync */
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
        el.textContent = rec ? ' · ' + rec.mb : '';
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

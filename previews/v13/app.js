/* ZeroExtract V13 — VengeanceUI + Three.js + Interactive Storage Lab */
(function () {
  'use strict';

  var rmQuery = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)');
  var reduced = !!(rmQuery && rmQuery.matches);
  var htmlEl = document.documentElement;

  /* 0. Theme Toggle + Scroll Progress */
  var themeBtn = document.getElementById('theme-toggle');
  if (themeBtn) {
    themeBtn.addEventListener('click', function () {
      var isDark = htmlEl.classList.toggle('dark');
      var metaTheme = document.querySelector('meta[name="theme-color"]');
      if (metaTheme) metaTheme.setAttribute('content', isDark ? '#060913' : '#F6F8FB');
      window.dispatchEvent(new CustomEvent('v13-theme-change', { detail: { dark: isDark } }));
    });
  }

  var scrollProg = document.getElementById('scroll-progress');
  window.addEventListener('scroll', function () {
    if (!scrollProg) return;
    var max = document.documentElement.scrollHeight - window.innerHeight;
    var pct = max > 0 ? Math.min(100, (window.scrollY / max) * 100) : 0;
    scrollProg.style.width = pct.toFixed(1) + '%';
  }, { passive: true });

  /* 1. VengeanceUI SpotlightNavbar + Mobile Drawer */
  (function initSpotlightNav() {
    var nav = document.getElementById('spotlight-nav');
    if (nav) {
      var links = Array.from(nav.querySelectorAll('a[data-nav-idx]'));
      var activeIdx = 0;

      function moveAmbience(idx) {
        var el = links[idx];
        if (!el) return;
        var nr = nav.getBoundingClientRect();
        var er = el.getBoundingClientRect();
        var cx = er.left - nr.left + er.width * 0.5;
        nav.style.setProperty('--ambience-x', cx.toFixed(1) + 'px');
        links.forEach(function (a, i) { a.classList.toggle('is-active', i === idx); });
      }

      nav.addEventListener('mousemove', function (e) {
        var r = nav.getBoundingClientRect();
        nav.style.setProperty('--spotlight-x', (e.clientX - r.left).toFixed(1) + 'px');
        nav.style.setProperty('--spotlight-opacity', '1');
      });
      nav.addEventListener('mouseleave', function () {
        nav.style.setProperty('--spotlight-opacity', '0');
      });
      links.forEach(function (a, idx) {
        a.addEventListener('click', function () {
          activeIdx = idx;
          moveAmbience(idx);
        });
      });
      window.addEventListener('resize', function () { moveAmbience(activeIdx); });
      setTimeout(function () { moveAmbience(0); }, 60);

      if ('IntersectionObserver' in window) {
        var spyIds = ['film', 'monitor', 'bento', 'safety', 'download'];
        var spyObs = new IntersectionObserver(function (entries) {
          entries.forEach(function (entry) {
            if (!entry.isIntersecting) return;
            var idx = spyIds.indexOf(entry.target.id);
            if (idx >= 0 && idx !== activeIdx) {
              activeIdx = idx;
              moveAmbience(idx);
            }
          });
        }, { rootMargin: '-35% 0px -50% 0px' });
        spyIds.forEach(function (id) {
          var sec = document.getElementById(id);
          if (sec) spyObs.observe(sec);
        });
      }
    }

    var mBtn = document.getElementById('mobile-menu-toggle');
    var mDrawer = document.getElementById('mobile-drawer');
    if (mBtn && mDrawer) {
      mBtn.addEventListener('click', function () {
        var open = mBtn.getAttribute('aria-expanded') === 'true';
        mBtn.setAttribute('aria-expanded', String(!open));
        mDrawer.hidden = open;
      });
      mDrawer.querySelectorAll('a').forEach(function (a) {
        a.addEventListener('click', function () {
          mDrawer.hidden = true;
          mBtn.setAttribute('aria-expanded', 'false');
        });
      });
    }
  })();

  /* 2. VengeanceUI WaveGridBackground (Three.js Instanced Cubes + Uniform Ripple Shader) */
  (function initWaveGrid() {
    var canvas = document.getElementById('wave-grid-canvas');
    if (!canvas || typeof THREE === 'undefined') return;

    var renderer;
    try {
      renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
    } catch (err) {
      return;
    }

    var GRID = 32;
    var CUBE_W = 0.82;
    var CUBE_H = 2.8;
    var GAP = 0.04;
    var SPACING = CUBE_W + GAP;
    var BOUNDS = GRID * SPACING;
    var MAX_TRAIL = 28;

    var scene = new THREE.Scene();
    var camera = new THREE.PerspectiveCamera(40, Math.max(1, canvas.clientWidth) / Math.max(1, canvas.clientHeight), 0.1, 300);

    function fitCamera() {
      var w = canvas.clientWidth || window.innerWidth;
      var h = canvas.clientHeight || 600;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      var vFov = THREE.MathUtils.degToRad(camera.fov) * 0.5;
      var hFov = Math.atan(Math.tan(vFov) * camera.aspect);
      var half = BOUNDS * 0.5;
      return Math.min(half / Math.tan(vFov), half / Math.tan(hFov)) * 0.86 + CUBE_H * 0.45;
    }

    var camRadius = fitCamera();
    var mouse = new THREE.Vector2(0, 0);
    var lerpedMouse = new THREE.Vector2(0, 0);

    function positionCamera(mx, my) {
      var alpha = my * Math.PI * 0.035 + 0.16;
      var beta = mx * Math.PI * 0.055;
      camera.position.set(
        -camRadius * Math.cos(alpha) * Math.sin(beta),
        camRadius * Math.cos(alpha) * Math.cos(beta),
        camRadius * Math.sin(alpha)
      );
      camera.up.set(0, 0, -1);
      camera.lookAt(0, 0, 0);
    }
    positionCamera(0, 0);

    scene.add(new THREE.AmbientLight(0xffffff, 0.55));
    var keyLight = new THREE.DirectionalLight(0x93c5fd, 2.8);
    keyLight.position.set(-18, 12, 8);
    scene.add(keyLight);
    var fillLight = new THREE.DirectionalLight(0x10b981, 1.3);
    fillLight.position.set(12, 8, -6);
    scene.add(fillLight);

    var trailVecs = [];
    for (var ti = 0; ti < MAX_TRAIL; ti++) trailVecs.push(new THREE.Vector4(0, 0, 99, 0));

    var isDark = htmlEl.classList.contains('dark');
    var uniforms = {
      uTrails: { value: trailVecs },
      uTrailCount: { value: 0 },
      uWaveSpeed: { value: 6.2 },
      uWaveFreq: { value: 1.25 },
      uWaveWidth: { value: 3.1 },
      uFadeTime: { value: 2.1 },
      uAmplitude: { value: 0.62 },
      uMaxHeight: { value: 0.65 },
      uColorBase: { value: new THREE.Color(isDark ? '#0B1328' : '#E2E8F0') },
      uColorHigh: { value: new THREE.Color(isDark ? '#38BDF8' : '#2563EB') }
    };

    window.addEventListener('v13-theme-change', function (e) {
      var dark = e.detail.dark;
      uniforms.uColorBase.value.set(dark ? '#0B1328' : '#E2E8F0');
      uniforms.uColorHigh.value.set(dark ? '#38BDF8' : '#2563EB');
    });

    var count = GRID * GRID;
    var geo = new THREE.BoxGeometry(CUBE_W, CUBE_H, CUBE_W);
    var offAttr = new THREE.InstancedBufferAttribute(new Float32Array(count * 2), 2);
    geo.setAttribute('aOffset', offAttr);

    var mat = new THREE.MeshPhongMaterial({ color: 0xffffff, shininess: 48 });
    mat.onBeforeCompile = function (shader) {
      Object.assign(shader.uniforms, uniforms);
      shader.vertexShader = shader.vertexShader
        .replace('#include <common>', [
          '#include <common>',
          'varying float vHeight;',
          'attribute vec2 aOffset;',
          'uniform vec4 uTrails[28];',
          'uniform int uTrailCount;',
          'uniform float uWaveSpeed;',
          'uniform float uWaveFreq;',
          'uniform float uWaveWidth;',
          'uniform float uFadeTime;',
          'uniform float uAmplitude;',
          'uniform float uMaxHeight;'
        ].join('\n'))
        .replace('#include <begin_vertex>', [
          '#include <begin_vertex>',
          'vHeight = 0.0;',
          'if (position.y > 0.0) {',
          '  float waveHeight = 0.0;',
          '  float totalWeight = 0.0;',
          '  for (int i = 0; i < 28; i++) {',
          '    if (i >= uTrailCount) break;',
          '    vec4 td = uTrails[i];',
          '    float dist = length(aOffset - td.xy);',
          '    float wavefront = uWaveSpeed * td.z;',
          '    float relDist = dist - wavefront;',
          '    float win = exp(-(relDist * relDist) / (uWaveWidth * uWaveWidth));',
          '    float fade = exp(-td.z / uFadeTime);',
          '    float atten = 1.0 / (1.0 + dist * 0.09);',
          '    float w = fade * win * atten * td.w;',
          '    waveHeight += w * cos(uWaveFreq * relDist);',
          '    totalWeight += w;',
          '  }',
          '  waveHeight /= max(totalWeight, 1.0);',
          '  float disp = clamp(waveHeight * uAmplitude, -uMaxHeight, uMaxHeight);',
          '  transformed.y += disp;',
          '  vHeight = disp;',
          '}'
        ].join('\n'));

      shader.fragmentShader = shader.fragmentShader
        .replace('#include <common>', [
          '#include <common>',
          'varying float vHeight;',
          'uniform vec3 uColorBase;',
          'uniform vec3 uColorHigh;',
          'uniform float uMaxHeight;'
        ].join('\n'))
        .replace('#include <color_fragment>', [
          '#include <color_fragment>',
          'float t = clamp(abs(vHeight) / max(uMaxHeight, 0.001), 0.0, 1.0);',
          'diffuseColor.rgb = mix(uColorBase, uColorHigh, t);'
        ].join('\n'));
    };

    var mesh = new THREE.InstancedMesh(geo, mat, count);
    var dummy = new THREE.Object3D();
    var offset = ((GRID - 1) * SPACING) * 0.5;
    for (var i = 0; i < GRID; i++) {
      for (var j = 0; j < GRID; j++) {
        var idx = i * GRID + j;
        var x = i * SPACING - offset;
        var z = j * SPACING - offset;
        dummy.position.set(x, 0, z);
        dummy.updateMatrix();
        mesh.setMatrixAt(idx, dummy.matrix);
        offAttr.setXY(idx, x, z);
      }
    }
    mesh.instanceMatrix.needsUpdate = true;
    offAttr.needsUpdate = true;
    scene.add(mesh);

    var rayPlane = new THREE.Mesh(
      new THREE.PlaneGeometry(BOUNDS * 1.4, BOUNDS * 1.4),
      new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, visible: false })
    );
    rayPlane.rotation.x = -Math.PI / 2;
    rayPlane.updateMatrixWorld(true);
    var raycaster = new THREE.Raycaster();
    var pointerNDC = new THREE.Vector2();

    var trail = [];
    var lastPt = null;
    var idleTimer = 0;
    var autoTimer = 1.2;

    function pushRipple(x, z, strength) {
      if (trail.length >= MAX_TRAIL) trail.shift();
      trail.push({ x: x, z: z, age: 0, s: strength });
    }
    pushRipple(0, 0, 1.0);

    var heroStage = document.querySelector('.hero-stage');
    if (heroStage) {
      heroStage.addEventListener('pointermove', function (e) {
        var rect = canvas.getBoundingClientRect();
        if (!rect.width || !rect.height) return;
        pointerNDC.set(
          ((e.clientX - rect.left) / rect.width) * 2 - 1,
          -((e.clientY - rect.top) / rect.height) * 2 + 1
        );
        mouse.copy(pointerNDC);
        raycaster.setFromCamera(pointerNDC, camera);
        var hits = raycaster.intersectObject(rayPlane);
        if (hits.length) {
          var p = hits[0].point;
          if (!lastPt || Math.hypot(p.x - lastPt.x, p.z - lastPt.z) > 0.35) {
            pushRipple(p.x, p.z, 1.0);
            lastPt = { x: p.x, z: p.z };
            idleTimer = 0;
          }
        }
      }, { passive: true });
    }

    function resize() {
      var w = Math.max(1, canvas.clientWidth);
      var h = Math.max(1, canvas.clientHeight);
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      renderer.setSize(w, h, false);
      camRadius = fitCamera();
    }
    window.addEventListener('resize', resize);
    resize();

    var lastNow = performance.now();
    var inHero = true;
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (entries) {
        inHero = entries[0].isIntersecting;
      }, { rootMargin: '120px' }).observe(canvas);
    }

    function tick(now) {
      var dt = Math.min((now - lastNow) / 1000, 0.05);
      lastNow = now;
      if (inHero && !document.hidden) {
        if (!reduced) {
          for (var k = trail.length - 1; k >= 0; k--) {
            trail[k].age += dt;
            if (trail[k].age > 6.5) trail.splice(k, 1);
          }
          idleTimer += dt;
          if (idleTimer > 1.8) {
            autoTimer += dt;
            if (autoTimer > 1.35) {
              pushRipple((Math.random() - 0.5) * BOUNDS * 0.55, (Math.random() - 0.5) * BOUNDS * 0.55, 0.9);
              autoTimer = 0;
            }
          }
        }
        uniforms.uTrailCount.value = trail.length;
        for (var m = 0; m < trail.length; m++) {
          trailVecs[m].set(trail[m].x, trail[m].z, trail[m].age, trail[m].s);
        }
        lerpedMouse.x += (mouse.x - lerpedMouse.x) * 0.05;
        lerpedMouse.y += (mouse.y - lerpedMouse.y) * 0.05;
        positionCamera(lerpedMouse.x, lerpedMouse.y);
        renderer.render(scene, camera);
      }
      requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
  })();

  /* 3. VengeanceUI GooeyTextReveal & StatsCounter */
  (function initRevealsAndCounters() {
    var gooeyEls = document.querySelectorAll('[data-gooey-reveal]');
    gooeyEls.forEach(function (el) {
      if (el.getAttribute('data-gooey-reveal') === 'immediate') {
        el.classList.add('is-animating');
      }
    });

    function animateCounter(el) {
      if (el.dataset.counted) return;
      el.dataset.counted = '1';
      var target = parseFloat(el.getAttribute('data-counter-target') || '0');
      var decimals = parseInt(el.getAttribute('data-counter-decimals') || '0', 10);
      var suffix = el.getAttribute('data-counter-suffix') || '';
      if (reduced) {
        el.textContent = target.toFixed(decimals) + suffix;
        return;
      }
      var start = performance.now();
      var dur = 1100;
      function step(now) {
        var p = Math.min(1, (now - start) / dur);
        var eased = 1 - Math.pow(1 - p, 3);
        el.textContent = (target * eased).toFixed(decimals) + suffix;
        if (p < 1) requestAnimationFrame(step);
      }
      requestAnimationFrame(step);
    }

    var counters = document.querySelectorAll('[data-counter-target]');
    if ('IntersectionObserver' in window) {
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting) return;
          if (entry.target.hasAttribute('data-gooey-reveal')) entry.target.classList.add('is-animating');
          if (entry.target.hasAttribute('data-counter-target')) animateCounter(entry.target);
          io.unobserve(entry.target);
        });
      }, { threshold: 0.25 });
      gooeyEls.forEach(function (el) {
        if (el.getAttribute('data-gooey-reveal') === 'scroll') io.observe(el);
      });
      counters.forEach(function (c) { io.observe(c); });
    } else {
      counters.forEach(animateCounter);
    }
  })();

  /* 4. VengeanceUI LiquidButton (Spring Fluid Blob + Inverted Clip Layer + Shockwave) */
  document.querySelectorAll('[data-liquid-button]').forEach(function (btn) {
    var svg = btn.querySelector('.liquid-svg');
    var blob = btn.querySelector('.lb-blob');
    var clipEll = btn.querySelector('.lb-clip-ellipse');
    var ripple = btn.querySelector('.lb-ripple');
    var src = btn.querySelector('.lb-content');
    var dst = btn.querySelector('.lb-inverted');
    if (!svg || !blob || !clipEll || !src || !dst) return;

    dst.innerHTML = src.innerHTML;

    var st = {
      x: 0, y: 0, r: 0, rv: 0, active: false,
      stretch: 1, angle: 0, targetAngle: 0, speed: 0,
      ringP: 0, ringPhase: 0, rx: 0, ry: 0,
      raf: 0, last: 0
    };

    function render() {
      var w = btn.clientWidth || 1;
      var h = btn.clientHeight || 1;
      var axis = Math.sqrt(st.stretch);
      var rx = Math.max(0, st.r * axis);
      var ry = Math.max(0, st.r / axis);
      [blob, clipEll].forEach(function (el) {
        el.setAttribute('cx', st.x.toFixed(1));
        el.setAttribute('cy', st.y.toFixed(1));
        el.setAttribute('rx', rx.toFixed(1));
        el.setAttribute('ry', ry.toFixed(1));
        el.setAttribute('transform', 'rotate(' + st.angle.toFixed(1) + ' ' + st.x.toFixed(1) + ' ' + st.y.toFixed(1) + ')');
      });
      if (ripple) {
        if (st.ringPhase > 0) {
          var rad = st.ringP * Math.max(w, h) * 0.7;
          ripple.setAttribute('cx', st.rx.toFixed(1));
          ripple.setAttribute('cy', st.ry.toFixed(1));
          ripple.setAttribute('r', rad.toFixed(1));
          ripple.setAttribute('opacity', Math.max(0, 1 - st.ringP).toFixed(2));
          ripple.style.display = 'block';
        } else {
          ripple.style.display = 'none';
        }
      }
    }

    function tick(now) {
      st.raf = 0;
      var dt = st.last ? Math.min(0.033, Math.max(0.004, (now - st.last) / 1000)) : 1 / 60;
      st.last = now;
      var w = btn.clientWidth || 1;
      var h = btn.clientHeight || 1;
      var maxD = Math.max(
        Math.hypot(st.x, st.y), Math.hypot(w - st.x, st.y),
        Math.hypot(st.x, h - st.y), Math.hypot(w - st.x, h - st.y)
      );
      var target = st.active ? maxD * 1.15 : 0;
      if (reduced) {
        st.r = target;
      } else {
        var acc = (target - st.r) * 160 - st.rv * 24;
        st.rv += acc * dt;
        st.r = Math.max(0, st.r + st.rv * dt);
        if (st.ringPhase > 0) {
          st.ringP += dt * 2.4;
          if (st.ringP >= 1) st.ringPhase = 0;
        }
      }
      render();
      if (st.active || st.ringPhase > 0 || st.r > 0.3) {
        st.raf = requestAnimationFrame(tick);
      } else {
        st.last = 0;
      }
    }
    function schedule() { if (!st.raf) st.raf = requestAnimationFrame(tick); }

    function setPt(e) {
      var r = btn.getBoundingClientRect();
      st.x = Math.max(0, Math.min(btn.clientWidth, e.clientX - r.left));
      st.y = Math.max(0, Math.min(btn.clientHeight, e.clientY - r.top));
    }

    btn.addEventListener('pointerenter', function (e) { setPt(e); st.active = true; schedule(); });
    btn.addEventListener('pointermove', function (e) { setPt(e); schedule(); });
    btn.addEventListener('pointerleave', function (e) { setPt(e); st.active = false; schedule(); });
    btn.addEventListener('pointerdown', function (e) {
      setPt(e);
      st.rx = st.x; st.ry = st.y; st.ringP = 0; st.ringPhase = 1;
      st.rv += 140;
      schedule();
    });
  });

  /* 5. Demo Video + Sound Toggle + Cinema Modal */
  (function initVideo() {
    var vid = document.getElementById('v13-demo-video');
    var modalVid = document.getElementById('v13-modal-video');
    var fab = document.getElementById('v13-sound-fab');
    var svg = document.getElementById('v13-sound-svg');
    var label = document.getElementById('v13-sound-label');
    var playBtn = document.getElementById('v13-play-btn');
    var muteBtn = document.getElementById('v13-mute-btn');
    var theaterBtn = document.getElementById('v13-theater-btn');
    var dialog = document.getElementById('v13-cinema-dialog');
    var modalSound = document.getElementById('v13-modal-sound');
    var modalClose = document.getElementById('v13-modal-close');

    function syncMute(muted) {
      if (vid) vid.muted = muted;
      if (modalVid) modalVid.muted = muted;
      if (svg) {
        svg.innerHTML = muted
          ? '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><line x1="23" y1="9" x2="17" y2="15"/><line x1="17" y1="9" x2="23" y2="15"/>'
          : '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/>';
      }
      if (fab) fab.classList.toggle('is-unmuted', !muted);
      if (label) label.textContent = muted ? 'Muted \u00b7 Tap for SFX' : 'SFX On \u00b7 Tap to Mute';
      if (muteBtn) {
        muteBtn.textContent = muted ? 'Unmute SFX' : 'Mute SFX';
        muteBtn.classList.toggle('is-unmuted', !muted);
      }
      if (modalSound) modalSound.textContent = muted ? 'Unmute SFX' : 'Mute SFX';
    }

    function toggleMute() {
      var next = vid ? !vid.muted : false;
      syncMute(next);
    }
    if (fab) fab.addEventListener('click', toggleMute);
    if (muteBtn) muteBtn.addEventListener('click', toggleMute);
    if (modalSound) modalSound.addEventListener('click', toggleMute);

    if (playBtn && vid) {
      playBtn.addEventListener('click', function () {
        if (vid.paused) { vid.play().catch(function () {}); playBtn.textContent = 'Pause'; }
        else { vid.pause(); playBtn.textContent = 'Play'; }
      });
    }
    if (theaterBtn && dialog && modalVid) {
      theaterBtn.addEventListener('click', function () {
        if (vid) modalVid.currentTime = vid.currentTime;
        if (typeof dialog.showModal === 'function') dialog.showModal();
        else dialog.setAttribute('open', '');
        modalVid.play().catch(function () {});
      });
    }
    if (modalClose && dialog && modalVid) {
      modalClose.addEventListener('click', function () {
        modalVid.pause();
        if (typeof dialog.close === 'function') dialog.close();
        else dialog.removeAttribute('open');
      });
    }
    if (dialog && modalVid) {
      dialog.addEventListener('click', function (e) {
        if (e.target === dialog) { modalVid.pause(); dialog.close(); }
      });
      dialog.addEventListener('close', function () { modalVid.pause(); });
    }
  })();

  /* 6. Interactive Space Monitor + 3D SSD Vault + Drag-to-Compare Wiper */
  (function initStorageLab() {
    var archSize = 100;
    var freeSize = 12;
    var simMode = 'zero';
    var simProgress = 0;
    var simPaused = false;
    var lastTime = performance.now();

    var zeroBtn = document.getElementById('v13-sim-zero');
    var stdBtn = document.getElementById('v13-sim-std');
    var badge = document.getElementById('v13-sim-badge');
    var fnameEl = document.getElementById('v13-sim-fname');
    var pctEl = document.getElementById('v13-sim-pct');
    var segExt = document.getElementById('v13-seg-ext');
    var segArch = document.getElementById('v13-seg-arch');
    var barErr = document.getElementById('v13-bar-err');
    var valExt = document.getElementById('v13-val-ext');
    var valArch = document.getElementById('v13-val-arch');
    var valFree = document.getElementById('v13-val-free');
    var chartRead = document.getElementById('v13-chart-readout');
    var flatArea = document.getElementById('v13-flat-area');
    var flatLine = document.getElementById('v13-flat-line');
    var flatDot = document.getElementById('v13-flat-dot');
    var archSlider = document.getElementById('v13-arch-slider');
    var freeSlider = document.getElementById('v13-free-slider');
    var archOut = document.getElementById('v13-arch-out');
    var freeOut = document.getElementById('v13-free-out');

    function setSimMode(m) {
      simMode = m;
      simProgress = 0;
      if (zeroBtn) { zeroBtn.classList.toggle('is-active', m === 'zero'); zeroBtn.setAttribute('aria-pressed', String(m === 'zero')); }
      if (stdBtn) { stdBtn.classList.toggle('is-active', m === 'std'); stdBtn.setAttribute('aria-pressed', String(m === 'std')); }
    }
    if (zeroBtn) zeroBtn.addEventListener('click', function () { setSimMode('zero'); });
    if (stdBtn) stdBtn.addEventListener('click', function () { setSimMode('std'); });

    document.querySelectorAll('.chip-btn[data-arch]').forEach(function (chip) {
      chip.addEventListener('click', function () {
        document.querySelectorAll('.chip-btn[data-arch]').forEach(function (c) { c.classList.remove('is-active'); });
        chip.classList.add('is-active');
        archSize = parseFloat(chip.getAttribute('data-arch'));
        freeSize = parseFloat(chip.getAttribute('data-free'));
        if (archSlider) archSlider.value = String(archSize);
        if (freeSlider) freeSlider.value = String(freeSize);
        if (archOut) archOut.textContent = archSize + ' GB';
        if (freeOut) freeOut.textContent = freeSize + ' GB';
        if (fnameEl) fnameEl.textContent = chip.getAttribute('data-name') || 'Archive.zip';
        simProgress = 0;
      });
    });

    if (archSlider) archSlider.addEventListener('input', function () {
      archSize = parseFloat(archSlider.value);
      if (archOut) archOut.textContent = archSize + ' GB';
      simProgress = 0;
    });
    if (freeSlider) freeSlider.addEventListener('input', function () {
      freeSize = parseFloat(freeSlider.value);
      if (freeOut) freeOut.textContent = freeSize + ' GB';
      simProgress = 0;
    });

    var pauseBtn = document.getElementById('v13-sim-pause');
    var replayBtn = document.getElementById('v13-sim-replay');
    if (pauseBtn) pauseBtn.addEventListener('click', function () {
      simPaused = !simPaused;
      pauseBtn.textContent = simPaused ? 'Resume' : 'Pause';
    });
    if (replayBtn) replayBtn.addEventListener('click', function () {
      simProgress = 0;
      simPaused = false;
      if (pauseBtn) pauseBtn.textContent = 'Pause';
    });

    function stepSim(now) {
      var dt = Math.min((now - lastTime) / 1000, 0.05);
      lastTime = now;
      if (!simPaused && !reduced) {
        simProgress += dt * 0.22;
        if (simProgress > 1.25) simProgress = 0;
      }
      var p = Math.min(1, reduced ? 0.65 : simProgress);
      var cap = archSize + freeSize;
      var ext = p * archSize;
      var archLeft = simMode === 'zero' ? (1 - p) * archSize : archSize;
      var failRatio = freeSize / Math.max(1, archSize);
      var choked = simMode === 'std' && p >= failRatio;
      var shownExt = choked ? freeSize : ext;
      var freeNow = Math.max(0, cap - shownExt - archLeft);

      if (segExt) segExt.style.width = ((shownExt / cap) * 100).toFixed(1) + '%';
      if (segArch) segArch.style.width = ((archLeft / cap) * 100).toFixed(1) + '%';
      if (barErr) {
        barErr.hidden = !choked;
        if (choked) barErr.textContent = 'Drive Full — Standard extractor needs ' + Math.max(1, Math.round(archSize - freeSize)) + ' GB more!';
      }
      if (pctEl) pctEl.textContent = choked ? 'Failed at ' + Math.round(failRatio * 100) + '%' : 'Unpacking ' + Math.round(p * 100) + '%';
      if (valExt) valExt.textContent = shownExt.toFixed(1) + ' GB';
      if (valArch) valArch.textContent = archLeft.toFixed(1) + ' GB';
      if (valFree) valFree.textContent = freeNow.toFixed(1) + ' GB';

      if (badge) {
        badge.className = 'status-badge ' + (choked ? 'is-danger' : 'is-safe');
        badge.textContent = choked ? 'Drive Full · 0.0 GB left' : 'Safe · ' + freeNow.toFixed(1) + ' GB flat';
      }

      if (flatLine && flatArea && flatDot && chartRead) {
        var xEnd = Math.max(4, Math.min(556, p * 556));
        if (simMode === 'zero') {
          flatLine.setAttribute('d', 'M0,24 L' + xEnd.toFixed(1) + ',24');
          flatLine.setAttribute('stroke', '#10B981');
          flatArea.setAttribute('d', 'M0,24 L' + xEnd.toFixed(1) + ',24 L' + xEnd.toFixed(1) + ',68 L0,68 Z');
          flatArea.setAttribute('fill', 'rgba(16,185,129,0.22)');
          flatDot.setAttribute('cx', xEnd.toFixed(1));
          flatDot.setAttribute('cy', '24');
          flatDot.setAttribute('fill', '#10B981');
          chartRead.textContent = 'Locked flat at ' + freeSize.toFixed(1) + ' GB';
        } else {
          var dropX = Math.min(xEnd, failRatio * 556);
          var dropY = 24 + (Math.min(p, failRatio) / Math.max(0.01, failRatio)) * 42;
          flatLine.setAttribute('d', 'M0,24 L' + dropX.toFixed(1) + ',' + dropY.toFixed(1));
          flatLine.setAttribute('stroke', '#EF4444');
          flatArea.setAttribute('d', 'M0,24 L' + dropX.toFixed(1) + ',' + dropY.toFixed(1) + ' L' + dropX.toFixed(1) + ',68 L0,68 Z');
          flatArea.setAttribute('fill', 'rgba(239,68,68,0.22)');
          flatDot.setAttribute('cx', dropX.toFixed(1));
          flatDot.setAttribute('cy', dropY.toFixed(1));
          flatDot.setAttribute('fill', '#EF4444');
          chartRead.textContent = choked ? 'Crashed at 0.0 GB free' : 'Draining: ' + freeNow.toFixed(1) + ' GB left';
        }
      }
      requestAnimationFrame(stepSim);
    }
    requestAnimationFrame(stepSim);

    /* Three.js 3D Orbitable SSD Vault */
    var vaultCanvas = document.getElementById('v13-three-canvas');
    var vaultBox = document.getElementById('v13-three-box');
    var v3Zero = document.getElementById('v13-3d-zero');
    var v3Std = document.getElementById('v13-3d-std');
    var v3Pause = document.getElementById('v13-3d-pause');
    var v3Note = document.getElementById('v13-3d-note');

    if (vaultCanvas && vaultBox && typeof THREE !== 'undefined') {
      var vRenderer;
      try {
        vRenderer = new THREE.WebGLRenderer({ canvas: vaultCanvas, antialias: true, alpha: true });
      } catch (e) { vRenderer = null; }
      if (vRenderer) {
        var vScene = new THREE.Scene();
        var vCam = new THREE.PerspectiveCamera(42, 1.4, 0.1, 100);
        vCam.position.set(0, 3.2, 7.6);
        vCam.lookAt(0, 0, 0);

        vScene.add(new THREE.AmbientLight(0xffffff, 0.75));
        var dLight = new THREE.DirectionalLight(0x38bdf8, 1.4);
        dLight.position.set(5, 8, 6);
        vScene.add(dLight);

        var rootGrp = new THREE.Group();
        vScene.add(rootGrp);

        var cage = new THREE.LineSegments(
          new THREE.EdgesGeometry(new THREE.BoxGeometry(4.2, 2.6, 2.6)),
          new THREE.LineBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.45 })
        );
        rootGrp.add(cage);

        var cubes = [];
        var cGeo = new THREE.BoxGeometry(0.46, 0.46, 0.46);
        for (var ix = 0; ix < 6; ix++) {
          for (var iy = 0; iy < 3; iy++) {
            for (var iz = 0; iz < 3; iz++) {
              var cMat = new THREE.MeshStandardMaterial({ color: 0x3b82f6, roughness: 0.3, metalness: 0.25 });
              var c = new THREE.Mesh(cGeo, cMat);
              var bx = -1.5 + ix * 0.6;
              var by = -0.65 + iy * 0.65;
              var bz = -0.65 + iz * 0.65;
              c.position.set(bx, by, bz);
              c.userData = { bx: bx, by: by, bz: bz, idx: cubes.length };
              rootGrp.add(c);
              cubes.push(c);
            }
          }
        }

        var vMode = 'zero';
        var vPaused = false;
        var vTime = 0;
        var dragging = false, px = 0, py = 0, rotY = 0.45, rotX = 0.18;

        vaultBox.addEventListener('pointerdown', function (e) { dragging = true; px = e.clientX; py = e.clientY; });
        window.addEventListener('pointerup', function () { dragging = false; });
        window.addEventListener('pointermove', function (e) {
          if (!dragging) return;
          rotY += (e.clientX - px) * 0.008;
          rotX = Math.max(-0.7, Math.min(0.7, rotX + (e.clientY - py) * 0.006));
          px = e.clientX; py = e.clientY;
        });

        if (v3Zero) v3Zero.addEventListener('click', function () {
          vMode = 'zero'; vTime = 0;
          v3Zero.classList.add('is-active'); if (v3Std) v3Std.classList.remove('is-active');
          if (v3Note) v3Note.textContent = 'Blue archive clusters transform inside the exact same drive boundary into emerald unpacked files — zero overflow.';
        });
        if (v3Std) v3Std.addEventListener('click', function () {
          vMode = 'std'; vTime = 0;
          v3Std.classList.add('is-active'); if (v3Zero) v3Zero.classList.remove('is-active');
          if (v3Note) v3Note.textContent = 'Standard extractors force every cube out simultaneously — overflowing the SSD chamber in red.';
        });
        if (v3Pause) v3Pause.addEventListener('click', function () {
          vPaused = !vPaused; v3Pause.textContent = vPaused ? 'Resume 3D' : 'Pause 3D';
        });

        function resizeVault() {
          var w = Math.max(1, vaultBox.clientWidth);
          var h = Math.max(1, vaultBox.clientHeight);
          vCam.aspect = w / h;
          vCam.updateProjectionMatrix();
          vRenderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
          vRenderer.setSize(w, h, false);
        }
        window.addEventListener('resize', resizeVault);
        resizeVault();

        function loopVault() {
          if (!vPaused && !reduced) {
            vTime += 0.009;
            if (!dragging) rotY += 0.0035;
          }
          var cycle = (vTime % 1.4) / 1.4;
          var threshold = Math.floor(cycle * cubes.length);
          for (var i = 0; i < cubes.length; i++) {
            var m = cubes[i];
            if (vMode === 'zero') {
              var done = i <= threshold;
              m.material.color.setHex(done ? 0x10b981 : 0x3b82f6);
              m.position.set(m.userData.bx, m.userData.by, m.userData.bz);
              m.scale.setScalar(done ? 0.94 : 1.0);
            } else {
              var overflow = i <= threshold;
              m.material.color.setHex(overflow ? 0xef4444 : 0x3b82f6);
              var push = overflow ? 1.55 : 1.0;
              m.position.set(m.userData.bx * push, m.userData.by * push, m.userData.bz * push);
              m.scale.setScalar(1.0);
            }
          }
          cage.material.color.setHex(vMode === 'zero' ? 0x38bdf8 : 0xef4444);
          rootGrp.rotation.y = rotY;
          rootGrp.rotation.x = rotX;
          vRenderer.render(vScene, vCam);
          requestAnimationFrame(loopVault);
        }
        requestAnimationFrame(loopVault);
      }
    }

    /* Drag-to-Compare Split Wiper */
    var wipeRange = document.getElementById('v13-wipe-range');
    var wipeZero = document.getElementById('v13-wipe-zero');
    var wipeHandle = document.getElementById('v13-wipe-handle');
    var wipeReadout = document.getElementById('v13-wipe-readout');
    if (wipeRange && wipeZero && wipeHandle) {
      wipeRange.addEventListener('input', function () {
        var val = wipeRange.value;
        wipeZero.style.clipPath = 'inset(0 ' + (100 - val) + '% 0 0)';
        wipeHandle.style.left = val + '%';
        if (wipeReadout) wipeReadout.textContent = val + '% Split';
      });
    }
  })();

  /* 7. VengeanceUI ResearchBentoGrid */
  (function initBento() {
    var tileBg = document.getElementById('bento-tile-bg');
    if (tileBg) {
      var litSet = new Set([5, 14, 29, 41, 56, 72, 85, 99, 112, 127]);
      var html = '';
      for (var i = 0; i < 144; i++) {
        html += '<span class="' + (litSet.has(i) ? 'is-lit' : '') + '"></span>';
      }
      tileBg.innerHTML = html;
    }

    var formats = [
      {
        title: 'Tail-to-Head ZIP & ZIP64 Truncation',
        desc: 'Extracts members from archive tail backwards, flushes each file, then calls SetEndOfFile / ftruncate so the archive physically shrinks in lockstep.',
        badge: 'Built-in \u00b7 0.00 GB Extra'
      },
      {
        title: 'Crash-Safe RAR4 Store Progressive Unlink',
        desc: 'Streams split .part1.rar Store archives with HMAC journals, SHA-256 readback checks, and automatic deletion of completed intermediate parts.',
        badge: 'Built-in \u00b7 Sparse + Unlink'
      },
      {
        title: 'Conservative RAR5 Extent Scanner (v0.4.0)',
        desc: 'Maps conservative RAR5 member extents and verifies free space budgets upfront before extracting or reclaiming eligible blocks safely.',
        badge: 'v0.4.0 \u00b7 Preflight Verified'
      },
      {
        title: 'Guarded 7z Block Reclamation (v0.4.0 Beta)',
        desc: 'Maps validated independent 7z streams to archive files and punches sparse holes only after verified write + readback integrity checks pass.',
        badge: 'v0.4.0 \u00b7 Guarded Beta'
      },
      {
        title: 'Source-Preserving TAR / GZ / BZ2 / XZ',
        desc: 'Streams standard TAR family archives safely with upfront path-traversal checks and accurate filesystem headroom validation.',
        badge: 'Built-in \u00b7 Source Safe'
      }
    ];

    var chips = document.querySelectorAll('.bento-chip[data-bento-idx]');
    var cursor = document.getElementById('bento-cursor');
    var titleEl = document.getElementById('bento-format-title');
    var descEl = document.getElementById('bento-format-desc');
    var badgeEl = document.getElementById('bento-format-badge');
    var stops = ['15%', '32%', '50%', '68%', '84%'];

    chips.forEach(function (chip) {
      chip.addEventListener('click', function () {
        var idx = parseInt(chip.getAttribute('data-bento-idx'), 10);
        chips.forEach(function (c, i) {
          c.classList.toggle('is-selected', i === idx);
          c.setAttribute('aria-selected', String(i === idx));
        });
        if (cursor) cursor.style.left = stops[idx] || '50%';
        var item = formats[idx];
        if (item) {
          if (titleEl) titleEl.textContent = item.title;
          if (descEl) descEl.textContent = item.desc;
          if (badgeEl) badgeEl.textContent = item.badge;
        }
      });
    });

    var pauseBtn = document.getElementById('bento-pause-btn');
    var pauseLbl = document.getElementById('bento-pause-label');
    var pauseDesc = document.getElementById('bento-pause-desc');
    if (pauseBtn && pauseLbl) {
      pauseBtn.addEventListener('click', function () {
        var paused = pauseBtn.getAttribute('aria-pressed') === 'true';
        var next = !paused;
        pauseBtn.setAttribute('aria-pressed', String(next));
        pauseLbl.textContent = next ? 'Resume' : 'Pause';
        if (pauseDesc) {
          pauseDesc.textContent = next
            ? 'Extraction journal sealed cleanly. Reopen anytime to resume right from the verified checkpoint.'
            : 'HMAC-authenticated sidecar journals track every finished extent so power cuts never corrupt your drive.';
        }
      });
    }
  })();

  /* 8. VengeanceUI TapReveal (Pixel-Shimmer Canvas Dissolve from Click Point) */
  document.querySelectorAll('[data-tap-reveal]').forEach(function (card, cardIdx) {
    var canvas = card.querySelector('.tap-canvas');
    var hideBtn = card.querySelector('.tap-hide-btn');
    if (!canvas) return;
    var ctx = canvas.getContext('2d');
    var cell = 9;
    var cols = 0, rows = 0, w = 0, h = 0;
    var state = 'sealed';
    var raf = 0;

    function getPalette() {
      var cs = getComputedStyle(htmlEl);
      return {
        base: cs.getPropertyValue('--surface-solid').trim() || '#0C1222',
        shades: [
          cs.getPropertyValue('--tap-1').trim() || '#0e1629',
          cs.getPropertyValue('--tap-2').trim() || '#121c33',
          cs.getPropertyValue('--tap-3').trim() || '#16223e'
        ],
        twinkle: cs.getPropertyValue('--tap-twinkle').trim() || '#38bdf8',
        flash: cs.getPropertyValue('--tap-flash').trim() || '#e2ff00'
      };
    }

    function shade(i) {
      var pal = getPalette();
      var v = ((i * 2654435761 + cardIdx * 97) >>> 0) % 10;
      return pal.shades[v < 6 ? 0 : v < 9 ? 1 : 2];
    }

    function paintCell(i, color, pal) {
      var x = (i % cols) * cell;
      var y = Math.floor(i / cols) * cell;
      ctx.fillStyle = pal.base;
      ctx.fillRect(x, y, cell, cell);
      ctx.fillStyle = color;
      ctx.fillRect(x, y, cell - 1, cell - 1);
    }

    function paintAll() {
      if (state !== 'sealed') return;
      var pal = getPalette();
      ctx.fillStyle = pal.base;
      ctx.fillRect(0, 0, w, h);
      for (var i = 0; i < cols * rows; i++) paintCell(i, shade(i), pal);
    }

    function resize() {
      w = card.clientWidth || 300;
      h = card.clientHeight || 190;
      var dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = w * dpr;
      canvas.height = h * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      cols = Math.ceil(w / cell);
      rows = Math.ceil(h / cell);
      if (state === 'sealed') paintAll();
    }
    resize();
    window.addEventListener('resize', resize);
    window.addEventListener('v13-theme-change', function () { setTimeout(paintAll, 20); });

    function shimmer() {
      if (state === 'sealed' && !reduced && cols * rows > 0) {
        var pal = getPalette();
        for (var k = 0; k < 2; k++) {
          var idx = Math.floor(Math.random() * cols * rows);
          paintCell(idx, Math.random() < 0.4 ? pal.twinkle : pal.shades[2], pal);
        }
      }
      raf = requestAnimationFrame(shimmer);
    }
    raf = requestAnimationFrame(shimmer);

    function revealFrom(ox, oy) {
      if (state !== 'sealed') return;
      state = 'revealing';
      card.classList.add('is-revealed');
      if (reduced) { state = 'open'; ctx.clearRect(0, 0, w, h); return; }

      var pal = getPalette();
      var reach = Math.max(Math.hypot(ox, oy), Math.hypot(w - ox, oy), Math.hypot(ox, h - oy), Math.hypot(w - ox, h - oy)) || 1;
      var count = cols * rows;
      var times = new Float32Array(count);
      var order = new Uint32Array(count);
      for (var i = 0; i < count; i++) {
        var cx = (i % cols) * cell + cell * 0.5;
        var cy = Math.floor(i / cols) * cell + cell * 0.5;
        times[i] = (Math.hypot(cx - ox, cy - oy) / reach) * 440 + Math.random() * 120;
        order[i] = i;
      }
      order.sort(function (a, b) { return times[a] - times[b]; });

      var lit = 0, cleared = 0, started = -1;
      function step(now) {
        if (started < 0) started = now;
        var el = now - started;
        while (lit < count && times[order[lit]] <= el) paintCell(order[lit++], pal.flash, pal);
        while (cleared < lit && times[order[cleared]] + 65 <= el) {
          var idx = order[cleared++];
          ctx.clearRect((idx % cols) * cell, Math.floor(idx / cols) * cell, cell, cell);
        }
        if (cleared < count) requestAnimationFrame(step);
        else { state = 'open'; ctx.clearRect(0, 0, w, h); }
      }
      requestAnimationFrame(step);
    }

    card.addEventListener('click', function (e) {
      if (state !== 'sealed') return;
      var r = card.getBoundingClientRect();
      revealFrom(e.clientX - r.left, e.clientY - r.top);
    });
    if (hideBtn) {
      hideBtn.addEventListener('click', function (e) {
        e.stopPropagation();
        state = 'sealed';
        card.classList.remove('is-revealed');
        paintAll();
      });
    }
  });

  /* 9. VengeanceUI HighlightGrid */
  (function initHighlightGrid() {
    var grid = document.getElementById('v13-highlight-grid');
    var pill = document.getElementById('v13-hg-pill');
    if (!grid || !pill) return;
    var cells = Array.from(grid.querySelectorAll('.hg-cell'));

    function moveTo(cell) {
      var gr = grid.getBoundingClientRect();
      var cr = cell.getBoundingClientRect();
      pill.style.opacity = '1';
      pill.style.transform = 'translate(' + (cr.left - gr.left) + 'px,' + (cr.top - gr.top) + 'px)';
      pill.style.width = cr.width + 'px';
      pill.style.height = cr.height + 'px';
      pill.style.backgroundColor = cell.getAttribute('data-hg-color') || '#2563EB';
      cells.forEach(function (c) { c.classList.toggle('is-active', c === cell); });
    }

    cells.forEach(function (c) {
      c.addEventListener('mouseenter', function () { moveTo(c); });
      c.addEventListener('focus', function () { moveTo(c); });
    });
    window.addEventListener('resize', function () {
      var act = grid.querySelector('.hg-cell.is-active') || cells[0];
      if (act) moveTo(act);
    });
    if (cells[0]) setTimeout(function () { moveTo(cells[0]); }, 80);
  })();

  /* 10. VengeanceUI TwistingRibbon Canvas Divider */
  (function initTwistingRibbon() {
    var canvas = document.getElementById('v13-twisting-ribbon');
    if (!canvas) return;
    var ctx = canvas.getContext('2d');
    var SEGMENTS = 220;
    var t = 0;

    function resize() {
      var dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.max(1, canvas.clientWidth * dpr);
      canvas.height = Math.max(1, canvas.clientHeight * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    window.addEventListener('resize', resize);
    resize();

    function lerp(a, b, f) {
      return [Math.round(a[0] + (b[0] - a[0]) * f), Math.round(a[1] + (b[1] - a[1]) * f), Math.round(a[2] + (b[2] - a[2]) * f)];
    }

    function frame() {
      var w = canvas.clientWidth || 800;
      var h = canvas.clientHeight || 110;
      ctx.clearRect(0, 0, w, h);
      if (!reduced) t += 0.02;

      var pts = [];
      for (var i = 0; i <= SEGMENTS; i++) {
        var pr = i / SEGMENTS;
        pts.push({
          x: pr * w * 1.15 - w * 0.07,
          y: h * 0.5 + Math.sin(pr * Math.PI * 3.5 + t * 0.8) * 28 + Math.sin(pr * Math.PI * 7 + t * 1.2) * 8
        });
      }
      var tops = [], bots = [], twists = [];
      for (var i = 0; i <= SEGMENTS; i++) {
        var dx = i === 0 ? pts[1].x - pts[0].x : i === SEGMENTS ? pts[SEGMENTS].x - pts[SEGMENTS - 1].x : pts[i + 1].x - pts[i - 1].x;
        var dy = i === 0 ? pts[1].y - pts[0].y : i === SEGMENTS ? pts[SEGMENTS].y - pts[SEGMENTS - 1].y : pts[i + 1].y - pts[i - 1].y;
        var len = Math.hypot(dx, dy) || 1;
        var nx = -dy / len, ny = dx / len;
        var tw = Math.cos((i / SEGMENTS) * Math.PI * 6 + t * 0.6);
        var rw = 10 * Math.abs(tw) * (tw >= 0 ? 1 : -1);
        twists.push(tw);
        tops.push({ x: pts[i].x + nx * rw, y: pts[i].y + ny * rw });
        bots.push({ x: pts[i].x - nx * rw, y: pts[i].y - ny * rw });
      }

      var colA = [56, 189, 248], colB = [16, 185, 129], colC = [226, 255, 0], face = [37, 99, 235];
      for (var i = 0; i < SEGMENTS; i++) {
        var cyc = (((i / SEGMENTS) * 2 + t * 0.25) % 1 + 1) % 1;
        var fold = cyc < 1 / 3 ? lerp(colA, colB, cyc * 3) : cyc < 2 / 3 ? lerp(colB, colC, (cyc - 1 / 3) * 3) : lerp(colC, colA, (cyc - 2 / 3) * 3);
        var c = lerp(fold, face, Math.pow(Math.abs(twists[i]), 1.2));
        ctx.fillStyle = 'rgb(' + c[0] + ',' + c[1] + ',' + c[2] + ')';
        ctx.beginPath();
        ctx.moveTo(tops[i].x, tops[i].y);
        ctx.lineTo(tops[i + 1].x, tops[i + 1].y);
        ctx.lineTo(bots[i + 1].x, bots[i + 1].y);
        ctx.lineTo(bots[i].x, bots[i].y);
        ctx.closePath();
        ctx.fill();
      }
      requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  })();

  /* 11. Plushy Eye Tracking + OS Tabs + Copy Buttons + VengeanceUI FaqAccordion */
  (function initDownloadAndFaq() {
    var pL = document.getElementById('v13-pupil-l');
    var pR = document.getElementById('v13-pupil-r');
    var plushyBtn = document.getElementById('v13-plushy-btn');
    var plushyBubble = document.getElementById('v13-plushy-bubble');
    var quotes = ['v0.4.0 \u00b7 Zero double space!', 'RAR5 & 7z block reclaim!', '100% offline & MIT!', 'Safe tail truncation!'];
    var qi = 0;

    if (pL && pR && !reduced) {
      window.addEventListener('pointermove', function (e) {
        var r = plushyBtn ? plushyBtn.getBoundingClientRect() : null;
        if (!r) return;
        var dx = Math.max(-2.6, Math.min(2.6, (e.clientX - (r.left + r.width * 0.5)) / 90));
        var dy = Math.max(-2.2, Math.min(2.2, (e.clientY - (r.top + r.height * 0.5)) / 90));
        var tr = 'translate(' + dx.toFixed(1) + 'px,' + dy.toFixed(1) + 'px)';
        pL.style.transform = tr;
        pR.style.transform = tr;
      }, { passive: true });
    }
    if (plushyBtn && plushyBubble) {
      plushyBtn.addEventListener('click', function () {
        qi = (qi + 1) % quotes.length;
        plushyBubble.textContent = quotes[qi];
      });
    }

    var osTabs = document.querySelectorAll('[data-v13-os]');
    var osPanes = document.querySelectorAll('[data-v13-pane]');
    osTabs.forEach(function (tab) {
      tab.addEventListener('click', function () {
        var os = tab.getAttribute('data-v13-os');
        osTabs.forEach(function (t) {
          var on = t === tab;
          t.classList.toggle('is-active', on);
          t.setAttribute('aria-selected', String(on));
        });
        osPanes.forEach(function (p) { p.hidden = p.getAttribute('data-v13-pane') !== os; });
      });
    });

    function wireCopy(btnId, codeId, idleText) {
      var btn = document.getElementById(btnId);
      var code = document.getElementById(codeId);
      if (!btn || !code) return;
      btn.addEventListener('click', function () {
        if (navigator.clipboard) navigator.clipboard.writeText(code.textContent.trim()).catch(function () {});
        btn.textContent = 'Copied!';
        setTimeout(function () { btn.textContent = idleText; }, 1600);
      });
    }
    wireCopy('v13-copy-sha', 'v13-sha-code', 'Copy SHA-256');
    wireCopy('v13-copy-cli', 'v13-cli-code', 'Copy Command');

    document.querySelectorAll('.v13-faq-trigger').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var item = btn.closest('.v13-faq-item');
        var isOpen = item.classList.contains('is-open');
        document.querySelectorAll('.v13-faq-item').forEach(function (x) {
          x.classList.remove('is-open');
          x.querySelector('.v13-faq-trigger').setAttribute('aria-expanded', 'false');
          x.querySelector('.faq-pm').textContent = '+';
        });
        if (!isOpen) {
          item.classList.add('is-open');
          btn.setAttribute('aria-expanded', 'true');
          btn.querySelector('.faq-pm').textContent = '\u2212';
        }
      });
    });
  })();

  /* 12. VengeanceUI AnimatedFooter (Procedural Cursor-Lit ASCII Art + Wordmark Character Reveal) */
  (function initAnimatedFooter() {
    var footer = document.getElementById('v13-footer');
    var wordmark = document.getElementById('v13-footer-wordmark');
    if (wordmark) {
      'ZeroExtract'.split('').forEach(function (ch, idx) {
        var sp = document.createElement('span');
        sp.textContent = ch;
        sp.style.transitionDelay = (Math.abs(idx - 5) * 45) + 'ms';
        wordmark.appendChild(sp);
      });
    }
    if (footer && 'IntersectionObserver' in window) {
      new IntersectionObserver(function (entries) {
        if (entries[0].isIntersecting) footer.classList.add('is-revealed');
      }, { threshold: 0.2 }).observe(footer);
    } else if (footer) {
      footer.classList.add('is-revealed');
    }

    var ramp = '....:::===++xxXX##01';
    function setupAsciiWing(canvasId, side) {
      var canvas = document.getElementById(canvasId);
      if (!canvas) return null;
      var ctx = canvas.getContext('2d');
      var COLS = 52, ROWS = 24, CS = 14;
      canvas.width = COLS * CS;
      canvas.height = ROWS * CS;
      var cells = [];

      for (var r = 0; r < ROWS; r++) {
        for (var c = 0; c < COLS; c++) {
          var nx = side < 0 ? c / COLS : 1 - c / COLS;
          var ny = (r - ROWS * 0.5) / (ROWS * 0.5);
          var wave = Math.sin(nx * 5.2 + ny * 3.1) * 0.5 + 0.5;
          var falloff = Math.max(0, 1 - nx * 0.92 - Math.abs(ny) * 0.38);
          var val = falloff * (0.4 + 0.6 * wave);
          if (val > 0.16) {
            var ci = Math.min(ramp.length - 1, Math.floor(val * ramp.length));
            cells.push({ c: c, r: r, ch: ramp[ci], litUntil: 0 });
          }
        }
      }
      return { canvas: canvas, ctx: ctx, cells: cells, cols: COLS, rows: ROWS, cs: CS };
    }

    var leftWing = setupAsciiWing('ascii-left-canvas', -1);
    var rightWing = setupAsciiWing('ascii-right-canvas', 1);
    var wings = [leftWing, rightWing].filter(Boolean);
    var leftWrap = document.getElementById('ascii-left-wrap');
    var rightWrap = document.getElementById('ascii-right-wrap');

    if (footer && wings.length) {
      footer.addEventListener('pointermove', function (e) {
        var now = Date.now();
        var rect = footer.getBoundingClientRect();
        var px = ((e.clientX - rect.left) / Math.max(1, rect.width) - 0.5) * 20;
        var py = ((e.clientY - rect.top) / Math.max(1, rect.height) - 0.5) * 14;
        if (leftWrap) leftWrap.style.transform = 'translate(' + px.toFixed(1) + 'px,' + (-py).toFixed(1) + 'px)';
        if (rightWrap) rightWrap.style.transform = 'translate(' + (-px).toFixed(1) + 'px,' + (-py).toFixed(1) + 'px)';

        wings.forEach(function (w) {
          var cr = w.canvas.getBoundingClientRect();
          if (!cr.width) return;
          var mc = ((e.clientX - cr.left) / cr.width) * w.cols;
          var mr = ((e.clientY - cr.top) / cr.height) * w.rows;
          w.cells.forEach(function (cell) {
            if (Math.hypot(mc - cell.c, mr - cell.r) < 5.5 && Math.random() < 0.45) {
              cell.litUntil = now + 340;
            }
          });
        });
      }, { passive: true });

      function drawAscii() {
        var now = Date.now();
        var dark = htmlEl.classList.contains('dark');
        wings.forEach(function (w) {
          w.ctx.clearRect(0, 0, w.cols * w.cs, w.rows * w.cs);
          w.ctx.font = '12px monospace';
          w.ctx.textAlign = 'center';
          w.ctx.textBaseline = 'middle';
          for (var i = 0; i < w.cells.length; i++) {
            var cell = w.cells[i];
            var lit = cell.litUntil > now;
            var x = cell.c * w.cs;
            var y = cell.r * w.cs;
            if (lit) {
              w.ctx.fillStyle = dark ? '#38BDF8' : '#2563EB';
              w.ctx.fillRect(x, y, w.cs, w.cs);
              w.ctx.fillStyle = '#060913';
            } else {
              w.ctx.fillStyle = dark ? 'rgba(56, 189, 248, 0.28)' : 'rgba(37, 99, 235, 0.25)';
            }
            w.ctx.fillText(cell.ch, x + w.cs * 0.5, y + w.cs * 0.5);
          }
        });
        requestAnimationFrame(drawAscii);
      }
      requestAnimationFrame(drawAscii);
    }
  })();

  /* 13. VengeanceUI AwwwardsNav Bottom Dock Toggle */
  (function initAwwwardsNav() {
    var nav = document.getElementById('v13-awwwards-nav');
    var btn = document.getElementById('aw-more-btn');
    var mega = document.getElementById('aw-mega');
    var icoList = btn ? btn.querySelector('.aw-ico-list') : null;
    var icoClose = btn ? btn.querySelector('.aw-ico-close') : null;
    if (!nav || !btn || !mega) return;

    function setOpen(open) {
      nav.classList.toggle('is-open', open);
      btn.setAttribute('aria-expanded', String(open));
      mega.hidden = !open;
      if (icoList) icoList.hidden = open;
      if (icoClose) icoClose.hidden = !open;
    }

    btn.addEventListener('click', function () {
      setOpen(mega.hidden);
    });
    mega.querySelectorAll('a').forEach(function (a) {
      a.addEventListener('click', function () { setOpen(false); });
    });
  })();
})();

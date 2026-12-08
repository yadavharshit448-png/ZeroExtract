(function () {
  'use strict';

  var prefersReducedMotion = typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* 1. Live --scroll Variable + Scroll Reveals + Mobile Navigation */
  var scrollPctEl = document.getElementById('scroll-pct-readout');
  var scrollRafPending = false;

  function updateScrollProgress() {
    scrollRafPending = false;
    var doc = document.documentElement;
    var maxScroll = Math.max(1, doc.scrollHeight - window.innerHeight);
    var ratio = Math.min(1, Math.max(0, (window.scrollY || window.pageYOffset || 0) / maxScroll));
    doc.style.setProperty('--scroll', ratio.toFixed(4));
    if (scrollPctEl) {
      var pct = Math.round(ratio * 100);
      scrollPctEl.textContent = (pct < 10 ? '0' : '') + pct + '%';
    }
  }

  window.addEventListener('scroll', function () {
    if (!scrollRafPending && !prefersReducedMotion) {
      scrollRafPending = true;
      window.requestAnimationFrame(updateScrollProgress);
    } else if (prefersReducedMotion) {
      updateScrollProgress();
    }
  }, { passive: true });
  updateScrollProgress();

  var revealEls = document.querySelectorAll('.reveal-on-scroll');
  if ('IntersectionObserver' in window) {
    var revealObs = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
          revealObs.unobserve(entry.target);
        }
      });
    }, { threshold: 0.08 });
    revealEls.forEach(function (el) { revealObs.observe(el); });
  } else {
    revealEls.forEach(function (el) { el.classList.add('is-visible'); });
  }

  var mobileToggle = document.getElementById('mobile-nav-toggle');
  var mobileMenu = document.getElementById('mobile-menu');
  if (mobileToggle && mobileMenu) {
    mobileToggle.addEventListener('click', function () {
      var expanded = mobileToggle.getAttribute('aria-expanded') === 'true';
      mobileToggle.setAttribute('aria-expanded', expanded ? 'false' : 'true');
      mobileMenu.hidden = expanded;
    });

    mobileMenu.querySelectorAll('a, button').forEach(function (el) {
      el.addEventListener('click', function () {
        mobileToggle.setAttribute('aria-expanded', 'false');
        mobileMenu.hidden = true;
      });
    });
  }

  /* 2. Native <dialog closedby="any"> Management + Tabs + Copy */
  function openDialogById(id) {
    var dlg = document.getElementById(id);
    if (!dlg || typeof dlg.showModal !== 'function') return;
    if (id === 'cinema-dialog') syncInlineToModalVideo();
    if (!dlg.open) dlg.showModal();
  }

  function closeDialogEl(dlg) {
    if (!dlg) return;
    if (dlg.id === 'cinema-dialog') {
      var modalVid = document.getElementById('modal-video');
      if (modalVid && !modalVid.paused) modalVid.pause();
    }
    if (dlg.open && typeof dlg.close === 'function') dlg.close();
  }

  document.querySelectorAll('[data-open-dialog]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      openDialogById(btn.getAttribute('data-open-dialog'));
    });
  });

  document.querySelectorAll('[data-close-dialog]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      closeDialogEl(document.getElementById(btn.getAttribute('data-close-dialog')));
    });
  });

  document.querySelectorAll('dialog.gallery-dialog').forEach(function (dlg) {
    dlg.addEventListener('click', function (e) {
      if (e.target === dlg) closeDialogEl(dlg);
    });
    dlg.addEventListener('close', function () {
      if (dlg.id === 'cinema-dialog') {
        var modalVid = document.getElementById('modal-video');
        if (modalVid && !modalVid.paused) modalVid.pause();
      }
    });
  });

  function wireTabGroup(tabSelector, panelSelector, dataAttr) {
    var tabs = document.querySelectorAll(tabSelector);
    var panels = document.querySelectorAll(panelSelector);
    tabs.forEach(function (tab) {
      tab.addEventListener('click', function () {
        var val = tab.getAttribute(dataAttr);
        tabs.forEach(function (t) {
          var active = t === tab;
          t.classList.toggle('is-active', active);
          t.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        panels.forEach(function (p) {
          p.hidden = p.getAttribute(dataAttr.replace('tab', 'panel')) !== val;
        });
      });
    });
  }

  wireTabGroup('[data-spec-tab]', '[data-spec-panel]', 'data-spec-tab');
  wireTabGroup('[data-dl-tab]', '[data-dl-panel]', 'data-dl-tab');

  function fallbackCopyText(text) {
    try {
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.left = '-9999px';
      document.body.appendChild(ta);
      ta.select();
      var ok = document.execCommand('copy');
      document.body.removeChild(ta);
      return ok;
    } catch (_) {
      return false;
    }
  }

  document.querySelectorAll('[data-copy-text]').forEach(function (btn) {
    var origText = btn.textContent;
    btn.addEventListener('click', function () {
      var text = btn.getAttribute('data-copy-text') || '';
      var markCopied = function () {
        btn.textContent = 'COPIED';
        window.setTimeout(function () { btn.textContent = origText; }, 1600);
      };
      if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
        navigator.clipboard.writeText(text).then(markCopied).catch(function () {
          if (fallbackCopyText(text)) markCopied();
        });
      } else if (fallbackCopyText(text)) {
        markCopied();
      }
    });
  });

  /* 3. Before vs After Drive Comparison Scrubber */
  var archiveSlider = document.getElementById('slider-archive');
  var freeSlider = document.getElementById('slider-free');
  var progressSlider = document.getElementById('slider-progress');
  var presetBtns = document.querySelectorAll('.preset-btn');
  var autoScrubBtn = document.getElementById('scrub-play-btn');
  var autoScrubTimer = null;

  function renderBudgetGallery() {
    if (!archiveSlider || !freeSlider || !progressSlider) return;
    var archGB = Number(archiveSlider.value);
    var freeGB = Number(freeSlider.value);
    var pct = Number(progressSlider.value);
    var capGB = archGB + freeGB;

    document.getElementById('readout-archive').textContent = archGB + ' GB';
    document.getElementById('readout-free').textContent = freeGB + ' GB';
    document.getElementById('readout-progress').textContent = pct + '%';

    document.querySelectorAll('[data-bind-archive]').forEach(function (el) {
      el.textContent = archGB + ' GB';
    });

    // BEFORE: Standard extractor keeps whole archive & writes extracted copy
    var stdCanFitAll = freeGB >= archGB;
    var stdMaxPct = stdCanFitAll ? 100 : Math.max(1, Math.floor((freeGB / archGB) * 100));
    var stdActualPct = Math.min(pct, stdMaxPct);
    var stdExtractedGB = (archGB * stdActualPct) / 100;
    var stdStalled = !stdCanFitAll && pct >= stdMaxPct;

    var beforeArchW = (archGB / capGB) * 100;
    var beforeExtW = Math.min(100 - beforeArchW, (stdExtractedGB / capGB) * 100);
    document.getElementById('before-bar-archive').style.width = beforeArchW.toFixed(1) + '%';
    var beforeExtBar = document.getElementById('before-bar-extracted');
    beforeExtBar.style.width = beforeExtW.toFixed(1) + '%';
    beforeExtBar.querySelector('span').textContent = stdStalled ? 'FULL' : (stdActualPct + '%');

    var beforeBadge = document.getElementById('before-status-badge');
    if (stdCanFitAll) {
      beforeBadge.textContent = '2X SPACE PRESENT';
      beforeBadge.className = 'status-pill status-ok';
    } else {
      beforeBadge.textContent = 'DISK FULL AT ' + stdMaxPct + '%';
      beforeBadge.className = 'status-pill status-danger';
    }

    document.getElementById('before-cap').textContent = capGB.toFixed(1) + ' GB';
    document.getElementById('before-peak').textContent = (archGB * 2).toFixed(1) + ' GB';
    var shortfall = Math.max(0, archGB - freeGB);
    document.getElementById('before-shortfall').textContent = shortfall > 0 ? '-' + shortfall.toFixed(1) + ' GB' : '0.0 GB';
    document.getElementById('before-outcome').textContent = shortfall > 0
      ? 'Halts at ' + stdMaxPct + '% · Not Enough Space'
      : 'Succeeds (2x free space available)';

    // AFTER: ZeroExtract reclaims finished archive bytes continuously
    var zeExtractedGB = (archGB * pct) / 100;
    var zeRemainingGB = Math.max(0, archGB - zeExtractedGB);
    var afterExtW = (zeExtractedGB / capGB) * 100;
    var afterArchW = (zeRemainingGB / capGB) * 100;
    var afterFreeW = Math.max(0, 100 - afterExtW - afterArchW);

    document.getElementById('after-bar-extracted').style.width = afterExtW.toFixed(1) + '%';
    document.getElementById('after-bar-archive').style.width = afterArchW.toFixed(1) + '%';
    document.getElementById('after-bar-free').style.width = afterFreeW.toFixed(1) + '%';

    document.getElementById('after-status-badge').textContent = pct === 100
      ? 'UNPACK COMPLETE · ' + freeGB.toFixed(1) + ' GB FREE'
      : 'HEADROOM SAFE · ' + freeGB.toFixed(1) + ' GB FREE';
    document.getElementById('after-extracted').textContent = zeExtractedGB.toFixed(1) + ' GB';
    document.getElementById('after-remaining').textContent = zeRemainingGB.toFixed(1) + ' GB';
    document.getElementById('after-free').textContent = freeGB.toFixed(1) + ' GB';
    document.getElementById('after-saved').textContent = zeExtractedGB.toFixed(1) + ' GB Reclaimed';
  }

  presetBtns.forEach(function (btn) {
    btn.addEventListener('click', function () {
      presetBtns.forEach(function (b) { b.classList.remove('is-active'); });
      btn.classList.add('is-active');
      if (archiveSlider) archiveSlider.value = btn.getAttribute('data-archive');
      if (freeSlider) freeSlider.value = btn.getAttribute('data-free');
      renderBudgetGallery();
    });
  });

  [archiveSlider, freeSlider, progressSlider].forEach(function (el) {
    if (el) el.addEventListener('input', renderBudgetGallery);
  });

  if (autoScrubBtn && progressSlider) {
    autoScrubBtn.addEventListener('click', function () {
      if (autoScrubTimer) {
        window.clearInterval(autoScrubTimer);
        autoScrubTimer = null;
        autoScrubBtn.setAttribute('aria-pressed', 'false');
        autoScrubBtn.textContent = 'AUTO-SCRUB';
        return;
      }
      autoScrubBtn.setAttribute('aria-pressed', 'true');
      autoScrubBtn.textContent = 'STOP SCRUB';
      autoScrubTimer = window.setInterval(function () {
        var next = (Number(progressSlider.value) + 2) % 102;
        progressSlider.value = String(next > 100 ? 0 : next);
        renderBudgetGallery();
      }, 90);
    });
  }
  renderBudgetGallery();

  /* 4. Real App Screening Room + Chapter Sync + Cinema Modal */
  var video = document.getElementById('demo-video');
  var playBtn = document.getElementById('video-play-btn');
  var playLabel = document.getElementById('video-play-label');
  var seekBar = document.getElementById('video-seek-bar');
  var timecodeEl = document.getElementById('video-timecode');
  var chapterPills = document.querySelectorAll('.chapter-pill');
  var modalVideo = document.getElementById('modal-video');
  var modalChapBtns = document.querySelectorAll('[data-modal-seek]');

  function syncChapterButtons(buttons, attr, curTime) {
    var activeBtn = null;
    buttons.forEach(function (btn) {
      var t = Number(btn.getAttribute(attr));
      if (curTime >= t - 0.15) activeBtn = btn;
    });
    if (!activeBtn && buttons.length) activeBtn = buttons[0];
    buttons.forEach(function (btn) {
      btn.classList.toggle('is-active', btn === activeBtn);
    });
  }

  function updateModalVideoUI() {
    if (!modalVideo) return;
    syncChapterButtons(modalChapBtns, 'data-modal-seek', modalVideo.currentTime || 0);
  }

  function formatSec(sec) {
    var s = Number.isFinite(sec) ? sec : 0;
    return (s < 10 ? '0' : '') + s.toFixed(1) + 's';
  }

  function updateVideoUI() {
    if (!video) return;
    var dur = Number.isFinite(video.duration) && video.duration > 0 ? video.duration : 13.0;
    var cur = video.currentTime || 0;
    if (seekBar) {
      seekBar.max = dur.toFixed(1);
      seekBar.value = cur.toFixed(1);
    }
    if (timecodeEl) timecodeEl.textContent = formatSec(cur) + ' / ' + formatSec(dur);

    syncChapterButtons(chapterPills, 'data-seek', cur);

    if (playBtn && playLabel) {
      var playing = !video.paused && !video.ended;
      playBtn.setAttribute('aria-pressed', playing ? 'true' : 'false');
      playLabel.textContent = playing ? 'PAUSE REEL' : 'PLAY REEL';
      var ip = playBtn.querySelector('.icon-play');
      var ipause = playBtn.querySelector('.icon-pause');
      if (ip) ip.hidden = playing;
      if (ipause) ipause.hidden = !playing;
    }
  }

  function syncInlineToModalVideo() {
    if (!modalVideo) return;
    if (video && !video.paused) video.pause();
    try {
      if (video && Number.isFinite(video.currentTime)) {
        modalVideo.currentTime = video.currentTime;
      }
      updateModalVideoUI();
      var playPromise = modalVideo.play();
      if (playPromise && typeof playPromise.catch === 'function') {
        playPromise.catch(function () {});
      }
    } catch (_) {}
  }

  if (video) {
    video.addEventListener('timeupdate', updateVideoUI);
    video.addEventListener('play', updateVideoUI);
    video.addEventListener('pause', updateVideoUI);
    video.addEventListener('loadedmetadata', updateVideoUI);
  }

  if (modalVideo) {
    modalVideo.addEventListener('timeupdate', updateModalVideoUI);
    modalVideo.addEventListener('play', updateModalVideoUI);
    modalVideo.addEventListener('loadedmetadata', updateModalVideoUI);
  }

  if (playBtn && video) {
    playBtn.addEventListener('click', function () {
      if (video.paused) {
        var p = video.play();
        if (p && typeof p.catch === 'function') p.catch(function () {});
      } else {
        video.pause();
      }
    });
  }

  if (seekBar && video) {
    seekBar.addEventListener('input', function () {
      video.currentTime = Number(seekBar.value);
      updateVideoUI();
    });
  }

  chapterPills.forEach(function (pill) {
    pill.addEventListener('click', function () {
      if (!video) return;
      video.currentTime = Number(pill.getAttribute('data-seek'));
      if (video.paused) {
        var p = video.play();
        if (p && typeof p.catch === 'function') p.catch(function () {});
      }
      updateVideoUI();
    });
  });

  modalChapBtns.forEach(function (btn) {
    btn.addEventListener('click', function () {
      if (!modalVideo) return;
      modalVideo.currentTime = Number(btn.getAttribute('data-modal-seek'));
      updateModalVideoUI();
      if (modalVideo.paused) {
        var p = modalVideo.play();
        if (p && typeof p.catch === 'function') p.catch(function () {});
      }
    });
  });
  updateModalVideoUI();
  updateVideoUI();

  /* 5. Format Support Matrix Filter */
  var formatTabs = document.querySelectorAll('[data-format-filter]');
  var formatCards = document.querySelectorAll('#format-matrix-grid .format-card');
  formatTabs.forEach(function (tab) {
    tab.addEventListener('click', function () {
      var filter = tab.getAttribute('data-format-filter');
      formatTabs.forEach(function (t) {
        var active = t === tab;
        t.classList.toggle('is-active', active);
        t.setAttribute('aria-selected', active ? 'true' : 'false');
      });
      formatCards.forEach(function (card) {
        var mode = card.getAttribute('data-mode');
        card.hidden = filter !== 'all' && mode !== filter;
      });
    });
  });

  /* 6. Explorer Context Menu Live Preview Card */
  var explorerData = {
    open: {
      badge: 'ENTRY 01 / 05',
      title: 'Open with ZeroExtract',
      summary: 'Launches the PySide6 desktop GUI with Game_Archive_84GB.zip preloaded in the drop zone so you can inspect entries, enter a password, or verify disk headroom before extracting.',
      cmd: 'zeroextract --gui "D:\\Downloads\\Game_Archive_84GB.zip"',
      mutation: 'None until you click Extract'
    },
    dialog: {
      badge: 'ENTRY 02 / 05',
      title: 'Extract files...',
      summary: 'Opens the desktop GUI and immediately shows the Choose Where to Extract folder dialog so you can pick another folder or drive before preflight starts.',
      cmd: 'zeroextract --gui --extract-dialog "D:\\Downloads\\Game_Archive_84GB.zip"',
      mutation: 'Opens destination picker; preflight runs first'
    },
    folder: {
      badge: 'ENTRY 03 / 05',
      title: 'Extract to archive folder (No Extra Space)',
      summary: 'Runs 0-byte preflight verification and extracts directly into D:\\Downloads\\Game_Archive_84GB\\ while truncating or sparse-punching finished archive space in-place.',
      cmd: 'zeroextract "D:\\Downloads\\Game_Archive_84GB.zip" -o "D:\\Downloads\\Game_Archive_84GB"',
      mutation: 'In-place reclamation after CRC32 verification'
    },
    here: {
      badge: 'ENTRY 04 / 05',
      title: 'Extract Here (No Extra Space)',
      summary: 'Extracts archive contents directly into the parent directory (D:\\Downloads\\) using --extract-here while enforcing PathTraversalError checks and 10 MiB headroom.',
      cmd: 'zeroextract "D:\\Downloads\\Game_Archive_84GB.zip" --extract-here',
      mutation: 'In-place reclamation into parent folder'
    },
    dryrun: {
      badge: 'ENTRY 05 / 05',
      title: 'Test archive (Dry-Run)',
      summary: 'Executes unified run_preflight() checks (headers, CRCs, password validation, and per-filesystem headroom simulation) without writing or truncating a single byte.',
      cmd: 'zeroextract "D:\\Downloads\\Game_Archive_84GB.zip" --dry-run',
      mutation: '0 bytes written · Archive untouched'
    }
  };

  var ctxBtns = document.querySelectorAll('[data-ctx-action]');
  ctxBtns.forEach(function (btn) {
    btn.addEventListener('click', function () {
      var key = btn.getAttribute('data-ctx-action');
      var info = explorerData[key];
      if (!info) return;
      ctxBtns.forEach(function (b) { b.classList.toggle('is-active', b === btn); });
      document.getElementById('ctx-badge').textContent = info.badge;
      document.getElementById('ctx-title').textContent = info.title;
      document.getElementById('ctx-summary').textContent = info.summary;
      document.getElementById('ctx-cmd').textContent = info.cmd;
      document.getElementById('ctx-mutation').textContent = info.mutation;
    });
  });

  /* 7. Three.js r128 Monumental Storage Slab Totem */
  var totemSlider = document.getElementById('totem-slider');
  var totemProgressReadout = document.getElementById('totem-progress-readout');
  var totemArchiveCount = document.getElementById('totem-archive-count');
  var totemExtractedCount = document.getElementById('totem-extracted-count');
  var totemBoundaryLabel = document.getElementById('totem-boundary-label');
  var totemStepBtn = document.getElementById('totem-step-btn');
  var totemAutoBtn = document.getElementById('totem-auto-btn');
  var totemResetBtn = document.getElementById('totem-reset-btn');

  var TOTAL_SLABS = 12;
  var totemProgress = 42;
  var totemAutoRotate = !prefersReducedMotion;

  function updateTotemTelemetry(pct) {
    var doneCount = Math.floor((pct / 100) * TOTAL_SLABS);
    var leftCount = TOTAL_SLABS - doneCount;
    if (totemProgressReadout) totemProgressReadout.textContent = Math.round(pct) + '%';
    if (totemArchiveCount) totemArchiveCount.textContent = leftCount + ' / ' + TOTAL_SLABS;
    if (totemExtractedCount) totemExtractedCount.textContent = doneCount + ' / ' + TOTAL_SLABS;
    if (totemBoundaryLabel) {
      totemBoundaryLabel.textContent = pct >= 100
        ? 'ARCHIVE CLEARED'
        : 'TAIL OFFSET ' + Math.max(0, 100 - Math.round(pct)) + '%';
    }
  }

  function initTotem3D() {
    var canvas = document.getElementById('totem-canvas');
    var box = document.getElementById('totem-canvas-box');
    var fallback = document.getElementById('totem-fallback');
    if (!canvas || !box || typeof window.THREE === 'undefined') {
      if (canvas) canvas.hidden = true;
      if (fallback) fallback.hidden = false;
      return;
    }

    try {
      var THREE = window.THREE;
      var renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

      var scene = new THREE.Scene();
      scene.background = new THREE.Color(0xF4F4F5);

      var camera = new THREE.PerspectiveCamera(38, 1, 0.1, 100);
      camera.position.set(0, 2.4, 7.6);
      camera.lookAt(0, 0.1, 0);

      var ambient = new THREE.AmbientLight(0xffffff, 0.72);
      scene.add(ambient);
      var keyLight = new THREE.DirectionalLight(0xffffff, 0.85);
      keyLight.position.set(5, 8, 6);
      scene.add(keyLight);
      var rimLight = new THREE.DirectionalLight(0xdc2626, 0.35);
      rimLight.position.set(-5, 3, -4);
      scene.add(rimLight);

      var stageGroup = new THREE.Group();
      scene.add(stageGroup);

      // Architectural Plinths
      var plinthGeo = new THREE.BoxGeometry(2.3, 0.16, 2.3);
      var plinthMatLeft = new THREE.MeshStandardMaterial({ color: 0x09090B, roughness: 0.7 });
      var plinthMatRight = new THREE.MeshStandardMaterial({ color: 0xE4E4E7, roughness: 0.6 });
      var plinthL = new THREE.Mesh(plinthGeo, plinthMatLeft);
      plinthL.position.set(-1.65, -2.05, 0);
      var plinthR = new THREE.Mesh(plinthGeo, plinthMatRight);
      plinthR.position.set(1.65, -2.05, 0);
      stageGroup.add(plinthL, plinthR);

      var slabs = [];
      var slabGeo = new THREE.BoxGeometry(1.72, 0.25, 1.72);
      var edgeGeo = new THREE.EdgesGeometry(slabGeo);

      for (var i = 0; i < TOTAL_SLABS; i++) {
        var bodyMat = new THREE.MeshStandardMaterial({
          color: 0x09090B,
          roughness: 0.45,
          metalness: 0.18
        });
        var edgeMat = new THREE.LineBasicMaterial({ color: 0x52525B });
        var mesh = new THREE.Mesh(slabGeo, bodyMat);
        var wire = new THREE.LineSegments(edgeGeo, edgeMat);
        mesh.add(wire);
        stageGroup.add(mesh);
        slabs.push({ index: i, mesh: mesh, bodyMat: bodyMat, edgeMat: edgeMat });
      }

      var rotY = -0.35;
      var rotX = 0.08;
      var dragging = false;
      var lastX = 0;
      var lastY = 0;

      canvas.addEventListener('pointerdown', function (e) {
        dragging = true;
        lastX = e.clientX;
        lastY = e.clientY;
      });
      window.addEventListener('pointerup', function () { dragging = false; });
      window.addEventListener('pointermove', function (e) {
        if (!dragging) return;
        rotY += (e.clientX - lastX) * 0.008;
        rotX = Math.max(-0.38, Math.min(0.45, rotX + (e.clientY - lastY) * 0.006));
        lastX = e.clientX;
        lastY = e.clientY;
      });

      function resizeScene() {
        var w = Math.max(260, box.clientWidth);
        var h = Math.max(300, box.clientHeight);
        renderer.setSize(w, h, false);
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
      }
      resizeScene();
      window.addEventListener('resize', resizeScene);

      var colorObsidian = new THREE.Color(0x09090B);
      var colorVermilion = new THREE.Color(0xDC2626);
      var colorAsh = new THREE.Color(0xFFFFFF);
      var colorEdgeDark = new THREE.Color(0x52525B);
      var colorEdgeInk = new THREE.Color(0x09090B);

      function renderLoop() {
        window.requestAnimationFrame(renderLoop);
        if (totemAutoRotate && !dragging) rotY += 0.0045;
        stageGroup.rotation.y = rotY;
        stageGroup.rotation.x = rotX;

        // Continuous slab progress across 12 slabs from tail (index 11) down to head (index 0)
        var exactDone = (totemProgress / 100) * TOTAL_SLABS;
        var activeSlabIdx = TOTAL_SLABS - 1 - Math.min(TOTAL_SLABS - 1, Math.floor(exactDone));

        for (var i = 0; i < TOTAL_SLABS; i++) {
          var slab = slabs[i];
          var tailOrder = TOTAL_SLABS - 1 - i; // 0 for top tail slab, 11 for bottom head slab
          var t = Math.min(1, Math.max(0, exactDone - tailOrder));

          var leftY = -1.8 + i * 0.31;
          var rightY = -1.8 + tailOrder * 0.31;
          var arcLift = Math.sin(t * Math.PI) * 1.15;

          slab.mesh.position.x = -1.65 + t * 3.3;
          slab.mesh.position.y = leftY * (1 - t) + rightY * t + arcLift;
          slab.mesh.rotation.y = t * Math.PI * 0.5;

          if (t >= 0.99) {
            slab.bodyMat.color.copy(colorAsh);
            slab.edgeMat.color.copy(colorEdgeInk);
          } else if (t > 0.01 || (i === activeSlabIdx && totemProgress < 100)) {
            slab.bodyMat.color.copy(colorVermilion);
            slab.edgeMat.color.copy(colorAsh);
          } else {
            slab.bodyMat.color.copy(colorObsidian);
            slab.edgeMat.color.copy(colorEdgeDark);
          }
        }

        renderer.render(scene, camera);
      }
      renderLoop();
    } catch (_) {
      canvas.hidden = true;
      if (fallback) fallback.hidden = false;
    }
  }

  if (totemSlider) {
    totemSlider.addEventListener('input', function () {
      totemProgress = Number(totemSlider.value);
      updateTotemTelemetry(totemProgress);
    });
  }

  if (totemStepBtn && totemSlider) {
    totemStepBtn.addEventListener('click', function () {
      var step = 100 / TOTAL_SLABS;
      totemProgress = Math.min(100, Math.round(totemProgress + step));
      if (totemProgress >= 100) totemProgress = 100;
      totemSlider.value = String(totemProgress);
      updateTotemTelemetry(totemProgress);
    });
  }

  if (totemResetBtn && totemSlider) {
    totemResetBtn.addEventListener('click', function () {
      totemProgress = 0;
      totemSlider.value = '0';
      updateTotemTelemetry(0);
    });
  }

  if (totemAutoBtn) {
    totemAutoBtn.setAttribute('aria-pressed', totemAutoRotate ? 'true' : 'false');
    totemAutoBtn.textContent = totemAutoRotate ? 'PAUSE ROTATION' : 'RESUME ROTATION';
    totemAutoBtn.addEventListener('click', function () {
      totemAutoRotate = !totemAutoRotate;
      totemAutoBtn.setAttribute('aria-pressed', totemAutoRotate ? 'true' : 'false');
      totemAutoBtn.textContent = totemAutoRotate ? 'PAUSE ROTATION' : 'RESUME ROTATION';
    });
  }

  updateTotemTelemetry(totemProgress);

  function loadThreeAndInitTotem() {
    if (typeof window.THREE !== 'undefined') {
      initTotem3D();
      return;
    }
    var settled = false;
    var timer = window.setTimeout(function () {
      if (!settled && typeof window.THREE === 'undefined') {
        settled = true;
        initTotem3D();
      }
    }, 4500);

    var script = document.createElement('script');
    script.src = 'https://cdn.jsdelivr.net/npm/three@0.128.0/build/three.min.js';
    script.async = true;
    script.onload = function () {
      if (settled) return;
      settled = true;
      window.clearTimeout(timer);
      initTotem3D();
    };
    script.onerror = function () {
      if (settled) return;
      settled = true;
      window.clearTimeout(timer);
      initTotem3D();
    };
    document.head.appendChild(script);
  }

  if (document.readyState === 'complete') {
    loadThreeAndInitTotem();
  } else {
    window.addEventListener('load', loadThreeAndInitTotem);
  }
})();

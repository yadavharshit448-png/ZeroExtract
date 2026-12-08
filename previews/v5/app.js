(function () {
  'use strict';

  var SHA256_HASH = '6c88e056ab18ca520b16a0501b347b5d75b0a397576bb7560e5536458de5ad50';
  var REDUCED_MOTION = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---------------------------------------------------------
     1. Mobile Navigation Drawer
  --------------------------------------------------------- */
  function initMobileNav() {
    var btn = document.getElementById('mobile-menu-btn');
    var drawer = document.getElementById('mobile-drawer');
    if (!btn || !drawer) return;

    function setOpen(open) {
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
      drawer.hidden = !open;
    }

    btn.addEventListener('click', function () {
      var isOpen = btn.getAttribute('aria-expanded') === 'true';
      setOpen(!isOpen);
    });

    drawer.querySelectorAll('a, button').forEach(function (el) {
      el.addEventListener('click', function () {
        setOpen(false);
      });
    });
  }

  /* ---------------------------------------------------------
     2. Scroll-Driven Reveal Fallback (IntersectionObserver)
  --------------------------------------------------------- */
  function initScrollReveals() {
    if (REDUCED_MOTION) return;
    var supportsViewTimeline = typeof CSS !== 'undefined' && CSS.supports && CSS.supports('animation-timeline: view()');
    if (supportsViewTimeline) return;

    var targets = document.querySelectorAll('.bento-reveal');
    if (!targets.length || typeof IntersectionObserver === 'undefined') return;

    document.documentElement.classList.add('has-io-reveal');

    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
          observer.unobserve(entry.target);
        }
      });
    }, { threshold: 0.12 });

    targets.forEach(function (el) {
      var rect = el.getBoundingClientRect();
      if (rect.top < window.innerHeight * 0.92) {
        el.classList.add('is-visible');
      } else {
        el.classList.add('io-pending');
        observer.observe(el);
      }
    });
  }

  /* ---------------------------------------------------------
     3. 3D Bento Sector Cube Matrix (Three.js r128 + Fallback)
  --------------------------------------------------------- */
  function initSectorMatrix() {
    var stage = document.getElementById('matrix-stage');
    var canvas = document.getElementById('sector-matrix-canvas');
    var fallbackEl = document.getElementById('matrix-fallback');
    var badge = document.getElementById('matrix-engine-badge');
    var scrub = document.getElementById('matrix-scrub');
    var pctReadout = document.getElementById('matrix-pct-readout');
    var archiveGbEl = document.getElementById('matrix-archive-gb');
    var extractedGbEl = document.getElementById('matrix-extracted-gb');
    var sectorsEl = document.getElementById('matrix-sectors-count');
    var autoplayBtn = document.getElementById('matrix-autoplay-btn');
    var resetBtn = document.getElementById('matrix-reset-btn');

    if (!stage || !scrub) return;

    var COLS = 16;
    var ROWS = 8;
    var TOTAL = COLS * ROWS; // 128 sectors
    var progress = Number(scrub.value) / 100;
    var autoPlaying = !REDUCED_MOTION;
    var autoDir = 1;
    var fallbackCells = [];

    if (autoplayBtn && REDUCED_MOTION) {
      autoplayBtn.textContent = 'Play Loop';
      autoplayBtn.setAttribute('aria-pressed', 'false');
    }

    function updateTelemetry() {
      var pct = Math.round(progress * 100);
      var reclaimedCount = Math.round(progress * TOTAL);
      var remainingGb = Math.max(0, (1 - progress) * 100).toFixed(1);
      var extractedGb = Math.min(100, progress * 100).toFixed(1);

      if (pctReadout) pctReadout.textContent = pct + '%';
      if (archiveGbEl) archiveGbEl.textContent = remainingGb + ' GB';
      if (extractedGbEl) extractedGbEl.textContent = extractedGb + ' GB';
      if (sectorsEl) sectorsEl.textContent = reclaimedCount + ' / ' + TOTAL;
    }

    function activateDomFallback(reason) {
      if (canvas) canvas.style.display = 'none';
      if (fallbackEl) {
        fallbackEl.hidden = false;
        if (!fallbackCells.length) {
          for (var i = 0; i < TOTAL; i++) {
            var cell = document.createElement('div');
            cell.className = 'fallback-cell';
            fallbackEl.appendChild(cell);
            fallbackCells.push(cell);
          }
        }
      }
      if (badge) {
        badge.textContent = reason || '2D Matrix Fallback';
      }
    }

    function renderDomFallback() {
      if (!fallbackCells.length) return;
      var cursor = progress * TOTAL;
      for (var i = 0; i < TOTAL; i++) {
        // Tail-to-head order: last cell reclaims first
        var tailIdx = TOTAL - 1 - i;
        var cell = fallbackCells[tailIdx];
        cell.classList.remove('is-reclaimed', 'is-verifying');
        if (i < Math.floor(cursor)) {
          cell.classList.add('is-reclaimed');
        } else if (i === Math.floor(cursor) && progress > 0 && progress < 1) {
          cell.classList.add('is-verifying');
        }
      }
    }

    // Attempt Three.js WebGL initialization inside strict try/catch
    var threeState = null;
    try {
      if (typeof window.THREE === 'undefined' || !canvas) {
        throw new Error('Three.js not loaded');
      }

      var THREE = window.THREE;
      var renderer = new THREE.WebGLRenderer({
        canvas: canvas,
        antialias: true,
        alpha: true,
        powerPreference: 'high-performance'
      });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

      var scene = new THREE.Scene();
      var camera = new THREE.PerspectiveCamera(40, 1.8, 0.1, 100);
      camera.position.set(0, 5.4, 14.2);
      camera.lookAt(0, 0, 0);

      var ambient = new THREE.AmbientLight(0xF5F3EE, 0.65);
      scene.add(ambient);

      var keyLight = new THREE.DirectionalLight(0xF4F4F0, 0.95);
      keyLight.position.set(8, 12, 10);
      scene.add(keyLight);

      var rimLight = new THREE.PointLight(0xA3E635, 1.35, 32);
      rimLight.position.set(-7, 4, 6);
      scene.add(rimLight);

      var group = new THREE.Group();
      scene.add(group);

      // Subtle base plate under sector cubes
      var plateGeo = new THREE.BoxGeometry(14.8, 0.24, 7.6);
      var plateMat = new THREE.MeshStandardMaterial({
        color: 0x1A1A18,
        roughness: 0.7,
        metalness: 0.25
      });
      var plate = new THREE.Mesh(plateGeo, plateMat);
      plate.position.y = -0.65;
      group.add(plate);

      var boxGeo = new THREE.BoxGeometry(0.72, 0.72, 0.72);
      var colorGraphite = new THREE.Color(0x3B3B36);
      var colorAmber = new THREE.Color(0xF59E0B);
      var colorLime = new THREE.Color(0xA3E635);
      var cubes = [];

      for (var r = 0; r < ROWS; r++) {
        for (var c = 0; c < COLS; c++) {
          var mat = new THREE.MeshStandardMaterial({
            color: colorGraphite.clone(),
            emissive: new THREE.Color(0x141413),
            emissiveIntensity: 0.2,
            roughness: 0.35,
            metalness: 0.18
          });
          var mesh = new THREE.Mesh(boxGeo, mat);
          mesh.position.set(
            (c - (COLS - 1) / 2) * 0.88,
            0,
            (r - (ROWS - 1) / 2) * 0.88
          );
          group.add(mesh);
          cubes.push(mesh);
        }
      }

      var targetRotY = -0.26;
      var targetRotX = 0.18;
      var currentRotY = targetRotY;
      var currentRotX = targetRotX;
      var dragging = false;
      var lastX = 0;
      var lastY = 0;

      function resizeThree() {
        var w = stage.clientWidth || 520;
        var h = stage.clientHeight || 280;
        renderer.setSize(w, h, false);
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
      }

      resizeThree();
      if (typeof ResizeObserver !== 'undefined') {
        new ResizeObserver(resizeThree).observe(stage);
      } else {
        window.addEventListener('resize', resizeThree);
      }

      stage.addEventListener('pointerdown', function (e) {
        dragging = true;
        lastX = e.clientX;
        lastY = e.clientY;
      });

      window.addEventListener('pointermove', function (e) {
        if (!dragging) return;
        var dx = e.clientX - lastX;
        var dy = e.clientY - lastY;
        lastX = e.clientX;
        lastY = e.clientY;
        targetRotY += dx * 0.008;
        targetRotX = Math.max(-0.45, Math.min(0.65, targetRotX + dy * 0.006));
      });

      window.addEventListener('pointerup', function () {
        dragging = false;
      });

      if (resetBtn) {
        resetBtn.addEventListener('click', function () {
          targetRotY = -0.26;
          targetRotX = 0.18;
        });
      }

      threeState = {
        render: function (t) {
          if (autoPlaying && !dragging && !REDUCED_MOTION) {
            progress += autoDir * 0.0022;
            if (progress >= 1) {
              progress = 1;
              autoDir = -1;
            } else if (progress <= 0) {
              progress = 0;
              autoDir = 1;
            }
            scrub.value = String(Math.round(progress * 100));
            updateTelemetry();
          }

          currentRotY += (targetRotY - currentRotY) * 0.12;
          currentRotX += (targetRotX - currentRotX) * 0.12;
          group.rotation.y = currentRotY + (REDUCED_MOTION ? 0 : Math.sin(t * 0.0007) * 0.06);
          group.rotation.x = currentRotX;

          var cursor = progress * TOTAL;
          var activeIndex = Math.floor(cursor);

          for (var i = 0; i < TOTAL; i++) {
            // Reclaim tail-to-head (end of matrix back to 0)
            var tailIdx = TOTAL - 1 - i;
            var cube = cubes[tailIdx];
            var mat = cube.material;

            if (i < activeIndex) {
              // Reclaimed & extracted -> glowing electric lime low-profile block
              mat.color.lerp(colorLime, 0.2);
              mat.emissive.lerp(colorLime, 0.18);
              mat.emissiveIntensity = 0.35;
              cube.scale.set(0.86, 0.24, 0.86);
              cube.position.y = -0.28;
            } else if (i === activeIndex && progress > 0 && progress < 1) {
              // Active CRC32 verification & tail truncation flash (amber)
              mat.color.lerp(colorAmber, 0.35);
              mat.emissive.lerp(colorAmber, 0.35);
              mat.emissiveIntensity = 0.72;
              var lift = REDUCED_MOTION ? 0.25 : 0.28 + Math.sin(t * 0.01) * 0.08;
              cube.scale.set(1.06, 1.06, 1.06);
              cube.position.y = lift;
            } else {
              // Unextracted archive tail clusters (graphite)
              mat.color.lerp(colorGraphite, 0.2);
              mat.emissive.setHex(0x141413);
              mat.emissiveIntensity = 0.15;
              cube.scale.set(1, 1, 1);
              cube.position.y = 0;
            }
          }

          renderer.render(scene, camera);
        }
      };
    } catch (_err) {
      activateDomFallback('2D Sector Matrix');
    }

    scrub.addEventListener('input', function () {
      progress = Number(scrub.value) / 100;
      autoPlaying = false;
      if (autoplayBtn) {
        autoplayBtn.textContent = 'Play Loop';
        autoplayBtn.setAttribute('aria-pressed', 'false');
      }
      updateTelemetry();
      if (!threeState) renderDomFallback();
    });

    if (autoplayBtn) {
      autoplayBtn.addEventListener('click', function () {
        autoPlaying = !autoPlaying;
        autoplayBtn.textContent = autoPlaying ? 'Pause Loop' : 'Play Loop';
        autoplayBtn.setAttribute('aria-pressed', autoPlaying ? 'true' : 'false');
      });
    }

    if (resetBtn && !threeState) {
      resetBtn.addEventListener('click', function () {
        progress = 0.42;
        scrub.value = '42';
        updateTelemetry();
        renderDomFallback();
      });
    }

    updateTelemetry();
    if (!threeState) {
      renderDomFallback();
    }

    function tick(now) {
      if (threeState) {
        threeState.render(now);
      } else if (autoPlaying && !REDUCED_MOTION) {
        progress += autoDir * 0.0028;
        if (progress >= 1) {
          progress = 1;
          autoDir = -1;
        } else if (progress <= 0) {
          progress = 0;
          autoDir = 1;
        }
        scrub.value = String(Math.round(progress * 100));
        updateTelemetry();
        renderDomFallback();
      }
      window.requestAnimationFrame(tick);
    }

    window.requestAnimationFrame(tick);
  }

  /* ---------------------------------------------------------
     4. Kinetic Theater Video Player & Synced Cinema Modal
  --------------------------------------------------------- */
  var CHAPTERS = [
    {
      time: 0.2,
      beat: 'BEAT 01 / 04',
      title: '0.2s · Drop Zone Ready',
      body: 'Drop any .zip, .part1.rar, .z01, or .7z archive onto the PySide6 window, or launch directly from Windows Explorer.',
      engine: 'GUI Intake & Path Bind',
      mutation: '0 Bytes Touched'
    },
    {
      time: 2.2,
      beat: 'BEAT 02 / 04',
      title: '2.2s · Tree & 0-Byte Preflight',
      body: 'run_preflight() validates Central Directory headers, CRCs, Zip Slip paths, and per-filesystem free headroom before mutating disk.',
      engine: 'PreflightShield.inspect()',
      mutation: 'Read-Only Verification'
    },
    {
      time: 5.2,
      beat: 'BEAT 03 / 04',
      title: '5.2s · Tail-Truncation Live',
      body: 'Entries unpack tail-to-head to .unpack_part, flush via os.fsync, pass CRC32, and truncate the archive tail via SetEndOfFile / ftruncate.',
      engine: 'zip_reverse.py Loop',
      mutation: 'Tail Shrinking In-Place'
    },
    {
      time: 11.5,
      beat: 'BEAT 04 / 04',
      title: '11.5s · 120 MB Reclaimed',
      body: 'All extracted files are verified and committed on disk while the 120 MB archive shrinks cleanly to 0 bytes—zero double-space spike.',
      engine: 'durable_replace + Clean Exit 0',
      mutation: '120 MB Reclaimed · 0 Extra GB'
    }
  ];

  function formatTimecode(sec) {
    var safe = Math.max(0, Number(sec) || 0);
    var mins = Math.floor(safe / 60);
    var rem = (safe % 60).toFixed(1);
    if (rem.length < 4) rem = '0' + rem;
    return (mins < 10 ? '0' + mins : String(mins)) + ':' + rem;
  }

  function initTheater() {
    var video = document.getElementById('demo-video');
    var modalVideo = document.getElementById('modal-demo-video');
    var timecodeEl = document.getElementById('theater-timecode');
    var chapterBtns = Array.prototype.slice.call(document.querySelectorAll('.chapter-btn[data-seek]'));
    var modalChapterBtns = Array.prototype.slice.call(document.querySelectorAll('.modal-chapter-btn[data-modal-seek]'));

    var stepBadge = document.getElementById('chapter-step-badge');
    var noteTitle = document.getElementById('chapter-note-title');
    var noteBody = document.getElementById('chapter-note-body');
    var noteEngine = document.getElementById('chapter-metric-engine');
    var noteMutation = document.getElementById('chapter-metric-mutation');

    var cinemaDialog = document.getElementById('video-cinema-dialog');
    var openModalBtns = [
      document.getElementById('open-video-modal-btn'),
      document.getElementById('open-video-modal-side')
    ];

    function setChapterUI(idx) {
      var ch = CHAPTERS[idx] || CHAPTERS[0];
      if (stepBadge) stepBadge.textContent = ch.beat;
      if (noteTitle) noteTitle.textContent = ch.title;
      if (noteBody) noteBody.textContent = ch.body;
      if (noteEngine) noteEngine.textContent = ch.engine;
      if (noteMutation) noteMutation.textContent = ch.mutation;

      chapterBtns.forEach(function (b, i) {
        var active = i === idx;
        b.classList.toggle('is-active', active);
        b.setAttribute('aria-pressed', active ? 'true' : 'false');
      });
      modalChapterBtns.forEach(function (b, i) {
        b.classList.toggle('is-active', i === idx);
      });
    }

    function detectChapterIndex(t) {
      var activeIdx = 0;
      for (var i = 0; i < CHAPTERS.length; i++) {
        if (t >= CHAPTERS[i].time - 0.15) {
          activeIdx = i;
        }
      }
      return activeIdx;
    }

    function applySeekAndPlay(targetVideo, seconds, autoPlay) {
      if (!targetVideo) return;
      function performSeek() {
        try {
          targetVideo.currentTime = seconds;
          if (autoPlay) {
            var p = targetVideo.play();
            if (p && typeof p.catch === 'function') {
              p.catch(function () { /* autoplay may be blocked until user gesture */ });
            }
          }
        } catch (_err) { /* ignore invalid seek */ }
      }

      if (targetVideo.readyState >= 1) {
        performSeek();
      } else {
        targetVideo._pendingSeek = seconds;
        targetVideo._pendingAutoPlay = autoPlay;
        if (!targetVideo._hasPendingSeekListener) {
          targetVideo._hasPendingSeekListener = true;
          targetVideo.addEventListener('loadedmetadata', function () {
            targetVideo._hasPendingSeekListener = false;
            applySeekAndPlay(targetVideo, targetVideo._pendingSeek, targetVideo._pendingAutoPlay);
          }, { once: true });
        }
      }
    }

    function seekPlayer(targetVideo, seconds, idx) {
      setChapterUI(idx);
      applySeekAndPlay(targetVideo, seconds, true);
    }

    chapterBtns.forEach(function (btn, idx) {
      btn.addEventListener('click', function () {
        var seekSec = Number(btn.getAttribute('data-seek')) || 0;
        seekPlayer(video, seekSec, idx);
      });
    });

    modalChapterBtns.forEach(function (btn, idx) {
      btn.addEventListener('click', function () {
        var seekSec = Number(btn.getAttribute('data-modal-seek')) || 0;
        seekPlayer(modalVideo, seekSec, idx);
      });
    });

    if (video) {
      video.addEventListener('timeupdate', function () {
        if (timecodeEl) timecodeEl.textContent = formatTimecode(video.currentTime);
        setChapterUI(detectChapterIndex(video.currentTime));
      });
    }

    if (modalVideo) {
      modalVideo.addEventListener('timeupdate', function () {
        setChapterUI(detectChapterIndex(modalVideo.currentTime));
      });
    }

    openModalBtns.forEach(function (trigger) {
      if (!trigger || !cinemaDialog) return;
      trigger.addEventListener('click', function () {
        if (video) video.pause();
        openNativeDialog(cinemaDialog);
        if (modalVideo) {
          applySeekAndPlay(modalVideo, video ? (video.currentTime || 0) : 0, true);
        }
      });
    });

    if (cinemaDialog) {
      cinemaDialog.addEventListener('close', function () {
        if (modalVideo) {
          modalVideo.pause();
          if (video) {
            applySeekAndPlay(video, modalVideo.currentTime || 0, false);
          }
        }
      });
    }
  }

  /* ---------------------------------------------------------
     5. Native <dialog closedby="any"> Management
  --------------------------------------------------------- */
  function openNativeDialog(dialog) {
    if (!dialog) return;
    if (typeof dialog.showModal === 'function') {
      if (!dialog.open) dialog.showModal();
    } else {
      dialog.setAttribute('open', '');
    }
  }

  function closeNativeDialog(dialog) {
    if (!dialog) return;
    if (typeof dialog.close === 'function') {
      if (dialog.open) dialog.close();
    } else {
      dialog.removeAttribute('open');
    }
  }

  function initDialogs() {
    var archDialog = document.getElementById('arch-specs-dialog');
    var archTriggers = [
      'open-arch-modal-nav',
      'open-arch-modal-mobile',
      'open-arch-modal-hero',
      'open-arch-modal-theater',
      'open-arch-modal-safety',
      'open-arch-modal-bottom',
      'open-arch-modal-download',
      'open-arch-modal-footer'
    ];

    archTriggers.forEach(function (id) {
      var el = document.getElementById(id);
      if (el && archDialog) {
        el.addEventListener('click', function () {
          openNativeDialog(archDialog);
        });
      }
    });

    // Close button handlers
    document.querySelectorAll('[data-close-dialog]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var targetId = btn.getAttribute('data-close-dialog');
        closeNativeDialog(document.getElementById(targetId));
      });
    });

    // Fallback backdrop click dismissal for browsers without native closedby="any"
    document.querySelectorAll('dialog.bento-dialog').forEach(function (dlg) {
      dlg.addEventListener('click', function (e) {
        if (e.target === dlg) {
          closeNativeDialog(dlg);
        }
      });
    });

    // Spec dialog internal tabs
    var specTabs = document.querySelectorAll('[data-spec-tab]');
    var specPanels = {
      sha: document.getElementById('spec-panel-sha'),
      engine: document.getElementById('spec-panel-engine'),
      explorer: document.getElementById('spec-panel-explorer')
    };

    specTabs.forEach(function (tab) {
      tab.addEventListener('click', function () {
        var key = tab.getAttribute('data-spec-tab');
        specTabs.forEach(function (t) {
          var active = t === tab;
          t.classList.toggle('is-active', active);
          t.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        Object.keys(specPanels).forEach(function (k) {
          var panel = specPanels[k];
          if (!panel) return;
          var active = k === key;
          panel.hidden = !active;
          panel.classList.toggle('is-active', active);
        });
      });
    });
  }

  /* ---------------------------------------------------------
     6. Interactive Format & Space Simulator
  --------------------------------------------------------- */
  var FORMAT_DATA = {
    zip: {
      zeLabel: 'ZeroExtract (ZIP Tail-Truncation)',
      enginePill: 'Built-in Engine · No External Tools',
      pillClass: 'status-lime',
      module: 'zeroextract/formats/zip_reverse.py',
      title: 'Single ZIP / ZIP64 Tail-Truncation',
      desc: 'Members extract strictly tail-to-head by physical offset. Each finished entry flushes via os.fsync, passes CRC32, commits atomically, and shrinks the archive tail via SetEndOfFile / ftruncate.',
      reclaims: true,
      mode: 'reclaimed',
      stripCaption: 'Live Block Map: Tail truncates continuously as entries pass CRC32',
      reclaimBadge: 'Reclaims In-Place',
      honestClass: 'is-lime',
      honestTitle: 'Source Archive Consumed In-Place',
      honestText: 'Finished archive bytes are truncated from the tail as extraction advances. Back up the original file to another drive if you want to keep a copy.',
      cli: 'zeroextract "Game_100GB.zip" --min-headroom 10485760 --chunk-size 1048576'
    },
    rar4: {
      zeLabel: 'ZeroExtract (Split RAR4 -m0 Sparse)',
      enginePill: 'Built-in Engine · No WinRAR Required',
      pillClass: 'status-lime',
      module: 'zeroextract/formats/rar_store.py',
      title: 'Split RAR4 Store (-m0) Sparse Punching',
      desc: 'Verifies member layouts upfront, flushes 16 MiB SHA-256 verified batches, updates dual-slot .cursor checkpoints, punches 64 KiB sparse holes (FSCTL_SET_ZERO_DATA / fallocate), and unlinks finished volumes.',
      reclaims: true,
      mode: 'sparse',
      stripCaption: 'Live Block Map: 64 KiB sparse holes punched & finished .partN.rar slices unlinked',
      reclaimBadge: 'Sparse + Volume Unlink',
      honestClass: 'is-lime',
      honestTitle: 'Store Volumes Reclaimed Progressively',
      honestText: 'Uncompressed RAR4 (-m0) parts are sparse-punched and removed once their extracted members flush cleanly. Tested across NTFS, ext4, and APFS.',
      cli: 'zeroextract "Repack.part01.rar" -o "D:\\Games\\Repack" --min-headroom 10485760'
    },
    z01: {
      zeLabel: 'ZeroExtract (Multipart .z01 / .zip.001)',
      enginePill: 'Built-in Engine · Safe Span Layout Check',
      pillClass: 'status-lime',
      module: 'zeroextract/formats/multi_volume.py',
      title: 'Multipart .z01 / .zip.001 Volume Reclamation',
      desc: 'Maps Central Directory and Local File Header volume spans with upfront CRC32 checks and an HMAC-authenticated restart journal, unlinking finished slices progressively when layout allows.',
      reclaims: true,
      mode: 'reclaimed',
      stripCaption: 'Live Block Map: Finished .z01/.z02 slices unlinked once all dependent entries pass CRC32',
      reclaimBadge: 'Conditional Slice Unlink',
      honestClass: 'is-lime',
      honestTitle: 'Safe Fallback on Data-Descriptor Layouts',
      honestText: 'If an archive uses unsafe cross-volume dependencies or bit 3 data descriptors, ZeroExtract automatically falls back to full source retention rather than risking partial loss.',
      cli: 'zeroextract "Archive.zip" --min-headroom 10485760 --chunk-size 1048576'
    },
    compressed: {
      zeLabel: 'ZeroExtract (Compressed .7z / RAR5 Safe Mode)',
      enginePill: 'External UnRAR / 7-Zip · Source Retained',
      pillClass: 'status-amber',
      module: 'zeroextract/formats/sevenz_sparse.py',
      title: 'Compressed .7z & RAR5 (Full Source Retention)',
      desc: 'Compressed RAR5 and solid .7z streams cannot safely drop mid-stream bytes without risking remaining files. ZeroExtract runs run_preflight() upfront and delegates safely to UnRAR or 7-Zip.',
      reclaims: false,
      mode: 'retained',
      stripCaption: 'Honest Mode: Source archive stays 100% intact; full output space verified upfront',
      reclaimBadge: 'Source Retained Intact',
      honestClass: 'is-amber',
      honestTitle: 'Honest Disclosure: Does Not Shrink Solid Compressed Streams',
      honestText: 'Your original .7z or compressed RAR5 archive stays untouched on disk. ZeroExtract verifies exact drive capacity upfront so extraction never fails mid-way.',
      cli: 'zeroextract "Dataset.7z" --dry-run --min-headroom 10485760'
    }
  };

  function initFormatSimulator() {
    var tabs = document.querySelectorAll('.format-tab[data-format]');
    var archiveRange = document.getElementById('sim-archive-range');
    var freeRange = document.getElementById('sim-free-range');
    var archiveVal = document.getElementById('sim-archive-val');
    var freeVal = document.getElementById('sim-free-val');
    var stdStatus = document.getElementById('sim-std-status');
    var stdBar = document.getElementById('sim-std-bar');
    var zeLabel = document.getElementById('sim-ze-label');
    var zeStatus = document.getElementById('sim-ze-status');
    var zeBar = document.getElementById('sim-ze-bar');
    var stripEl = document.getElementById('sim-block-strip');
    var stripCaption = document.getElementById('sim-strip-caption');
    var reclaimBadge = document.getElementById('sim-reclaim-badge');

    var enginePill = document.getElementById('sim-engine-pill');
    var modulePath = document.getElementById('sim-module-path');
    var formatTitle = document.getElementById('sim-format-title');
    var formatDesc = document.getElementById('sim-format-desc');
    var honestBox = document.getElementById('sim-honest-box');
    var honestTitle = document.getElementById('sim-honest-title');
    var honestText = document.getElementById('sim-honest-text');
    var cliCode = document.getElementById('sim-cli-code');
    var copyCliBtn = document.getElementById('copy-sim-cli-btn');

    if (!archiveRange || !freeRange || !stripEl) return;

    var blocks = [];
    for (var i = 0; i < 24; i++) {
      var b = document.createElement('div');
      b.className = 'sim-block';
      stripEl.appendChild(b);
      blocks.push(b);
    }

    var currentFormat = 'zip';

    function renderSim() {
      var fmt = FORMAT_DATA[currentFormat] || FORMAT_DATA.zip;
      var archiveGb = Number(archiveRange.value);
      var freeGb = Number(freeRange.value);

      if (archiveVal) archiveVal.textContent = archiveGb + ' GB';
      if (freeVal) freeVal.textContent = freeGb + ' GB';

      // Standard extractor always needs archiveGb extra free space
      var stdFits = freeGb >= archiveGb;
      if (stdStatus) {
        stdStatus.textContent = stdFits
          ? 'Needs ' + archiveGb + ' GB extra · FITS'
          : 'Needs ' + archiveGb + ' GB extra · FAILS (' + (archiveGb - freeGb) + ' GB short)';
        stdStatus.className = stdFits ? 'badge-lime' : 'badge-caution';
      }
      if (stdBar) {
        var stdPct = Math.min(100, Math.round((archiveGb / Math.max(1, freeGb)) * 65));
        stdBar.style.width = stdPct + '%';
        stdBar.className = 'bar-fill ' + (stdFits ? 'bar-fill-lime' : 'bar-fill-amber');
      }

      // ZeroExtract behavior depends on format
      if (zeLabel) zeLabel.textContent = fmt.zeLabel;
      if (fmt.reclaims) {
        // Needs only ~10 MiB headroom + active largest entry buffer (~2 GB illustrative cap for UI)
        var minNeededGb = Math.max(1, Math.round(archiveGb * 0.04));
        var zeFits = freeGb >= minNeededGb;
        if (zeStatus) {
          zeStatus.textContent = zeFits
            ? 'Peak extra: 10 MiB + active entry · FITS'
            : 'Need ~' + minNeededGb + ' GB entry buffer · PREFLIGHT GUARD';
          zeStatus.className = zeFits ? 'badge-lime' : 'badge-caution';
        }
        if (zeBar) {
          zeBar.style.width = zeFits ? '8%' : '92%';
          zeBar.className = 'bar-fill ' + (zeFits ? 'bar-fill-lime' : 'bar-fill-amber');
        }
      } else {
        var compFits = freeGb >= archiveGb;
        if (zeStatus) {
          zeStatus.textContent = compFits
            ? 'Source retained · Preflight verified (' + archiveGb + ' GB free)'
            : 'Source retained · Preflight aborts cleanly (0 bytes touched)';
          zeStatus.className = compFits ? 'badge-lime' : 'badge-caution';
        }
        if (zeBar) {
          zeBar.style.width = compFits ? '72%' : '100%';
          zeBar.className = 'bar-fill ' + (compFits ? 'bar-fill-lime' : 'bar-fill-amber');
        }
      }

      if (stripCaption) stripCaption.textContent = fmt.stripCaption;
      if (reclaimBadge) {
        reclaimBadge.textContent = fmt.reclaimBadge;
        reclaimBadge.className = 'status-pill ' + fmt.pillClass;
      }

      blocks.forEach(function (blk, idx) {
        blk.className = 'sim-block';
        if (fmt.mode === 'retained') {
          blk.classList.add('is-retained');
        } else if (fmt.mode === 'sparse') {
          if (idx >= 8) blk.classList.add('is-sparse');
        } else {
          if (idx >= 6) blk.classList.add('is-reclaimed');
        }
      });

      if (enginePill) {
        enginePill.textContent = fmt.enginePill;
        enginePill.className = 'status-pill ' + fmt.pillClass;
      }
      if (modulePath) modulePath.textContent = fmt.module;
      if (formatTitle) formatTitle.textContent = fmt.title;
      if (formatDesc) formatDesc.textContent = fmt.desc;
      if (honestBox) honestBox.className = 'honest-callout ' + fmt.honestClass;
      if (honestTitle) honestTitle.textContent = fmt.honestTitle;
      if (honestText) honestText.textContent = fmt.honestText;
      if (cliCode) cliCode.textContent = fmt.cli;
    }

    tabs.forEach(function (tab) {
      tab.addEventListener('click', function () {
        currentFormat = tab.getAttribute('data-format') || 'zip';
        tabs.forEach(function (t) {
          var active = t === tab;
          t.classList.toggle('is-active', active);
          t.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        renderSim();
      });
    });

    archiveRange.addEventListener('input', renderSim);
    freeRange.addEventListener('input', renderSim);

    if (copyCliBtn && cliCode) {
      copyCliBtn.addEventListener('click', function () {
        copyTextWithFeedback(cliCode.textContent, copyCliBtn, 'Copied', 'Copy');
      });
    }

    renderSim();
  }

  /* ---------------------------------------------------------
     7. Windows Explorer 5-Menu Context Inspector
  --------------------------------------------------------- */
  var CTX_ACTIONS = {
    open: {
      title: 'Open with ZeroExtract',
      desc: 'Opens the selected archive inside the PySide6 desktop GUI so you can inspect entries, supply a password, or run a dry-run check.',
      cmd: 'zeroextract --gui "GameArchive.zip"'
    },
    dialog: {
      title: 'Extract files...',
      desc: 'Launches ZeroExtract straight into the Choose Where to Extract dialog for custom output destination and advanced recovery options.',
      cmd: 'zeroextract --gui --extract-dialog "GameArchive.zip"'
    },
    folder: {
      title: 'Extract to archive folder (No Extra Space)',
      desc: 'Runs in-place extraction into a new subfolder beside the archive, coalescing multi-file selections via zeroextract-explorer.exe named-pipe IPC.',
      cmd: 'zeroextract "GameArchive.zip" -o ".\\GameArchive\\"'
    },
    here: {
      title: 'Extract Here (No Extra Space)',
      desc: 'Extracts entries directly into the archive parent directory while reclaiming finished archive tail or store parts live.',
      cmd: 'zeroextract "GameArchive.zip" --extract-here'
    },
    dryrun: {
      title: 'Test archive (Dry-Run)',
      desc: 'Executes run_preflight() and disk budget simulation without writing files or modifying a single byte of the archive.',
      cmd: 'zeroextract "GameArchive.zip" --dry-run'
    }
  };

  function initExplorerMenu() {
    var items = document.querySelectorAll('.ctx-item[data-ctx]');
    var titleEl = document.getElementById('ctx-action-title');
    var descEl = document.getElementById('ctx-action-desc');
    var cmdEl = document.getElementById('ctx-action-cmd');

    items.forEach(function (item) {
      item.addEventListener('click', function () {
        var key = item.getAttribute('data-ctx');
        var data = CTX_ACTIONS[key] || CTX_ACTIONS.open;

        items.forEach(function (other) {
          var active = other === item;
          other.classList.toggle('is-active', active);
          other.setAttribute('aria-selected', active ? 'true' : 'false');
        });

        if (titleEl) titleEl.textContent = data.title;
        if (descEl) descEl.textContent = data.desc;
        if (cmdEl) cmdEl.textContent = data.cmd;
      });
    });
  }

  /* ---------------------------------------------------------
     8. Clipboard Helpers (SHA-256 + CLI)
  --------------------------------------------------------- */
  function copyTextWithFeedback(text, btn, doneLabel, resetLabel) {
    if (!btn) return;
    function finish() {
      btn.textContent = doneLabel;
      window.setTimeout(function () {
        btn.textContent = resetLabel;
      }, 1800);
    }

    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(finish).catch(function () {
        fallbackCopy(text);
        finish();
      });
    } else {
      fallbackCopy(text);
      finish();
    }
  }

  function fallbackCopy(text) {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.left = '-9999px';
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand('copy');
    } catch (_err) { /* ignore */ }
    document.body.removeChild(ta);
  }

  function initShaCopyButtons() {
    var mainBtn = document.getElementById('copy-sha-btn');
    var modalBtn = document.getElementById('modal-copy-sha-btn');

    if (mainBtn) {
      mainBtn.addEventListener('click', function () {
        copyTextWithFeedback(SHA256_HASH, mainBtn, 'SHA-256 Copied', 'Copy SHA-256');
      });
    }

    if (modalBtn) {
      modalBtn.addEventListener('click', function () {
        copyTextWithFeedback(SHA256_HASH, modalBtn, 'SHA-256 Copied', 'Copy SHA-256');
      });
    }
  }

  /* ---------------------------------------------------------
     Bootstrap
  --------------------------------------------------------- */
  document.addEventListener('DOMContentLoaded', function () {
    initMobileNav();
    initScrollReveals();
    initSectorMatrix();
    initTheater();
    initDialogs();
    initFormatSimulator();
    initExplorerMenu();
    initShaCopyButtons();
  });
})();

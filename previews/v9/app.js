/* ZeroExtract v0.3.2 — Version 9: Nordic Daylight Ceramic & Terracotta */
(function () {
  'use strict';

  var reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* 1. Scroll-Driven Reveal Fallback (when animation-timeline: view() is unsupported) */
  (function initScrollReveals() {
    var reveals = document.querySelectorAll('.ceramic-reveal');
    var supportsViewTimeline = typeof CSS !== 'undefined' && typeof CSS.supports === 'function' && CSS.supports('animation-timeline: view()');
    if (supportsViewTimeline || reducedMotion || !('IntersectionObserver' in window)) {
      reveals.forEach(function (el) { el.classList.add('is-visible'); });
      return;
    }

    var obs = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
          obs.unobserve(entry.target);
        }
      });
    }, { threshold: 0.08, rootMargin: '0px 0px -30px 0px' });

    reveals.forEach(function (el) { obs.observe(el); });
  })();

  /* 2. Mobile Navigation Drawer */
  (function initMobileNav() {
    var toggle = document.getElementById('mobile-menu-toggle');
    var drawer = document.getElementById('mobile-drawer');
    if (!toggle || !drawer) return;

    function closeDrawer() {
      toggle.setAttribute('aria-expanded', 'false');
      drawer.hidden = true;
    }

    toggle.addEventListener('click', function () {
      var isOpen = toggle.getAttribute('aria-expanded') === 'true';
      toggle.setAttribute('aria-expanded', String(!isOpen));
      drawer.hidden = isOpen;
    });

    drawer.querySelectorAll('a, button').forEach(function (item) {
      item.addEventListener('click', closeDrawer);
    });
  })();

  /* 3. Dialog Helpers (Native <dialog closedby="any"> + Safe Backdrop Click Fallback) */
  function openDialogById(id) {
    var dlg = document.getElementById(id);
    if (!dlg) return;
    if (typeof dlg.showModal === 'function') {
      if (!dlg.open) dlg.showModal();
    } else {
      dlg.setAttribute('open', '');
    }
  }

  function closeDialogEl(dlg) {
    if (!dlg) return;
    if (typeof dlg.close === 'function') {
      if (dlg.open) dlg.close();
    } else {
      dlg.removeAttribute('open');
    }
  }

  document.querySelectorAll('[data-open-safety]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      openDialogById('safety-dialog');
    });
  });

  document.querySelectorAll('[data-close-dialog]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var targetId = btn.getAttribute('data-close-dialog');
      closeDialogEl(document.getElementById(targetId));
    });
  });

  document.querySelectorAll('dialog.ceramic-dialog').forEach(function (dlg) {
    dlg.addEventListener('click', function (e) {
      if (e.target === dlg) {
        closeDialogEl(dlg);
      }
    });
  });

  /* 4. Clipboard Helper with Safe Fallback */
  function copyTextWithFeedback(text, btn, defaultLabel) {
    function markCopied() {
      btn.textContent = 'Copied';
      window.setTimeout(function () {
        btn.textContent = defaultLabel;
      }, 1800);
    }

    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
      navigator.clipboard.writeText(text).then(markCopied).catch(function () {
        fallbackCopy(text, markCopied);
      });
    } else {
      fallbackCopy(text, markCopied);
    }
  }

  function fallbackCopy(text, onSuccess) {
    try {
      var area = document.createElement('textarea');
      area.value = text;
      area.setAttribute('readonly', '');
      area.style.position = 'fixed';
      area.style.opacity = '0';
      document.body.appendChild(area);
      area.select();
      document.execCommand('copy');
      document.body.removeChild(area);
      onSuccess();
    } catch (_) {
      /* Ignore clipboard restriction quietly */
    }
  }

  var copyShaBtn = document.getElementById('copy-sha-btn');
  var shaValEl = document.getElementById('sha256-value');
  if (copyShaBtn && shaValEl) {
    copyShaBtn.addEventListener('click', function () {
      copyTextWithFeedback(shaValEl.textContent.trim(), copyShaBtn, 'Copy SHA-256');
    });
  }

  /* 5. Ceramic Studio Theater Player & Fullscreen Modal */
  (function initStudioTheater() {
    var video = document.getElementById('studio-video');
    var playBtn = document.getElementById('video-play-btn');
    var playLabel = document.getElementById('play-btn-label');
    var playIcon = document.getElementById('play-icon');
    var scrub = document.getElementById('video-scrub');
    var timeEl = document.getElementById('video-time');
    var muteBtn = document.getElementById('video-mute-btn');
    var beatCards = Array.prototype.slice.call(document.querySelectorAll('.beat-card'));
    var openModalBtn = document.getElementById('open-theater-modal');
    var theaterDialog = document.getElementById('theater-dialog');
    var modalVideo = document.getElementById('modal-video');
    var modalBeats = Array.prototype.slice.call(document.querySelectorAll('.modal-beat-btn'));

    if (!video) return;

    var beatRatios = [0, 0.24, 0.50, 0.77];
    var pendingStudioSeek = null;
    var pendingModalSeek = null;

    function seekVideoSafe(el, targetTime, isModal) {
      if (!el) return;
      if (el.readyState >= 1) {
        el.currentTime = targetTime;
        if (isModal) pendingModalSeek = null;
        else pendingStudioSeek = null;
      } else if (isModal) {
        pendingModalSeek = targetTime;
      } else {
        pendingStudioSeek = targetTime;
      }
    }

    function formatClock(sec) {
      if (!isFinite(sec) || sec < 0) sec = 0;
      var m = Math.floor(sec / 60);
      var s = Math.floor(sec % 60);
      return String(m).padStart(2, '0') + ':' + String(s).padStart(2, '0');
    }

    function getDuration() {
      return isFinite(video.duration) && video.duration > 0 ? video.duration : 13.2;
    }

    function getBeatTime(index, fallbackAttr) {
      var dur = getDuration();
      if (index >= 0 && index < beatRatios.length) {
        return dur * beatRatios[index];
      }
      return parseFloat(fallbackAttr || '0') || 0;
    }

    function setActiveBeat(index) {
      beatCards.forEach(function (card, i) {
        card.classList.toggle('is-active', i === index);
      });
      modalBeats.forEach(function (btn, i) {
        btn.classList.toggle('is-active', i === index);
      });
    }

    function updateBeatForTime(current) {
      var dur = getDuration();
      var ratio = dur > 0 ? current / dur : 0;
      var activeIdx = 0;
      for (var i = beatRatios.length - 1; i >= 0; i--) {
        if (ratio >= beatRatios[i] - 0.01) {
          activeIdx = i;
          break;
        }
      }
      setActiveBeat(activeIdx);
    }

    function syncPlayUi() {
      var playing = !video.paused && !video.ended;
      if (playLabel) playLabel.textContent = playing ? 'Pause' : 'Play Demo';
      if (playBtn) playBtn.setAttribute('aria-label', playing ? 'Pause studio video' : 'Play studio video');
      if (playIcon) {
        playIcon.innerHTML = playing
          ? '<rect x="6" y="4" width="4" height="16"></rect><rect x="14" y="4" width="4" height="16"></rect>'
          : '<polygon points="6,4 20,12 6,20"></polygon>';
      }
    }

    function updateTimeUi() {
      var dur = getDuration();
      var cur = video.currentTime || 0;
      if (timeEl) timeEl.textContent = formatClock(cur) + ' / ' + formatClock(dur);
      if (scrub && dur > 0) scrub.value = String(Math.round((cur / dur) * 1000));
      updateBeatForTime(cur);
    }

    function safePlay(el) {
      var p = el.play();
      if (p && typeof p.catch === 'function') {
        p.catch(function () { /* Autoplay blocked safely ignored */ });
      }
    }

    if (playBtn) {
      playBtn.addEventListener('click', function () {
        if (video.paused || video.ended) {
          safePlay(video);
        } else {
          video.pause();
        }
      });
    }

    if (muteBtn) {
      muteBtn.addEventListener('click', function () {
        video.muted = !video.muted;
        muteBtn.textContent = video.muted ? 'Unmute' : 'Mute';
      });
    }

    if (scrub) {
      scrub.addEventListener('input', function () {
        var dur = getDuration();
        seekVideoSafe(video, (Number(scrub.value) / 1000) * dur, false);
        updateTimeUi();
      });
    }

    beatCards.forEach(function (card, idx) {
      card.addEventListener('click', function () {
        var targetTime = getBeatTime(idx, card.getAttribute('data-beat-time'));
        seekVideoSafe(video, targetTime, false);
        setActiveBeat(idx);
        updateTimeUi();
        safePlay(video);
      });
    });

    video.addEventListener('loadedmetadata', function () {
      if (pendingStudioSeek !== null) {
        video.currentTime = pendingStudioSeek;
        pendingStudioSeek = null;
      }
      updateTimeUi();
    });
    video.addEventListener('timeupdate', updateTimeUi);
    video.addEventListener('play', syncPlayUi);
    video.addEventListener('pause', syncPlayUi);
    video.addEventListener('ended', syncPlayUi);

    if (openModalBtn && theaterDialog && modalVideo) {
      openModalBtn.addEventListener('click', function () {
        var cur = pendingStudioSeek !== null ? pendingStudioSeek : (video.currentTime || 0);
        video.pause();
        openDialogById('theater-dialog');
        seekVideoSafe(modalVideo, cur, true);
        modalVideo.muted = video.muted;
        safePlay(modalVideo);
      });

      modalBeats.forEach(function (btn, idx) {
        btn.addEventListener('click', function () {
          var targetTime = getBeatTime(idx, btn.getAttribute('data-beat-time'));
          seekVideoSafe(modalVideo, targetTime, true);
          setActiveBeat(idx);
          safePlay(modalVideo);
        });
      });

      modalVideo.addEventListener('loadedmetadata', function () {
        if (pendingModalSeek !== null) {
          modalVideo.currentTime = pendingModalSeek;
          pendingModalSeek = null;
        }
      });

      modalVideo.addEventListener('timeupdate', function () {
        updateBeatForTime(modalVideo.currentTime || 0);
      });

      theaterDialog.addEventListener('close', function () {
        var syncTime = pendingModalSeek !== null ? pendingModalSeek : (modalVideo.currentTime || 0);
        modalVideo.pause();
        seekVideoSafe(video, syncTime, false);
        updateTimeUi();
      });
    }

    updateTimeUi();
    syncPlayUi();
  })();

  /* 6. Interactive "Will It Reclaim Space?" Format Compatibility Wizard */
  (function initFormatWizard() {
    var FORMATS = {
      zip: {
        badge: 'In-Place Reclaim',
        badgeClass: 'badge-teal',
        title: 'Single ZIP (.zip)',
        summary: 'Extracts members strictly tail-to-head by physical header offset, verifying CRC32 before calling Win32 SetEndOfFile or POSIX ftruncate to shrink the archive continuously.',
        reclaim: '~100%',
        gaugePct: 100,
        retained: false,
        behavior: 'Continuous tail-truncation per member after os.fsync and durable_replace.',
        tools: 'None (100% built-in Python stdlib)',
        engine: 'zip_reverse.py · Pre-checked by run_preflight() & --min-headroom 10 MiB',
        cli: 'zeroextract "D:\\Downloads\\GameArchive.zip" --min-headroom 10485760 -o "D:\\Games\\GameArchive"'
      },
      zip64: {
        badge: 'In-Place Reclaim (64-bit)',
        badgeClass: 'badge-teal',
        title: 'ZIP64 (.zip > 4 GB)',
        summary: 'Handles massive single-file archives over 4 GiB using 64-bit Central Directory and Local File Header offsets, reclaiming space continuously from tail to head.',
        reclaim: '~100%',
        gaugePct: 100,
        retained: false,
        behavior: '64-bit tail-to-head member extraction with live file truncation after each verified file.',
        tools: 'None (100% built-in Python stdlib)',
        engine: 'zip_reverse.py · ZIP64 extra-field parser + --min-headroom 10 MiB guard',
        cli: 'zeroextract "D:\\Downloads\\MassivePack.zip" --chunk-size 1048576 --min-headroom 10485760'
      },
      z01: {
        badge: 'Progressive Slice Unlink',
        badgeClass: 'badge-teal',
        title: 'Multipart .z01 / .zip.001',
        summary: 'Maps Central Directory and Local File Header volume spans upfront. On safe layouts, finished split slices unlink progressively; unsafe or bit-3 data-descriptor layouts fall back to full source retention.',
        reclaim: 'Up to 100%',
        gaugePct: 86,
        retained: false,
        behavior: 'Unlinks completed .z01/.z02 slices progressively when member spans allow; retains source on bit-3 layouts.',
        tools: 'None (100% built-in Python stdlib)',
        engine: 'multi_volume.py · HMAC-authenticated .zip-multi-journal.json restart state',
        cli: 'zeroextract "D:\\Downloads\\GameArchive.z01" --dry-run'
      },
      'rar4-store': {
        badge: 'Sparse Punch & Unlink',
        badgeClass: 'badge-teal',
        title: 'Split RAR4 Store (-m0 / .part1.rar)',
        summary: 'Verifies member layouts upfront, flushes 16 MiB batches with SHA-256 readback checks, then punches 64 KiB sparse holes and unlinks completed volumes automatically.',
        reclaim: '~100%',
        gaugePct: 100,
        retained: false,
        behavior: 'Punches sparse holes (FSCTL_SET_ZERO_DATA / fallocate) inside Store parts and unlinks finished slices.',
        tools: 'None (100% built-in Python stdlib)',
        engine: 'rar_store.py · Dual-slot .cursor checkpoints + SHA-256 batch verification',
        cli: 'zeroextract "D:\\Downloads\\GameArchive.part01.rar" -o "D:\\Games\\GameArchive"'
      },
      rar5: {
        badge: 'Source Retained Safely',
        badgeClass: 'badge-terracotta',
        title: 'Compressed RAR5 (.rar / .part1.rar)',
        summary: 'Standard compressed RAR5 streams cannot safely drop finished pieces mid-stream without risking remaining files. ZeroExtract checks exact free space upfront and keeps your original archive untouched.',
        reclaim: '0% (Retained)',
        gaugePct: 12,
        retained: true,
        behavior: 'Keeps original compressed .rar parts intact; verifies total required disk budget before extracting.',
        tools: 'WinRAR / UnRAR (unrar executable)',
        engine: 'rar_sparse.py & external.py · .unpack_part staging + preflight budget guard',
        cli: 'zeroextract "D:\\Downloads\\CompressedPack.part1.rar" --dry-run'
      },
      '7z': {
        badge: 'Source Retained Safely',
        badgeClass: 'badge-terracotta',
        title: '7-Zip Solid & Standard (.7z / .7z.001)',
        summary: 'Solid .7z compression streams interleave dictionary data across files, so mid-stream deletion is unsafe. ZeroExtract delegates safely to 7-Zip after verifying upfront disk headroom.',
        reclaim: '0% (Retained)',
        gaugePct: 12,
        retained: true,
        behavior: 'Keeps original .7z archive untouched; blocks start if free space is below archive + --min-headroom.',
        tools: '7-Zip (7z / 7zz / 7za)',
        engine: 'sevenz_sparse.py & external.py · .zeroextract-journal.json resume state',
        cli: 'zeroextract "D:\\Downloads\\ModBundle.7z" -p "secret" -o "D:\\Games\\ModBundle"'
      }
    };

    var pills = Array.prototype.slice.call(document.querySelectorAll('.format-pill'));
    var badgeEl = document.getElementById('wiz-badge');
    var titleEl = document.getElementById('wiz-title');
    var summaryEl = document.getElementById('wiz-summary');
    var reclaimEl = document.getElementById('wiz-reclaim');
    var gaugeEl = document.getElementById('wiz-gauge-fill');
    var behaviorEl = document.getElementById('wiz-behavior');
    var toolsEl = document.getElementById('wiz-tools');
    var engineEl = document.getElementById('wiz-engine');
    var cliEl = document.getElementById('wiz-cli');
    var copyCliBtn = document.getElementById('copy-cli-btn');

    function renderFormat(key) {
      var data = FORMATS[key] || FORMATS.zip;
      pills.forEach(function (btn) {
        var active = btn.getAttribute('data-format') === key;
        btn.classList.toggle('is-active', active);
        btn.setAttribute('aria-selected', String(active));
      });

      if (badgeEl) {
        badgeEl.textContent = data.badge;
        badgeEl.className = 'dossier-badge ' + data.badgeClass;
      }
      if (titleEl) titleEl.textContent = data.title;
      if (summaryEl) summaryEl.textContent = data.summary;
      if (reclaimEl) {
        reclaimEl.textContent = data.reclaim;
        reclaimEl.classList.toggle('is-retained', Boolean(data.retained));
      }
      if (gaugeEl) {
        gaugeEl.style.width = data.gaugePct + '%';
        gaugeEl.style.background = data.retained ? '#C2410C' : '#0F766E';
      }
      if (behaviorEl) behaviorEl.textContent = data.behavior;
      if (toolsEl) toolsEl.textContent = data.tools;
      if (engineEl) engineEl.textContent = data.engine;
      if (cliEl) cliEl.textContent = data.cli;
    }

    pills.forEach(function (btn) {
      btn.addEventListener('click', function () {
        renderFormat(btn.getAttribute('data-format'));
      });
    });

    if (copyCliBtn && cliEl) {
      copyCliBtn.addEventListener('click', function () {
        copyTextWithFeedback(cliEl.textContent.trim(), copyCliBtn, 'Copy Command');
      });
    }

    renderFormat('zip');
  })();

  /* 7. Three.js r128 3D Tactile Ceramic Volume Plinth + Safe 2D Fallback */
  (function initCeramicPlinth() {
    var viewport = document.getElementById('plinth-viewport');
    var canvas = document.getElementById('plinth-canvas');
    var fallbackEl = document.getElementById('plinth-fallback');
    var dragHint = document.getElementById('plinth-drag-hint');
    var rangeEl = document.getElementById('plinth-range');
    var presetBtns = Array.prototype.slice.call(document.querySelectorAll('[data-plinth-val]'));
    var autoBtn = document.getElementById('plinth-auto-btn');
    var telProg = document.getElementById('tel-progress');
    var telArch = document.getElementById('tel-archive');
    var telExt = document.getElementById('tel-extracted');
    var phaseLabel = document.getElementById('plinth-phase-label');

    var fbBeam = document.getElementById('fb-beam');
    var fbTerrGroup = document.getElementById('fb-terracotta-group');
    var fbTealGroup = document.getElementById('fb-teal-group');

    var progress = 0; // 0..1
    var isAnimatingCycle = false;
    var cycleRaf = 0;

    function updateTelemetry(t) {
      var pct = Math.round(t * 100);
      var totalMb = 120;
      var remMb = Math.max(0, totalMb * (1 - t));
      var extMb = Math.min(totalMb, totalMb * t);

      if (telProg) telProg.textContent = pct + '%';
      if (telArch) telArch.textContent = remMb.toFixed(1) + ' MB';
      if (telExt) telExt.textContent = extMb.toFixed(1) + ' MB';

      if (phaseLabel) {
        if (pct === 0) phaseLabel.textContent = 'Preflight Verified (0%)';
        else if (pct < 45) phaseLabel.textContent = 'Tail Truncation Active (' + pct + '%)';
        else if (pct < 95) phaseLabel.textContent = 'Live Space Reclaiming (' + pct + '%)';
        else phaseLabel.textContent = 'Extraction Complete (' + pct + '%)';
      }

      presetBtns.forEach(function (btn) {
        btn.classList.toggle('is-active', Number(btn.getAttribute('data-plinth-val')) === pct);
      });
    }

    function updateFallbackSvg(t) {
      if (!fbTerrGroup || !fbTealGroup || !fbBeam) return;
      var tilt = Math.sin(t * Math.PI) * 2.2;
      fbBeam.setAttribute('transform', 'rotate(' + tilt.toFixed(2) + ' 280 174)');

      var blocks = 6;
      var terrHtml = '';
      var tealHtml = '';
      for (var i = 0; i < blocks; i++) {
        var stepStart = i / blocks;
        var stepEnd = (i + 1) / blocks;
        var local = Math.min(1, Math.max(0, (t - stepStart) / (stepEnd - stepStart)));

        var terrScale = 1 - local;
        if (terrScale > 0.04) {
          var w1 = 22;
          var h1 = 44 * terrScale;
          var x1 = 96 + i * 26;
          var y1 = 162 - h1;
          terrHtml += '<rect x="' + x1 + '" y="' + y1.toFixed(1) + '" width="' + w1 + '" height="' + h1.toFixed(1) + '" rx="5" fill="#C2410C" opacity="' + (0.35 + 0.65 * terrScale).toFixed(2) + '"></rect>';
        }

        if (local > 0.04) {
          var w2 = 22;
          var h2 = 44 * local;
          var x2 = 312 + i * 26;
          var y2 = 162 - h2;
          tealHtml += '<rect x="' + x2 + '" y="' + y2.toFixed(1) + '" width="' + w2 + '" height="' + h2.toFixed(1) + '" rx="5" fill="#0F766E" opacity="' + (0.35 + 0.65 * local).toFixed(2) + '"></rect>';
        }
      }
      fbTerrGroup.innerHTML = terrHtml;
      fbTealGroup.innerHTML = tealHtml;
    }

    function setProgress(pct) {
      var clamped = Math.max(0, Math.min(100, Number(pct) || 0));
      progress = clamped / 100;
      if (rangeEl && Number(rangeEl.value) !== Math.round(clamped)) {
        rangeEl.value = String(Math.round(clamped));
      }
      updateTelemetry(progress);
      updateFallbackSvg(progress);
    }

    if (rangeEl) {
      rangeEl.addEventListener('input', function () {
        isAnimatingCycle = false;
        setProgress(rangeEl.value);
      });
    }

    presetBtns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        isAnimatingCycle = false;
        setProgress(btn.getAttribute('data-plinth-val'));
      });
    });

    if (autoBtn) {
      autoBtn.addEventListener('click', function () {
        if (isAnimatingCycle) {
          isAnimatingCycle = false;
          autoBtn.textContent = 'Animate Cycle';
          return;
        }
        isAnimatingCycle = true;
        autoBtn.textContent = 'Pause Cycle';
        var startVal = progress >= 0.99 ? 0 : progress * 100;
        var startTs = performance.now();
        var durationMs = 4600;

        function stepCycle(now) {
          if (!isAnimatingCycle) {
            autoBtn.textContent = 'Animate Cycle';
            return;
          }
          var elapsed = now - startTs;
          var nextPct = startVal + (elapsed / durationMs) * 100;
          if (nextPct >= 100) {
            setProgress(100);
            isAnimatingCycle = false;
            autoBtn.textContent = 'Animate Cycle';
            return;
          }
          setProgress(nextPct);
          cycleRaf = requestAnimationFrame(stepCycle);
        }
        cycleRaf = requestAnimationFrame(stepCycle);
      });
    }

    function activateFallback() {
      if (fallbackEl) fallbackEl.hidden = false;
      if (canvas) canvas.style.display = 'none';
      if (dragHint) dragHint.style.display = 'none';
      setProgress(progress * 100);
    }

    /* Initialize Three.js r128 Tactile Ceramic Volume Plinth */
    if (!viewport || !canvas || typeof window.THREE === 'undefined') {
      activateFallback();
      return;
    }

    var THREE = window.THREE;
    var renderer;
    try {
      renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true });
    } catch (_) {
      activateFallback();
      return;
    }

    try {
      var scene = new THREE.Scene();
      var width = viewport.clientWidth || 560;
      var height = viewport.clientHeight || 380;
      var camera = new THREE.PerspectiveCamera(36, width / height, 0.1, 100);
      camera.position.set(0, 2.35, 7.2);
      camera.lookAt(0, 0.2, 0);

      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      renderer.setSize(width, height, false);
      renderer.outputEncoding = THREE.sRGBEncoding;

      var hemi = new THREE.HemisphereLight(0xfaf8f5, 0xd6cfc2, 0.95);
      scene.add(hemi);

      var keyLight = new THREE.DirectionalLight(0xfffbf5, 0.9);
      keyLight.position.set(4.5, 7.5, 5.5);
      scene.add(keyLight);

      var fillLight = new THREE.DirectionalLight(0x0f766e, 0.28);
      fillLight.position.set(-5.0, 2.5, -3.5);
      scene.add(fillLight);

      function makeChamferedSlab(w, h, d, r) {
        var shape = new THREE.Shape();
        var hw = w / 2 - r;
        var hd = d / 2 - r;
        shape.moveTo(-hw, -d / 2);
        shape.lineTo(hw, -d / 2);
        shape.quadraticCurveTo(w / 2, -d / 2, w / 2, -hd);
        shape.lineTo(w / 2, hd);
        shape.quadraticCurveTo(w / 2, d / 2, hw, d / 2);
        shape.lineTo(-hw, d / 2);
        shape.quadraticCurveTo(-w / 2, d / 2, -w / 2, hd);
        shape.lineTo(-w / 2, -hd);
        shape.quadraticCurveTo(-w / 2, -d / 2, -hw, -d / 2);

        var geo = new THREE.ExtrudeGeometry(shape, {
          depth: h,
          bevelEnabled: true,
          bevelThickness: 0.05,
          bevelSize: 0.04,
          bevelSegments: 3
        });
        geo.rotateX(-Math.PI / 2);
        geo.center();
        return geo;
      }

      var plinthRoot = new THREE.Group();
      scene.add(plinthRoot);

      var limestoneMat = new THREE.MeshStandardMaterial({
        color: 0xe5e0d6,
        roughness: 0.65,
        metalness: 0.04
      });

      var glazedMat = new THREE.MeshStandardMaterial({
        color: 0xfaf8f5,
        roughness: 0.28,
        metalness: 0.05
      });

      var basePlinth = new THREE.Mesh(makeChamferedSlab(5.8, 0.24, 2.2, 0.22), limestoneMat);
      basePlinth.position.y = -0.95;
      plinthRoot.add(basePlinth);

      var fulcrumGeo = new THREE.CylinderGeometry(0.18, 0.42, 0.65, 24);
      var fulcrum = new THREE.Mesh(fulcrumGeo, limestoneMat);
      fulcrum.position.y = -0.52;
      plinthRoot.add(fulcrum);

      var beamGroup = new THREE.Group();
      beamGroup.position.y = -0.14;
      plinthRoot.add(beamGroup);

      var scaleBeam = new THREE.Mesh(makeChamferedSlab(5.1, 0.16, 1.55, 0.16), glazedMat);
      beamGroup.add(scaleBeam);

      var blockGeo = makeChamferedSlab(0.32, 0.78, 0.92, 0.07);
      var terracottaBlocks = [];
      var tealBlocks = [];
      var blockCount = 6;

      for (var i = 0; i < blockCount; i++) {
        var terrMat = new THREE.MeshStandardMaterial({
          color: 0xc2410c,
          roughness: 0.32,
          metalness: 0.05,
          transparent: true,
          opacity: 1
        });
        var terrMesh = new THREE.Mesh(blockGeo, terrMat);
        terrMesh.position.set(-2.05 + i * 0.36, 0.52, 0);
        beamGroup.add(terrMesh);
        terracottaBlocks.push(terrMesh);

        var tealMat = new THREE.MeshStandardMaterial({
          color: 0x0f766e,
          roughness: 0.26,
          metalness: 0.06,
          transparent: true,
          opacity: 0
        });
        var tealMesh = new THREE.Mesh(blockGeo, tealMat);
        tealMesh.position.set(0.25 + i * 0.36, 0.52, 0);
        tealMesh.scale.set(1, 0.05, 1);
        beamGroup.add(tealMesh);
        tealBlocks.push(tealMesh);
      }

      /* Pointer Orbit Interaction */
      var targetRotY = -0.22;
      var targetRotX = 0.08;
      var currentRotY = targetRotY;
      var currentRotX = targetRotX;
      var dragging = false;
      var lastX = 0;
      var lastY = 0;

      viewport.addEventListener('pointerdown', function (e) {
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
        targetRotX = Math.max(-0.32, Math.min(0.45, targetRotX + dy * 0.005));
      });

      window.addEventListener('pointerup', function () {
        dragging = false;
      });

      function handleResize() {
        var w = viewport.clientWidth || 560;
        var h = viewport.clientHeight || 380;
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
        renderer.setSize(w, h, false);
      }

      if ('ResizeObserver' in window) {
        new ResizeObserver(handleResize).observe(viewport);
      } else {
        window.addEventListener('resize', handleResize);
      }

      function renderScene(now) {
        var idle = reducedMotion || dragging ? 0 : Math.sin(now * 0.0007) * 0.06;
        currentRotY += (targetRotY + idle - currentRotY) * 0.1;
        currentRotX += (targetRotX - currentRotX) * 0.1;
        plinthRoot.rotation.y = currentRotY;
        plinthRoot.rotation.x = currentRotX;

        /* Balance scale slight gentle motion during transfer, zeroed at rest */
        beamGroup.rotation.z = -Math.sin(progress * Math.PI) * 0.045;

        for (var k = 0; k < blockCount; k++) {
          var start = k / blockCount;
          var end = (k + 1) / blockCount;
          var local = Math.min(1, Math.max(0, (progress - start) / (end - start)));

          /* Tail-to-head unstacking on Terracotta side */
          var tMesh = terracottaBlocks[k];
          var remScale = Math.max(0.001, 1 - local);
          tMesh.visible = local < 0.98;
          tMesh.scale.set(1, remScale, 1);
          tMesh.position.y = 0.14 + (0.78 * remScale) / 2;
          tMesh.material.opacity = 1 - local * 0.65;

          /* Gliding extracted blocks on Fjord Teal side */
          var fMesh = tealBlocks[k];
          var extScale = Math.max(0.001, local);
          fMesh.visible = local > 0.02;
          fMesh.scale.set(1, extScale, 1);
          fMesh.position.y = 0.14 + (0.78 * extScale) / 2 + (1 - local) * 0.25;
          fMesh.position.x = 0.25 + k * 0.36 - (1 - local) * 0.35;
          fMesh.material.opacity = Math.min(1, local * 1.15);
        }

        renderer.render(scene, camera);
        requestAnimationFrame(renderScene);
      }

      setProgress(0);
      requestAnimationFrame(renderScene);
    } catch (_) {
      activateFallback();
    }
  })();
})();

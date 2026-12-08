(function () {
  'use strict';

  var prefersReducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var toastEl = document.getElementById('v15-toast');
  var toastTimer = null;

  function showToast(msg) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.classList.add('is-shown');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      toastEl.classList.remove('is-shown');
    }, 2400);
  }

  function copyText(text, label) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () {
        showToast(label + ' copied');
      }).catch(function () {
        showToast('Press Ctrl+C to copy ' + label);
      });
    } else {
      showToast('Copy supported on HTTPS/localhost');
    }
  }

  /* ── 1. Mobile Navigation Drawer ─────────────────────────────────── */
  var mobileBtn = document.getElementById('mobile-menu-toggle');
  var mobileDrawer = document.getElementById('mobile-drawer');
  if (mobileBtn && mobileDrawer) {
    mobileBtn.addEventListener('click', function () {
      var open = mobileDrawer.hasAttribute('hidden');
      if (open) mobileDrawer.removeAttribute('hidden');
      else mobileDrawer.setAttribute('hidden', '');
      mobileBtn.setAttribute('aria-expanded', String(open));
    });
    mobileDrawer.querySelectorAll('a').forEach(function (link) {
      link.addEventListener('click', function () {
        mobileDrawer.setAttribute('hidden', '');
        mobileBtn.setAttribute('aria-expanded', 'false');
      });
    });
  }

  /* ── 2. 3D Perspective Grid Tiles (Cursor Trail + Ambient Pulse) ──── */
  var gridEl = document.getElementById('perspective-grid');
  if (gridEl) {
    var gridSize = 18;
    var totalTiles = gridSize * gridSize;
    var frag = document.createDocumentFragment();
    var tiles = [];
    for (var i = 0; i < totalTiles; i++) {
      var tile = document.createElement('div');
      tile.className = 'pgrid-tile';
      tile.dataset.idx = String(i);
      frag.appendChild(tile);
      tiles.push(tile);
    }
    gridEl.appendChild(frag);

    gridEl.addEventListener('pointermove', function (e) {
      var target = e.target;
      if (!target || !target.classList || !target.classList.contains('pgrid-tile')) return;
      var idx = parseInt(target.dataset.idx || '0', 10);
      var col = idx % gridSize;
      var row = Math.floor(idx / gridSize);
      var offsets = [[0, 0, 'is-lit'], [1, 0, 'is-ink'], [-1, 0, 'is-ink'], [0, 1, 'is-lit'], [0, -1, 'is-ink']];
      offsets.forEach(function (off) {
        var nc = col + off[0];
        var nr = row + off[1];
        if (nc >= 0 && nc < gridSize && nr >= 0 && nr < gridSize) {
          var t = tiles[nr * gridSize + nc];
          if (!t) return;
          t.classList.add(off[2]);
          setTimeout(function () { t.classList.remove(off[2]); }, 450);
        }
      });
    });

    if (!prefersReducedMotion) {
      setInterval(function () {
        var rIdx = Math.floor(Math.random() * totalTiles);
        var t = tiles[rIdx];
        if (t) {
          t.classList.add('is-lit');
          setTimeout(function () { t.classList.remove('is-lit'); }, 650);
        }
      }, 280);
    }
  }

  /* ── 3. Hero Morph Text Rotation ─────────────────────────────────── */
  var morphStage = document.getElementById('hero-morph-stage');
  if (morphStage && !prefersReducedMotion) {
    var words = Array.prototype.slice.call(morphStage.querySelectorAll('.morph-word'));
    var wordIdx = 0;
    setInterval(function () {
      words[wordIdx].classList.remove('is-active');
      wordIdx = (wordIdx + 1) % words.length;
      words[wordIdx].classList.add('is-active');
    }, 2600);
  }

  /* ── 4. 3D Hinged Folder Specimen & Tail-Trim Sector Ledger ──────── */
  var folderSpecimen = document.getElementById('folder-specimen');
  var folderHint = document.getElementById('folder-hint-text');
  var heroStatus = document.getElementById('hero-folder-status');
  if (folderSpecimen) {
    function toggleFolder() {
      var open = folderSpecimen.classList.toggle('is-open');
      folderSpecimen.setAttribute('aria-pressed', String(open));
      if (folderHint) {
        folderHint.textContent = open
          ? '4 batches fanned out while archive tail shrinks cleanly'
          : 'Hover or click folder to fan out extracted batches';
      }
      if (heroStatus) {
        heroStatus.textContent = open ? 'Batches Active' : 'Tail-First Ready';
      }
    }
    folderSpecimen.addEventListener('click', toggleFolder);
    folderSpecimen.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        toggleFolder();
      }
    });
  }

  var ledgerEl = document.getElementById('hero-block-ledger');
  var tailScrub = document.getElementById('tail-scrub');
  var tailPctEl = document.getElementById('tail-scrub-pct');
  var valUnpacked = document.getElementById('val-unpacked');
  var valArchive = document.getElementById('val-archive');
  var valFree = document.getElementById('val-free');
  var sectorCells = [];

  if (ledgerEl) {
    for (var s = 0; s < 24; s++) {
      var cell = document.createElement('div');
      cell.className = 'sector-cell';
      ledgerEl.appendChild(cell);
      sectorCells.push(cell);
    }
  }

  function renderSectorLedger(pct) {
    var totalMB = 120.0;
    var unpackedMB = (totalMB * pct) / 100;
    var archiveMB = totalMB - unpackedMB;
    var unpackedCount = Math.round((pct / 100) * 12);
    var reclaimedCount = Math.round((pct / 100) * 12);

    sectorCells.forEach(function (c, idx) {
      c.classList.remove('is-unpacked', 'is-reclaimed');
      if (idx < unpackedCount) {
        c.classList.add('is-unpacked');
      } else if (idx >= 24 - reclaimedCount) {
        c.classList.add('is-reclaimed');
      }
    });

    if (tailPctEl) tailPctEl.textContent = pct + '% unpacked';
    if (valUnpacked) valUnpacked.textContent = unpackedMB.toFixed(1) + ' MB';
    if (valArchive) valArchive.textContent = archiveMB.toFixed(1) + ' MB';
    if (valFree) {
      valFree.textContent = pct === 100 ? '9.12 GB (0 leftover archive)' : '9.12 GB steady';
    }
    if (heroStatus) {
      heroStatus.textContent = pct === 100 ? 'Complete · Archive Cleared' : (pct === 0 ? 'Tail-First Ready' : 'Truncating Tail');
    }
  }

  if (tailScrub) {
    renderSectorLedger(parseInt(tailScrub.value, 10) || 35);
    tailScrub.addEventListener('input', function () {
      renderSectorLedger(parseInt(tailScrub.value, 10) || 0);
    });
  }

  /* ── 5. Stage Mode Switch + 5-Beat Cinetic Director Canvas ─────────── */
  var stageTabs = document.querySelectorAll('[data-stage-mode]');
  var videoPane = document.getElementById('stage-video-pane');
  var directorPane = document.getElementById('stage-director-pane');
  var demoVideo = document.getElementById('v15-demo-video');
  var playToggle = document.getElementById('director-play-toggle');
  var iconPlay = document.getElementById('icon-play');
  var iconPause = document.getElementById('icon-pause');
  var transportEq = document.getElementById('transport-eq');
  var transportClock = document.getElementById('transport-clock');
  var beatButtons = document.querySelectorAll('.beat-pill[data-beat]');
  var directorCanvas = document.getElementById('director-canvas');
  var beatNumEl = document.getElementById('director-beat-num');
  var beatTitleEl = document.getElementById('director-beat-title');
  var beatDescEl = document.getElementById('director-beat-desc');

  var beatsData = [
    {
      num: 'Beat 01 / 05',
      title: '9.12 GB left. Standard extractors refuse to start.',
      desc: 'Traditional unzip allocates a full second copy of extracted game files on top of the archive still sitting on your SSD.',
      archivePct: 1.0,
      unpackedPct: 0.0,
      freeGB: '9.12 GB',
      pointer: 0.92,
      crash: false
    },
    {
      num: 'Beat 02 / 05',
      title: 'End-first seek reads from the highest byte offset.',
      desc: 'ZeroExtract indexes headers first and jumps straight to trailing members so file truncation can begin immediately.',
      archivePct: 0.82,
      unpackedPct: 0.18,
      freeGB: '9.05 GB',
      pointer: 0.80,
      crash: false
    },
    {
      num: 'Beat 03 / 05',
      title: 'Every finished batch truncates the archive tail in-place.',
      desc: 'As bounded 64 MB chunks finish flushing, ftruncate / FSCTL_SET_ZERO_DATA returns blocks directly to the OS.',
      archivePct: 0.44,
      unpackedPct: 0.56,
      freeGB: '9.11 GB',
      pointer: 0.44,
      crash: false
    },
    {
      num: 'Beat 04 / 05',
      title: 'Interrupted mid-run? Crash journal resumes to the byte.',
      desc: 'State stored in .zeroextract_state tracks exact truncated boundaries so re-running picks up without corruption.',
      archivePct: 0.24,
      unpackedPct: 0.76,
      freeGB: '9.10 GB',
      pointer: 0.24,
      crash: true
    },
    {
      num: 'Beat 05 / 05',
      title: '120.00 MB unpacked. Full drive headroom preserved.',
      desc: 'When the final header entry completes, zero leftover archive wrapper remains—every byte of disk budget stays intact.',
      archivePct: 0.0,
      unpackedPct: 1.0,
      freeGB: '9.12 GB',
      pointer: 0.04,
      crash: false
    }
  ];

  var currentMode = 'video';
  var currentBeat = 0;
  var directorPlaying = !prefersReducedMotion;
  var directorTime = 0;

  function setPlayIcons(isPlaying) {
    if (iconPlay) iconPlay.hidden = isPlaying;
    if (iconPause) iconPause.hidden = !isPlaying;
    if (transportEq) transportEq.classList.toggle('is-paused', !isPlaying);
  }

  function selectBeat(idx) {
    currentBeat = Math.max(0, Math.min(4, idx));
    beatButtons.forEach(function (b) {
      b.classList.toggle('is-active', parseInt(b.dataset.beat || '0', 10) === currentBeat);
    });
    var d = beatsData[currentBeat];
    if (beatNumEl) beatNumEl.textContent = d.num;
    if (beatTitleEl) beatTitleEl.textContent = d.title;
    if (beatDescEl) beatDescEl.textContent = d.desc;
    if (currentMode === 'video' && demoVideo && demoVideo.duration && isFinite(demoVideo.duration)) {
      demoVideo.currentTime = (currentBeat / 5) * demoVideo.duration;
    }
  }

  function switchStageMode(mode) {
    currentMode = mode;
    stageTabs.forEach(function (tab) {
      var active = tab.dataset.stageMode === mode;
      tab.classList.toggle('is-active', active);
      tab.setAttribute('aria-selected', String(active));
    });
    if (videoPane && directorPane) {
      if (mode === 'video') {
        videoPane.removeAttribute('hidden');
        directorPane.setAttribute('hidden', '');
        if (demoVideo) demoVideo.play().catch(function () {});
        setPlayIcons(demoVideo ? !demoVideo.paused : true);
      } else {
        videoPane.setAttribute('hidden', '');
        directorPane.removeAttribute('hidden');
        if (demoVideo) demoVideo.pause();
        setPlayIcons(directorPlaying);
      }
    }
  }

  stageTabs.forEach(function (tab) {
    tab.addEventListener('click', function () {
      switchStageMode(tab.dataset.stageMode || 'video');
    });
  });

  beatButtons.forEach(function (btn) {
    btn.addEventListener('click', function () {
      var idx = parseInt(btn.dataset.beat || '0', 10);
      if (currentMode === 'video') {
        switchStageMode('director');
      }
      selectBeat(idx);
    });
  });

  if (playToggle) {
    playToggle.addEventListener('click', function () {
      if (currentMode === 'video' && demoVideo) {
        if (demoVideo.paused) {
          demoVideo.play().catch(function () {});
          setPlayIcons(true);
        } else {
          demoVideo.pause();
          setPlayIcons(false);
        }
      } else {
        directorPlaying = !directorPlaying;
        setPlayIcons(directorPlaying);
      }
    });
  }

  var heroWatchBtn = document.getElementById('hero-watch-film');
  if (heroWatchBtn) {
    heroWatchBtn.addEventListener('click', function () {
      var stageSection = document.getElementById('stage');
      if (stageSection) stageSection.scrollIntoView({ behavior: 'smooth' });
      switchStageMode('video');
    });
  }

  if (demoVideo) {
    demoVideo.addEventListener('timeupdate', function () {
      if (currentMode !== 'video') return;
      var cur = demoVideo.currentTime || 0;
      var dur = demoVideo.duration || 13.8;
      if (transportClock) {
        transportClock.textContent = '00:' + String(Math.floor(cur)).padStart(2, '0') + ' / 00:' + dur.toFixed(1);
      }
      var syncBeat = Math.min(4, Math.floor((cur / dur) * 5));
      if (syncBeat !== currentBeat) {
        currentBeat = syncBeat;
        beatButtons.forEach(function (b) {
          b.classList.toggle('is-active', parseInt(b.dataset.beat || '0', 10) === currentBeat);
        });
      }
    });
    demoVideo.play().catch(function () {
      setPlayIcons(false);
    });
  }

  /* Director 2D Canvas Renderer */
  var beatTimer = 0;
  function drawDirectorFrame(dt) {
    if (!directorCanvas) return;
    var ctx = directorCanvas.getContext('2d');
    if (!ctx) return;

    var W = directorCanvas.width;
    var H = directorCanvas.height;
    directorTime += dt;

    if (currentMode === 'director' && directorPlaying) {
      beatTimer += dt;
      if (beatTimer > 3.6) {
        beatTimer = 0;
        selectBeat((currentBeat + 1) % beatsData.length);
      }
      if (transportClock) {
        var totalSec = currentBeat * 2.75 + beatTimer;
        transportClock.textContent = 'BEAT 0' + (currentBeat + 1) + ' · ' + totalSec.toFixed(1) + 's';
      }
    }

    var d = beatsData[currentBeat];
    ctx.clearRect(0, 0, W, H);

    // Architectural carbon background grid
    ctx.fillStyle = '#0D0E12';
    ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = 'rgba(255,255,255,0.05)';
    ctx.lineWidth = 1;
    for (var gx = 0; gx < W; gx += 56) {
      ctx.beginPath(); ctx.moveTo(gx, 0); ctx.lineTo(gx, H); ctx.stroke();
    }
    for (var gy = 0; gy < H; gy += 56) {
      ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(W, gy); ctx.stroke();
    }

    // SSD Volume Frame
    var barX = 88;
    var barY = 128;
    var barW = W - 176;
    var barH = 124;

    ctx.fillStyle = '#171920';
    ctx.strokeStyle = '#2F333E';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.roundRect(barX, barY, barW, barH, 16);
    ctx.fill();
    ctx.stroke();

    // Unpacked files growing from left
    var unpackedW = Math.max(0, barW * 0.84 * d.unpackedPct);
    if (unpackedW > 2) {
      ctx.fillStyle = '#15803D';
      ctx.beginPath();
      ctx.roundRect(barX + 10, barY + 12, unpackedW, barH - 24, 10);
      ctx.fill();
    }

    // Archive tail shrinking from right inward
    var archiveW = Math.max(0, barW * 0.84 * d.archivePct);
    var archiveX = barX + barW - 10 - archiveW;
    if (archiveW > 2) {
      ctx.fillStyle = d.crash ? '#B45309' : '#E03E1A';
      ctx.beginPath();
      ctx.roundRect(archiveX, barY + 12, archiveW, barH - 24, 10);
      ctx.fill();
    }

    // Animated Tail Read/Truncate Head Marker (kept clear of the vertical hairline)
    var ptrX = barX + 10 + barW * 0.84 * d.pointer + Math.sin(directorTime * 3.2) * 4;
    ctx.strokeStyle = '#F6F4EF';
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(ptrX, barY - 12);
    ctx.lineTo(ptrX, barY + barH + 14);
    ctx.stroke();

    var headLabel = d.crash ? 'JOURNAL CHECKPOINT' : 'SEEK / TRUNCATE HEAD';
    ctx.font = '700 13px "JetBrains Mono", monospace';
    var pillW = ctx.measureText(headLabel).width + 20;
    var pillX = Math.min(W - barX - pillW, Math.max(barX, ptrX - pillW / 2));
    var pillY = barY - 46;
    ctx.fillStyle = d.crash ? '#B45309' : '#E03E1A';
    ctx.beginPath();
    ctx.roundRect(pillX, pillY, pillW, 26, 6);
    ctx.fill();
    ctx.fillStyle = '#FFFFFF';
    ctx.fillText(headLabel, pillX + 10, pillY + 17);

    // Top telemetry readout
    ctx.fillStyle = '#E2E4E9';
    ctx.font = '600 15px "JetBrains Mono", monospace';
    ctx.fillText('FREE: ' + d.freeGB + '  |  ARCHIVE: ' + Math.round(d.archivePct * 120) + ' MB  |  UNPACKED: ' + Math.round(d.unpackedPct * 120) + ' MB', barX, 56);

    // Small sector pulses at bottom of track
    for (var bx = 0; bx < 16; bx++) {
      var sx = barX + bx * ((barW) / 16);
      var ratio = bx / 16;
      ctx.fillStyle = ratio < d.unpackedPct ? '#22C55E' : (ratio > 1 - d.archivePct ? '#E03E1A' : '#262932');
      ctx.fillRect(sx, barY + barH + 26, (barW / 16) - 6, 10);
    }
  }

  var lastTs = performance.now();
  function animationLoop(now) {
    var dt = Math.min(0.05, (now - lastTs) / 1000);
    lastTs = now;
    drawDirectorFrame(dt);
    requestAnimationFrame(animationLoop);
  }
  requestAnimationFrame(animationLoop);

  /* ── 6. 3D Perspective Carousel (5 Tight-Drive Scenarios) ────────── */
  var carouselItems = [
    {
      num: '01',
      tag: 'HANDHELD PC',
      title: '100 GB Steam Deck Repack',
      body: 'Extract full game builds right inside your 512 GB microSD or SSD even when Windows shows single-digit gigabytes remaining.',
      stat: 'Saves ~100 GB temporary headroom'
    },
    {
      num: '02',
      tag: 'NEW IN v0.4.0',
      title: 'RAR5 & 7z Block Reclaim',
      body: 'Supports tail-end truncation or sparse file hole-punching (FSCTL_SET_ZERO_DATA / FALLOC_FL_PUNCH_HOLE) across multi-file containers.',
      stat: 'Full Windows + Linux sparse reclaim'
    },
    {
      num: '03',
      tag: 'CRASH SAFE',
      title: 'ZIP Resume Restoration',
      body: 'v0.4.0 hardens exact journal checkpoints so interrupted extractions restore cleanly from the last verified offset.',
      stat: 'Zero corrupted half-unpacked archives'
    },
    {
      num: '04',
      tag: 'HIGH SPEED',
      title: 'Bounded Batch Streaming',
      body: 'ZIP batches process inside tight 64 MB\u2013256 MB memory and disk ceilings for significantly higher sequential throughput.',
      stat: 'No unbounded temp copies'
    },
    {
      num: '05',
      tag: 'ZERO TELEMETRY',
      title: '100% Offline Local Engine',
      body: 'Open-source MIT codebase with zero analytics sockets, portable single-file .exe, and SHA-256 verification.',
      stat: '30.8 MB standalone binary'
    }
  ];

  var stageEl = document.getElementById('pcarousel-stage');
  var dotsEl = document.getElementById('pcarousel-dots');
  var counterEl = document.getElementById('carousel-index-label');
  var prevBtn = document.getElementById('pcarousel-prev');
  var nextBtn = document.getElementById('pcarousel-next');
  var pCarouselRoot = document.getElementById('pcarousel');
  var activeSlide = 0;

  if (stageEl && dotsEl) {
    var cardEls = [];
    var dotEls = [];

    carouselItems.forEach(function (item, idx) {
      var card = document.createElement('button');
      card.type = 'button';
      card.className = 'pcard';
      card.innerHTML =
        '<div class="pcard-top"><span class="pcard-num">' + item.num + '</span><span class="pcard-tag">' + item.tag + '</span></div>' +
        '<div><h3>' + item.title + '</h3><p>' + item.body + '</p></div>' +
        '<div class="pcard-stat">' + item.stat + '</div>';
      card.addEventListener('click', function () {
        activeSlide = idx;
        renderCarousel();
      });
      stageEl.appendChild(card);
      cardEls.push(card);

      var dot = document.createElement('button');
      dot.type = 'button';
      dot.className = 'pdot';
      dot.setAttribute('aria-label', 'Show scenario ' + (idx + 1) + ': ' + item.title);
      dot.addEventListener('click', function () {
        activeSlide = idx;
        renderCarousel();
      });
      dotsEl.appendChild(dot);
      dotEls.push(dot);
    });

    function renderCarousel() {
      var narrow = window.innerWidth < 640;
      var spread = narrow ? 175 : 270;
      cardEls.forEach(function (card, idx) {
        var delta = idx - activeSlide;
        // Wrap around gracefully for 5 items
        if (delta > 2) delta -= carouselItems.length;
        if (delta < -2) delta += carouselItems.length;

        var absD = Math.abs(delta);
        var scale = delta === 0 ? 1 : (absD === 1 ? 0.86 : 0.72);
        var rotY = delta * -28;
        var tx = delta * spread;
        var opacity = absD > 2 ? 0 : (delta === 0 ? 1 : (absD === 1 ? 0.84 : 0.45));

        card.style.transform = 'translateX(' + tx + 'px) rotateY(' + rotY + 'deg) scale(' + scale + ')';
        card.style.zIndex = String(10 - absD);
        card.style.opacity = String(opacity);
        card.classList.toggle('is-center', delta === 0);
        card.setAttribute('aria-current', delta === 0 ? 'true' : 'false');
      });
      dotEls.forEach(function (d, idx) {
        d.classList.toggle('is-active', idx === activeSlide);
      });
      if (counterEl) counterEl.textContent = '0' + (activeSlide + 1);
    }

    renderCarousel();
    window.addEventListener('resize', renderCarousel);

    if (prevBtn) {
      prevBtn.addEventListener('click', function () {
        activeSlide = (activeSlide - 1 + carouselItems.length) % carouselItems.length;
        renderCarousel();
      });
    }
    if (nextBtn) {
      nextBtn.addEventListener('click', function () {
        activeSlide = (activeSlide + 1) % carouselItems.length;
        renderCarousel();
      });
    }
    if (pCarouselRoot) {
      pCarouselRoot.addEventListener('keydown', function (e) {
        if (e.key === 'ArrowLeft') {
          e.preventDefault();
          activeSlide = (activeSlide - 1 + carouselItems.length) % carouselItems.length;
          renderCarousel();
        } else if (e.key === 'ArrowRight') {
          e.preventDefault();
          activeSlide = (activeSlide + 1) % carouselItems.length;
          renderCarousel();
        }
      });
    }
  }

  /* ── 7. Format Hover-Reveal Index ────────────────────────────────── */
  var formatDetails = {
    zip: {
      ext: 'ZIP · END-FIRST',
      fs: 'NTFS · APFS · ext4 · exFAT',
      desc: 'Reads the central directory, orders member entries from the highest byte offset downward, extracts bounded 64 MB batches, and shortens the archive file tail with zero temp folders.',
      meta: ['Zero third-party binaries required', 'Atomic resume journal saved in .zeroextract_state']
    },
    rar: {
      ext: 'RAR & RAR5 · TAIL / SPARSE',
      fs: 'Win32 FSCTL · Linux fallocate',
      desc: 'Supports both tail truncation and OS sparse hole-punching in v0.4.0 via UnRAR so completed archive payload blocks return to free storage mid-run.',
      meta: ['New in v0.4.0 release', 'Rollback-protected boundary checks']
    },
    '7z': {
      ext: '7z & LZMA2 · BLOCK RECLAIM',
      fs: 'Multi-file Container Support',
      desc: 'Groups entries into safe bounded extraction waves via 7-Zip and trims completed container regions progressively instead of waiting for full unpack.',
      meta: ['New in v0.4.0 release', 'Path traversal & symlink guardrails enforced']
    },
    tar: {
      ext: 'TAR & .TAR.GZ · STREAM-ORDER',
      fs: 'macOS · Linux · Windows',
      desc: 'Inspects tar members sequentially with safety preflight validation, cleans source container chunks cleanly, and honors case-safe directory paths.',
      meta: ['Native Python tarfile safety filter', 'Supports --dry-run inspection']
    }
  };

  var formatRows = document.querySelectorAll('.reveal-row[data-format]');
  var specExt = document.getElementById('format-spec-ext');
  var specFs = document.getElementById('format-spec-fs');
  var specDesc = document.getElementById('format-spec-desc');
  var specMeta = document.getElementById('format-spec-meta');

  function activateFormat(key) {
    var d = formatDetails[key];
    if (!d) return;
    formatRows.forEach(function (r) {
      r.classList.toggle('is-active', r.dataset.format === key);
    });
    if (specExt) specExt.textContent = d.ext;
    if (specFs) specFs.textContent = d.fs;
    if (specDesc) specDesc.textContent = d.desc;
    if (specMeta) {
      specMeta.innerHTML = '<span>' + d.meta[0] + '</span><span>' + d.meta[1] + '</span>';
    }
  }

  formatRows.forEach(function (row) {
    var key = row.dataset.format || 'zip';
    row.addEventListener('mouseenter', function () { activateFormat(key); });
    row.addEventListener('click', function () { activateFormat(key); });
  });

  /* ── 8. Interactive 3D Isometric Mechanical Keyboard ─────────────── */
  var kbTop = document.getElementById('tk-kb-top');
  var typedOut = document.getElementById('tk-typed-output');
  var kbPresets = document.querySelectorAll('.kb-preset[data-cmd]');
  var copyKbBtn = document.getElementById('copy-kb-cmd');
  var tkStage = document.getElementById('tk-stage');
  var activeCmd = 'zeroextract Starfall_HD.zip --in-place';
  var keyDomMap = {};

  var kbLayout = [
    [{ l: 'ESC', cls: 'mod' }, { l: '1' }, { l: '2' }, { l: '3' }, { l: '4' }, { l: '5' }, { l: '6' }, { l: '7' }, { l: '8' }, { l: '9' }, { l: '0' }, { l: '-' }, { l: '.' }, { l: 'DEL', cls: 'w-2 mod' }],
    [{ l: 'TAB', cls: 'w-2 mod' }, { l: 'Q' }, { l: 'W' }, { l: 'E' }, { l: 'R' }, { l: 'T' }, { l: 'Y' }, { l: 'U' }, { l: 'I' }, { l: 'O' }, { l: 'P' }, { l: '_' }, { l: '/' }],
    [{ l: 'CAPS', cls: 'w-2 mod' }, { l: 'A' }, { l: 'S' }, { l: 'D' }, { l: 'F' }, { l: 'G' }, { l: 'H' }, { l: 'J' }, { l: 'K' }, { l: 'L' }, { l: ':' }, { l: 'RUN', cls: 'w-2 enter' }],
    [{ l: 'SHIFT', cls: 'w-3 mod' }, { l: 'Z' }, { l: 'X' }, { l: 'C' }, { l: 'V' }, { l: 'B' }, { l: 'N' }, { l: 'M' }, { l: ',' }, { l: '?' }, { l: 'CTRL', cls: 'w-2 mod' }],
    [{ l: 'FN', cls: 'mod' }, { l: 'ALT', cls: 'mod' }, { l: 'SPACE', cls: 'w-6' }, { l: 'CMD', cls: 'mod' }, { l: 'OPT', cls: 'mod' }]
  ];

  if (kbTop) {
    kbLayout.forEach(function (row) {
      var rowEl = document.createElement('div');
      rowEl.className = 'tk-row';
      row.forEach(function (k) {
        var keyEl = document.createElement('div');
        keyEl.className = 'tk-key' + (k.cls ? ' ' + k.cls : '');
        keyEl.innerHTML = '<div class="tk-cap">' + k.l + '</div>';
        rowEl.appendChild(keyEl);
        keyDomMap[k.l.toUpperCase()] = keyEl;
      });
      kbTop.appendChild(rowEl);
    });
  }

  function pressKeyVisual(ch) {
    var k = ch === ' ' ? 'SPACE' : (ch === '\n' ? 'RUN' : ch.toUpperCase());
    var el = keyDomMap[k] || null;
    if (el) {
      el.classList.add('is-down');
      setTimeout(function () { el.classList.remove('is-down'); }, 110);
    }
  }

  var typePos = 0;
  var typeTimer = null;
  function runAutoType(cmd) {
    clearTimeout(typeTimer);
    activeCmd = cmd;
    typePos = 0;
    if (typedOut) typedOut.textContent = '';

    if (prefersReducedMotion) {
      if (typedOut) typedOut.textContent = cmd;
      return;
    }

    function step() {
      if (!typedOut) return;
      if (typePos < activeCmd.length) {
        var c = activeCmd[typePos];
        typedOut.textContent += c;
        pressKeyVisual(c);
        typePos++;
        typeTimer = setTimeout(step, 48 + Math.random() * 52);
      } else {
        pressKeyVisual('\n');
        typeTimer = setTimeout(function () {
          typePos = 0;
          typedOut.textContent = '';
          typeTimer = setTimeout(step, 600);
        }, 2800);
      }
    }
    typeTimer = setTimeout(step, 450);
  }

  runAutoType(activeCmd);

  kbPresets.forEach(function (btn) {
    btn.addEventListener('click', function () {
      kbPresets.forEach(function (b) { b.classList.toggle('is-active', b === btn); });
      runAutoType(btn.dataset.cmd || activeCmd);
    });
  });

  if (copyKbBtn) {
    copyKbBtn.addEventListener('click', function () {
      copyText(activeCmd, 'CLI command');
    });
  }

  if (tkStage) {
    tkStage.addEventListener('keydown', function (e) {
      if (e.key && e.key.length === 1) {
        pressKeyVisual(e.key);
      } else if (e.key === 'Enter') {
        pressKeyVisual('\n');
      }
    });
  }

  /* ── 9. Tight-Drive Disk Budget Simulator ────────────────────────── */
  var simArchInput = document.getElementById('sim-archive-gb');
  var simFreeInput = document.getElementById('sim-free-gb');
  var simRatioInput = document.getElementById('sim-ratio');
  var simArchVal = document.getElementById('sim-archive-val');
  var simFreeVal = document.getElementById('sim-free-val');
  var simRatioVal = document.getElementById('sim-ratio-val');
  var simStdStatus = document.getElementById('sim-std-status');
  var simStdBar = document.getElementById('sim-std-bar');
  var simStdNote = document.getElementById('sim-std-note');
  var simZeroStatus = document.getElementById('sim-zero-status');
  var simZeroBar = document.getElementById('sim-zero-bar');
  var simZeroNote = document.getElementById('sim-zero-note');

  function updateSimulator() {
    var archGB = parseFloat(simArchInput ? simArchInput.value : '95');
    var freeGB = parseFloat(simFreeInput ? simFreeInput.value : '12');
    var ratio = (parseFloat(simRatioInput ? simRatioInput.value : '125') || 125) / 100;
    var unpackedGB = archGB * ratio;

    if (simArchVal) simArchVal.textContent = archGB.toFixed(0) + ' GB';
    if (simFreeVal) simFreeVal.textContent = freeGB.toFixed(0) + ' GB';
    if (simRatioVal) simRatioVal.textContent = ratio.toFixed(2) + '\u00d7 (' + unpackedGB.toFixed(0) + ' GB unpacked)';

    var stdDelta = freeGB - unpackedGB;
    if (simStdStatus) {
      simStdStatus.textContent = stdDelta >= 0
        ? 'PASSES (+' + stdDelta.toFixed(1) + ' GB spare)'
        : 'OUT OF DISK (' + stdDelta.toFixed(1) + ' GB short)';
    }
    if (simStdBar) {
      simStdBar.style.width = Math.min(100, Math.max(12, (unpackedGB / Math.max(1, freeGB)) * 65)) + '%';
    }
    if (simStdNote) {
      simStdNote.textContent = stdDelta >= 0
        ? 'Fits only because you have ' + freeGB.toFixed(0) + ' GB free above the ' + archGB.toFixed(0) + ' GB archive.'
        : 'Needs all ' + unpackedGB.toFixed(0) + ' GB free while holding the entire ' + archGB.toFixed(0) + ' GB archive untouched.';
    }

    // ZeroExtract batch overhead (~0.25 GB for bounded reclaim + expansion delta between unpacked - archive + buffer)
    var netGrowth = Math.max(0.25, unpackedGB - archGB + 0.25);
    var zeroRemaining = freeGB - netGrowth;
    if (simZeroStatus) {
      simZeroStatus.textContent = zeroRemaining >= 0
        ? 'PASSES (+' + zeroRemaining.toFixed(1) + ' GB buffer)'
        : 'NEEDS ' + Math.abs(zeroRemaining).toFixed(1) + ' GB MORE (Expansion Ratio)';
    }
    if (simZeroBar) {
      simZeroBar.style.width = Math.min(100, Math.max(14, (netGrowth / Math.max(1, freeGB + archGB * 0.25)) * 100)) + '%';
    }
    if (simZeroNote) {
      simZeroNote.textContent = zeroRemaining >= 0
        ? 'Reclaims archive chunks as extracted batches flush—peaks near ' + netGrowth.toFixed(1) + ' GB temporary net growth.'
        : 'Archive expands by +' + (unpackedGB - archGB).toFixed(0) + ' GB once uncompressed; clean ' + Math.ceil(Math.abs(zeroRemaining)) + ' GB first.';
    }
  }

  [simArchInput, simFreeInput, simRatioInput].forEach(function (el) {
    if (el) el.addEventListener('input', updateSimulator);
  });
  updateSimulator();

  /* ── 10. Verse Cards Interactive Safety Deck ─────────────────────── */
  var safetyCardsData = [
    {
      num: 'RULE 01 / 05',
      title: 'Rollback Before Delete',
      body: 'ZeroExtract flushes and validates extracted member bytes before shortening the source archive offset.',
      status: 'VERIFIED ATOMIC WRITE'
    },
    {
      num: 'RULE 02 / 05',
      title: 'Path Traversal Block',
      body: 'Malicious ../ or rooted member paths inside archives are normalized and rejected before creation.',
      status: 'SANDBOXED TARGET PATHS'
    },
    {
      num: 'RULE 03 / 05',
      title: 'Symlink Escape Guard',
      body: 'Links targeting directories outside the extraction folder are blocked so writes never escape.',
      status: 'ENFORCED PER ENTRY'
    },
    {
      num: 'RULE 04 / 05',
      title: 'Crash Resume State',
      body: 'Every processed chunk updates .zeroextract_state atomically so interrupted runs recover safely.',
      status: 'HARDENED IN v0.4.0'
    },
    {
      num: 'RULE 05 / 05',
      title: 'Preflight Dry-Run',
      body: 'Preview exact batch schedule, disk buffer requirements, and archive integrity without editing disk.',
      status: '--dry-run READY'
    }
  ];

  var verseStackEl = document.getElementById('verse-cards-stack');
  var verseToggleBtn = document.getElementById('verse-toggle-btn');
  var verseResetBtn = document.getElementById('verse-reset-btn');
  var verseHintEl = document.getElementById('verse-deck-hint');
  var verseTriggerLabel = document.getElementById('verse-trigger-label');
  var verseFanned = false;
  var verseDealt = 0;

  if (verseStackEl) {
    var verseEls = [];
    safetyCardsData.forEach(function (cardData, idx) {
      var card = document.createElement('button');
      card.type = 'button';
      card.className = 'verse-card';
      card.innerHTML =
        '<span class="verse-card-num">' + cardData.num + '</span>' +
        '<div><h4>' + cardData.title + '</h4><p>' + cardData.body + '</p></div>' +
        '<span class="verse-card-status">' + cardData.status + '</span>';
      card.addEventListener('click', function () {
        if (idx === verseDealt) {
          verseDealt = (verseDealt + 1) % safetyCardsData.length;
          renderVerseDeck();
        }
      });
      verseStackEl.appendChild(card);
      verseEls.push(card);
    });

    function renderVerseDeck() {
      var narrowDeck = window.innerWidth < 640;
      verseEls.forEach(function (el, idx) {
        var offset = (idx - verseDealt + safetyCardsData.length) % safetyCardsData.length;
        if (verseFanned) {
          var fanX = (offset - 2) * (narrowDeck ? 11 : 32);
          var fanY = Math.abs(offset - 2) * (narrowDeck ? 6 : 8) + (narrowDeck ? (offset - 2) * 4 : 0);
          var fanRot = (offset - 2) * (narrowDeck ? 2.5 : 6.5);
          el.style.transform = 'translate(' + fanX + 'px, ' + fanY + 'px) rotate(' + fanRot + 'deg)';
        } else {
          var sX = narrowDeck ? 3.5 : 7;
          var sY = narrowDeck ? 3.5 : 5;
          var sR = narrowDeck ? 1.1 : 2.2;
          el.style.transform = 'translate(' + (offset * sX) + 'px, ' + (offset * sY) + 'px) rotate(' + (offset * sR) + 'deg)';
        }
        el.style.zIndex = String(20 - offset);
        el.style.opacity = offset > 3 && !verseFanned ? '0.6' : '1';
        el.style.pointerEvents = offset === 0 ? 'auto' : 'none';
      });
      if (verseHintEl) {
        verseHintEl.textContent = 'Viewing rule ' + (verseDealt + 1) + ' of 5 — click top card for next';
      }
    }

    renderVerseDeck();
    window.addEventListener('resize', renderVerseDeck);

    if (verseToggleBtn) {
      verseToggleBtn.addEventListener('click', function () {
        verseFanned = !verseFanned;
        verseToggleBtn.setAttribute('aria-expanded', String(verseFanned));
        if (verseTriggerLabel) {
          verseTriggerLabel.textContent = verseFanned ? 'Stack Deck' : 'Fan Safety Deck (5)';
        }
        renderVerseDeck();
      });
    }
    if (verseResetBtn) {
      verseResetBtn.addEventListener('click', function () {
        verseDealt = 0;
        verseFanned = false;
        if (verseTriggerLabel) verseTriggerLabel.textContent = 'Fan Safety Deck (5)';
        renderVerseDeck();
      });
    }
  }

  /* ── 11. OS Tabs, Copy Checksum, FAQ Accordion ───────────────────── */
  var osTabs = document.querySelectorAll('.os-tab[data-os]');
  var osPanels = document.querySelectorAll('.os-panel[data-os-panel]');
  osTabs.forEach(function (tab) {
    tab.addEventListener('click', function () {
      var os = tab.dataset.os;
      osTabs.forEach(function (t) {
        var on = t === tab;
        t.classList.toggle('is-active', on);
        t.setAttribute('aria-selected', String(on));
      });
      osPanels.forEach(function (panel) {
        if (panel.dataset.osPanel === os) panel.removeAttribute('hidden');
        else panel.setAttribute('hidden', '');
      });
    });
  });

  var copyShaBtn = document.getElementById('v15-copy-sha');
  var shaCodeEl = document.getElementById('v15-sha256');
  if (copyShaBtn && shaCodeEl) {
    copyShaBtn.addEventListener('click', function () {
      copyText(shaCodeEl.textContent || '', 'SHA-256 digest');
    });
  }

  var copyLinuxBtn = document.getElementById('v15-copy-linux');
  var linuxCmdEl = document.getElementById('v15-linux-cmd');
  if (copyLinuxBtn && linuxCmdEl) {
    copyLinuxBtn.addEventListener('click', function () {
      copyText(linuxCmdEl.textContent || '', 'Linux pipx command');
    });
  }

  var faqTriggers = document.querySelectorAll('.v15-faq-trigger');
  faqTriggers.forEach(function (btn) {
    btn.addEventListener('click', function () {
      var item = btn.closest('.v15-faq-item');
      if (!item) return;
      var willOpen = !item.classList.contains('is-open');
      item.classList.toggle('is-open', willOpen);
      btn.setAttribute('aria-expanded', String(willOpen));
    });
  });

  /* ── 12. Cursor-Lit ASCII Horizon Footer (AnimatedFooter) ───────── */
  var asciiPre = document.getElementById('ascii-canvas');
  var asciiWrap = document.getElementById('ascii-horizon');
  if (asciiPre) {
    var asciiBanner = [
      '███████╗███████╗██████╗  ██████╗ ███████╗██╗  ██╗████████╗██████╗  █████╗  ██████╗████████╗',
      '╚══███╔╝██╔════╝██╔══██╗██╔═══██╗██╔════╝╚██╗██╔╝╚══██╔══╝██╔══██╗██╔══██╗██╔════╝╚══██╔══╝',
      '  ███╔╝ █████╗  ██████╔╝██║   ██║█████╗   ╚███╔╝    ██║   ██████╔╝███████║██║        ██║   ',
      ' ███╔╝  ██╔══╝  ██╔══██╗██║   ██║██╔══╝   ██╔██╗    ██║   ██╔══██╗██╔══██║██║        ██║   ',
      '███████╗███████╗██║  ██║╚██████╔╝███████╗██╔╝ ██╗   ██║   ██║  ██║██║  ██║╚██████╗   ██║   ',
      '╚══════╝╚══════╝╚═╝  ╚═╝ ╚═════╝ ╚══════╝╚═╝  ╚═╝   ╚═╝   ╚═╝  ╚═╝╚═╝  ╚═╝ ╚═════╝   ╚═╝   '
    ];

    function renderAsciiHorizon(hoverRatio) {
      var cols = asciiBanner[0].length;
      var html = '';
      asciiBanner.forEach(function (line) {
        for (var c = 0; c < cols; c++) {
          var ch = line[c];
          if (hoverRatio !== null && Math.abs(c / cols - hoverRatio) < 0.08 && ch !== ' ') {
            html += '<span class="ascii-lit">' + ch + '</span>';
          } else {
            html += ch;
          }
        }
        html += '\n';
      });
      asciiPre.innerHTML = html;
    }

    renderAsciiHorizon(null);
    if (asciiWrap) {
      asciiWrap.addEventListener('pointermove', function (e) {
        var rect = asciiPre.getBoundingClientRect();
        var ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / Math.max(1, rect.width)));
        renderAsciiHorizon(ratio);
      });
      asciiWrap.addEventListener('pointerleave', function () {
        renderAsciiHorizon(null);
      });
    }
  }

  /* ── 13. Ctrl+K Quick Command Palette (SearchModal) ──────────────── */
  var cmdOverlay = document.getElementById('cmd-palette-overlay');
  var cmdOpenBtn = document.getElementById('open-command-palette');
  var cmdCloseBtn = document.getElementById('cmd-close-btn');
  var cmdInput = document.getElementById('cmd-search-input');
  var cmdResults = document.getElementById('cmd-results');
  var cmdTags = document.querySelectorAll('.cmd-tag[data-filter]');
  var cmdFilter = 'all';

  var cmdData = [
    { title: 'ZIP End-First Tail Truncation', meta: 'Bounded batches + native Python engine', type: 'format', action: function () { activateFormat('zip'); location.hash = '#formats'; } },
    { title: 'RAR & RAR5 Block Reclaim', meta: 'New in v0.4.0 via UnRAR + sparse hole punch', type: 'format', action: function () { activateFormat('rar'); location.hash = '#formats'; } },
    { title: '7z & LZMA2 Reclaim', meta: 'New in v0.4.0 multi-file archive block reclaim', type: 'format', action: function () { activateFormat('7z'); location.hash = '#formats'; } },
    { title: 'Download zeroextract.exe (30.8 MB)', meta: 'Windows portable build · SHA-256 verified', type: 'action', action: function () { location.hash = '#download'; } },
    { title: 'Copy SHA-256 Digest', meta: '6f384d5ce128d7fda24224c496598b4a7f8832f551d0e6def9a81c9fa1ee224b', type: 'action', action: function () { copyText('6f384d5ce128d7fda24224c496598b4a7f8832f551d0e6def9a81c9fa1ee224b', 'SHA-256 digest'); } },
    { title: 'Watch 5-Beat Director Canvas', meta: 'Interactive step-by-step disk reclaim timeline', type: 'section', action: function () { switchStageMode('director'); location.hash = '#stage'; } },
    { title: 'Open Tight-Drive Space Simulator', meta: 'Calculate archive vs free drive headroom live', type: 'section', action: function () { location.hash = '#budget'; } },
    { title: 'Inspect 5 Safety Rules', meta: 'Rollback, traversal guard, crash journal & dry-run', type: 'section', action: function () { location.hash = '#budget'; } }
  ];

  function renderCmdResults(q) {
    if (!cmdResults) return;
    var query = (q || '').trim().toLowerCase();
    var filtered = cmdData.filter(function (item) {
      var matchType = cmdFilter === 'all' || item.type === cmdFilter;
      var matchQuery = !query || item.title.toLowerCase().indexOf(query) !== -1 || item.meta.toLowerCase().indexOf(query) !== -1;
      return matchType && matchQuery;
    });
    cmdResults.innerHTML = '';
    if (!filtered.length) {
      cmdResults.innerHTML = '<div style="padding:18px;text-align:center;color:#4A4D57;font-size:0.86rem;">No matching commands found.</div>';
      return;
    }
    filtered.forEach(function (item) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'cmd-item';
      btn.innerHTML = '<div><strong>' + item.title + '</strong><small>' + item.meta + '</small></div><span class="cmd-item-type">' + item.type + '</span>';
      btn.addEventListener('click', function () {
        closeCmdModal();
        item.action();
      });
      cmdResults.appendChild(btn);
    });
  }

  function openCmdModal() {
    if (!cmdOverlay) return;
    cmdOverlay.removeAttribute('hidden');
    if (cmdInput) {
      cmdInput.value = '';
      setTimeout(function () { cmdInput.focus(); }, 20);
    }
    renderCmdResults('');
  }

  function closeCmdModal() {
    if (!cmdOverlay) return;
    cmdOverlay.setAttribute('hidden', '');
  }

  if (cmdOpenBtn) cmdOpenBtn.addEventListener('click', openCmdModal);
  if (cmdCloseBtn) cmdCloseBtn.addEventListener('click', closeCmdModal);
  if (cmdOverlay) {
    cmdOverlay.addEventListener('click', function (e) {
      if (e.target === cmdOverlay) closeCmdModal();
    });
  }
  if (cmdInput) {
    cmdInput.addEventListener('input', function () {
      renderCmdResults(cmdInput.value);
    });
  }
  cmdTags.forEach(function (tag) {
    tag.addEventListener('click', function () {
      cmdFilter = tag.dataset.filter || 'all';
      cmdTags.forEach(function (t) { t.classList.toggle('is-active', t === tag); });
      renderCmdResults(cmdInput ? cmdInput.value : '');
    });
  });

  document.addEventListener('keydown', function (e) {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      if (cmdOverlay && !cmdOverlay.hasAttribute('hidden')) closeCmdModal();
      else openCmdModal();
    } else if (e.key === 'Escape' && cmdOverlay && !cmdOverlay.hasAttribute('hidden')) {
      closeCmdModal();
    }
  });
})();

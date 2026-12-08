(() => {
  'use strict';

  const SHA256_HASH = '6c88e056ab18ca520b16a0501b347b5d75b0a397576bb7560e5536458de5ad50';

  const STAGE_DATA = [
    {
      tag: '01 INTAKE',
      seek: 0.2,
      code: 'CALLOUT // 01-INTAKE',
      syscalls: '_acquire_archive_lock · NamedPipe IPC',
      text: 'Drop archive onto the PySide6 window or launch from Windows Explorer. Target format and volume boundaries are mapped with zero disk writes.'
    },
    {
      tag: '02 PREFLIGHT',
      seek: 2.2,
      code: 'CALLOUT // 02-PREFLIGHT',
      syscalls: 'run_preflight() · PreflightShield.inspect()',
      text: 'Validates headers, CRCs, passwords, Zip Slip traversal (PathTraversalError), and per-filesystem st_dev budgets against --min-headroom 10 MiB.'
    },
    {
      tag: '03 TRUNCATE / PUNCH',
      seek: 5.2,
      code: 'CALLOUT // 03-RECLAIM',
      syscalls: 'os.fsync · durable_replace · SetEndOfFile / FSCTL_SET_ZERO_DATA',
      text: 'Stages members into .unpack_part, flushes and verifies CRC32/SHA-256, promotes output, then truncates ZIP tails or punches 64 KiB sparse holes.'
    },
    {
      tag: '04 COMPLETE',
      seek: 11.5,
      code: 'CALLOUT // 04-COMPLETE',
      syscalls: 'Journal Cleanup · Exit Code 0',
      text: 'All 120 MB unpacked and verified with the source footprint reclaimed in-place. Resume journals and .cursor checkpoints are cleared cleanly.'
    }
  ];

  const PIPELINE_NODES = {
    intake: {
      kicker: 'NODE 01 // INTAKE & SINGLE-INSTANCE IPC',
      title: 'Explorer IPC & Archive Lock',
      summary: 'Coalesces multi-file Explorer selections into one GUI session and prevents concurrent extraction races on the same archive.',
      module: 'zeroextract/cli/explorer.py · _acquire_archive_lock',
      syscalls: 'CreateNamedPipeW · FILE_FLAG_FIRST_PIPE_INSTANCE · PIPE_REJECT_REMOTE_CLIENTS',
      guards: [
        'Restricts named-pipe DACL to the current user SID and verifies peer PID, session ID, and image path.',
        'Enforces mutual HMAC challenge-response before accepting Explorer path payloads.',
        'Acquires exclusive archive lock so two processes cannot mutate the same tail simultaneously.'
      ]
    },
    preflight: {
      kicker: 'NODE 02 // UNIFIED PREFLIGHT GUARD',
      title: 'run_preflight() / PreflightShield.inspect()',
      summary: 'Executes a strict 0-byte read-only validation and per-filesystem disk budget simulation shared by CLI, GUI, and --dry-run.',
      module: 'zeroextract/app/preflight.py · PreflightReport',
      syscalls: 'os.statvfs / GetDiskFreeSpaceExW · st_dev grouping',
      guards: [
        'Rejects Zip Slip path traversal (PathTraversalError) and case/Unicode output collisions upfront.',
        'Simulates peak temporary allocation across every filesystem against --min-headroom (10 MiB default).',
        'Identifies exact first_over_budget step and exits with code 1 before any source bytes are modified.'
      ]
    },
    router: {
      kicker: 'NODE 03 // FORMAT STRATEGY DISPATCH',
      title: 'Reclaimable vs Source-Retained Router',
      summary: 'Selects the safest engine based on archive structure, compression method, and volume layout.',
      module: 'zeroextract/formats/{zip_reverse,rar_store,multi_volume,external}.py',
      syscalls: 'Central Directory / RAR4 -m0 / LFH inspection',
      guards: [
        'Single ZIP/ZIP64 routes to reverse tail-to-head truncation.',
        'Uncompressed split RAR4 (-m0 Store) routes to 64 KiB sparse hole punching + slice unlinking.',
        'Compressed RAR4/RAR5 and .7z delegate to UnRAR / 7-Zip with full source retention and upfront budget guard.'
      ]
    },
    staging: {
      kicker: 'NODE 04 // ATOMIC STAGING & PROMOTION',
      title: '.unpack_part Staging & durable_replace',
      summary: 'Never writes directly over destination paths or reclaims source data before extracted bytes are durable on disk.',
      module: 'zeroextract/fs/ · durable_replace',
      syscalls: 'os.fsync · MoveFileExW (Win32) / os.replace (POSIX)',
      guards: [
        'Streams payload in --chunk-size (1 MiB default) buffers into temporary .unpack_part files.',
        'Verifies CRC32 per member (or 16 MiB SHA-256 readback batches on RAR4 Store) prior to promotion.',
        'Promotes atomically via durable_replace only after os.fsync succeeds.'
      ]
    },
    reclaim: {
      kicker: 'NODE 05 // KERNEL RECLAMATION ENGINE',
      title: 'Tail Truncation & 64 KiB Sparse Punching',
      summary: 'Releases physical SSD/HDD blocks back to the filesystem as soon as dependent archive slices finish verifying.',
      module: 'zeroextract/formats/zip_reverse.py · rar_store.py · multi_volume.py',
      syscalls: 'SetEndOfFile / ftruncate · FSCTL_SET_ZERO_DATA / fallocate(FALLOC_FL_PUNCH_HOLE)',
      guards: [
        'ZIP/ZIP64 strictly extracts highest physical offset to lowest so tail truncation never invalidates pending offsets.',
        'Multipart ZIP (.z01/.zip.001) falls back to source retention automatically on unsafe or data-descriptor (bit 3) layouts.',
        'RAR4 Store punches 64 KiB-aligned sparse holes inside active parts and unlinks finished volumes.'
      ]
    },
    journal: {
      kicker: 'NODE 06 // AUTHENTICATED CHECKPOINTS & RECOVERY',
      title: 'HMAC Journals, .cursor & --recover',
      summary: 'Persists crash-safe resume state next to the archive and provides verified recovery for EOCD-less ZIPs.',
      module: 'zeroextract/formats/rar_store.py · multi_volume.py · zip_reverse.py',
      syscalls: 'HMAC-SHA256 authenticated JSON · dual-slot .cursor',
      guards: [
        'Resumes cleanly after power loss or Ctrl+C (exit code 130) if extracted output, remaining parts, and journal stay together.',
        'Refuses to continue if previously extracted files were deleted after earlier archive parts were already reclaimed.',
        '--recover scans unambiguous Local File Headers and validates CRCs in memory; rejects encrypted or bit-3 entries.'
      ]
    },
    verify: {
      kicker: 'NODE 07 // COMPLETION & EXIT CONTRACT',
      title: 'Verified Output & Deterministic Exit Codes',
      summary: 'Cleans temporary journals once the final member promotes and returns standardized status codes for scripts and GUIs.',
      module: 'zeroextract/cli/main.py',
      syscalls: 'sys.exit(0 | 1 | 2 | 130)',
      guards: [
        'Exit 0: Extraction or --dry-run preflight completed and passed all integrity checks.',
        'Exit 1: Runtime, I/O, password, corruption, or preflight budget exceedance error.',
        'Exit 2: Invalid CLI arguments. Exit 130: Interrupted via SIGINT (Ctrl+C).'
      ]
    }
  };

  const EXPLORER_ACTIONS = {
    open: {
      action: 'ACTIONS["open"] · Inspect in GUI',
      cli: 'zeroextract --gui "CyberRPG_Build_032.zip"',
      desc: 'Forwards selection over current-user SID-restricted Windows named pipe (FILE_FLAG_FIRST_PIPE_INSTANCE, PIPE_REJECT_REMOTE_CLIENTS, mutual HMAC) and opens the archive tree in the running GUI without mutating disk.'
    },
    dialog: {
      action: 'ACTIONS["dialog"] · Choose Destination',
      cli: 'zeroextract --gui --extract-dialog "CyberRPG_Build_032.zip"',
      desc: 'Opens the PySide6 window directly to the target folder picker, runs run_preflight() on the selected destination drive st_dev, and displays exact peak headroom before extracting.'
    },
    folder: {
      action: 'ACTIONS["folder"] · Subfolder In-Place',
      cli: 'zeroextract "CyberRPG_Build_032.zip" -o "./CyberRPG_Build_032"',
      desc: 'Creates ./CyberRPG_Build_032/ beside the archive, validates headers & 10 MiB headroom via run_preflight(), then unpacks tail-to-head while shrinking the archive live.'
    },
    here: {
      action: 'ACTIONS["here"] · Extract Here In-Place',
      cli: 'zeroextract "CyberRPG_Build_032.zip" --extract-here',
      desc: 'Extracts directly into the archive parent directory without creating an extra wrapper folder, enforcing Zip Slip and output collision checks before writing a single byte.'
    },
    test: {
      action: 'ACTIONS["test"] · 0-Byte Dry-Run Check',
      cli: 'zeroextract "CyberRPG_Build_032.zip" --dry-run',
      desc: 'Runs unified PreflightShield.inspect() across all entries, verifies CRCs/headers and per-filesystem budgets, and prints strategy + peak allocation with zero disk mutations.'
    }
  };

  const FORMAT_CALC_SPECS = {
    zip: {
      reclaims: true,
      modeTitle: 'ZIP / ZIP64 Reverse Tail-Truncation',
      note: '<strong>ZIP / ZIP64 Reverse Tail-Truncation:</strong> Extracts members tail-to-head to <code>.unpack_part</code>, verifies CRC32 + <code>os.fsync</code>, promotes via <code>durable_replace</code>, and truncates tail via <code>SetEndOfFile</code> / <code>ftruncate</code>.'
    },
    'rar-store': {
      reclaims: true,
      modeTitle: 'Split RAR4 (-m0) 64 KiB Sparse Punching',
      note: '<strong>Split RAR4 (-m0 Store):</strong> Verifies layouts upfront, flushes 16 MiB SHA-256 readback batches, punches 64 KiB sparse holes via <code>FSCTL_SET_ZERO_DATA</code> / <code>fallocate</code>, and unlinks finished volume slices.'
    },
    z01: {
      reclaims: true,
      modeTitle: 'Multipart ZIP (.z01 / .zip.001) Slice Unlink',
      note: '<strong>Multipart ZIP (.z01 / .zip.001):</strong> Maps Central Directory spans across slices with HMAC-signed <code>.zip-multi-journal.json</code>, unlinking completed volumes progressively (retains source if unsafe <code>bit 3</code> layout detected).'
    },
    '7z': {
      reclaims: false,
      modeTitle: 'External 7-Zip / UnRAR (Source Retained)',
      note: '<strong>Honest .7z &amp; Compressed RAR5 Behavior:</strong> Solid compressed streams cannot drop finished blocks mid-stream safely. ZeroExtract keeps the source archive intact and enforces <code>run_preflight()</code> upfront so you never crash mid-unpack.'
    }
  };

  /* ------------------------------------------------------------------------
     1. 3D Isometric SSD NAND Cutaway Block (Three.js r128 + Safe SVG Fallback)
     ------------------------------------------------------------------------ */
  function initNandCutaway() {
    const canvas = document.getElementById('nand-canvas');
    const viewport = document.getElementById('nand-viewport');
    const fallbackEl = document.getElementById('nand-fallback');
    const scrubber = document.getElementById('nand-scrubber');
    const pctReadout = document.getElementById('nand-pct-readout');
    const stageBadge = document.getElementById('nand-stage-badge');
    const hudSource = document.getElementById('hud-source-gb');
    const hudExtracted = document.getElementById('hud-extracted-gb');
    const hudFree = document.getElementById('hud-free-gb');
    const playBtn = document.getElementById('nand-play-btn');
    const stepBtn = document.getElementById('nand-step-btn');
    const resetBtn = document.getElementById('nand-reset-btn');
    const fallbackSrcPoly = document.getElementById('fallback-src-poly');
    const fallbackExtPoly = document.getElementById('fallback-ext-poly');

    if (!canvas || !viewport || !scrubber) return;

    let progress = 0; // 0..100
    let playing = false;
    let rafId = null;
    let lastTs = 0;
    let threeState = null;

    function updateHud(pct) {
      const ratio = pct / 100;
      const sourceLeft = Math.max(0, 50 * (1 - ratio));
      const extracted = 50 * ratio;
      const freeCushion = 5 + 50 * ratio - (ratio > 0 && ratio < 1 ? 0.5 : 0);

      pctReadout.textContent = Math.round(pct) + '%';
      hudSource.textContent = sourceLeft.toFixed(1) + ' GB';
      hudExtracted.textContent = extracted.toFixed(1) + ' GB';
      hudFree.textContent = Math.max(0.01, freeCushion).toFixed(1) + ' GB';

      if (pct === 0) {
        stageBadge.textContent = '0% · READY';
      } else if (pct < 100) {
        stageBadge.textContent = Math.round(pct) + '% · RECLAIMING';
      } else {
        stageBadge.textContent = '100% · RECLAIMED';
      }

      // Sync 2D fallback SVG if visible
      if (fallbackSrcPoly && fallbackExtPoly) {
        fallbackSrcPoly.style.opacity = String(Math.max(0.08, 0.85 * (1 - ratio)));
        fallbackExtPoly.style.opacity = String(0.15 + 0.85 * ratio);
      }
    }

    function applyThreeProgress(pct) {
      if (!threeState) return;
      const { sourceCells, extractedCells, activeHead } = threeState;
      const ratio = pct / 100;
      const total = sourceCells.length;
      const completedCount = Math.floor(ratio * total);

      for (let i = 0; i < total; i++) {
        // Tail-to-head reclamation: highest index source cell shrinks first
        const tailIdx = total - 1 - i;
        const srcMesh = sourceCells[tailIdx];
        const extMesh = extractedCells[i];

        const cellStart = i / total;
        const cellSpan = 1 / total;
        const localT = Math.max(0, Math.min(1, (ratio - cellStart) / cellSpan));

        // Source block shrinks & lifts out smoothly
        if (localT >= 1) {
          srcMesh.visible = false;
        } else {
          srcMesh.visible = true;
          const s = Math.max(0.08, 1 - localT * 0.9);
          srcMesh.scale.set(s, s, s);
          srcMesh.position.y = srcMesh.userData.baseY + localT * 1.1;
          srcMesh.material.opacity = 0.88 * (1 - localT);
        }

        // Extracted sector locks into bottom NAND tier
        if (localT <= 0.02) {
          extMesh.visible = false;
        } else {
          extMesh.visible = true;
          const es = Math.min(1, 0.25 + localT * 0.75);
          extMesh.scale.set(es, es, es);
          extMesh.position.y = extMesh.userData.baseY + (1 - localT) * 0.45;
          extMesh.material.opacity = 0.92;
        }
      }

      if (activeHead) {
        if (pct > 0 && pct < 100) {
          const idx = Math.min(total - 1, completedCount);
          const target = extractedCells[idx];
          activeHead.visible = true;
          activeHead.position.set(target.position.x, 0.25, target.position.z);
        } else {
          activeHead.visible = false;
        }
      }
    }

    function setProgress(nextPct) {
      progress = Math.max(0, Math.min(100, nextPct));
      scrubber.value = String(Math.round(progress));
      updateHud(progress);
      applyThreeProgress(progress);
    }

    function stopPlay() {
      playing = false;
      playBtn.textContent = 'Simulate Extract';
    }

    function enableFallback() {
      canvas.hidden = true;
      if (fallbackEl) fallbackEl.hidden = false;
    }

    // Attempt Three.js initialization safely
    try {
      if (typeof THREE === 'undefined') {
        throw new Error('THREE unavailable');
      }

      const width = Math.max(280, viewport.clientWidth);
      const height = Math.max(240, viewport.clientHeight);
      const renderer = new THREE.WebGLRenderer({
        canvas,
        antialias: true,
        alpha: true,
        powerPreference: 'default'
      });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      renderer.setSize(width, height, false);

      const scene = new THREE.Scene();

      // Orthographic Isometric Camera
      const aspect = width / height;
      const d = 4.5;
      const camera = new THREE.OrthographicCamera(-d * aspect, d * aspect, d, -d, 0.1, 100);
      camera.position.set(8.5, 7.2, 8.5);
      camera.lookAt(0, 0.2, 0);

      // Lighting
      scene.add(new THREE.AmbientLight(0xffffff, 0.75));
      const dirLight = new THREE.DirectionalLight(0xffffff, 0.85);
      dirLight.position.set(6, 12, 8);
      scene.add(dirLight);
      const fillLight = new THREE.DirectionalLight(0x7dd3fc, 0.35);
      fillLight.position.set(-8, 4, -6);
      scene.add(fillLight);

      const rootGroup = new THREE.Group();
      scene.add(rootGroup);

      // Outer Cobalt Wireframe SSD Cutaway Enclosure
      const frameGeo = new THREE.BoxGeometry(5.6, 2.7, 4.0);
      const edgesGeo = new THREE.EdgesGeometry(frameGeo);
      const wireMat = new THREE.LineBasicMaterial({ color: 0x0A2540, transparent: true, opacity: 0.72 });
      const wireframe = new THREE.LineSegments(edgesGeo, wireMat);
      wireframe.position.y = 0.25;
      rootGroup.add(wireframe);

      // Base Substrate Plate
      const baseGeo = new THREE.BoxGeometry(5.5, 0.22, 3.9);
      const baseMat = new THREE.MeshLambertMaterial({ color: 0xDDE8F5 });
      const baseMesh = new THREE.Mesh(baseGeo, baseMat);
      baseMesh.position.y = -1.0;
      rootGroup.add(baseMesh);

      // Midplane Divider Grid (Separating Extracted NAND Bank below vs Source Archive Tail above)
      const gridHelper = new THREE.GridHelper(5.2, 8, 0x0284C7, 0x94A3B8);
      gridHelper.scale.z = 3.7 / 5.2;
      gridHelper.position.y = 0.05;
      rootGroup.add(gridHelper);

      // Build 24 sector pairs (6 cols x 4 rows)
      const cols = 6;
      const rows = 4;
      const sourceCells = [];
      const extractedCells = [];
      const cellGeo = new THREE.BoxGeometry(0.68, 0.48, 0.68);
      const cellEdgeGeo = new THREE.EdgesGeometry(cellGeo);

      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          const x = (c - (cols - 1) / 2) * 0.82;
          const z = (r - (rows - 1) / 2) * 0.82;

          // Amber Source Sector (upper archive layer)
          const srcMat = new THREE.MeshLambertMaterial({
            color: 0xD97706,
            transparent: true,
            opacity: 0.88
          });
          const srcMesh = new THREE.Mesh(cellGeo, srcMat);
          srcMesh.position.set(x, 0.85, z);
          srcMesh.userData.baseY = 0.85;
          srcMesh.add(new THREE.LineSegments(cellEdgeGeo, new THREE.LineBasicMaterial({ color: 0x0A2540, transparent: true, opacity: 0.38 })));
          rootGroup.add(srcMesh);
          sourceCells.push(srcMesh);

          // Cyan Extracted Sector (lower verified NAND layer)
          const extMat = new THREE.MeshLambertMaterial({
            color: 0x0284C7,
            transparent: true,
            opacity: 0.92
          });
          const extMesh = new THREE.Mesh(cellGeo, extMat);
          extMesh.position.set(x, -0.45, z);
          extMesh.userData.baseY = -0.45;
          extMesh.visible = false;
          extMesh.add(new THREE.LineSegments(cellEdgeGeo, new THREE.LineBasicMaterial({ color: 0x0A2540, transparent: true, opacity: 0.45 })));
          rootGroup.add(extMesh);
          extractedCells.push(extMesh);
        }
      }

      // Emerald Active Write Head Ring
      const headGeo = new THREE.BoxGeometry(0.78, 0.14, 0.78);
      const headMat = new THREE.MeshBasicMaterial({ color: 0x059669, transparent: true, opacity: 0.85 });
      const activeHead = new THREE.Mesh(headGeo, headMat);
      activeHead.visible = false;
      rootGroup.add(activeHead);

      threeState = { sourceCells, extractedCells, activeHead };

      // Pointer drag to orbit/tilt cleanly
      let isDragging = false;
      let prevX = 0;
      let prevY = 0;
      let targetRotY = -0.12;
      let targetRotX = 0.04;

      viewport.addEventListener('pointerdown', (e) => {
        isDragging = true;
        prevX = e.clientX;
        prevY = e.clientY;
        viewport.setPointerCapture(e.pointerId);
      });

      viewport.addEventListener('pointermove', (e) => {
        if (!isDragging) return;
        const dx = e.clientX - prevX;
        const dy = e.clientY - prevY;
        prevX = e.clientX;
        prevY = e.clientY;
        targetRotY += dx * 0.008;
        targetRotX = Math.max(-0.45, Math.min(0.45, targetRotX + dy * 0.006));
      });

      const endDrag = () => { isDragging = false; };
      viewport.addEventListener('pointerup', endDrag);
      viewport.addEventListener('pointercancel', endDrag);

      // Resize observer
      const resizeScene = () => {
        const w = Math.max(280, viewport.clientWidth);
        const h = Math.max(240, viewport.clientHeight);
        const a = w / h;
        camera.left = -d * a;
        camera.right = d * a;
        camera.top = d;
        camera.bottom = -d;
        camera.updateProjectionMatrix();
        renderer.setSize(w, h, false);
      };

      if (typeof ResizeObserver !== 'undefined') {
        new ResizeObserver(resizeScene).observe(viewport);
      } else {
        window.addEventListener('resize', resizeScene);
      }

      const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

      const tick = (ts) => {
        if (playing) {
          const dt = lastTs ? Math.min(0.05, (ts - lastTs) / 1000) : 0.016;
          const next = progress + dt * 24;
          if (next >= 100) {
            setProgress(100);
            stopPlay();
          } else {
            setProgress(next);
          }
        }
        lastTs = ts;

        if (!isDragging && !prefersReduced) {
          targetRotY += 0.0018;
        }
        rootGroup.rotation.y += (targetRotY - rootGroup.rotation.y) * 0.12;
        rootGroup.rotation.x += (targetRotX - rootGroup.rotation.x) * 0.12;

        renderer.render(scene, camera);
        rafId = window.requestAnimationFrame(tick);
      };

      applyThreeProgress(0);
      rafId = window.requestAnimationFrame(tick);
    } catch (_err) {
      enableFallback();
    }

    // Bind Controls (work seamlessly for both 3D and 2D fallback)
    scrubber.addEventListener('input', () => {
      stopPlay();
      setProgress(Number(scrubber.value));
    });

    playBtn.addEventListener('click', () => {
      if (progress >= 100) {
        setProgress(0);
      }
      if (threeState) {
        playing = !playing;
        playBtn.textContent = playing ? 'Pause Sim' : 'Simulate Extract';
      } else {
        // Simple fallback timer if WebGL unavailable
        if (playing) {
          stopPlay();
        } else {
          playing = true;
          playBtn.textContent = 'Pause Sim';
          const stepFallback = () => {
            if (!playing) return;
            if (progress >= 100) {
              stopPlay();
              return;
            }
            setProgress(Math.min(100, progress + 4));
            window.setTimeout(stepFallback, 100);
          };
          stepFallback();
        }
      }
    });

    stepBtn.addEventListener('click', () => {
      stopPlay();
      setProgress(progress >= 100 ? 0 : Math.min(100, progress + 25));
    });

    resetBtn.addEventListener('click', () => {
      stopPlay();
      setProgress(0);
    });

    updateHud(0);
    void rafId;
  }

  /* ------------------------------------------------------------------------
     2. Drive Capacity Calculator
     ------------------------------------------------------------------------ */
  function initCapacityCalculator() {
    const archiveSlider = document.getElementById('calc-archive-slider');
    const freeSlider = document.getElementById('calc-free-slider');
    const archiveOut = document.getElementById('calc-archive-out');
    const freeOut = document.getElementById('calc-free-out');
    const fmtPills = document.querySelectorAll('.fmt-pill');
    const engineNote = document.getElementById('calc-engine-note');

    const stdBadge = document.getElementById('std-badge');
    const stdBar = document.getElementById('std-bar');
    const stdDetail = document.getElementById('std-detail');

    const zxModeTitle = document.getElementById('zx-mode-title');
    const zxBadge = document.getElementById('zx-badge');
    const zxBar = document.getElementById('zx-bar');
    const zxDetail = document.getElementById('zx-detail');

    const telPeak = document.getElementById('tel-peak');
    const telReclaimed = document.getElementById('tel-reclaimed');
    const telVerdict = document.getElementById('tel-verdict');

    if (!archiveSlider || !freeSlider) return;

    let activeFormat = 'zip';

    function renderCalc() {
      const archiveGB = Number(archiveSlider.value);
      const freeGB = Number(freeSlider.value);
      const spec = FORMAT_CALC_SPECS[activeFormat] || FORMAT_CALC_SPECS.zip;

      archiveOut.textContent = archiveGB + ' GB';
      freeOut.textContent = freeGB + ' GB';
      engineNote.innerHTML = spec.note;
      zxModeTitle.textContent = spec.modeTitle;

      // Standard Extractor: Always needs >= archiveGB free space on top of the archive sitting on disk
      const stdShortage = archiveGB - freeGB;
      const stdRatio = Math.min(100, Math.round((archiveGB / Math.max(1, freeGB)) * 65));
      stdBar.style.width = (stdShortage > 0 ? 100 : Math.max(22, stdRatio)) + '%';

      if (stdShortage > 0) {
        stdBadge.textContent = 'FAILS · INSUFFICIENT SPACE';
        stdBadge.className = 'status-badge status-badge--red';
        stdBar.className = 'meter-fill meter-fill--red';
        stdDetail.innerHTML = `Requires <strong>${archiveGB.toFixed(2)} GB</strong> extra free space while keeping the <strong>${archiveGB} GB</strong> archive intact. With <strong>${freeGB.toFixed(2)} GB</strong> free, standard extraction aborts <strong>${stdShortage.toFixed(2)} GB</strong> short.`;
      } else {
        stdBadge.textContent = 'SUCCEEDS (2X SPACE AVAILABLE)';
        stdBadge.className = 'status-badge status-badge--emerald';
        stdBar.className = 'meter-fill meter-fill--emerald';
        stdDetail.innerHTML = `Standard extractor succeeds only because your drive has <strong>${freeGB.toFixed(2)} GB</strong> free — enough to store a full duplicate of the <strong>${archiveGB} GB</strong> archive.`;
      }

      // ZeroExtract Calculation
      // Largest individual game asset chunk is modeled realistically at min(4.0 GB, max(0.5 GB, archiveGB * 0.05)) + 10 MiB (~0.01 GB) headroom
      const headroomGB = 10 / 1024;
      const largestMemberGB = Math.min(4.0, Math.max(0.5, archiveGB * 0.05));
      const peakOverheadGB = spec.reclaims ? (largestMemberGB + headroomGB) : (archiveGB + headroomGB);
      const zxOk = freeGB >= peakOverheadGB;
      const zxBarPct = Math.max(8, Math.min(100, Math.round((peakOverheadGB / Math.max(freeGB, peakOverheadGB)) * 82)));

      zxBar.style.width = (zxOk ? zxBarPct : 100) + '%';

      if (spec.reclaims) {
        telPeak.textContent = '~' + peakOverheadGB.toFixed(2) + ' GB';
        telReclaimed.textContent = archiveGB.toFixed(1) + ' GB';
        if (zxOk) {
          const margin = freeGB - peakOverheadGB;
          zxBadge.textContent = 'SUCCEEDS · 10 MiB HEADROOM';
          zxBadge.className = 'status-badge status-badge--emerald';
          zxBar.className = 'meter-fill meter-fill--emerald';
          zxDetail.innerHTML = `Peak temporary spike is bounded to largest active member + <strong>10 MiB</strong> headroom (~<strong>${peakOverheadGB.toFixed(2)} GB</strong>). Reclaims <strong>${archiveGB} GB</strong> in-place with <strong>${margin.toFixed(2)} GB</strong> cushion remaining.`;
          telVerdict.textContent = 'WITHIN BUDGET (EXIT 0)';
        } else {
          const deficit = peakOverheadGB - freeGB;
          zxBadge.textContent = 'PREFLIGHT BLOCKS SAFELY';
          zxBadge.className = 'status-badge status-badge--red';
          zxBar.className = 'meter-fill meter-fill--red';
          zxDetail.innerHTML = `<code>run_preflight()</code> detects the largest member + <strong>10 MiB</strong> headroom (~<strong>${peakOverheadGB.toFixed(2)} GB</strong>) exceeds <strong>${freeGB.toFixed(2)} GB</strong> free by <strong>${deficit.toFixed(2)} GB</strong>. Aborts cleanly before touching disk.`;
          telVerdict.textContent = 'OVER BUDGET (EXIT 1)';
        }
      } else {
        // Compressed .7z / RAR5 retains source
        telPeak.textContent = peakOverheadGB.toFixed(2) + ' GB';
        telReclaimed.textContent = '0.0 GB (Retained)';
        if (zxOk) {
          zxBadge.textContent = 'WITHIN BUDGET · SOURCE KEPT';
          zxBadge.className = 'status-badge status-badge--emerald';
          zxBar.className = 'meter-fill meter-fill--emerald';
          zxDetail.innerHTML = `Compressed <code>.7z</code> / RAR5 cannot drop mid-stream blocks safely. <code>run_preflight()</code> confirms <strong>${freeGB.toFixed(2)} GB</strong> covers the full <strong>${archiveGB} GB</strong> output + <strong>10 MiB</strong> headroom while keeping source intact.`;
          telVerdict.textContent = 'WITHIN BUDGET (EXIT 0)';
        } else {
          const deficit = peakOverheadGB - freeGB;
          zxBadge.textContent = 'GUARDED ABORT · SOURCE SAFE';
          zxBadge.className = 'status-badge status-badge--red';
          zxBar.className = 'meter-fill meter-fill--red';
          zxDetail.innerHTML = `Because compressed <code>.7z</code> / RAR5 keeps the original archive, <code>run_preflight()</code> refuses to start <strong>${deficit.toFixed(2)} GB</strong> short of budget (exit code <code>1</code>), saving you from a failed half-extraction.`;
          telVerdict.textContent = 'GUARDED BLOCK (EXIT 1)';
        }
      }
    }

    archiveSlider.addEventListener('input', renderCalc);
    freeSlider.addEventListener('input', renderCalc);

    fmtPills.forEach((pill) => {
      pill.addEventListener('click', () => {
        activeFormat = pill.dataset.format || 'zip';
        fmtPills.forEach((p) => {
          const on = p === pill;
          p.classList.toggle('is-active', on);
          p.setAttribute('aria-pressed', String(on));
        });
        renderCalc();
      });
    });

    renderCalc();
  }

  /* ------------------------------------------------------------------------
     3. Sticky Scrollytelling 4-Stage Engineering Chapter + Real Video Monitor
     ------------------------------------------------------------------------ */
  function initScrollyMonitor() {
    const stageCards = Array.from(document.querySelectorAll('.stage-card'));
    const chapBtns = Array.from(document.querySelectorAll('.chap-btn'));
    const video = document.getElementById('demo-video');
    const monitorTag = document.getElementById('monitor-stage-tag');
    const calloutCode = document.getElementById('callout-code');
    const calloutSyscalls = document.getElementById('callout-syscalls');
    const calloutText = document.getElementById('callout-text');

    if (!stageCards.length || !video) return;

    let currentStage = 0;
    let pendingSeek = null;
    let manualLockUntil = 0;

    function seekVideoSafe(seconds) {
      if (video.readyState >= 1) {
        try {
          video.currentTime = seconds;
        } catch (_err) {
          // Ignore media seek edge cases
        }
      } else {
        pendingSeek = seconds;
      }
    }

    video.addEventListener('loadedmetadata', () => {
      if (pendingSeek !== null) {
        seekVideoSafe(pendingSeek);
        pendingSeek = null;
      }
    });

    function setStage(idx, shouldSeek) {
      const clamped = Math.max(0, Math.min(STAGE_DATA.length - 1, idx));
      currentStage = clamped;
      const data = STAGE_DATA[clamped];

      stageCards.forEach((card, i) => card.classList.toggle('is-active', i === clamped));
      chapBtns.forEach((btn, i) => btn.classList.toggle('is-active', i === clamped));

      if (monitorTag) monitorTag.textContent = data.tag;
      if (calloutCode) calloutCode.textContent = data.code;
      if (calloutSyscalls) calloutSyscalls.textContent = data.syscalls;
      if (calloutText) calloutText.textContent = data.text;

      if (shouldSeek) {
        seekVideoSafe(data.seek);
      }
    }

    stageCards.forEach((card) => {
      const activate = () => {
        manualLockUntil = Date.now() + 900;
        setStage(Number(card.dataset.stage || 0), true);
      };
      card.addEventListener('click', activate);
      card.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          activate();
        }
      });
    });

    chapBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        manualLockUntil = Date.now() + 900;
        setStage(Number(btn.dataset.stage || 0), true);
        if (video.paused) {
          video.play().catch(() => {});
        }
      });
    });

    if ('IntersectionObserver' in window) {
      const observer = new IntersectionObserver((entries) => {
        if (Date.now() < manualLockUntil) return;
        let bestEntry = null;
        for (const entry of entries) {
          if (entry.isIntersecting) {
            if (!bestEntry || entry.intersectionRatio > bestEntry.intersectionRatio) {
              bestEntry = entry;
            }
          }
        }
        if (bestEntry) {
          const idx = Number(bestEntry.target.dataset.stage || 0);
          if (idx !== currentStage) {
            setStage(idx, true);
          }
        }
      }, {
        rootMargin: '-32% 0px -38% 0px',
        threshold: [0.25, 0.55, 0.8]
      });

      stageCards.forEach((card) => observer.observe(card));
    }
  }

  /* ------------------------------------------------------------------------
     4. Native <dialog closedby="any"> Pop-ups (Pipeline Node + CLI Manual)
     ------------------------------------------------------------------------ */
  function openDialogSafely(dlg) {
    if (!dlg) return;
    if (typeof dlg.showModal === 'function') {
      if (!dlg.open) dlg.showModal();
    } else {
      dlg.setAttribute('open', '');
    }
  }

  function closeDialogSafely(dlg) {
    if (!dlg) return;
    if (typeof dlg.close === 'function' && dlg.open) {
      dlg.close();
    } else {
      dlg.removeAttribute('open');
    }
  }

  function initDialogs() {
    const nodeDialog = document.getElementById('node-dialog');
    const nodeKicker = document.getElementById('node-dialog-kicker');
    const nodeTitle = document.getElementById('node-dialog-title');
    const nodeSummary = document.getElementById('node-dialog-summary');
    const nodeModule = document.getElementById('node-dialog-module');
    const nodeSyscalls = document.getElementById('node-dialog-syscalls');
    const nodeGuards = document.getElementById('node-dialog-guards');

    const manualDialog = document.getElementById('manual-dialog');

    // Pipeline SVG nodes + quick buttons
    const nodeTriggers = document.querySelectorAll('[data-node]');
    nodeTriggers.forEach((el) => {
      const openNode = () => {
        const key = el.getAttribute('data-node');
        const info = PIPELINE_NODES[key];
        if (!info || !nodeDialog) return;

        nodeKicker.textContent = info.kicker;
        nodeTitle.textContent = info.title;
        nodeSummary.textContent = info.summary;
        nodeModule.textContent = info.module;
        nodeSyscalls.textContent = info.syscalls;
        nodeGuards.innerHTML = '';
        info.guards.forEach((g) => {
          const li = document.createElement('li');
          li.textContent = g;
          nodeGuards.appendChild(li);
        });
        openDialogSafely(nodeDialog);
      };

      el.addEventListener('click', openNode);
      el.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          openNode();
        }
      });
    });

    // CLI & Checksum Manual triggers
    ['open-manual-top', 'open-manual-hero', 'open-manual-footer'].forEach((id) => {
      const btn = document.getElementById(id);
      if (btn) {
        btn.addEventListener('click', () => openDialogSafely(manualDialog));
      }
    });

    // Close buttons
    document.querySelectorAll('[data-close-dialog]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const target = document.getElementById(btn.getAttribute('data-close-dialog'));
        closeDialogSafely(target);
      });
    });

    // Backdrop click fallback for browsers without native closedby="any"
    [nodeDialog, manualDialog].forEach((dlg) => {
      if (!dlg) return;
      dlg.addEventListener('click', (e) => {
        if (e.target === dlg) {
          closeDialogSafely(dlg);
        }
      });
    });
  }

  /* ------------------------------------------------------------------------
     5. Interactive Windows Explorer 5-Item Context Menu Inspector
     ------------------------------------------------------------------------ */
  function initExplorerInspector() {
    const items = document.querySelectorAll('.ctx-item');
    const actionCode = document.getElementById('ctx-action-code');
    const cliCode = document.getElementById('ctx-cli-code');
    const desc = document.getElementById('ctx-desc');

    if (!items.length) return;

    items.forEach((item) => {
      item.addEventListener('click', () => {
        const key = item.dataset.ctx;
        const info = EXPLORER_ACTIONS[key];
        if (!info) return;

        items.forEach((btn) => {
          const on = btn === item;
          btn.classList.toggle('is-active', on);
          btn.setAttribute('aria-selected', String(on));
        });

        actionCode.textContent = info.action;
        cliCode.textContent = info.cli;
        desc.textContent = info.desc;
      });
    });
  }

  /* ------------------------------------------------------------------------
     6. Copy SHA-256 Buttons & Scroll-Reveal Observer Fallback
     ------------------------------------------------------------------------ */
  function initCopyAndReveal() {
    const copyBtns = [
      document.getElementById('copy-sha-btn'),
      document.getElementById('copy-sha-modal-btn')
    ].filter(Boolean);

    copyBtns.forEach((btn) => {
      const origLabel = btn.textContent;
      btn.addEventListener('click', async () => {
        try {
          if (navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(SHA256_HASH);
          } else {
            const ta = document.createElement('textarea');
            ta.value = SHA256_HASH;
            ta.setAttribute('readonly', '');
            ta.style.position = 'fixed';
            ta.style.opacity = '0';
            document.body.appendChild(ta);
            ta.select();
            document.execCommand('copy');
            document.body.removeChild(ta);
          }
          btn.textContent = 'Copied SHA-256';
          window.setTimeout(() => { btn.textContent = origLabel; }, 1800);
        } catch (_err) {
          btn.textContent = 'Select Hash Above';
          window.setTimeout(() => { btn.textContent = origLabel; }, 1800);
        }
      });
    });

    const supportsViewTimeline = typeof CSS !== 'undefined' &&
      typeof CSS.supports === 'function' &&
      CSS.supports('animation-timeline: view()');

    const revealBlocks = document.querySelectorAll('.reveal-block');
    if (!supportsViewTimeline && revealBlocks.length) {
      if ('IntersectionObserver' in window) {
        const ro = new IntersectionObserver((entries, obs) => {
          entries.forEach((entry) => {
            if (entry.isIntersecting) {
              entry.target.classList.add('is-visible');
              obs.unobserve(entry.target);
            }
          });
        }, { threshold: 0.08 });
        revealBlocks.forEach((b) => ro.observe(b));
      } else {
        revealBlocks.forEach((b) => b.classList.add('is-visible'));
      }
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    initNandCutaway();
    initCapacityCalculator();
    initScrollyMonitor();
    initDialogs();
    initExplorerInspector();
    initCopyAndReveal();
  });
})();

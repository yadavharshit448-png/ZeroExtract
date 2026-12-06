(function () {
  'use strict';

  const navToggle = document.getElementById('nav-menu-toggle');
  const navigation = document.getElementById('site-navigation');

  if (navToggle && navigation) {
    function setNavigation(open) {
      navToggle.setAttribute('aria-expanded', String(open));
      navigation.classList.toggle('is-open', open);
    }

    navToggle.addEventListener('click', () => {
      setNavigation(navToggle.getAttribute('aria-expanded') !== 'true');
    });
    navigation.querySelectorAll('a').forEach(link => {
      link.addEventListener('click', () => setNavigation(false));
    });
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape' && navToggle.getAttribute('aria-expanded') === 'true') {
        setNavigation(false);
        navToggle.focus();
      }
    });
    document.addEventListener('click', event => {
      if (!navigation.contains(event.target) && !navToggle.contains(event.target)) {
        setNavigation(false);
      }
    });
  }

  const archiveInput = document.getElementById('archive-size');

  if (archiveInput) {
    const fields = [
      [archiveInput, document.getElementById('archive-value')],
      [document.getElementById('output-size'), document.getElementById('output-value')],
      [document.getElementById('drive-free'), document.getElementById('free-value')]
    ];
    const presets = Array.from(document.querySelectorAll('[data-scenario]'));
    const scenarios = { game: [100, 100, 12], backup: [40, 65, 30], media: [75, 105, 18] };
    const availableLabel = document.getElementById('available-result');
    const regularSpace = document.getElementById('regular-space');
    const inplaceSpace = document.getElementById('inplace-space');
    const regularMeter = document.getElementById('regular-meter');
    const inplaceMeter = document.getElementById('inplace-meter');
    const regularResult = document.getElementById('regular-result');
    const inplaceResult = document.getElementById('inplace-result');
    const calculatorStatus = document.getElementById('calculator-status');

    function renderCalculator(announce, editingField) {
      const [archive, unpacked, free] = fields.map(([input, output]) => {
        const size = input.valueAsNumber;
        const position = 100 * (size - Number(input.min)) / (Number(input.max) - Number(input.min));
        input.style.setProperty('--range', position + '%');
        input.setAttribute('aria-valuetext', size + ' GB');
        if (output !== editingField) output.value = size;
        return size;
      });

      presets.forEach(button => {
        const [presetArchive, presetOutput, presetFree] = scenarios[button.dataset.scenario];
        const selected = archive === presetArchive && unpacked === presetOutput && free === presetFree;
        button.setAttribute('aria-pressed', String(selected));
      });

      const extra = Math.max(0, unpacked - archive);
      const scale = Math.max(unpacked, free);
      availableLabel.textContent = free + ' GB free on your drive';
      regularSpace.firstChild.nodeValue = unpacked + ' ';
      inplaceSpace.firstChild.nodeValue = extra + ' ';
      regularMeter.style.setProperty('--portion', 100 * unpacked / scale + '%');
      inplaceMeter.style.setProperty('--portion', 100 * extra / scale + '%');
      [regularMeter, inplaceMeter].forEach(meter => {
        meter.nextElementSibling.style.setProperty('--available', 100 * free / scale + '%');
      });

      const standardShort = unpacked > free;
      const inplaceShort = extra > free;
      regularResult.dataset.short = String(standardShort);
      inplaceResult.dataset.short = String(inplaceShort);
      regularResult.textContent = standardShort
        ? (unpacked - free) + ' GB short'
        : 'Fits, with ' + (free - unpacked) + ' GB left';
      if (inplaceShort) {
        inplaceResult.textContent = (extra - free) + ' GB short before temporary overhead';
      } else if (extra === free) {
        inplaceResult.textContent = 'No room left for temporary files';
      } else {
        inplaceResult.textContent = (free - extra) + ' GB left before temporary overhead';
      }

      if (announce) {
        calculatorStatus.textContent = 'Regular extraction: ' + regularResult.textContent +
          '. In-place ZIP: ' + inplaceResult.textContent + '.';
      }
    }

    fields.forEach(([input, number]) => {
      input.addEventListener('input', () => renderCalculator(false));
      input.addEventListener('change', () => renderCalculator(true));
      number.addEventListener('input', () => {
        if (!number.value || !number.validity.valid) return;
        input.value = number.value;
        renderCalculator(false, number);
      });
      number.addEventListener('change', () => {
        if (number.value) input.value = Math.round(number.valueAsNumber);
        renderCalculator(true);
      });
      number.addEventListener('blur', () => { number.value = input.value; });
    });
    presets.forEach(button => {
      button.addEventListener('click', () => {
        const sizes = scenarios[button.dataset.scenario];
        fields.forEach(([input], index) => { input.value = sizes[index]; });
        renderCalculator(true);
      });
    });
    renderCalculator(false);
  }

  function bindTabs(tabs, onSelect) {
    function select(tab) {
      tabs.forEach(candidate => {
        const selected = candidate === tab;
        candidate.setAttribute('aria-selected', String(selected));
        candidate.tabIndex = selected ? 0 : -1;
        const panel = document.getElementById(candidate.getAttribute('aria-controls'));
        if (panel) panel.hidden = !selected;
      });
      onSelect(tab);
    }

    tabs.forEach((tab, index) => {
      tab.addEventListener('click', () => select(tab));
      tab.addEventListener('keydown', event => {
        let next;
        if (event.key === 'ArrowRight') next = (index + 1) % tabs.length;
        else if (event.key === 'ArrowLeft') next = (index + tabs.length - 1) % tabs.length;
        else if (event.key === 'Home') next = 0;
        else if (event.key === 'End') next = tabs.length - 1;
        else return;
        event.preventDefault();
        select(tabs[next]);
        tabs[next].focus();
      });
    });
    return select;
  }

  const downloadTabs = Array.from(document.querySelectorAll('[data-dl-tab]'));
  const downloadPanels = document.querySelectorAll('[data-dl-panel]');
  const selectDownloadTab = bindTabs(downloadTabs, tab => {
    const target = tab.getAttribute('data-dl-tab');
    downloadPanels.forEach(panel => {
      panel.hidden = panel.getAttribute('data-dl-panel') !== target;
    });
  });

  const platform = (navigator.userAgentData && navigator.userAgentData.platform) || navigator.platform || '';
  const mobile = /Android|iPad|iPhone|iPod/i.test(navigator.userAgent || '') ||
    (platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  const platformLabels = { windows: 'Get it for Windows', macos: 'Get it for macOS', linux: 'Install on Linux' };

  if (!mobile) {
    const platformTab = /^Mac/i.test(platform) ? 'macos' : /^Linux/i.test(platform) ? 'linux' : 'windows';
    const initialTab = downloadTabs.find(tab => tab.getAttribute('data-dl-tab') === platformTab);
    const heroDownload = document.getElementById('hero-download');
    if (initialTab) selectDownloadTab(initialTab);
    if (heroDownload) {
      heroDownload.querySelector('span').textContent = platformLabels[platformTab];
      heroDownload.addEventListener('click', () => {
        if (initialTab) selectDownloadTab(initialTab);
      });
    }
  }

  function bindCopy(buttonId, sourceId, valid) {
    const button = document.getElementById(buttonId);
    const source = document.getElementById(sourceId);
    if (!button || !source) return;

    let resetTimer;
    button.addEventListener('click', async () => {
      const text = source.textContent.trim();
      if (!valid(text)) return;

      const status = document.getElementById('dl-copy-status');
      const label = button.querySelector('.cast-copy-label');
      const initial = label.dataset.initial || label.textContent;
      label.dataset.initial = initial;
      let copied = false;
      try {
        await navigator.clipboard.writeText(text);
        copied = true;
      } catch (_) {
        const selection = window.getSelection();
        if (selection) {
          const range = document.createRange();
          range.selectNodeContents(source);
          selection.removeAllRanges();
          selection.addRange(range);
        }
      }

      window.clearTimeout(resetTimer);
      button.classList.toggle('is-copied', copied);
      label.textContent = copied ? 'Copied!' : 'Copy manually';
      status.textContent = copied ? 'Copied to clipboard.' : 'Copy is unavailable. The text is selected for manual copying.';
      resetTimer = window.setTimeout(() => {
        button.classList.remove('is-copied');
        label.textContent = initial;
        status.textContent = '';
      }, 2200);
    });
  }

  bindCopy('copy-sha-btn', 'release-sha256', value => /^[a-f0-9]{64}$/i.test(value));
  bindCopy('copy-dl-cli-btn', 'dl-linux-cmd', Boolean);

  (function syncLatestRelease() {
    if (typeof window.fetch !== 'function') return;

    var REPO = 'yadavharshit448-png/ZeroExtract';
    var API_URL = 'https://api.github.com/repos/' + REPO + '/releases/latest';
    var ASSET_NAMES = ['zeroextract.exe', 'zeroextract-explorer.exe', 'ZeroExtract-macOS-arm64.dmg', 'ZeroExtract-macOS-x86_64.dmg'];
    var CACHE_KEY = 'zx_latest_release_v1';
    var CACHE_TTL_MS = 10 * 60 * 1000;

    function formatMegabytes(bytes) {
      return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
    }

    function parseReleaseAssets(data, tag) {
      var base = 'https://github.com/' + REPO + '/releases/download/' + tag + '/';
      var assets = {};
      data.assets.forEach(function (asset) {
        if (!asset || ASSET_NAMES.indexOf(asset.name) < 0 ||
            asset.browser_download_url !== base + asset.name ||
            !Number.isSafeInteger(asset.size) || asset.size <= 0) return;
        var digest = typeof asset.digest === 'string' && /^sha256:([a-f0-9]{64})$/i.exec(asset.digest.trim());
        assets[asset.name] = {
          url: asset.browser_download_url,
          sizeBytes: asset.size,
          sizeLabel: formatMegabytes(asset.size),
          sha256: digest ? digest[1].toLowerCase() : null
        };
      });
      return assets;
    }

    function applyReleaseData(data) {
      if (!data || typeof data.tag_name !== 'string' || !Array.isArray(data.assets)) return false;
      var tag = data.tag_name.trim();
      if (!/^v?\d+\.\d+\.\d+$/.test(tag)) return false;
      var versionTag = tag.charAt(0) === 'v' ? tag : 'v' + tag;
      var assets = parseReleaseAssets(data, tag);
      var record = assets['zeroextract.exe'];
      if (!record) return false;

      document.querySelectorAll('[data-release-download]').forEach(function (link) {
        var asset = assets[link.getAttribute('data-release-download')];
        link.hidden = !asset;
        if (asset) link.setAttribute('href', asset.url);
      });
      document.querySelectorAll('[data-release-details]').forEach(function (details) {
        details.hidden = !assets[details.getAttribute('data-release-details')];
      });
      document.querySelectorAll('[data-release-size]').forEach(function (element) {
        var asset = assets[element.getAttribute('data-release-size')];
        element.textContent = asset ? ' \u00B7 ' + asset.sizeLabel : ' \u00B7 Unavailable';
      });
      document.querySelectorAll('[data-release-digest]').forEach(function (element) {
        var asset = assets[element.getAttribute('data-release-digest')];
        element.textContent = asset && asset.sha256 ? 'SHA-256 ' + asset.sha256 : 'SHA-256 unavailable';
      });

      var versionBadges = document.querySelectorAll('[data-release-version]');
      for (var i = 0; i < versionBadges.length; i++) {
        versionBadges[i].textContent = versionTag;
      }

      var terminalEl = document.querySelector('[data-release-terminal]');
      if (terminalEl) {
        terminalEl.textContent = 'zeroextract ' + versionTag + ' \u00B7 CLI';
      }

      var warpSubEl = document.querySelector('[data-release-warp-sub]');
      if (warpSubEl) {
        warpSubEl.textContent = 'Download ZeroExtract ' + versionTag + ' for Windows, macOS, or Linux. 100% offline, zero telemetry.';
      }

      var footerSummaryEl = document.querySelector('[data-release-footer-summary]');
      if (footerSummaryEl) {
        footerSummaryEl.textContent = 'ZeroExtract ' + versionTag + ' \u00B7 Free & Open Source (MIT License) \u00B7 Windows, macOS & Linux.';
      }

      var footerLegalEl = document.querySelector('[data-release-footer-legal]');
      if (footerLegalEl) {
        footerLegalEl.textContent = 'ZeroExtract ' + versionTag + ' \u00B7 MIT License \u00B7 Copyright 2026 Harshit Yadav';
      }

      var dlBtn = document.getElementById('download-exe-btn');
      if (dlBtn) {
        dlBtn.setAttribute('href', record.url);
      }

      var dlLabel = document.getElementById('download-exe-label');
      if (dlLabel) {
        dlLabel.textContent = 'Download zeroextract.exe (' + record.sizeLabel + ')';
      }

      var assetMetaEl = document.getElementById('release-asset-meta');
      if (assetMetaEl) {
        while (assetMetaEl.firstChild) assetMetaEl.removeChild(assetMetaEl.firstChild);
        var codeEl = document.createElement('code');
        codeEl.textContent = 'zeroextract.exe';
        assetMetaEl.appendChild(codeEl);
        assetMetaEl.appendChild(
          document.createTextNode(
            ' \u00B7 ' + versionTag + ' \u00B7 ' + record.sizeLabel + ' (' + record.sizeBytes.toLocaleString('en-US') + ' bytes)'
          )
        );
      }

      var shaEl = document.getElementById('release-sha256');
      var shaCopy = document.getElementById('copy-sha-btn');
      if (shaEl) {
        if (record.sha256) {
          shaEl.textContent = record.sha256;
          if (shaCopy) {
            shaCopy.removeAttribute('hidden');
            shaCopy.disabled = false;
          }
        } else {
          shaEl.textContent = 'Unavailable for this release \u2014 verify on GitHub Releases';
          if (shaCopy) {
            shaCopy.setAttribute('hidden', '');
            shaCopy.disabled = true;
          }
        }
      }
      return true;
    }

    try {
      if (window.sessionStorage) {
        var cachedRaw = sessionStorage.getItem(CACHE_KEY);
        if (cachedRaw) {
          var cached = JSON.parse(cachedRaw);
          if (cached && typeof cached.ts === 'number' && (Date.now() - cached.ts) < CACHE_TTL_MS &&
              applyReleaseData(cached.data)) {
            return;
          }
        }
      }
    } catch (_) {
      /* ignore storage errors */
    }

    window.fetch(API_URL, { headers: { Accept: 'application/vnd.github+json' } })
      .then(function (resp) {
        if (!resp || !resp.ok) return null;
        return resp.json();
      })
      .then(function (data) {
        if (!applyReleaseData(data)) return;
        try {
          if (window.sessionStorage) {
            sessionStorage.setItem(CACHE_KEY, JSON.stringify({ ts: Date.now(), data: data }));
          }
        } catch (_) {
          /* ignore storage errors */
        }
      })
      .catch(function () {
        /* keep static HTML fallback values */
      });
  })();
})();

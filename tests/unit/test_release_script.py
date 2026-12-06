"""Unit tests for scripts/release.py, release workflow invariants, and docs release sync (D1-D5)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import release as release_script  # noqa: E402


def _copy_release_targets(dest: Path) -> Path:
    (dest / "zeroextract").mkdir(parents=True, exist_ok=True)
    (dest / "docs").mkdir(parents=True, exist_ok=True)
    for rel in [
        "pyproject.toml",
        "setup.py",
        "zeroextract/__init__.py",
        "README.md",
        "CHANGELOG.md",
        "docs/index.html",
    ]:
        shutil.copy2(REPO_ROOT / rel, dest / rel)
    return dest


def test_normalize_version() -> None:
    assert release_script.normalize_version("0.2.2") == "0.2.2"
    assert release_script.normalize_version("v0.2.2") == "0.2.2"
    with pytest.raises(ValueError):
        release_script.normalize_version("0.2")
    with pytest.raises(ValueError):
        release_script.normalize_version("0.2.2-beta")


def test_update_version_files_and_exe_metadata(tmp_path: Path) -> None:
    root = _copy_release_targets(tmp_path)

    changed = release_script.update_version_files("99.0.1", root=root)
    assert len(changed) == 5

    assert 'version = "99.0.1"' in (root / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version="99.0.1",' in (root / "setup.py").read_text(encoding="utf-8")
    assert '__version__ = "99.0.1"' in (root / "zeroextract" / "__init__.py").read_text(encoding="utf-8")
    assert "git tag v99.0.1 && git push origin v99.0.1" in (root / "README.md").read_text(encoding="utf-8")

    html = (root / "docs" / "index.html").read_text(encoding="utf-8")
    assert '<span class="badge-new" data-release-version>v99.0.1</span>' in html
    assert "zeroextract v99.0.1" in html
    assert "ZeroExtract v99.0.1" in html
    assert "<code>zeroextract.exe</code> · v99.0.1" in html
    for asset in ("zeroextract.exe", "zeroextract-explorer.exe", "ZeroExtract-macOS-arm64.dmg", "ZeroExtract-macOS-x86_64.dmg"):
        assert f"https://github.com/yadavharshit448-png/ZeroExtract/releases/download/v99.0.1/{asset}" in html

    fake_exe = root / "zeroextract.exe"
    payload = b"MZ" + (b"\x00" * (2 * 1024 * 1024 + 123))
    fake_exe.write_bytes(payload)
    expected_sha = hashlib.sha256(payload).hexdigest()

    size_bytes, size_mb, sha256 = release_script.inject_exe_metadata_into_docs(fake_exe, root=root)
    assert size_bytes == len(payload)
    assert size_mb == "2.0 MB"
    assert sha256 == expected_sha

    updated_html = (root / "docs" / "index.html").read_text(encoding="utf-8")
    assert "Download zeroextract.exe (2.0 MB)" in updated_html
    assert f"2.0 MB ({len(payload):,} bytes)" in updated_html
    assert f'<code id="release-sha256" class="trust-sha-code">{expected_sha}</code>' in updated_html


def test_update_changelog_prepends_and_is_idempotent(tmp_path: Path) -> None:
    root = _copy_release_targets(tmp_path)
    cur_ver = release_script.verify_release_metadata(root=root)
    commits = ["abc1234 Add automated release script", "def5678 Update docs"]

    added = release_script.update_changelog("99.0.1", commits, root=root, release_date="2026-12-06")
    assert added is True

    text = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## [v99.0.1] - 2026-12-06" in text
    assert "- Add automated release script (`abc1234`)" in text
    assert text.index("## [v99.0.1]") < text.index(f"## [v{cur_ver}]")

    added_again = release_script.update_changelog("99.0.1", commits, root=root, release_date="2026-12-06")
    assert added_again is False


def test_verify_release_metadata_checks_agreement_and_exe(tmp_path: Path) -> None:
    """Metadata verification catches tag, package, changelog, and executable mismatches (D2)."""
    root = _copy_release_targets(tmp_path)
    cur_ver = release_script.verify_release_metadata(root=root)
    assert release_script.verify_release_metadata(root=root, tag=f"v{cur_ver}") == cur_ver

    with pytest.raises(ValueError, match="does not match"):
        release_script.verify_release_metadata("99.0.1", root=root, tag=f"v{cur_ver}")

    with pytest.raises(ValueError, match="Release metadata mismatch"):
        release_script.verify_release_metadata(root=root, tag="v9.9.9")

    # Missing CHANGELOG section fails
    cl_p = root / "CHANGELOG.md"
    orig_cl = cl_p.read_text(encoding="utf-8")
    cl_p.write_text("# Changelog\n", encoding="utf-8")
    with pytest.raises(ValueError, match="CHANGELOG.md"):
        release_script.verify_release_metadata(root=root, tag=f"v{cur_ver}")
    cl_p.write_text(orig_cl, encoding="utf-8")

    # Mismatched __init__.py version fails
    init_p = root / "zeroextract" / "__init__.py"
    init_p.write_text('__version__ = "0.0.1"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="zeroextract/__init__.py"):
        release_script.verify_release_metadata(root=root)


def test_workflow_static_validation_d1_d2_d4_t2_t5() -> None:
    """Validate release.yml input handling, SHA pinning, metadata verification, and test matrix."""
    wf_text = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

    # D1: Never interpolate inputs.version or github.ref_name inside shell scripts
    for line in wf_text.splitlines():
        if "run:" in line or line.strip().startswith(("python ", "RAW=", "echo ")):
            assert "${{ inputs." not in line
            assert "${{ github.ref_name" not in line
            assert "${{ github.event_name" not in line
    # Check across entire run blocks: no direct ${{ inputs.* }} in run scripts
    run_blocks = re.findall(r"run:\s*(?:\|\s*\n((?:\s+.*\n?)*)|(.*))", wf_text)
    for block_multi, block_single in run_blocks:
        body = block_multi or block_single
        assert "${{ inputs." not in body
        assert "${{ github.ref_name" not in body
        assert "${{ github.event_name" not in body

    # D2: Build jobs must not mutate release files
    assert "--no-commit" not in wf_text
    assert "--verify-metadata" in wf_text

    # D4: Every action uses a 40-char commit SHA and constrained release tools are used
    uses_lines = re.findall(r"uses:\s*([^\s#]+)", wf_text)
    assert len(uses_lines) >= 8
    for target in uses_lines:
        assert re.match(r"^[^@]+@[0-9a-f]{40}$", target), f"Unpinned GitHub Action: {target}"
    assert "requirements-release.txt" in wf_text
    assert "--no-isolation" in wf_text
    assert "pip install --upgrade pip" not in wf_text

    # D3: Static docs fallback asset button must use immutable tagged asset URL matching checksum
    current_vtag = f"v{release_script.verify_release_metadata(root=REPO_ROOT)}"
    index_html = (REPO_ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert f'id="download-exe-btn" class="btn btn-light btn-lg" href="https://github.com/yadavharshit448-png/ZeroExtract/releases/download/{current_vtag}/zeroextract.exe"' in index_html

    # T2 & T5: Python 3.9, 3.12, 3.13 matrix and required offscreen GUI job
    assert '"3.9"' in wf_text and '"3.12"' in wf_text and '"3.13"' in wf_text
    assert "test-gui:" in wf_text
    assert "ZEROEXTRACT_REQUIRE_GUI_TESTS" in wf_text


def test_docs_app_js_release_sync_d3(tmp_path: Path) -> None:
    """Exercise release metadata and platform selection in the download UI."""
    if shutil.which("node") is None:
        pytest.skip("Node.js not available")

    app_js = (REPO_ROOT / "docs" / "app.js").read_text(encoding="utf-8")
    harness = r"""
const fs = require('fs');
const assert = require('assert');
const vm = require('vm');

const appSource = fs.readFileSync(process.argv[2], 'utf8');

function makeElem(initialText = '', attrs = {}) {
  return {
    textContent: initialText,
    attrs: Object.assign({}, attrs),
    children: [],
    style: {},
    disabled: false,
    classList: { toggle() {}, add() {}, remove() {} },
    handlers: {},
    addEventListener(name, handler) { this.handlers[name] = handler; },
    focus() { this.focused = true; },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; },
    removeAttribute(k) { delete this.attrs[k]; },
    hasAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k); },
    appendChild(c) { this.children.push(c); },
    removeChild(c) { this.children = this.children.filter((x) => x !== c); },
    get firstChild() { return this.children[0] || null; },
    querySelectorAll() { return []; },
  };
}

async function runCase({ fetchImpl, initialCache, platform }) {
  const store = {};
  if (initialCache !== undefined) store['zx_latest_release_v1'] = JSON.stringify(initialCache);

  const badge = makeElem('v0.2.1');
  const terminal = makeElem('zeroextract v0.2.1 · Windows & Linux CLI');
  const warpSub = makeElem('Download ZeroExtract v0.2.1 ...');
  const footerSum = makeElem('ZeroExtract v0.2.1 ...');
  const footerLeg = makeElem('ZeroExtract v0.2.1 ...');
  const dlBtn = makeElem('', { href: 'https://github.com/yadavharshit448-png/ZeroExtract/releases/download/v0.2.1/zeroextract.exe' });
  const dlLabel = makeElem('Download zeroextract.exe (45.7 MB)');
  const assetMeta = makeElem('zeroextract.exe · v0.2.1');
  const shaEl = makeElem('4a9d3d961afa2cf673264d86ad4b987ecaaca7399d251d1ce51386504fa2c7d2');
  const copyShaBtn = makeElem('Copy SHA-256');
  const assetNames = ['zeroextract.exe', 'zeroextract-explorer.exe', 'ZeroExtract-macOS-arm64.dmg', 'ZeroExtract-macOS-x86_64.dmg'];
  const releaseLinks = assetNames.map((name) => makeElem('', { 'data-release-download': name }));
  const sizes = assetNames.map((name) => makeElem('', { 'data-release-size': name }));
  const digests = assetNames.map((name) => makeElem('', { 'data-release-digest': name }));
  const platforms = ['windows', 'macos', 'linux'];
  const tabs = platforms.map((name) => makeElem('', { 'data-dl-tab': name }));
  const panels = [...platforms, ...platforms].map((name) => makeElem('', { 'data-dl-panel': name }));

  const byId = {
    'download-exe-btn': dlBtn,
    'download-exe-label': dlLabel,
    'release-asset-meta': assetMeta,
    'release-sha256': shaEl,
    'copy-sha-btn': copyShaBtn,
  };
  const bySel = {
    '[data-release-terminal]': terminal,
    '[data-release-warp-sub]': warpSub,
    '[data-release-footer-summary]': footerSum,
    '[data-release-footer-legal]': footerLeg,
  };

  const windowObj = {
    matchMedia() { return { matches: false }; },
    requestAnimationFrame() { return 0; },
    cancelAnimationFrame() {},
    sessionStorage: {
      getItem(k) { return Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null; },
      setItem(k, v) { store[k] = String(v); },
    },
    fetch: fetchImpl,
  };
  const documentObj = {
    getElementById(id) { return byId[id] || null; },
    querySelector(sel) { return bySel[sel] || null; },
    querySelectorAll(sel) {
      if (sel === '[data-release-version]') return [badge];
      if (sel === '[data-dl-tab]') return tabs;
      if (sel === '[data-dl-panel]') return panels;
      if (sel === '[data-release-download]') return releaseLinks;
      if (sel === '[data-release-size]') return sizes;
      if (sel === '[data-release-digest]') return digests;
      return [];
    },
    createElement() { return makeElem(); },
    createTextNode(t) { return { textContent: t }; },
    addEventListener() {},
  };

  const sandbox = {
    window: windowObj,
    document: documentObj,
    navigator: { platform },
    Date,
    JSON,
    setTimeout,
    clearTimeout,
  };
  sandbox.globalThis = sandbox;
  vm.runInNewContext(appSource, sandbox);
  await new Promise((r) => setTimeout(r, 20));
  return { badge, dlBtn, dlLabel, assetMeta, shaEl, copyShaBtn, store, tabs, panels, releaseLinks, sizes, digests };
}

(async () => {
  const validDigest = 'a'.repeat(64);
  // 1. Newer release with valid digest
  const c1 = await runCase({
    fetchImpl: () => Promise.resolve({
      ok: true,
      json: () => Promise.resolve({
        tag_name: 'v0.2.9',
        assets: ['zeroextract.exe', 'zeroextract-explorer.exe', 'ZeroExtract-macOS-arm64.dmg', 'ZeroExtract-macOS-x86_64.dmg'].map((name, index) => ({
          name,
          size: (50 + index) * 1024 * 1024,
          browser_download_url: 'https://github.com/yadavharshit448-png/ZeroExtract/releases/download/v0.2.9/' + name,
          digest: 'sha256:' + (index === 0 ? validDigest : index.toString(16).repeat(64)),
        })),
      }),
    }),
  });
  assert.strictEqual(c1.badge.textContent, 'v0.2.9');
  assert.strictEqual(c1.shaEl.textContent, validDigest);
  assert.strictEqual(c1.copyShaBtn.disabled, false);
  assert.strictEqual(c1.releaseLinks[0].getAttribute('href'), c1.dlBtn.getAttribute('href'));
  for (let index = 1; index < c1.releaseLinks.length; index++) {
    const link = c1.releaseLinks[index];
    assert(link.getAttribute('href').endsWith('/v0.2.9/' + link.getAttribute('data-release-download')));
    assert(c1.sizes[index].textContent.endsWith((50 + index) + '.0 MB'));
    assert.strictEqual(c1.digests[index].textContent, 'SHA-256 ' + index.toString(16).repeat(64));
  }

  // 2. Newer release WITHOUT digest must NOT leave old v0.2.1 SHA-256 beside v0.3.0 asset
  const c2 = await runCase({
    fetchImpl: () => Promise.resolve({
      ok: true,
      json: () => Promise.resolve({
        tag_name: 'v0.3.0',
        assets: [{
          name: 'zeroextract.exe',
          size: 51 * 1024 * 1024,
          browser_download_url: 'https://github.com/yadavharshit448-png/ZeroExtract/releases/download/v0.3.0/zeroextract.exe',
        }],
      }),
    }),
  });
  assert.strictEqual(c2.badge.textContent, 'v0.3.0');
  assert(!c2.shaEl.textContent.includes('4a9d3d96'), 'Old static SHA-256 remained beside newer binary!');
  assert.strictEqual(c2.copyShaBtn.disabled, true);
  assert.strictEqual(c2.copyShaBtn.hasAttribute('hidden'), true);
  assert(c2.releaseLinks.slice(1).every((link) => link.hidden));
  assert(c2.digests.slice(1).every((digest) => digest.textContent === 'SHA-256 unavailable'));

  // 3. Stale cache is bypassed and refreshed
  const c3 = await runCase({
    initialCache: {
      ts: Date.now() - (20 * 60 * 1000),
      data: {
        tag_name: 'v0.2.0',
        assets: [{ name: 'zeroextract.exe', size: 1024, browser_download_url: 'https://github.com/x', digest: 'sha256:' + 'b'.repeat(64) }],
      },
    },
    fetchImpl: () => Promise.resolve({
      ok: true,
      json: () => Promise.resolve({
        tag_name: 'v0.3.1',
        assets: [{
          name: 'zeroextract.exe',
          size: 52 * 1024 * 1024,
          browser_download_url: 'https://github.com/yadavharshit448-png/ZeroExtract/releases/download/v0.3.1/zeroextract.exe',
          digest: 'sha256:' + 'c'.repeat(64),
        }],
      }),
    }),
  });
  assert.strictEqual(c3.badge.textContent, 'v0.3.1');
  assert.strictEqual(c3.shaEl.textContent, 'c'.repeat(64));

  // 4. Offline fallback keeps static v0.2.1 fallback values intact
  const c4 = await runCase({
    fetchImpl: () => Promise.reject(new Error('offline')),
    platform: 'MacIntel',
  });
  assert.strictEqual(c4.badge.textContent, 'v0.2.1');
  assert(c4.shaEl.textContent.startsWith('4a9d3d96'));
  assert.deepStrictEqual(c4.tabs.map((tab) => tab.tabIndex), [-1, 0, -1]);
  assert.deepStrictEqual(c4.panels.map((panel) => panel.hidden), [true, false, true, true, false, true]);
  c4.tabs[1].handlers.keydown({ key: 'ArrowRight', preventDefault() {} });
  assert.deepStrictEqual(c4.tabs.map((tab) => tab.tabIndex), [-1, -1, 0]);
  assert.deepStrictEqual(c4.panels.map((panel) => panel.hidden), [true, true, false, true, true, false]);
  assert.strictEqual(c4.tabs[2].focused, true);
  console.log('DOCS_APP_JS_OK');
})();
"""
    script_path = tmp_path / "test_app.js"
    script_path.write_text(harness, encoding="utf-8")
    res = subprocess.run(
        ["node", str(script_path), str(REPO_ROOT / "docs" / "app.js")],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, f"Node harness failed: stdout={res.stdout!r}, stderr={res.stderr!r}"
    assert "DOCS_APP_JS_OK" in res.stdout


def test_release_script_git_guards_and_throwaway_repo_push(tmp_path: Path) -> None:
    """Validate clean tree, branch checks, non-main branch push, and revision binding in throwaway git repos (D5)."""
    remote_repo = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", str(remote_repo)], check=True, capture_output=True)

    work = tmp_path / "work"
    work.mkdir()
    subprocess.run(["git", "init", "-b", "main", str(work)], check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "ci@example.com"], cwd=work, check=True)
    subprocess.run(["git", "config", "user.name", "CI"], cwd=work, check=True)
    subprocess.run(["git", "remote", "add", "origin", str(remote_repo)], cwd=work, check=True)

    _copy_release_targets(work)
    cur_ver = release_script.verify_release_metadata(root=work)
    subprocess.run(["git", "add", "-A"], cwd=work, check=True)
    subprocess.run(["git", "commit", "-m", "initial"], cwd=work, check=True, capture_output=True)

    # 1. Dirty tracked file aborts BEFORE modifying any files
    readme = work / "README.md"
    orig_readme = readme.read_text(encoding="utf-8")
    readme.write_text(orig_readme + "\n# dirty\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="uncommitted changes"):
        release_script.main(["99.0.1", "--skip-tests", "--skip-build"], root=work)
    assert f'version = "{cur_ver}"' in (work / "pyproject.toml").read_text(encoding="utf-8")
    readme.write_text(orig_readme, encoding="utf-8")

    # 2. Pre-staged change in index aborts BEFORE modifying any files
    (work / "extra.txt").write_text("staged", encoding="utf-8")
    subprocess.run(["git", "add", "extra.txt"], cwd=work, check=True)
    with pytest.raises(SystemExit, match="pre-staged"):
        release_script.main(["99.0.1", "--skip-tests", "--skip-build"], root=work)
    assert f'version = "{cur_ver}"' in (work / "pyproject.toml").read_text(encoding="utf-8")
    subprocess.run(["git", "reset", "HEAD", "extra.txt"], cwd=work, check=True, capture_output=True)
    (work / "extra.txt").unlink()

    # 3. Wrong branch aborts BEFORE modifying any files
    subprocess.run(["git", "checkout", "-b", "release-prep"], cwd=work, check=True, capture_output=True)
    with pytest.raises(SystemExit, match="expected 'main'"):
        release_script.main(["99.0.1", "--skip-tests", "--skip-build"], root=work)
    assert f'version = "{cur_ver}"' in (work / "pyproject.toml").read_text(encoding="utf-8")

    # 4. Detached HEAD aborts BEFORE modifying any files
    head_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=work, capture_output=True, text=True, check=True).stdout.strip()
    subprocess.run(["git", "checkout", "--detach", head_sha], cwd=work, check=True, capture_output=True)
    with pytest.raises(SystemExit, match="Detached HEAD"):
        release_script.main(["99.0.1", "--skip-tests", "--skip-build", "--branch", ""], root=work)
    subprocess.run(["git", "checkout", "release-prep"], cwd=work, check=True, capture_output=True)

    # 5. Releasing on checked-out branch with --branch release-prep pushes THAT branch and exact tag SHA
    rc = release_script.main(
        ["99.0.1", "--skip-tests", "--skip-build", "--branch", "release-prep"],
        root=work,
    )
    assert rc == 0
    local_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=work, capture_output=True, text=True, check=True).stdout.strip()
    remote_branch = subprocess.run(
        ["git", "rev-parse", "refs/heads/release-prep"],
        cwd=remote_repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    remote_tag = subprocess.run(
        ["git", "rev-parse", "refs/tags/v99.0.1^{commit}"],
        cwd=remote_repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert remote_branch == local_head
    assert remote_tag == local_head
    main_check = subprocess.run(["git", "rev-parse", "-q", "--verify", "refs/heads/main"], cwd=remote_repo, capture_output=True)
    assert main_check.returncode != 0

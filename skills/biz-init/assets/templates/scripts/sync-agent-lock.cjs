'use strict';

// Only the explicit frontend install may reconcile the dependency added by Agent wiring.
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { isDeepStrictEqual } = require('node:util');

const name = 'react-markdown';
const version = '10.1.0';
const lockFile = 'package-lock.json';

function findManifest() {
  const candidates = [
    path.resolve(__dirname, '..', 'project-manifest.json'),
    path.resolve('..', 'project-manifest.json'),
    path.resolve('..', '..', 'project-manifest.json'),
  ];
  for (const candidate of candidates) {
    try {
      if (fs.lstatSync(candidate).isFile()) return candidate;
    } catch (error) {
      if (error && error.code !== 'ENOENT') throw error;
    }
  }
  return candidates[0];
}

class SyncError extends Error {}
function check(ok, message) {
  if (!ok) throw new SyncError(message);
}

function read(file) {
  check(fs.lstatSync(file).isFile(), '请检查前端依赖文件，拒绝改写链接。');
  return fs.readFileSync(file);
}

function checkGit() {
  const git = (...args) => spawnSync('git', args, { encoding: 'utf8' });
  const status = git('status', '--porcelain', '--untracked-files=all', '--', lockFile);
  check(status.status === 0, '无法确认依赖锁的 Git 状态，请检查工作区。');
  if (!status.stdout) return;
  if (status.stdout.startsWith('?? ') && git('rev-parse', '--verify', '--quiet', 'HEAD').status === 1) {
    console.warn('首次提交前没有 Git 基线，将核对直接依赖和已锁定的版本。');
    return;
  }
  throw new SyncError('依赖锁已有未提交的改动，请先审阅并提交。');
}

function updateCandidate(dir) {
  const env = { ...process.env };
  for (const key of Object.keys(env)) {
    if (/^(npm_config_registry|corepack_npm_registry)$/i.test(key)) delete env[key];
  }
  const args = ['install', '--package-lock-only', '--ignore-scripts', '--no-audit', '--no-fund'];
  const options = { cwd: dir, env, stdio: 'inherit' };
  const result = process.platform === 'win32'
    ? spawnSync('cmd.exe', ['/d', '/c', 'npm.cmd', ...args], options)
    : spawnSync('npm', args, options);
  check(result.status === 0, 'npm 同步失败，请检查前端依赖及项目 .npmrc。');
}

function sync() {
  const manifest = findManifest();
  const wiring = JSON.parse(read(manifest)).wiring;
  if (!wiring.agent_lock) return;
  check(wiring.agent && wiring.agent_lock.dependency === name && wiring.agent_lock.version === version,
    'Agent 接线记录异常，请核对项目清单。');

  const pkgBytes = read('package.json');
  const lockBytes = read(lockFile);
  const pkg = JSON.parse(pkgBytes);
  const lock = JSON.parse(lockBytes);
  const root = lock.packages[''];
  const installed = lock.packages['node_modules/' + name];
  if (root.dependencies?.[name] === pkg.dependencies?.[name] && installed?.version &&
      (pkg.dependencies?.[name] !== version || installed.version === version)) return;

  check(pkg.dependencies?.[name] === version && !Object.hasOwn(root.dependencies ?? {}, name),
    'react-markdown 版本或锁定条目与接线记录不符，请手工核对。');
  const expected = { ...root, dependencies: { ...root.dependencies, [name]: version } };
  for (const key of ['name', 'version', 'dependencies', 'devDependencies', 'optionalDependencies', 'peerDependencies']) {
    check(isDeepStrictEqual(pkg[key], expected[key]), '存在其他依赖差异，请先核对 package.json 和依赖锁。');
  }
  checkGit();
  const rc = read('.npmrc');
  check(/^\s*registry\s*=\s*\S+/m.test(rc.toString()), '项目 .npmrc 需要声明 registry。');

  // Resolve in isolation so an npm failure cannot leave a half-written lock in the project.
  const dir = fs.mkdtempSync(path.resolve('.agent-lock-'));
  try {
    const candidate = path.join(dir, lockFile);
    fs.writeFileSync(path.join(dir, 'package.json'), pkgBytes);
    fs.writeFileSync(path.join(dir, '.npmrc'), rc);
    fs.writeFileSync(candidate, lockBytes);
    updateCandidate(dir);
    const next = JSON.parse(read(candidate));
    check(isDeepStrictEqual(next.packages[''], expected) &&
      next.packages['node_modules/' + name]?.version === version, 'npm 生成的 react-markdown 锁定条目不符合预期。');
    for (const [key, previous] of Object.entries(lock.packages)) {
      const current = next.packages[key];
      check(current && current.version === previous.version && current.integrity === previous.integrity &&
        current.resolved === previous.resolved,
        '同步将删除或更新已锁定的依赖，请手工核对。');
    }
    check(pkgBytes.equals(read('package.json')) && lockBytes.equals(read(lockFile)), '同步期间前端依赖文件已被修改。');
    fs.renameSync(candidate, lockFile);
    const relLock = path.relative(path.dirname(manifest), path.resolve(lockFile)).replaceAll('\\', '/');
    console.log(`已同步 react-markdown，请审阅并提交 ${relLock}。`);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
}

try {
  sync();
} catch (error) {
  console.error(error instanceof SyncError ? error.message : '前端依赖锁同步失败，请检查清单、依赖文件和文件权限。');
  process.exitCode = 1;
}

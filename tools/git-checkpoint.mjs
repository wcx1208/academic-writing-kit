// tools/git-checkpoint.mjs — Safe anti-pollution Git checkpoint helper
// Usage:
//   node tools/git-checkpoint.mjs --init [--project "<dir>"] [--message "init: ..."]
//   node tools/git-checkpoint.mjs --message "feat: stage 1" [--project "<dir>"]
//   node tools/git-checkpoint.mjs --status [--project "<dir>"]
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';

function parseArgs(argv) {
  const flags = {};
  const pos = [];
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '-m' && i + 1 < argv.length) {
      flags.message = argv[++i];
    } else if (a.startsWith('--')) {
      const eq = a.indexOf('=');
      if (eq >= 0) {
        flags[a.slice(2, eq)] = a.slice(eq + 1);
      } else {
        const k = a.slice(2);
        const nxt = argv[i + 1];
        if (nxt && !nxt.startsWith('-')) {
          flags[k] = nxt;
          i++;
        } else {
          flags[k] = true;
        }
      }
    } else {
      pos.push(a);
    }
  }
  return { flags, pos };
}

const REQUIRED_IGNORES = [
  '# Academic writing anti-pollution rules',
  '.venv/',
  '**/.venv/',
  'node_modules/',
  '**/node_modules/',
  '__pycache__/',
  '**/__pycache__/',
  '*.pyc',
  '*.aux',
  '*.bbl',
  '*.blg',
  '*.fdb_latexmk',
  '*.fls',
  '*.log',
  '*.out',
  '*.synctex.gz',
  '*.toc',
  '*.tmp',
  '_tmp/',
  '~$*.docx',
  '~$*.doc',
  '.agents/',
  '.claude/',
];

function ensureGitignore(projectDir) {
  const giPath = path.join(projectDir, '.gitignore');
  const existing = fs.existsSync(giPath) ? fs.readFileSync(giPath, 'utf8') : '';
  const existingLines = new Set(
    existing
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter((l) => l && !l.startsWith('#'))
  );
  const missing = REQUIRED_IGNORES.filter((rule) => !rule.startsWith('#') && !existingLines.has(rule));
  if (!fs.existsSync(giPath)) {
    fs.writeFileSync(giPath, REQUIRED_IGNORES.join('\n') + '\n', 'utf8');
    return true;
  }
  if (missing.length > 0) {
    const suffix =
      (existing.endsWith('\n') || existing === '' ? '' : '\n') +
      '\n# Academic writing anti-pollution rules\n' +
      missing.join('\n') +
      '\n';
    fs.writeFileSync(giPath, existing + suffix, 'utf8');
    return true;
  }
  return false;
}

function runGit(projectDir, args, allowFail = false) {
  try {
    return execFileSync('git', args, {
      cwd: projectDir,
      encoding: 'utf8',
      stdio: ['ignore', 'pipe', 'pipe'],
    }).trim();
  } catch (err) {
    if (allowFail) return null;
    const msg = (err.stderr || err.stdout || err.message || '').toString().trim();
    throw new Error(`git ${args.join(' ')} failed: ${msg}`);
  }
}

function ensureIdentity(projectDir) {
  const name = runGit(projectDir, ['config', 'user.name'], true);
  const email = runGit(projectDir, ['config', 'user.email'], true);
  if (!name) {
    runGit(projectDir, ['config', 'user.name', process.env.ACADEMIC_AUTHOR || 'Author']);
  }
  if (!email) {
    runGit(projectDir, ['config', 'user.email', process.env.ACADEMIC_EMAIL || 'author@example.com']);
  }
}

function getBranchAndHead(projectDir) {
  const branch =
    runGit(projectDir, ['symbolic-ref', '--short', 'HEAD'], true) ||
    runGit(projectDir, ['rev-parse', '--abbrev-ref', 'HEAD'], true) ||
    'main';
  const hash = runGit(projectDir, ['rev-parse', '--short', 'HEAD'], true) || 'none';
  const subject = runGit(projectDir, ['log', '-1', '--pretty=%s'], true) || '';
  return { branch, hash, subject };
}

function main() {
  const { flags, pos } = parseArgs(process.argv.slice(2));
  if (flags.help) {
    console.log('Usage: node git-checkpoint.mjs [--init] [--message "note"] [--status] [--project "<dir>"]');
    process.exit(0);
  }

  const projectDir = path.resolve(
    typeof flags.project === 'string' ? flags.project : pos[0] || process.cwd()
  );
  if (!fs.existsSync(projectDir)) {
    console.error(`[git-checkpoint] directory not found: ${projectDir}`);
    process.exit(1);
  }

  const gitDir = path.join(projectDir, '.git');
  const hasGit = fs.existsSync(gitDir);

  if (flags.status) {
    if (!hasGit) {
      console.log(`[git-checkpoint] not a git repository: ${projectDir}`);
      process.exit(1);
    }
    const { branch, hash, subject } = getBranchAndHead(projectDir);
    const shortStatus = runGit(projectDir, ['status', '--short'], true) || '';
    console.log(`[git-checkpoint] branch=${branch} head=${hash}${subject ? ` (${subject})` : ''}`);
    console.log(shortStatus || '[git-checkpoint] working tree clean');
    process.exit(0);
  }

  if (flags.init) {
    if (!hasGit) {
      try {
        runGit(projectDir, ['init', '-b', 'main']);
      } catch {
        runGit(projectDir, ['init']);
        runGit(projectDir, ['branch', '-M', 'main'], true);
      }
    }
    ensureIdentity(projectDir);
    ensureGitignore(projectDir);
    runGit(projectDir, ['add', '-A']);
    const headExists = runGit(projectDir, ['rev-parse', '--verify', 'HEAD'], true) !== null;
    const status = runGit(projectDir, ['status', '--porcelain'], true) || '';
    const msg = typeof flags.message === 'string' ? flags.message : 'chore: init paper project';
    if (!headExists || status.length > 0) {
      const commitArgs = ['commit', '-m', msg];
      if (!headExists && status.length === 0) commitArgs.push('--allow-empty');
      runGit(projectDir, commitArgs);
    }
    const info = getBranchAndHead(projectDir);
    console.log(`[git-checkpoint] initialized | branch=${info.branch} | head=${info.hash} | msg=${info.subject}`);
    process.exit(0);
  }

  if (!hasGit) {
    console.error(`[git-checkpoint] missing .git; run with --init first: ${projectDir}`);
    process.exit(1);
  }

  ensureIdentity(projectDir);
  ensureGitignore(projectDir);
  runGit(projectDir, ['add', '-A']);
  const status = runGit(projectDir, ['status', '--porcelain'], true) || '';
  if (!status) {
    const info = getBranchAndHead(projectDir);
    console.log(`[git-checkpoint] no changes | branch=${info.branch} | head=${info.hash}`);
    process.exit(0);
  }
  const msg =
    typeof flags.message === 'string'
      ? flags.message
      : `checkpoint: ${new Date().toISOString().slice(0, 19).replace('T', ' ')}`;
  runGit(projectDir, ['commit', '-m', msg]);
  const info = getBranchAndHead(projectDir);
  console.log(`[git-checkpoint] committed | branch=${info.branch} | head=${info.hash} | msg=${info.subject}`);
}

main();

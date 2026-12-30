// tools/init_paper_project.mjs — Cross-platform paper project scaffolder
// Usage:
//   node tools/init_paper_project.mjs "<project-path>" [--venue custom] [--lang en|zh] [--format docx|latex|typst|md] [--no-git] [--no-link] [--force]
//   node tools/init_paper_project.mjs --unlink "<project-path>"
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const TOOLS_DIR = path.dirname(fileURLToPath(import.meta.url));
const WORKSPACE_ROOT = path.resolve(process.env.ACADEMIC_WRITING_ROOT || path.resolve(TOOLS_DIR, '..'));
const PLUGIN_SRC = path.join(WORKSPACE_ROOT, '.agents', 'plugins', 'academic-writing');
const GIT_CHECKPOINT_SCRIPT = path.join(TOOLS_DIR, 'git-checkpoint.mjs');
const AGENTS_TEMPLATE = path.join(WORKSPACE_ROOT, 'templates', 'project_agents_template.md');

function parseArgs(argv) {
  const flags = {};
  const pos = [];
  const boolFlags = new Set(['no-git', 'no-link', 'force', 'help']);
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a.startsWith('--')) {
      const eq = a.indexOf('=');
      if (eq >= 0) {
        flags[a.slice(2, eq)] = a.slice(eq + 1);
      } else {
        const k = a.slice(2);
        const nxt = argv[i + 1];
        if (!boolFlags.has(k) && nxt && !nxt.startsWith('--')) {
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

function isJunctionOrSymlink(p) {
  try {
    return fs.lstatSync(p).isSymbolicLink();
  } catch {
    return false;
  }
}

function removeLinkSafe(p) {
  if (!fs.existsSync(p) && !isJunctionOrSymlink(p)) return false;
  if (isJunctionOrSymlink(p)) {
    fs.rmdirSync(p);
    return true;
  }
  return false;
}

function createLink(linkPath, targetPath) {
  fs.mkdirSync(path.dirname(linkPath), { recursive: true });
  if (isJunctionOrSymlink(linkPath) && fs.realpathSync(linkPath) === fs.realpathSync(targetPath)) return;
  if (fs.existsSync(linkPath) || isJunctionOrSymlink(linkPath)) {
    throw new Error(`Target plugin path already exists: ${linkPath}`);
  }
  const linkType = process.platform === 'win32' ? 'junction' : 'dir';
  fs.symlinkSync(targetPath, linkPath, linkType);
}

function buildProjectAgentsMd(venue, lang, format) {
  if (fs.existsSync(AGENTS_TEMPLATE)) {
    return fs
      .readFileSync(AGENTS_TEMPLATE, 'utf8')
      .replaceAll('{{VENUE}}', venue)
      .replaceAll('{{LANG}}', lang)
      .replaceAll('{{FORMAT}}', format);
  }
  return `# Paper Project Rules\n\nTarget: ${venue} | Language: ${lang} | Format: ${format}\n`;
}

function buildPlanTemplate(projectName, venue, lang, format) {
  return `# ${projectName} | Research & Writing Notes

Initial target: ${venue} | ${lang} | ${format}

## Research Question & Decision

## Data Sources, Units & Methodology

## Key Claims, Evidence & Falsifiable Checks

## Reproducible Commands & Deliverables

## Next Priority
`;
}

function main() {
  const { flags, pos } = parseArgs(process.argv.slice(2));

  if (flags.unlink) {
    const targetDir = path.resolve(
      typeof flags.unlink === 'string' ? flags.unlink : pos[0] || process.cwd()
    );
    const pluginLink = path.join(targetDir, '.agents', 'plugins', 'academic-writing');
    const removed = removeLinkSafe(pluginLink) ? 1 : 0;
    console.log(`[unlink] done (${removed} link removed).`);
    process.exit(0);
  }

  if (flags.help || (!pos[0] && !flags.name)) {
    console.log(
      'Usage: node init_paper_project.mjs "<project-path-or-name>" [--venue custom] [--lang en|zh] [--format docx|latex|typst|md] [--no-git] [--no-link] [--force]'
    );
    console.log('Unlink: node init_paper_project.mjs --unlink "<project-path>"');
    process.exit(flags.help ? 0 : 1);
  }

  const rawTarget = pos[0] || path.join(WORKSPACE_ROOT, 'projects', String(flags.name));
  const projectDir = path.isAbsolute(rawTarget)
    ? path.resolve(rawTarget)
    : path.resolve(WORKSPACE_ROOT, /^projects[\\/]/i.test(rawTarget) ? '.' : 'projects', rawTarget);

  const lowerProj = projectDir.toLowerCase();
  const lowerRoot = WORKSPACE_ROOT.toLowerCase();
  const lowerProjectsRoot = path.join(WORKSPACE_ROOT, 'projects').toLowerCase();
  const isInsideRoot = lowerProj === lowerRoot || lowerProj.startsWith(lowerRoot + path.sep);
  const isInsideProjects = lowerProj.startsWith(lowerProjectsRoot + path.sep);
  if (isInsideRoot && !isInsideProjects) {
    console.error(
      `[error] Refusing to scaffold directly inside toolkit root. Use an external path or projects/<name>: ${projectDir}`
    );
    process.exit(1);
  }

  const venue = String(flags.venue || 'custom');
  const lang = String(flags.lang || 'en');
  const format = String(flags.format || 'docx');
  const noGit = Boolean(flags['no-git']);
  const noLink = Boolean(flags['no-link']);
  const projectName = path.basename(projectDir);

  const hasContent = fs.existsSync(projectDir) && fs.readdirSync(projectDir).length > 0;
  const dirs = [
    path.join(projectDir, '00-plan'),
    path.join(projectDir, '01-data-refs'),
    path.join(projectDir, '02-workspace'),
    path.join(projectDir, '03-output'),
  ];
  for (const d of dirs) {
    fs.mkdirSync(d, { recursive: true });
  }

  let mountedPlugin = false;
  if (!isInsideRoot && !noLink && fs.existsSync(PLUGIN_SRC)) {
    const pluginDst = path.join(projectDir, '.agents', 'plugins', 'academic-writing');
    createLink(pluginDst, PLUGIN_SRC);
    mountedPlugin = true;
  }

  const writeIfMissing = (p, content) => {
    if (!fs.existsSync(p) || flags.force) fs.writeFileSync(p, content, 'utf8');
  };
  writeIfMissing(path.join(projectDir, 'AGENTS.md'), buildProjectAgentsMd(venue, lang, format));
  writeIfMissing(path.join(dirs[0], 'research-notes.md'), buildPlanTemplate(projectName, venue, lang, format));

  const bibPath = path.join(dirs[1], 'references.bib');
  if (!fs.existsSync(bibPath)) {
    fs.writeFileSync(bibPath, '% Project BibTeX references\n', 'utf8');
  }

  let gitInitialized = false;
  if (!noGit && !hasContent && fs.existsSync(GIT_CHECKPOINT_SCRIPT)) {
    execFileSync(
      process.execPath,
      [
        GIT_CHECKPOINT_SCRIPT,
        '--init',
        '--project',
        projectDir,
        '--message',
        `chore: init paper project ${projectName} (${venue}, ${lang}, ${format})`,
      ],
      { stdio: 'inherit' }
    );
    gitInitialized = true;
  }

  console.log(`[init_paper_project] created: ${projectDir}`);
  console.log(`  plugin_linked=${mountedPlugin} | git_initialized=${gitInitialized}`);
}

main();

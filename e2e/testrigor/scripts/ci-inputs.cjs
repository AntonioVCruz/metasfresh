// Freeze the exact CLI-parsed inputs before any cloud execution.
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const {createRequire} = require('module');
const cli = createRequire(path.join(process.env.CLI_PACKAGE_PATH, 'package.json'));
const parser = cli('./dist/util/parser.js');
const yaml = cli('yaml');
const sha = p => crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');

async function prepare() {
  const base = 'e2e/testrigor';
  const casePaths = ['test-cases', 'guides'].flatMap(dir => fs.readdirSync(`${base}/${dir}`)
    .filter(name => /^(TC|GUIDE)-\d\d .*\.yaml$/.test(name)).map(name => `${base}/${dir}/${name}`)).sort();
  const rulePaths = ['rules', 'guides/rules'].flatMap(dir => fs.readdirSync(`${base}/${dir}`)
    .filter(name => name.endsWith('.txt')).map(name => `${base}/${dir}/${name}`)).sort();
  if (casePaths.length !== 8 || rulePaths.length !== 12) throw Error('Unexpected case/rule scope');
  const rules = new Map(rulePaths.map(p => [path.basename(p, '.txt'), p]));
  const cases = [];
  for (const source of casePaths) {
    const name = path.basename(source, '.yaml');
    const prefix = name.split(' ')[0];
    const data = yaml.parse(fs.readFileSync(source, 'utf8'));
    const label = {'TC-01': 'partial-shipment', 'TC-02': 'zero-delivery', 'TC-03': 'selection-isolation'}[prefix] || prefix.toLowerCase();
    if (!data.labels.includes(label)) throw Error('Missing selection label');
    const selected = new Set();
    function visit(steps) {
      for (const line of steps.split(/\r?\n/)) {
        const key = line.trim();
        if (rules.has(key) && !selected.has(key)) {
          selected.add(key);
          visit(fs.readFileSync(rules.get(key), 'utf8'));
        }
      }
    }
    visit(data.customSteps);
    const folder = path.join(process.env.CI_REPORT_DIR, 'inputs', prefix);
    fs.mkdirSync(path.join(folder, 'rules'), {recursive: true});
    const casePath = path.join(folder, path.basename(source));
    fs.copyFileSync(source, casePath);
    for (const key of selected) fs.copyFileSync(rules.get(key), path.join(folder, 'rules', `${key}.txt`));
    const rulesPattern = `${folder}/rules/*.txt`;
    const parsedCases = await parser.parseTestCases(casePath);
    const parsedRules = await parser.parseRules(rulesPattern);
    if (parsedCases.length !== 1 || parsedCases[0].description !== name || !parsedCases[0].labels.includes(label)) throw Error('CLI case selection mismatch');
    if (JSON.stringify(parsedRules.map(r => r.name).sort()) !== JSON.stringify([...selected].sort())) throw Error('CLI rule selection mismatch');
    cases.push({prefix, name, label, case_path: casePath, rules_pattern: rulesPattern, rules: [...selected].sort(),
      hashes: Object.fromEntries([casePath, ...[...selected].map(k => path.join(folder, 'rules', `${k}.txt`))].map(p => [p, sha(p)]))});
  }
  const expected = ['TC-01', 'TC-02', 'TC-03', 'GUIDE-01', 'GUIDE-02', 'GUIDE-03', 'GUIDE-04', 'GUIDE-05'].sort();
  if (JSON.stringify(cases.map(c => c.prefix).sort()) !== JSON.stringify(expected)) throw Error('Unexpected case identities');
  const manifest = {suite: process.env.TESTRIGOR_SUITE_ID, target: 'http://localhost:18300/login', cli: '3.0.0', node: process.version,
    source_sha: process.env.GITHUB_SHA, harness_sha: process.env.GITHUB_SHA, branch: process.env.E2E_BRANCH, cases,
    expected_cases_per_run: 1, expected_flows_per_run: 1, root_replacement: false,
    identity_limit: 'All workflow summaries are provisional until independent remote readback verifies the intended case and passed flow; clean filtered JUnit alone is insufficient.'};
  fs.writeFileSync(path.join(process.env.CI_REPORT_DIR, 'intended.json'), JSON.stringify(manifest, null, 2));
}
prepare().catch(() => { process.stderr.write('Input preparation failed; no cloud run started.\n'); process.exitCode = 1; });

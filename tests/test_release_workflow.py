"""Regresje ochrony wydania; nie uruchamiają publikacji ani nie używają GitHuba."""
from pathlib import Path
import subprocess
import sys

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / '.github/workflows/publikacja.yml'
pytestmark = pytest.mark.skipif(
    not WORKFLOW.exists() and not (ROOT / '.git').exists(),
    reason='paczka sdist nie zawiera konfiguracji GitHub Actions',
)


def _workflow():
    return yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)


def test_release_only_from_reviewed_main_plan():
    w = _workflow()
    assert w['on'] == {'push': {'branches': ['main'], 'paths': ['.github/release-plan.json']},
                       'workflow_dispatch': ''}
    assert w['permissions'] == {'contents': 'read'}
    build = w['jobs']['build']
    guard = build['if']
    assert 'github.ref_protected' in guard and "'tmierzwa/fikus'" in guard and 'refs/heads/main' in guard
    assert 'workflow_dispatch' in guard and 'refs/tags/v' in guard
    plan_step = next(step for step in build['steps'] if step.get('id') == 'plan')
    assert 'rev-list --first-parent origin/main' in plan_step['run']
    assert 'GITHUB_SHA^1' in plan_step['run']
    checkout = next(step for step in build['steps'] if step.get('uses', '').startswith('actions/checkout@'))
    assert checkout['with']['ref'] == '${{ github.sha }}'
    assert checkout['with']['persist-credentials'] == 'false'


def test_release_fails_closed_before_distribution():
    jobs = _workflow()['jobs']
    build = jobs['build']
    assert {name for name, job in jobs.items() if job['permissions'].get('contents') == 'write'} == {
        'tag-dispatch', 'github-draft', 'github-release',
    }
    dispatcher = jobs['tag-dispatch']
    assert dispatcher['needs'] == 'build' and dispatcher['if'] == "github.event_name == 'push'"
    assert dispatcher['permissions'] == {'contents': 'write', 'actions': 'write'}
    assert all(jobs[name]['if'] == "github.event_name == 'workflow_dispatch'" for name in
               ('github-draft', 'pypi', 'github-release'))
    assert jobs['github-draft']['needs'] == 'build'
    assert set(jobs['pypi']['needs']) == {'build', 'github-draft'}
    assert set(jobs['github-release']['needs']) == {'build', 'pypi'}
    assert jobs['pypi']['environment']['name'] == 'pypi'
    assert jobs['pypi']['permissions'] == {'id-token': 'write'}
    assert all(not step.get('uses', '').startswith('actions/checkout@') for name in ('tag-dispatch', 'github-draft', 'github-release')
               for step in jobs[name]['steps'])
    assert not any(step.get('uses', '').startswith('actions/cache') for step in build['steps'])
    checks = next(step for step in build['steps'] if 'scripts/sprawdz_cytaty.py' in step.get('run', ''))
    lines = checks['run'].splitlines()
    cache = next(i for i, line in enumerate(lines) if 'FIKUS_CACHE=' in line)
    quotes = next(i for i, line in enumerate(lines) if 'sprawdz_cytaty.py' in line)
    assert cache < quotes and 'mktemp -d' in lines[cache] and '--offline' not in lines[quotes]
    assert checks.get('continue-on-error', 'false') == 'false' and 'if' not in checks


@pytest.mark.parametrize(('plan', 'previous', 'ok'), [
    ('{"version":"0.6.2","request":1}', None, True),
    ('{"version":"0.6.2","request":1}', '{"version":"0.6.1","request":3}', True),
    ('{"version":"0.6.2","request":1}', '{"version":"0.6.2"}', True),
    ('{"version":"0.6.2","request":2}', '{"version":"0.6.2","request":1}', True),
    ('{"version":"0.6.2","request":1}', '{"version":"0.6.2","request":1}', False),
    ('{"version":"0.6.2","request":3}', '{"version":"0.6.2","request":1}', False),
    ('{"version":"0.6.2","request":2}', None, False),
    ('{"version":"0.6.2","request":true}', None, False),
    ('{"version":"0.6.2","request":0}', None, False),
    ('{"version":"0.6.2"}', None, False),
    ('{"version":"0.6.3","request":1}', None, False),
    ('{"version":"v0.6.2","request":1}', None, False),
    ('{"version":"0.6.2","request":1,"skip":true}', None, False),
])
def test_exact_release_plan_parser(tmp_path, plan, previous, ok):
    plan_step = next(step for step in _workflow()['jobs']['build']['steps'] if step.get('id') == 'plan')
    python = plan_step['run'].split("<<'PYPLAN'\n", 1)[1].split('\nPYPLAN', 1)[0]
    (tmp_path / '.github').mkdir()
    (tmp_path / '.github' / 'release-plan.json').write_text(plan)
    (tmp_path / 'pyproject.toml').write_text('[project]\nname="fikus"\nversion="0.6.2"\n')
    (tmp_path / 'CHANGELOG.md').write_text('## [0.6.2] - 2026-12-04\n\n- Fix.\n\n## [0.6.1] - 2026-11-28\nOlder.\n')
    (tmp_path / 'CITATION.cff').write_text('version: 0.6.2\n')
    output = tmp_path / 'github-output'
    env = {'GITHUB_OUTPUT': str(output)}
    if previous is not None:
        env['PREVIOUS_PLAN'] = previous
    result = subprocess.run([sys.executable, '-c', python], cwd=tmp_path,
                            env=env, capture_output=True, text=True)
    assert (result.returncode == 0) == ok, result.stderr
    if ok:
        assert output.read_text() == 'version=0.6.2\ntag=v0.6.2\n'
        assert (tmp_path / 'release-notes.md').read_text() == '- Fix.\n'
    else:
        assert not output.exists()

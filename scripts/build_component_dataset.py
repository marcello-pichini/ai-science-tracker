"""Package a standalone public dataset and its source information for distribution."""
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = 'https://aisciencetracker.org/'
COMPONENTS = {
    'discoveries': ('AI Science Tracker Discoveries', '', 'cc-by-4.0',
                    ['data/discoveries.json', 'data/discoveries.csv'],
                    'Scientific results enabled by AI, with original sources and editorial assessments.'),
    'ai-models': ('AI Science Tracker Models', 'models.html', 'cc-by-4.0',
                  ['data/models.json', 'data/model-progress.json'],
                  'Selected model releases and progress metrics. Attribute [Epoch AI](https://epoch.ai/data/ai-models) '
                  'under CC BY 4.0. AI Science Tracker selects entries and links releases to catalog findings. '
                  'The two files have overlapping coverage and use separate schemas.'),
    'math-attack': ('AI Science Tracker Math Attack', 'open-problems.html', 'other',
                    ['data/open-problems.json'],
                    'Status counts and result links from [Left to Solve](https://lefttosolve.com/) and '
                    '[P = NP?](https://pequalnp.com/). Neither source states a licence; each keeps its own terms, and the copy holds only status counts, titles and links. Outcomes follow the original '
                    'trackers, including provisional outcomes and statements later marked misstated.'),
}


def build(kind, output):
    title, page, license_id, paths, description = COMPONENTS[kind]
    output.mkdir(parents=True, exist_ok=False)
    for name in paths:
        shutil.copyfile(ROOT / name, output / Path(name).name)
    if kind == 'math-attack':
        source = json.loads((ROOT / paths[0]).read_text())
        names = ('id', 'outcome', 'polarity', 'date', 'handle', 'agent', 'model', 'pr')
        results = []
        for entry in source['result_files']:
            month = json.loads((ROOT / entry['file']).read_text())
            for row in month['rows']:
                record = dict(zip(month['fields'], row))
                results.append({name: record[name] for name in names})
        (output / 'results.json').write_text(json.dumps(results, ensure_ascii=False) + '\n')
        summary = {key: source[key] for key in ('updated', 'history', 'results_total')}
        summary['sources'] = {
            key: {field: value[field] for field in ('name', 'url', 'counts')}
            for key, value in source['sources'].items()
        }
        summary['result_file'] = 'results.json'
        (output / 'open-problems.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
    card = (f'---\npretty_name: {title}\nlicense: {license_id}\n---\n\n# {title}\n\n'
            f'{description}\n\nExplore the data on [AI Science Tracker]({SITE + page}).\n')
    (output / 'README.md').write_text(card)
    checksums = ''.join(f'{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n'
                        for path in sorted(output.iterdir()))
    (output / 'content.sha256').write_text(checksums)
    return hashlib.sha256(checksums.encode()).hexdigest()[:16]


if __name__ == '__main__':
    print(build(sys.argv[1], Path(sys.argv[2])))

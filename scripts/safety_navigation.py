"""Add the pilot link to English HTML at packaging and preview time only."""

import re


CORE_DOSSIERS = {
    'ai-alignment-dossier.html': (
        'Alignment', 'What does a higher reward teach a model?',
        'Compare preference ratings, reward scores and performance on new tasks. See what each test can tell us about AI alignment.'),
    'ai-deception-dossier.html': (
        'Deception and scheming', 'When is a wrong answer evidence of deception?',
        'Examine experiments on selective failures and hidden behavior. Learn how the test design affects what we can infer about intent.'),
    'ai-safeguards-dossier.html': (
        'Safeguards', 'What do safety filters miss or block by mistake?',
        'Compare refusals of harmless requests with failures to stop unsafe replies. Explore how the results vary across languages and judges.'),
    'ai-oversight-dossier.html': (
        'Interpretability and oversight', 'Can a supervisor catch a mistake?',
        'Compare evidence from model internals, critiques and debate. See how access to evidence changes the accuracy of human and model judges.'),
    'ai-control-dossier.html': (
        'Control and autonomy', 'When can people interrupt an autonomous system?',
        'Explore tests of AI agents, monitoring and intervention. See which assumptions limit what simulated tasks can tell us about control.'),
}


COVER_ALT = {
    'ai-alignment-dossier.html': 'A surveying instrument aimed at a target on a distant hill.',
    'ai-deception-dossier.html': 'A clockwork chameleon among oak leaves.',
    'ai-safeguards-dossier.html': 'A stack of fine sieves separating stones by size.',
    'ai-oversight-dossier.html': 'A magnifying glass over the gears of a pocket watch.',
    'ai-control-dossier.html': 'A lever above the toothed wheel of a mechanical brake.',
    'ai-safety-dossier.html': 'A balance weighing a microchip against an open book.',
}


def cover_path(path):
    return '/assets/dossiers/' + path.removesuffix('-dossier.html')


def dossier_image(path, *, thumbnail=False):
    base = cover_path(path)
    alt = '' if thumbnail else COVER_ALT[path]
    classes = 'dossier-thumb' if thumbnail else 'dossier-cover dossier-thumb'
    sizes = ('(max-width:600px) calc(100vw - 4rem), (max-width:1100px) 45vw, 530px'
             if thumbnail else '(max-width:760px) calc(100vw - 2rem), 720px')
    return (f'<img class="{classes}" src="{base}.webp" srcset="{base}-600.webp 600w, {base}.webp 1200w" '
            f'sizes="{sizes}" alt="{alt}" width="1200" height="630" loading="lazy" decoding="async">')


def safety_dossiers():
    core = ''.join(f'<article class="pannello">{dossier_image(path, thumbnail=True)}<h3><a href="{path}">{label}</a></h3>'
                   f'<p>{question}</p></article>' for path, (label, question, _) in CORE_DOSSIERS.items())
    return ('<section class="sez" aria-labelledby="safety-dossiers"><div class="wrap">'
            '<h2 id="safety-dossiers">AI Safety dossiers</h2>'
            f'<div class="dossier-grid">{core}'
            '<article class="pannello"><a href="ai-safety-dossier.html" aria-label="AI in everyday decisions">'
            + dossier_image('ai-safety-dossier.html', thumbnail=True) + '</a><h3>AI in everyday decisions</h3>'
            '<p><a href="ai-safety-dossier.html">Overview</a> · <a href="ai-safety-dossier.html#synthetic-media">Synthetic media</a> · '
            '<a href="ai-safety-dossier.html#decisions">Health</a> · '
            '<a href="ai-safety-dossier.html#work">Work</a> · '
            '<a href="ai-safety-dossier.html#learning">Learning</a></p></article></div></div></section>')


def safety_navigation(text, prefix=''):
    def add(match):
        menu = match.group()
        if 'ai-safety.html' in menu:
            return menu
        marker = '<details class="nav-group"><summary>Analysis</summary>'
        return menu.replace(marker, f'<a href="{prefix}ai-safety.html">AI Safety</a>' + marker, 1)

    # Only the English artifact has these collection links.
    if 'id="models-security"' in text and 'id="safety-dossiers"' not in text:
        marker = '<section class="sez" aria-labelledby="models-security">'
        text = text.replace(marker, safety_dossiers() + marker, 1)
        marker = '<a href="#models-security">'
        text = text.replace(marker, '<a href="#safety-dossiers">AI Safety</a> ' + marker, 1)
    if 'id="scientific-dataset"' in text and 'id="safety-dataset"' not in text:
        marker = '<h2 id="scientific-dataset">'
        section = """<h2 id="safety-dataset">AI Safety dataset</h2>
      <p><a href="ai-safety.html">Explore the evidence</a> · <a href="data/ai-safety.csv">CSV</a> · <a href="data/ai-safety.json">JSON</a> · <a href="api/v1/ai-safety/index.json">API</a> · <a href="#safety-archives">Mirrors and DOIs</a></p>
      <p>Read <a href="api/v1/ai-safety/claims/asc-001.json">one claim in JSON</a> for the result, its limitation and the original study. Replace <code>asc-001</code> with any claim ID from the API.</p>
      """
        text = text.replace(marker, section + marker, 1)
        # AI Safety is added at packaging time and has a separate snapshot index.
        text = text.replace('Current counts require the component manifest; the downloads',
                            'Current component counts require the manifest; AI Safety has its own index. The downloads', 1)
        text = text.replace('every current collection JSON and CSV. Each archived component',
                            'the files it lists. The <a href="api/v1/ai-safety/index.json">AI Safety index</a> identifies its separate snapshot and files. Each archived component', 1)
        text = text.replace('The separate component manifest covers all collection files with exact-byte hashes.',
                            'The separate component manifest covers the collection files it lists with exact-byte hashes; AI Safety uses its own index.', 1)
        table = '<table aria-labelledby="published-datasets">'
        row = """
            <tr id="safety-archives">
              <th scope="row"><a href="#safety-dataset">AI Safety</a></th>
              <td><a href="https://huggingface.co/datasets/marcello-pichini/ai-safety-research">Hugging Face</a></td>
              <td><a href="https://www.kaggle.com/datasets/marcellopichini/ai-safety-research">Kaggle</a><br><a href="https://www.kaggle.com/datasets/marcellopichini/ai-safety-research/versions/2">v2 · 19 Dec 2026</a></td>
              <td><a href="https://doi.org/10.5281/zenodo.25410932">Concept DOI</a><br><a href="https://doi.org/10.5281/zenodo.25428396">DOI · 19 Dec 2026</a><br><a href="https://doi.org/10.5281/zenodo.25410933">Pilot DOI · 18 Dec 2026</a></td>
            </tr>"""
        before, start, after = text.partition(table)
        if start:
            text = before + start + after.replace('<tbody>', '<tbody>' + row, 1)
    return re.sub(r'<nav class="menu" id="site-nav"[^>]*>.*?</nav>', add, text, count=1, flags=re.S)

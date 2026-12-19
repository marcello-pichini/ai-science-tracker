"""Add the pilot link to English HTML at packaging and preview time only."""

import re


def safety_navigation(text, prefix=''):
    def add(match):
        menu = match.group()
        if 'ai-safety.html' in menu:
            return menu
        marker = '<details class="nav-group"><summary>Analysis</summary>'
        return menu.replace(marker, f'<a href="{prefix}ai-safety.html">AI Safety</a>' + marker, 1)

    # Only the English artifact has these collection links.
    if 'id="models-security"' in text and 'href="ai-safety-dossier.html"' not in text:
        marker = '<h2 id="models-security">Models and software security</h2>'
        text = text.replace(marker, marker + '<p><a href="ai-safety-dossier.html">AI Safety dossier</a> · '
                            'When do model tests predict outcomes for people?</p>', 1)
    if 'id="scientific-dataset"' in text and 'id="safety-dataset"' not in text:
        marker = '<h2 id="scientific-dataset">'
        section = """<h2 id="safety-dataset">AI Safety dataset</h2>
      <p><a href="ai-safety.html">Explore the evidence</a> · <a href="data/ai-safety.csv">CSV</a> · <a href="data/ai-safety.json">JSON</a> · <a href="api/v1/ai-safety/index.json">API</a> · <a href="#safety-archives">Mirrors and DOIs</a></p>
      <p>Read <a href="api/v1/ai-safety/claims/asc-001.json">one claim in JSON</a> for the result, its limitation and the original study. Replace <code>asc-001</code> with any claim ID from the API.</p>
      """
        text = text.replace(marker, section + marker, 1)
        table = '<table aria-labelledby="published-datasets">'
        row = """
            <tr id="safety-archives">
              <th scope="row"><a href="#safety-dataset">AI Safety</a></th>
              <td><a href="https://huggingface.co/datasets/marcello-pichini/ai-safety-research">Hugging Face</a></td>
              <td><a href="https://www.kaggle.com/datasets/marcellopichini/ai-safety-research">Kaggle</a><br><a href="https://www.kaggle.com/datasets/marcellopichini/ai-safety-research/versions/2">v2 · 19 Dec 2026</a></td>
              <td><a href="https://doi.org/10.5281/zenodo.25428396">DOI · 19 Dec 2026</a><br><a href="https://doi.org/10.5281/zenodo.25410933">Pilot DOI · 18 Dec 2026</a></td>
            </tr>"""
        before, start, after = text.partition(table)
        if start:
            text = before + start + after.replace('<tbody>', '<tbody>' + row, 1)
    return re.sub(r'<nav class="menu" id="site-nav"[^>]*>.*?</nav>', add, text, count=1, flags=re.S)

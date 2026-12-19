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
        text = text.replace('<h2 id="scientific-dataset">', '<h2 id="safety-dataset">AI Safety dataset</h2>'
                            '<p><a href="ai-safety.html">Explore the evidence</a> · '
                            '<a href="data/ai-safety.csv">CSV</a> · <a href="data/ai-safety.json">JSON</a> · '
                            '<a href="api/v1/ai-safety/index.json">API</a></p><h2 id="scientific-dataset">', 1)
    return re.sub(r'<nav class="menu" id="site-nav"[^>]*>.*?</nav>', add, text, count=1, flags=re.S)

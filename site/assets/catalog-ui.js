/* Shared source explanations, correction drafts and descriptive catalog metrics. */
globalThis.AST_t ||= (en, vars) => {
  const table = globalThis.AST_MESSAGES;
  let s = table && Object.prototype.hasOwnProperty.call(table, en) && typeof table[en] === 'string' ? table[en] : en;
  if (vars) for (const key of Object.keys(vars)) s = s.split('{' + key + '}').join(String(vars[key]));
  return s;
};
// Generated from data/share-paths.json by generate_share.py.
const shareSlugs = Object.freeze({
  "2020-01-interpretable-multi-omics-machine-learning-reveals-unexpected-drug-mechanisms-in-huntington-disease-models": "huntington-drug-effects",
  "2020-05-prognostic-significance-of-immune-cell-populations-identified-by-machi": "colorectal-immunity",
  "2020-10-2019-novel-coronavirus-infected-pneumonia-on-ct-a-feasibility-stud": "pneumonia-ct",
  "2021-01-a-novel-approach-for-predicting-atrial-fibrillation-recurrence-after-a": "af-recurrence",
  "2021-02-biological-activity-profile-modeling-identifies-sars-cov-2-antiviral-leads": "antiviral-leads",
  "2021-04-the-caresses-randomised-controlled-trial-exploring-the-health-rel": "caresses",
  "2021-08-deep-learning-designs-abiotic-miniproteins-that-improve-antisense-oligonucleotide-nuclear-delivery": "miniprotein-delivery",
  "2021-12-a-clinical-prognostic-model-based-on-machine-learning-from-the-fondazi": "mcl0208",
  "2022-01-machine-learned-multiscale-simulations-reveal-lipid-dependent-ras-organization-at-membranes": "ras-membranes",
  "2022-02-machine-learning-guided-screening-identifies-bcl-2-family-inhibitors-is20-and-is21": "bcl2-inhibitors",
  "2022-03-a-prospective-multicenter-validation-study-of-a-machine-learning-algor": "dementia-eeg",
  "2022-03-diagnosis-of-covid-19-cases-from-chest-x-ray-images-using-deep-neural": "covid-xrays",
  "2022-03-machine-learning-selection-uncovers-plant-enzymes-for-alkaloid-pathway-branches": "plant-alkaloids",
  "2022-04-the-diagnostic-and-predictive-significance-of-immune-related-genes-and": "iga-nephropathy",
  "2022-06-multimodal-data-integration-using-machine-learning-improves-risk": "ovarian-risk",
  "2022-07-flashida-enables-intelligent-data-acquisition-for-top-down-proteomics-to-boost-proteofor": "flashida",
  "2022-07-scaffolding-functional-sites-hallucination-inpainting": "protein-scaffolds",
  "2022-08-atlas-boosted-decision-trees-enable-first-observation-of-triple-w-boson-production": "triple-w-bosons",
  "2022-08-experimental-demonstration-of-adversarial-examples-in-learning-topological-phases": "topological-phases",
  "2022-08-machine-learning-generates-active-daunomycin-binding-synthetic-nucleic-acid-polymers-outside-selected-sequence-families": "synthetic-dna-binding",
  "2022-09-identification-of-pyroptosis-related-lncrna-signature-and-ac005253-1-as": "prostate-lncrna",
  "2022-09-improving-breast-cancer-diagnostics-with-deep-learning-for-mri": "breast-mri",
  "2022-09-mimal-predicts-and-experimentally-validates-five-yeast-gene-functions-from-proteinmetabolite-profiles": "mimal-yeast",
  "2022-09-the-predictive-role-of-subcutaneous-adipose-tissue-in-the-pathogenesis": "sleep-apnoea",
  "2022-10-bionic-links-the-natural-product-np329-to-yeast-cell-wall-biogenesis-and-1-6-glucan-synthesis": "bionic-np329",
  "2022-10-machine-learning-screening-finds-previously-unreported-antibacterial-compounds-active-against-burkholderia-and-eskape-pathogens": "antibacterial-screen",
  "2022-11-machine-learning-guided-pbmc-proteomics-identifies-sle-diagnosis-and-activity-biomarker-panels": "lupus-biomarkers",
  "2022-12-unsupervised-seismic-clustering-reveals-distinct-drainage-signals-at-gornergletscher": "glacier-drainage",
  "2023-02-renalase-identified-by-machine-learning-methods-as-a-novel-independent": "renalase",
  "2023-03-adaptive-learning-finds-higher-activity-fenc-oxygen-reduction-catalysts": "fenc-catalysts",
  "2023-04-machine-learning-screening-yields-novel-potent-acetylcholinesterase-and-butyrylcholinesterase-inhibitors": "cholinesterase-inhibitors",
  "2023-04-sample-to-answer-platform-for-the-clinical-evaluation-of-covid-19": "covid-phone-assay",
  "2023-05-adaptive-content-tuning-of-social-network-digital-health-interventions-u": "health-messaging",
  "2023-06-alphafold-assisted-structural-clustering-discovers-new-deaminase-functions-and-compact-base-editing-enzymes": "deaminase-families",
  "2023-06-atlas-graph-neural-network-enables-first-observation-of-four-top-quark-production": "four-top-quarks",
  "2023-06-sequence-conditioned-cogmol-designs-sars-cov-2-spike-and-main-protease-inhibitors": "cogmol",
  "2023-07-cms-makes-the-first-hadron-collider-observation-of-boosted-zcc-decay": "boosted-zcc",
  "2023-07-machine-learning-analysis-of-plasma-metabolomic-fingerprints-yields-a-21-metabolite-gastric-cancer-panel-validated-across-multicentre-cohorts": "gastric-cancer-panel",
  "2023-07-ovarian-recurrence-risk-assessment-using-machine-learning-clinical-infor": "ovarian-recurrence",
  "2023-10-predicting-the-performance-of-functional-materials-composed-of-polymer": "polymer-properties",
  "2023-12-machine-learning-discovers-d-amino-acid-mixtures-that-boost-anti-biofilm-antibiotic-cocktails": "biofilm-mixtures",
  "2023-12-machine-learning-identifies-bacterial-strains-and-combinations-that-reduce-pathogen-colonization-in-arabidopsis": "arabidopsis-colonization",
  "2024-01-a-computational-model-of-circrna-associated-diseases-based": "circrna",
  "2024-01-alphafold-multimer-guided-experiments-corroborate-six-novel-human-protein-interfaces": "human-interfaces",
  "2024-01-machine-learning-models-identify-carbon-source-dependent-metabolic-reactions-that-control-escherichia-coli-growth": "carbon-sources",
  "2024-02-machine-learning-x-ray-analysis-provides-bulk-evidence-for-a-bragg-glass-phase-in-pdxerte3": "bragg-glass",
  "2024-03-ai-ranked-sars-cov-2-protein-interactions-guide-discovery-of-an-nsp10nsp16-inhibitor": "nsp-inhibitor",
  "2024-03-an-ml-generated-mine-homolog-restores-bacterial-cell-division-patterning-in-vivo": "mine-homolog",
  "2024-03-predictors-of-flares-in-recent-onset-psoriatic-arthritis-results": "arthritis-flares",
  "2024-03-targeting-protein-ligand-neosurfaces-using-a-generalizable-deep-learni": "ligand-neosurfaces",
  "2024-04-ai-resolution-of-tonic-concentrations-of-highly-similar-neurotransmitters-using-voltammetry-a": "neurotransmitter-signals",
  "2024-06-alphafold2-structures-guide-prospective-ligand-discovery": "alphafold-ligands",
  "2024-06-deep-learning-enabled-antibiotic-discovery-through-molecular-de-extinc": "molecular-deextinction",
  "2024-07-nucleotide-dependency-analysis-of-dna-language-models-reveals-genomic-functional-elements-9f83ee95": "dna-language-models",
  "2024-10-pilot-deployment-of-a-machine-learning-enhanced-prediction-of-nee": "shockmatrix",
  "2024-11-developing-predictive-models-for-residual-back-pain-after-percutaneous-vertebr": "vertebral-pain",
  "2024-11-modulation-of-iron-metabolism-by-new-chemicals-interacting-with-the-iron-regulatory-system-719429e5": "iron-regulation",
  "2024-12-deep-learning-identifies-externally-replicated-fast-and-slow-cognitive-progressor-groups-in-early-alzheimer-dementia": "alzheimer-progression",
  "2025-01-machine-learning-guided-cell-free-engineering-creates-specialized-amide-synthetases-for-pharmaceutical-molecules": "amide-synthetases",
  "2025-02-protgps-reveals-sequence-signals-that-direct-proteins-to-subcellular-compartments": "protgps",
  "2025-04-alphafold-structure-analysis-helps-reveal-phgdh-transcriptional-activity-linked-to-alzheimers-amyloid-pathology": "phgdh-alzheimer",
  "2025-04-esm-ezy-mining-identifies-multicopper-oxidases-and-asparaginases-with-experimentally-improved-catalytic-properties": "esm-ezy",
  "2025-06-deep-learning-predicts-onset-acceleration-of-38-age-associated-di": "disease-onset",
  "2025-07-prediction-of-cell-states-and-key-transcription-factors-of-the-human-cornea-through-integrated-singl-9c9b928c": "cornea-cell-states",
  "2025-08-development-and-validation-of-a-deep-learning-model-for-early-det": "retinopathy-screen",
  "2025-09-label-free-machine-learning-assisted-impedance-assessment-of-basophil-ac": "basophil-impedance",
  "2025-10-prot-vae-designs-synthetic-enzymes-with-measured-activity-and-high-temperature-stability": "prot-vae",
  "2025-11-evo-genomic-language-model-designs-functional-toxin-antitoxin-and-anti-crispr-systems": "evo-genomics",
  "2025-12-development-and-external-validation-of-a-non-invasive-early-gesta": "gestational-diabetes",
  "2026-03-ai-assisted-work-proves-a-latin-square-imbalance-bound-with-optimal-examples-through-order-52": "latin-square-bound",
  "2026-03-prospective-multicentre-study-combines-ev-protein-biomarkers-and-machine-learning-for-preclinical-oesophageal-cancer-detection": "oesophageal-screen",
  "2026-04-ai-guided-design-enables-e-coli-ribosomal-proteins-without-isoleucine": "ribosomal-proteins",
  "2026-04-metgenx-annotates-two-previously-uncharacterized-metabolites-in-mouse-liver": "metgenx",
  "2026-04-reinforcement-learning-based-automated-anesthesia-system-for-gastrointestinal": "endoscopy-anesthesia",
  "2026-06-ai-designed-bacterial-anti-defense-proteins-enable-phage-infection-and-plasmid-retention": "bacterial-defense",
  "2026-06-deep-learning-network-tailored-microenvironment-matching-of-4d-bioprinting-bioactive-scaffolds-for-bone-regeneration": "bone-scaffolds",
  "2026-07-ai-guided-proof-search-solves-five-open-problems-in-banach-space-theory": "banach-spaces",
  "2026-07-neuropact-efficient-detection-of-epileptic-drop-attacks-from-eeg": "neuropact",
  "2026-08-a-habitat-imaging-based-radiomics-and-deep-learning-fusion-for-pr": "breast-invasion",
  "2026-08-an-ensemble-model-approach-for-identifying-pulmonary-tuberculosis": "tb-detection",
  "2026-08-automated-microbial-recognition-from-gram-stained-micrographs-via-cnn-and-metadata-decision-support": "gram-stain",
  "2026-08-the-impact-of-artificial-intelligence-based-clinical-training-on-burnout-among-practitioners-tr": "training-burnout",
  "2026-09-ai-discovered-proof-resolves-the-komlos-vector-balancing-conjecture": "komlos-bound",
  "2026-09-development-and-validation-of-a-habitat-based-radiomics-fusion-mo": "lung-immunotherapy",
  "2026-09-gpt-6-astra-finds-a-counting-proof-of-the-erdossos-tree-embedding-conjecture": "erdos-sos",
  "2026-10-ai-assisted-proof-establishes-a-dimension-independent-kls-isoperimetric-bound": "kls-bound",
  "2026-10-astra-assisted-gauge-invariant-lattice-fermion-measure": "lattice-fermions",
  "2026-10-carbon-aware-electric-vehicle-routing-problem-with-decision-focused-lear": "ev-routing",
  "2026-10-claude-discovers-algorithms-that-refute-the-3sum-and-apsp-time-complexity-hypotheses": "3sum-apsp",
  "2026-10-deep-learning-reconstruction-combined-with-contrast-enhancement-boost-improves": "low-dose-ctpa",
  "2026-10-design-and-validation-of-a-robotic-knee-exoskeleton-with-musculos": "knee-exoskeleton",
  "2026-10-generative-design-and-graph-neural-network-screening-of-novel-bimetallic-alloy-catalysts-for-the-hydrogen-evolution-reaction": "hydrogen-catalysts",
  "2026-10-gpt-6-astra-proves-a-linear-coloring-bound-for-graphs-excluding-clique-minors": "clique-minors",
  "2026-10-gpt-6-astra-resolves-the-spectral-isometry-conjecture-for-arbitrary-unital-c-algebras": "spectral-isometry",
  "2026-10-gpt-6-pro-proves-an-optimal-anticoncentration-bound-for-polynomial-littlewoodofford-inequalities": "littlewood-offord",
  "2026-10-hoag-type-galaxies-a-photometric-study-of-the-cores-and-rings-of-thirty-systems-from-the-desi-l": "hoag-galaxies",
  "2026-10-mobile-ai-assisted-oral-lesion-triage-for-community-oral-cancer-screenin": "oral-lesion-triage",
  "2026-10-peddx-an-end-to-end-deep-learning-framework-for-pediatric-posteri": "peddx",
  "2026-10-pinal-designs-functional-proteins-from-natural-language-descriptions": "pinal",
  "2026-10-real-time-reinforcement-learning-on-coupling-correction": "coupling-correction",
  "2026-10-validation-of-a-deep-neural-network-workflow-for-fully-automated": "dicentric-analysis",
  "2026-10-viral-host-assignment-across-the-tree-of-life-with-vhamster": "vhamster",
  "2026-11-decomposing-earth-embeddings-with-sparse-autoencoders": "earth-embeddings",
  "2026-11-deltacata-guides-methyltransferase-engineering-for-icaritin-synthesis": "deltacata",
  "2026-11-detecting-and-explaining-robot-policy-failures-from-sparse-internal-feat": "robot-failures",
  "2026-11-discovering-formally-verified-quantum-programs-with-ai": "quantum-programs",
  "2026-11-factored-neural-representations-reduce-forgetting-in-controlled-fine-tuning-experiments": "factored-finetuning",
  "2026-11-glyph-an-interpretability-engine-for-ai-driven-scientific-discovery": "glyph",
  "2026-11-gpt-astra-free-hyperplane-arrangement-without-lattice": "hyperplane-arrangements",
  "2026-11-grounded-but-not-immune-confirmation-bias-in-agent-as-a-judge": "judge-bias",
  "2026-11-hlo-amp-transfers-object-aware-motion-priors-to-humanoid-box-handling": "hlo-amp",
  "2026-11-mapping-the-phase-space-of-cubic-chiral-semiconductors-high-throughput-search-stability-and-prototyp-fbd25bb3": "chiral-semiconductors",
  "2026-11-mass-producing-training-data-with-surprising-side-effects": "training-side-effects",
  "2026-11-pixels-over-symbols-sensory-realism-improves-behavioral-alignment-in-models-of-cognit": "sensory-realism",
  "2026-11-prism-primitive-routing-via-in-context-skill-mixing-for-retentive-vla-ad": "prism-routing",
  "2026-11-scaling-laws-in-machine-learning-on-non-ideal-experimental-data-enable-i": "cooling-coatings",
  "2026-11-scamworld-documents-a-recognition-to-action-gap-in-web-agent-fraud-scenarios": "scamworld",
  "2026-11-simulation-driven-approach-for-occlusion-based-non-line-of-sight-detec": "occlusion-lidar",
  "2026-11-study-automatic-assistance-to-reduce-information-overload-during-software-issue-report-understanding": "issue-reports",
  "2026-11-study-heads-that-write-not-just-point-image-retrieval-heads-in-vision-language-models": "image-retrieval-heads",
  "2026-11-study-same-answer-different-future-dissociating-belief-content-and-evidence-weight-in-language-models": "belief-updates",
  "2026-11-task-tampering-cases-expose-gaps-in-indirect-prompt-injection-defenses": "task-tampering",
  "2026-11-the-memory-trap-language-agents-overgeneralize-from-benign-interactions": "memory-trap",
  "2026-12-llm-agents-fast-radio-burst-dispersion-measure-models": "radio-burst-dispersion",
  "2026-12-whole-blood-signature-intervertebral-disc-degeneration-cyp27a1": "disc-degeneration"
});
globalThis.CatalogUI = {
  shareSlug(id) {
    return encodeURIComponent(Object.hasOwn(shareSlugs, id) ? shareSlugs[id] : id);
  },
  // Semicolons separate organizations; commas and conjunctions can belong to a name.
  // Shared output guards: escape text for HTML, keep only http(s) links (record URLs are not trusted as markup).
  esc: value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),
  httpUrls(urls) {
    return (urls || []).filter(url => { try { return ['http:', 'https:'].includes(new URL(url).protocol); } catch { return false; } });
  },
  leadOrganization(name) { return name.split(';')[0].trim(); },
  messages: null,
  // Optional {id: {title, archived}} supplied by a host page that holds the whole catalog; links fall back to the id.
  recordTitles: null,
  dateLocale: globalThis.AST_INTL_LOCALE || 'en-GB',
  t(en, vars) {
    const table = this.messages || globalThis.AST_MESSAGES;
    let s = table && Object.prototype.hasOwnProperty.call(table, en) && typeof table[en] === 'string' ? table[en] : en;
    if (vars) for (const key of Object.keys(vars)) s = s.split('{' + key + '}').join(String(vars[key]));
    return s;
  },
  sitePath(path) {
    const root = globalThis.AST_SITE_ROOT || '';
    return /^(share|profiles|data|api|og)\//.test(path) ? root + path : path;
  },
  // Validation follows the catalog test category; definitions and precedence are in methodology.html.
  testLevels: {'not reported':1, 'retrospective or benchmark':2, 'direct test':3, 'prospective or independent check':4, 'replication or operational use':5},
  // Relevance 20-100: mean of the three subscores x 20, but never more than one level above the evidence (validation + 1) x 20.
  score(record) {
    const r = record.relevance;
    return Math.min(Math.round((r.impact + r.validation + r.novelty) / 3 * 20), (r.validation + 1) * 20);
  },
  citationLine(record) {
    const c = record.citation;
    if (!c || !Number.isSafeInteger(c.cited_by) || c.cited_by < 0 ||
        !Number.isFinite(c.percentile) || c.percentile < 0 || c.percentile > 100 ||
        typeof c.top_1 !== 'boolean' || typeof c.top_10 !== 'boolean') return '';
    const esc = this.esc;
    const band = c.top_1 ? this.t('in the top 1%') : c.top_10 ? this.t('in the top 10%') : this.t('at percentile {n}', {n: Math.round(c.percentile)});
    const checked = /^\d{4}-\d{2}-\d{2}$/.test(c.checked || '') && !Number.isNaN(Date.parse(c.checked));
    const asOf = checked ? this.t('as of {date}', {date: new Intl.DateTimeFormat(this.dateLocale || 'en-GB', {day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}).format(new Date(c.checked + 'T12:00:00Z'))}) : this.t('snapshot date unavailable');
    const source = /^10\.\d{4,9}\/\S+$/.test(c.doi || '')
      ? `<a href="${esc('https://openalex.org/works?filter=doi:' + encodeURIComponent(c.doi))}" rel="noopener">${this.t('OpenAlex work metrics')}</a>` : 'OpenAlex';
    return `<p>${this.t('Citations:')} ${band} ${this.t('of works of the same type, year and subfield')} (${source}, ${esc(c.cited_by.toLocaleString(this.dateLocale || 'en-GB'))} ${this.t(new Intl.PluralRules(this.dateLocale || 'en-GB').select(c.cited_by) === 'one' ? 'citation' : 'citations')}; ${asOf}). ${this.t('Attention, not a measure of correctness; not part of the score.')}</p>`;
  },
  // Same rule as scripts/evidence_levels.py abstract_only(): the review scope says the full text was not read and names no Methods reading.
  abstractOnly(record) {
    const scope = String(record.source_review?.scope || '');
    return /\bfull[- ]?text (?:was )?not (?:accessed|read|reviewed)\b/i.test(scope) && !/\bMethods\b/.test(scope);
  },
  sourceStatus(record) {
    if (record.verification_status !== 'verified') return this.t('Needs source check');
    return this.abstractOnly(record) ? this.t('Source checked (abstract only)') : this.t('Source checked');
  },
  sourceBadge(record) {
    return `<p class="source-status"><b>${this.t('Editorial check:')}</b> ${this.t('{text}.', {text: this.sourceStatus(record)})}</p>`;
  },
  sourceLinks(record) {
    const esc = this.esc;
    const {source_url: source, paper_url: paper, source_type: type} = record;
    const publication = record.evidence?.publication_status;
    const isPreprint = url => /^https?:\/\/(?:(?:[\w-]+\.)*(?:arxiv\.org|biorxiv\.org|medrxiv\.org|researchsquare\.com|chemrxiv\.org|preprints\.org|preprints\.jmir\.org|ssrn\.com)\/|(?:www\.)?osf\.io\/preprints\/|(?:www\.)?cambridge\.org\/engage\/|(?:dx\.)?doi\.org\/(?:10\.48550\/arxiv\.|10\.(?:1101|64898)\/\d{4}\.\d{2}\.\d{2}\.|10\.21203\/rs\.|10\.26434\/chemrxiv|10\.2139\/ssrn\.|10\.20944\/preprints|10\.2196\/preprints\.|10\.31219\/osf\.))/i.test(url || '');
    // A repository deposit is not the journal's published version, whatever the record's publication status.
    const isDeposit = url => /^https?:\/\/(?:(?:[\w-]+\.)*zenodo\.org\/|(?:dx\.)?doi\.org\/10\.5281\/zenodo\.)/i.test(url || '');
    const scholarly = (url, other) => {
      if (isPreprint(url) || (publication === 'Preprint' && !isPreprint(other))) return this.t('Preprint');
      if (publication === 'Peer-reviewed paper' && !isDeposit(url)) return this.t('Published article');
      return this.t('Scientific article');
    };
    const links = [];
    if (source) {
      let label = this.t('Discovery source');
      if (type === 'paper' || source === paper) label = scholarly(source, paper);
      else if (type === 'press release') label = this.t('Press release');
      else if (type === 'blog') label = this.t('Blog post');
      links.push([source, label]);
    }
    if (paper && paper !== source) links.push([paper, scholarly(paper, type === 'paper' ? source : '')]);
    // The same address is shown once; links that still share a label are told apart by where they lead.
    const shown = this.uniqueLinks(links.filter(([url]) => this.httpUrls([url]).length));
    this.tellApart(shown);
    return shown.map(([url, label]) => `<a href="${esc(this.doiLink(url))}" rel="noopener">${esc(label)}</a>`).join('');
  },
  uniqueLinks(links) {
    const key = url => this.doiLink(url).replace(/#.*$/, '').replace(/\/+$/, '').toLowerCase();
    return links.filter(([url], index, all) => all.findIndex(([other]) => key(other) === key(url)) === index);
  },
  // Where a link leads: a file type, a version, or the host. Used only to tell equal labels apart.
  linkWhere(url) {
    const link = this.doiLink(url);
    if (/\.pdf(?:$|[?#])|\/pdf\//i.test(link)) return 'PDF';
    // A version is the last path segment (/v2) or glued to a numeric identifier (2401.12345v2), never a DOI suffix such as adv7924 or a /v17/ volume.
    const version = link.match(/(?:\/|\d)v(\d+)\/?(?:[?#]|$)/i);
    if (version) return `${/^https?:\/\/(?:www\.)?arxiv\.org\//i.test(link) ? 'arXiv ' : ''}v${version[1]}`;
    return this.linkHost(link);
  },
  linkHost(link) {
    const host = ((link.match(/^https?:\/\/(?:www\.)?([^/]+)/i) || [])[1] || '').toLowerCase();
    if (host === 'arxiv.org') return /\/html\//i.test(link) ? 'arXiv HTML' : 'arXiv';
    return {'doi.org': 'DOI', 'pubmed.ncbi.nlm.nih.gov': 'PubMed', 'pmc.ncbi.nlm.nih.gov': 'PMC', 'europepmc.org': 'Europe PMC'}[host] || host;
  },
  // Adds a suffix to every link whose label another link shares; equal suffixes also name the host
  // ("v1, DOI" and "v1, researchsquare.com"); only a repeat after that is numbered.
  tellApart(links) {
    const repeated = labels => labels.filter(label => labels.indexOf(label) !== labels.lastIndexOf(label));
    const duplicated = repeated(links.map(link => link[1]));
    const parts = links.map(([url, label]) => duplicated.includes(label) ? [label, this.linkWhere(url)] : [label]);
    const same = repeated(parts.map(part => part.join('|')));
    parts.forEach((part, i) => {
      const host = this.linkHost(this.doiLink(links[i][0])).replace(/^arXiv ?/, '');
      if (part[1] && same.includes(part.join('|')) && host && !part[1].includes(host)) part[1] += ', ' + host;
    });
    const used = {};
    links.forEach((link, i) => {
      const [base, suffix] = parts[i];
      if (!suffix) return;
      used[base + suffix] = (used[base + suffix] || 0) + 1;
      link[1] = `${base} (${suffix}${used[base + suffix] > 1 ? ' ' + used[base + suffix] : ''})`;
    });
    return links;
  },
  // Publisher URLs move; the DOI they contain does not. The record keeps the original URL.
  doiLink(url) {
    if (/^https?:\/\/(?:dx\.)?doi\.org\//i.test(url)) return url;
    let path;
    try { path = decodeURIComponent(url.split('://')[1] || ''); } catch { return url; }
    const match = path.match(/(?:^|\/)(10\.\d{4,9}\/[^?#]+)/);
    if (!match) return url;
    let doi = match[1].replace(/\/(?:full|abstract|pdf|epdf|html|meta|fulltext|full-text|supplementary|tables|figures)(?:\/.*)?$/i, '');
    doi = /^10\.(?:1101|64898)\//.test(doi) ? doi.replace(/(?:v\d+)?(?:\.full)?(?:\.pdf|\.html)?$/, '') : doi.replace(/(?:_reference\.pdf|(?:\.full)?(?:\.pdf|\.html))$/, '');
    // ACS, Diabetes Journals and OUP append an article number and title slug; elsewhere numeric segments belong to the DOI.
    if (/^(?:www\.)?(?:pubs\.acs\.org|diabetesjournals\.org|academic\.oup\.com)$/i.test(path.split('/')[0])) doi = doi.replace(/\/\d+(?:\/.*)?$/, '');
    doi = doi.replace(/[/.]+$/, '');
    if (!/^10\.\d{4,9}\/./.test(doi)) return url;
    return 'https://doi.org/' + doi.split('/').map(encodeURIComponent).join('/');
  },
  reviewCoverage(records) {
    return {total:records.length, annotated:records.filter(r => r.evidence).length,
      reviewed:records.filter(r => r.source_review?.date && r.source_review?.scope).length,
      checked:records.filter(r => r.verification_status === 'verified').length};
  },
  readingContext(record) {
    const esc = this.esc;
    const e = record.evidence;
    if (!e) return `<p class="evidence-strip">${this.t('AI contribution, test and limitation are not annotated in this catalog; this does not establish their absence from the source.')}</p>`;
    const rows = [[this.t('AI contribution'), this.evidenceValue(record, 'ai_role')],
      ...(e.tested && e.tested === record.summary ? [] : [[this.t('Test and result'), this.evidenceValue(record, 'tested')]]),
      [this.t('Limitation / still unknown'), this.evidenceValue(record, 'unknown')]];
    return `<dl class="reading-context">${rows.map(([label,value]) => `<div><dt>${label}</dt><dd>${esc(value)}</dd></div>`).join('')}</dl>`;
  },
  sourceDetails(record, archived = false) {
    const esc = this.esc;
    const checked = record.verification_status === 'verified';
    const status = this.sourceStatus(record);
    const [source] = this.httpUrls([record.source_url]);
    const [paper] = this.httpUrls([record.paper_url]);
    let paperStatus = this.t('not linked in this catalog; this does not mean no paper exists');
    if (paper && paper !== source) paperStatus = this.t('linked separately');
    else if (source && (record.source_type === 'paper' || paper === source)) paperStatus = this.t('linked as the original source');
    const checkedSentence = !checked ? this.t('The source has not been fully checked or contains conflicting information.')
      : this.abstractOnly(record) ? this.t('Only the abstract and bibliographic metadata were checked against this entry; the full text was not read.')
      : this.t('The source page was checked against this entry.');
    const review = record.source_review
      ? this.t('Review date: {date}. Review scope: {scope}.', {date: esc(this.contextDate(record.source_review.date)), scope: esc(String(record.source_review.scope).replace(/[.\s]+$/, ''))})
      : this.t('Review scope and date are not recorded; source checked does not establish full-text review.');
    return `${this.evidenceSummary(record)}${this.readingContext(record)}${record.evidence ? `<details class="source-details"><summary>${this.t('Evidence sources and annotation context')}</summary>${this.evidenceBlock(record, false)}</details>` : ''}<details class="source-details"><summary>${status} · ${this.t('editorial details')}</summary>
      <p>${checkedSentence} ${this.t('Independent confirmation is not assessed by this label.')}</p>
      <p>${this.t('Source type:')} ${esc(record.source_type)}. ${this.t('Paper:')} ${paperStatus}.</p>
      <p>${review}</p>
      ${this.citationLine(record)}${!record.follow_up?.length && !record.relationships?.length && !record.follow_up_review ? this.historyAbsence() : ''}
      ${archived ? '</details>' : `<p>${this.t('Editorial assessment:')} ${this.t('Impact')} ${esc(record.relevance.impact)}/5 · ${this.t('Validation')} ${esc(record.relevance.validation)}/5 · ${this.t('Novelty')} ${esc(record.relevance.novelty)}/5. ${this.t('Impact and novelty are editorial judgments; validation follows the annotated test type where one exists. Not an evidence grade.')} <a href="methodology.html">${this.t('Scoring criteria')}</a>.</p></details>`}${this.historyBlock(record)}`;
  },
  // Source descriptions stay separate from the editorial test category that sets validation.
  evidenceBlock(record, includeRows = true) {
    const e = record.evidence;
    if (!e) return '';
    const esc = this.esc;
    const rows = [['Publication status', e.publication_status], ['Test type', e.test_type], ['Tested', e.tested], ['Still unknown', e.unknown], ['AI role', e.ai_role]]
      .map(([label, value]) => `<li><b>${this.t('{label}:', {label: this.t(label)})}</b> ${esc(label === 'Publication status' || label === 'Test type' ? this.t(String(value ?? '')) : value)}</li>`).join('');
    const links = this.httpUrls(e.evidence_urls).map(url => `<a href="${esc(url)}" rel="noopener">${esc(url)}</a>`);
    const legacy = [e.publication_status, e.tested, e.unknown, e.ai_role].some(value => /^Not reported\.?$/.test(value));
    return `<p><b>${this.t('Evidence context')}</b> ${this.t('(descriptions follow the cited sources; test type is a catalog classification):')}</p>${includeRows ? `<ul class="evidence-context">${rows}</ul>` : ''}${links.length ? `<p>${this.t('Evidence sources:')} ${links.join(' · ')}</p>` : ''}${legacy ? `<p>${this.t('The legacy label “Not reported” does not distinguish information absent from reviewed material from information not assessed. It is not a scientific finding of absence.')}</p>` : ''}`;
  },
  // translate=false returns the English value, used as a stable filter value in URLs.
  evidenceValue(record, key, translate = true) {
    const value = record.evidence?.[key];
    if (!translate) return !value ? 'Not annotated in this catalog'
      : key === 'test_type' && value === 'not reported' ? 'Test context unspecified in annotation'
      : key === 'publication_status' && value === 'Not reported' ? 'Publication status unspecified in annotation' : String(value);
    if (!value) return this.t('Not annotated in this catalog');
    if (key === 'test_type' && value === 'not reported') return this.t('Test context unspecified in annotation');
    if (key === 'publication_status' && value === 'Not reported') return this.t('Publication status unspecified in annotation');
    const labels = {
      'retrospective or benchmark': this.t('retrospective or benchmark'), 'direct test': this.t('direct test'),
      'prospective or independent check': this.t('prospective or independent check'), 'replication or operational use': this.t('replication or operational use'),
      'Peer-reviewed paper': this.t('Peer-reviewed paper'), 'Preprint': this.t('Preprint'), 'Announcement only': this.t('Announcement only')
    };
    if (key === 'test_type' || key === 'publication_status') return labels[value] || this.t(String(value));
    return value;
  },
  evidenceSummary(record) {
    const esc = this.esc;
    return `<p class="evidence-strip"><b>${this.t('Publication:')}</b> ${esc(this.evidenceValue(record, 'publication_status'))} · <b>${this.t('Test context:')}</b> ${this.t('{text}.', {text: esc(this.evidenceValue(record, 'test_type'))})} ${this.t('Catalog categories, not an evidence grade.')}</p>`;
  },
  selectionCounts(records, key) {
    const counts = {};
    records.forEach(record => { const value = this.evidenceValue(record, key); counts[value] = (counts[value] || 0) + 1; });
    return Object.entries(counts).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  },
  contextDate(value) {
    if (!value) return 'Date unknown';
    if (/^\d{4}$/.test(value)) return value;
    const options = value.length === 7 ? {month:'short', year:'numeric'} : {day:'numeric', month:'short', year:'numeric'};
    return new Intl.DateTimeFormat(this.dateLocale || 'en-GB', {...options, timeZone:'UTC'}).format(new Date(value + (value.length === 7 ? '-01' : '') + 'T12:00:00Z'));
  },
  historyAbsence() {
    return `<p>${this.t('No follow-up recorded; this is not a claim that no follow-up exists. Follow-up review scope and date are not recorded. No source-supported relationships recorded.')}</p>`;
  },
  historyBlock(record) {
    if (!record.follow_up?.length && !record.relationships?.length && !record.follow_up_review) return '';
    const esc = this.esc;
    // DOI-bearing URLs (including Crossref and bioRxiv API endpoints) open the human DOI page.
    const sources = (urls, label = this.t('Source')) => this.tellApart(this.uniqueLinks(this.httpUrls(urls).map(url => [this.doiLink(url), label]))).map(([url, text]) => `<a href="${esc(url)}" rel="noopener">${esc(text)}</a>`).join(' · ');
    const events = (record.follow_up || []).map(event => `<li id="event-${esc(record.id)}-${esc(event.id)}"><b>${esc(event.kind)}</b> · ${esc(this.contextDate(event.date))}: ${esc(event.note)} ${sources(event.source_urls, event.kind === 'correction' ? this.t('Correction notice') : undefined)}. ${this.t('Recorded {date}.', {date: esc(this.contextDate(event.recorded_date))})}</li>`).join('');
    const review = record.follow_up_review;
    const relationships = (record.relationships || []).map(link => `<li><a href="${this.sitePath('share/' + this.shareSlug(link.target_id) + '.html')}">${esc(this.recordTitles?.[link.target_id]?.title || link.target_id)}</a>${this.recordTitles?.[link.target_id]?.archived ? ' (archived)' : ''} · ${esc(link.type)}: ${esc(link.reason)} ${sources(link.source_urls)}</li>`).join('');
    return `<details class="source-details"><summary>${this.t('Follow-up and relationships')}</summary>${events ? `<ul>${events}</ul>` : `<p>${this.t('No follow-up recorded; this is not a claim that no follow-up exists.')}</p>`}${review ? `<p>${this.t('Follow-up checked {date} within scope: {scope}.', {date: esc(this.contextDate(review.date)), scope: esc(String(review.scope).replace(/[.\s]+$/, ''))})}</p>` : `<p>${this.t('Follow-up review scope and date are not recorded.')}</p>`}${relationships ? `<p>${this.t('Directed relationships from this entry; they do not merge catalog counts.')}</p><ul>${relationships}</ul>` : `<p>${this.t('No source-supported relationships recorded.')}</p>`}</details>`;
  },
  correctionUrl(record) {
    const query = new URLSearchParams({template:'correction.yml', title:`[Correction] ${record.id}`, record_id:record.id,
      entry:'https://aisciencetracker.org/share/' + this.shareSlug(record.id) + '.html', source:record.source_url});
    return 'https://github.com/marcello-pichini/ai-science-tracker/issues/new?' + query;
  },
  entryUrl(record) {
    return 'https://aisciencetracker.org/share/' + this.shareSlug(record.id) + '.html';
  },
  // Plain catalog reference; deliberately carries no authors, DOI or publisher, which the catalog does not hold.
  reference(record, accessed) {
    const date = new Date(record.publication_date + 'T12:00:00').toLocaleDateString(this.dateLocale || 'en-GB', {day:'numeric', month:'short', year:'numeric'});
    // A paper is published, a preprint posted; press releases, blogs and other sources are announced.
    const verb = record.source_type !== 'paper' ? this.t('announced') : record.evidence?.publication_status === 'Preprint' ? this.t('posted') : this.t('published');
    return `${record.title}. ${record.organization}, ${verb} ${date}. ${this.t('Source:')} ${record.source_url}. ${this.t('Catalog entry:')} AI Science Tracker, ${this.entryUrl(record)}${accessed ? ` (${this.t('accessed')} ${accessed})` : ''}.`;
  },
  csvColumns: ['id', 'title', 'summary', 'field', 'ai_technology', 'organization', 'source_url', 'source_type', 'publication_date', 'added_date', 'verification_status', 'paper_url', 'impact', 'validation', 'novelty', 'catalog_entry_url', 'publication_status', 'test_type', 'tested', 'unknown', 'ai_role', 'evidence_urls', 'source_review', 'follow_up', 'follow_up_review', 'relationships'],
  // Cells starting with = + - @ get a leading apostrophe so spreadsheets do not run them as formulas.
  toCsv(records) {
    const cell = value => {
      let text = String(value ?? '');
      if (/^[=+\-@\t\r]/.test(text)) text = "'" + text;
      return /[",\n\r]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text;
    };
    const rows = records.map(r => [r.id, r.title, r.summary, r.field, r.ai_technology, r.organization, r.source_url, r.source_type,
      r.publication_date, r.added_date, r.verification_status, r.paper_url, r.relevance.impact, r.relevance.validation, r.relevance.novelty, this.entryUrl(r), ...['publication_status', 'test_type', 'tested', 'unknown', 'ai_role'].map(k => r.evidence?.[k] || ''), JSON.stringify(r.evidence?.evidence_urls || []), ...['source_review', 'follow_up', 'follow_up_review', 'relationships'].map(k => JSON.stringify(r[k] ?? null))]);
    return [this.csvColumns, ...rows].map(row => row.map(cell).join(',')).join('\r\n') + '\r\n';
  },
  fieldYear(records) {
    const cells = {}, fields = new Set(), years = new Set();
    for (const record of records) {
      const field = record.field, year = record.publication_date.slice(0, 4);
      fields.add(field); years.add(year);
      cells[field + '|' + year] = (cells[field + '|' + year] || 0) + 1;
    }
    return {cells, fields:[...fields].sort(), years:[...years].sort()};
  },
  // Counts entries per source website (host without "www."); top is the number of busiest hosts to total.
  sourceConcentration(records, top = 8) {
    const hosts = {};
    for (const record of records) {
      let host = '';
      try { host = new URL(record.source_url).hostname.replace(/^www\./, ''); } catch { host = ''; }
      if (host) hosts[host] = (hosts[host] || 0) + 1;
    }
    const counts = Object.values(hosts).sort((a, b) => b - a);
    return {top: Math.min(top, counts.length), entries: counts.slice(0, top).reduce((sum, n) => sum + n, 0), total: records.length, websites: counts.length};
  },
  focusEntry(element, scrollOptions) {
    if (!element) return;
    const target = element.querySelector('h3') || element;
    target.setAttribute('tabindex', '-1');
    target.focus({preventScroll:true});
    element.scrollIntoView(scrollOptions);
  },
  // Keep keyboard focus on the equivalent control when a chart is redrawn.
  restoreChartFocus(container, control) {
    const match = [...container.querySelectorAll(control.tagName)].find(node =>
      Object.keys(control.dataset).every(key => node.dataset[key] === control.dataset[key]));
    match?.focus({preventScroll:true});
  },
  chartInteraction(svg, points, {describe, open, showTip, hideTip, penalty = () => 0, radius = 24}) {
    const status = document.createElement('p');
    status.className = 'vis-nascosto'; status.setAttribute('role', 'status'); status.setAttribute('aria-atomic', 'true');
    const chooser = document.createElement('div'); chooser.className = 'chart-choice'; chooser.hidden = true;
    const label = document.createElement('label'), select = document.createElement('select'), button = document.createElement('button');
    const caption = document.createElement('span');
    label.append(caption, select); button.type = 'button'; button.textContent = this.t('Open selected entry');
    chooser.append(label, button); svg.after(status, chooser);
    const order = points.map((_, i) => i).sort((a, b) => points[a].x - points[b].x);
    let current = -1;
    const clear = () => {
      svg.querySelector('.su')?.classList.remove('su'); current = -1; hideTip(); status.textContent = '';
    };
    const choose = (i, x, y) => {
      if (i < 0) return;
      const lines = describe(points[i]);
      if (i !== current) {
        svg.querySelector('.su')?.classList.remove('su');
        svg.querySelector(`[data-i="${i}"]`).classList.add('su'); current = i;
        status.textContent = this.t('{n} of {total}. {detail}', {n: order.indexOf(i) + 1, total: points.length, detail: lines.join('. ')});
      }
      if (x == null) {
        const rect = svg.querySelector(`[data-i="${i}"]`).getBoundingClientRect(); x = rect.left + rect.width / 2; y = rect.top;
      }
      showTip(lines, x, y);
    };
    const nearest = e => {
      const p = svg.createSVGPoint(); p.x = e.clientX; p.y = e.clientY;
      const v = p.matrixTransform(svg.getScreenCTM().inverse());
      let best = -1, distance = Infinity;
      points.forEach((point, i) => {
        const d = (point.y == null ? Math.abs(point.x - v.x) : Math.hypot(point.x - v.x, point.y - v.y)) + penalty(point);
        if (d < distance) { distance = d; best = i; }
      });
      return distance < radius ? best : -1;
    };
    svg.addEventListener('pointermove', e => { const i = nearest(e); if (i >= 0) choose(i, e.clientX, e.clientY); else clear(); });
    svg.addEventListener('pointerleave', hideTip); svg.addEventListener('blur', hideTip);
    svg.addEventListener('click', e => {
      const i = nearest(e); if (i < 0) return;
      choose(i, e.clientX, e.clientY);
      // Nearby marks share a chooser within 8 CSS pixels; dates keep their true positions.
      const matrix = svg.getScreenCTM(), screen = points.map(point => {
        const p = svg.createSVGPoint(); p.x = point.x; p.y = point.y ?? 0; return p.matrixTransform(matrix);
      });
      const group = order.filter(j => (points[i].y == null && points[i].date && points[j].date === points[i].date) ||
        Math.hypot(screen[j].x - screen[i].x, screen[j].y - screen[i].y) <= 8);
      if (group.length === 1) { chooser.hidden = true; open(points[i]); return; }
      const multipleDates = new Set(group.map(j => points[j].date)).size > 1;
      caption.textContent = multipleDates || !points[i].date ? this.t('{n} nearby entries. Choose an entry ', {n: group.length}) : this.t('{date}: {n} entries. Choose an entry ', {date: points[i].date, n: group.length});
      select.replaceChildren(...group.map(j => {
        const option = document.createElement('option'); option.value = j;
        option.textContent = describe(points[j])[0] + (multipleDates && points[j].date ? ` — ${points[j].date}` : ''); return option;
      }));
      select.value = String(i); chooser.hidden = false; select.focus({preventScroll:true});
    });
    select.addEventListener('change', () => choose(+select.value));
    button.addEventListener('click', () => open(points[+select.value]));
    chooser.addEventListener('keydown', e => { if (e.key === 'Escape') { e.preventDefault(); chooser.hidden = true; clear(); svg.focus({preventScroll:true}); } });
    svg.addEventListener('keydown', e => {
      if (['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(e.key) && order.length) {
        e.preventDefault(); chooser.hidden = true;
        const pos = current < 0 ? (e.key === 'ArrowLeft' ? order.length : -1) : order.indexOf(current);
        const n = e.key === 'Home' ? 0 : e.key === 'End' ? order.length - 1 : Math.max(0, Math.min(order.length - 1, pos + (e.key === 'ArrowLeft' ? -1 : 1)));
        choose(order[n]);
      } else if ((e.key === 'Enter' || e.key === ' ') && current >= 0) { e.preventDefault(); open(points[current]); }
      else if (e.key === 'Escape') { chooser.hidden = true; clear(); }
    });
  },
  annualStats(records) {
    const years = {};
    for (const record of records) {
      const year = record.publication_date.slice(0, 4), r = record.relevance;
      const group = years[year] ||= {count:0, total:0};
      group.count++;
      group.total += this.score(record);
    }
    return Object.keys(years).sort().map(year => ({year, count:years[year].count, mean:Math.round(years[year].total / years[year].count)}));
  }
};

// Print all evidence details, then restore the reader's open/closed choices.
if (typeof window !== 'undefined') {
  let closedBeforePrint = [];
  window.addEventListener('beforeprint', () => {
    CatalogUI.beforePrint?.();
    closedBeforePrint = [...document.querySelectorAll('.source-details:not([open])')];
    closedBeforePrint.forEach(details => { details.open = true; });
  });
  window.addEventListener('afterprint', () => {
    closedBeforePrint.forEach(details => { details.open = false; });
    closedBeforePrint = [];
    CatalogUI.afterPrint?.();
  });
}

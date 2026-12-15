import json
import datetime
import re
import sys
import unittest
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from fetch_citations import doi_of

RECORDS = json.loads((ROOT / 'data/discoveries.json').read_text())
# Source-corrected dates keep the historical IDs used by existing links.
CORRECTED_DATES = {
    '2025-04-astar-solare': '2024-10-03',
    '2022-01-machine-learning-screening-of-icm104-energetic-material': '2022-02-24',
    '2025-08-machine-learning-identifies-serum-protein-signatures-for-progression-from-asymptomatic-atherosclerosis-to-ischemic-stroke': '2025-07-12',
    '2025-08-additivi-lnmo': '2025-04-10',
    '2024-07-ai-guided-huj3-mutation-improves-hiv-1-gp120-binding-and-neutralization-in-assays': '2024-09-16',
    '2024-01-machine-learning-derived-active-sleep-as-an-early-predictor-of-white-matter-development-in-preterm-infants': '2023-12-11',
    '2020-04-machine-learning-guided-synthesis-yields-a-new-blue-emitting-perovskite-like-single-crystal': '2020-03-10',
    '2020-10-cstnet-reactive-flow-tomography': '2022-03-24',
    '2022-09-automated-detection-of-enlarged-extraocular-muscle-in-graves-ophth': '2022-02-22',
    '2020-10-the-qubrics-machine-learning-survey-spectroscopically-identifies-224-new-bright-high-redshift-quasars': '2020-08-10',
    '2020-12-study-10-1039-d0sc06222g': '2020-05-26',
    '2021-02-machine-learning-and-ab-initio-screening-predict-60-stable-two-dimensional-ferroelectric-bimetal-phosphates': '2020-04-18',
    '2021-03-a-fully-automated-deep-learning-based-network-for-detecting-covid-19-f': '2020-06-12',
    '2021-04-10-1038-s41598-021-93543-8': '2021-07-28',
    '2021-06-10-21203-rs-3-rs-580218-v1': '2021-05-01',
    '2021-06-ml-proteomics-pah-systemic-sclerosis': '2020-12-17',
    '2021-06-mpro-synthesis-directed-design': '2021-05-06',
    '2021-07-combining-microfluidics-with-machine-learning-algorithms-for-rbc-classification-in': '2021-06-30',
    '2021-08-learned-models-reveal-nonmonotonic-bacterial-patterns-in-boreal-lakes': '2021-03-22',
    '2021-08-wittmann-directed-evolution': '2020-12-04',
    '2021-09-development-validation-and-application-of-a-machine-learning-model-to': '2022-01-05',
    '2021-09-ml-guided-ptfecu-nanocatalyst-shows-enhanced-oxygen-reduction-activity-and-durability': '2021-06-28',
    '2021-09-pnet-prostate-cancer': '2020-12-09',
    '2021-10-enformer': '2021-04-08',
    '2021-10-outbreakflow-model-based-bayesian-inference-of-disease-outbreak-d': '2020-10-01',
    '2021-11-deep-learning-extends-the-mapped-extent-of-a-north-anatolian-fault-slow-slip-event': '2020-12-27',
    '2021-11-high-resolution-machine-learning-catalog-outlines-a-potential-unmapped-fault-in-the-weiyuan-shale-gas-region': '2021-08-12',
    '2021-11-identification-of-iron-sulfur-fe-s-cluster-and-zinc-zn-binding-sites-within-proteomes-predicted-by-d-2c2c02a7': '2021-10-09',
    '2021-11-study-10-1002-adma-202106248': '2021-08-10',
    '2021-12-learned-soundscape-features-predict-tropical-forest-species-occurrence': '2020-09-25',
    '2022-02-active-learning-ternary-hydrogen-evolution-catalyst': '2022-03-18',
    '2022-03-de-novo-fluorescent-molecule-quantum-chemistry-ml': '2021-03-26',
    '2022-04-genesis-gene-specific-machine-learning-models-for-variants-of-uncertai': '2022-03-31',
    '2022-05-generative-sars-cov-2-mpro-rbd-inhibitors': '2022-04-19',
    '2022-05-learned-tracking-mouse-route-choice': '2021-12-15',
    '2022-07-protgpt2': '2022-03-12',
    '2022-08-experimental-demonstration-of-adversarial-examples-in-learning-topological-phases': '2021-11-24',
    '2022-09-pink1-parkinson-alphafold': '2021-12-21',
    '2022-11-autonomous-microscopy-discovers-an-edge-plasmon-in-layered-mnps3': '2021-08-06',
    '2022-12-diagnostic-performance-of-artificial-intelligence-algorithms-for': '2022-07-15',
    '2023-01-the-use-of-machine-learning-and-deep-learning-techniques-to-asses': '2022-04-12',
    '2023-03-acoustic-learning-maps-spider-monkey-associations-with-forest-disturbance': '2022-05-13',
    '2023-03-sev-mirna-panel-laryngeal-cancer': '2023-01-17',
    '2023-04-10-1038-s41467-023-38110-7': '2022-06-29',
    '2023-04-regle-representation-learning-genomic-discovery': '2023-08-29',
    '2023-04-study-10-1126-sciadv-adg1505': '2022-12-05',
    '2023-06-ml-ecg-occlusion-myocardial-infarction': '2023-01-30',
    '2023-07-cms-makes-the-first-hadron-collider-observation-of-boosted-zcc-decay': '2022-11-25',
    '2023-07-dl-ecg-images-lv-dysfunction': '2023-03-14',
    '2023-07-study-10-1039-d3fo01602a': '2023-06-26',
    '2023-08-an-artificial-intelligence-model-for-predicting-trauma-mortality-among-emergen': '2023-05-24',
    '2023-08-peptidi-ominini': '2023-07-28',
    '2023-09-cross-sectional-ct-distributions-from-qpcr-tests-can-provide-an-early-warning': '2023-01-14',
    '2023-09-low-rate-smartphone-videoscopy-for-microsecond-luminescence-lifetime-ima': '2023-04-20',
    '2023-09-pairing-explainable-deep-learning-classification-with-clustering-to-un': '2023-03-02',
    '2023-10-a-hybrid-decision-tree-and-deep-learning-approach-combinin-10-2196-46905': '2023-03-01',
    '2023-10-ai-algorithm-to-predict-acute-coronary-syndrome-in-prehospital-ca': '2023-07-31',
    '2023-11-proteomics-forest-heart-failure-hcm': '2023-07-14',
    '2023-12-study-10-1038-s43588-023-00581-5': '2023-08-08',
    '2024-01-ai-structure-of-the-space-of-folding-protein-sequences-defined-by-large-language-models': '2023-11-10',
    '2024-01-machine-learning-prioritizes-ruthenium-complexes-with-increased-mrsa-antibacterial-hit-rates': '2023-11-23',
    '2024-01-t2dm-ferroptosis-genes-ml': '2023-10-11',
    '2024-02-interpretable-machine-learning-finds-a-perpendicular-spin-signature-consistent-with-a-spinon-fermi-surface': '2023-06-05',
    '2024-02-machine-learning-x-ray-analysis-provides-bulk-evidence-for-a-bragg-glass-phase-in-pdxerte3': '2022-07-29',
    '2024-03-astronomaly-three-lens-candidates': '2023-09-15',
    '2024-04-semapimod-batteri-dormienti': '2023-11-28',
    '2024-04-spectroscopy-validates-machine-selected-populations-of-obscured-active-galaxies': '2024-03-19',
    '2024-05-active-learning-identifies-a-higher-activity-streptavidin-variant-for-gold-catalyzed-hydroamination': '2024-02-06',
    '2024-05-neuroanatomical-predictors-of-transcranial-direct-current-stimulat': '2024-03-28',
    '2024-06-machine-learning-helps-identify-61-new-cataclysmic-variables-in-sdss-v-spectroscopy': '2024-11-08',
    '2024-07-deep-learning-artificial-intelligence-predicts-homologous-recombin': '2023-02-26',
    '2024-09-ai-a-deep-learning-approach-for-the-identification-of-the-molecular-subtypes-of-pancreatic-du': '2024-08-31',
    '2024-09-ai-deep-learning-domain-adaptation-to-understand-physico-chemical-processes-from-fluorescence': '2024-07-16',
    '2024-09-deepbiosphere-maps-plant-distributions-and-fire-change': '2022-08-16',
    '2024-09-neural-operators-microfluidic-waves': '2024-04-19',
    '2024-09-solventi-batterie-flusso': '2024-03-29',
    '2024-10-crispr-perturbation-and-bayesian-network-inference-map-immune-disease-regulatory-cascades-in-primary-cd4-t-cells': '2023-09-17',
    '2024-11-deep-learning-resolves-subtle-seismic-wave-changes-across-the-2016-norcia-earthquake-cycle': '2024-06-03',
    '2024-11-prospective-deep-learning-screen-identifies-nanomolar-irak1-inhibitor-scaffolds': '2023-09-21',
    '2024-11-scimilarity-links-fibrosis-associated-macrophage-states-across-diseases-and-validates-a-matching-in-vitro-cell-state': '2023-07-19',
    '2024-12-ml-beclin2-ubiquilin1-interaction': '2024-11-19',
    '2024-12-omnifold-enables-an-unbinned-24-dimensional-z-jets-cross-section-measurement-by-atlas': '2024-05-30',
    '2024-12-study-10-1021-acs-langmuir-4c04181': '2024-10-23',
    '2024-12-xlumina-computationally-discovers-a-super-resolution-microscopy-blueprint-combining-two-optical-principles': '2023-12-07',
    '2025-01-active-learning-identifies-a-protoglobin-variant-with-99-yield-and-cis-selective-cyclopropanation': '2024-07-28',
    '2025-01-ai-determination-of-sexual-dimorphism-with-cbct-images-of-the-frontal-sinus-using-a-predictiv': '2025-06-27',
    '2025-01-graph-neural-network-enables-first-observation-of-c-ne-e-decay': '2024-10-17',
    '2025-01-intracranial-gct-facial-photos-dl': '2024-03-24',
    '2025-02-ai-built-baihetan-reservoir-catalog-reveals-fault-controlled-and-depth-dependent-seismicity': '2024-03-19',
    '2025-02-bioemu': '2024-12-05',
    '2025-02-machine-learning-network-analysis-identifies-a-conserved-cell-mechanics-gene-module': '2021-04-27',
    '2025-03-ai-structural-modeling-helps-map-nearly-300-metabolite-binding-interactions-in-e-coli': '2025-01-24',
    '2025-03-in-house-synthesizable-denovo-mgll-ligands': '2024-03-05',
    '2025-03-transfer-learning-ni-atroposelective-coupling': '2024-03-04',
    '2025-04-active-learning-flaviolin-media': '2024-10-01',
    '2025-04-active-learning-oxygen-evolution-catalysts': '2024-07-05',
    '2025-04-cnn-guided-spectroscopy-confirms-28-new-extremely-metal-poor-galaxies': '2025-02-03',
    '2025-04-tbir3-puni3-structure': '2025-02-25',
    '2025-05-contrastive-learning-biomarker-discovered-from-phase-2-data-retrospectively-generalizes-to-phase-3-immunotherapy-outcomes': '2025-04-17',
    '2025-05-machine-learning-guided-screening-validates-14-previously-unreported-druggpcr-interactions': '2024-06-13',
    '2025-05-study-10-1002-anie-202507835': '2024-05-29',
    '2025-06-ferroai-ferroelectric-morphotropic-boundary': '2025-08-29',
    '2025-07-earthlink-identifies-an-eight-month-predictor-set-for-atlantic-nino-hindcasts': '2025-11-03',
    '2025-07-lhcb-makes-the-first-high-significance-observation-of-the-rare-p-decay': '2025-04-08',
    '2025-07-lhcb-observes-cp-violation-for-the-first-time-in-baryon-decays': '2025-03-21',
    '2025-07-venusmine-kbpetase': '2024-11-15',
    '2025-08-symbolic-regression-turbulence-analysis-separates-transferable-flow-physics-from-dataset-specific-closure-terms': '2025-07-25',
    '2025-08-zeobind-osda-zeolite-compositions': '2024-10-03',
    '2025-09-ai-assisted-transfer-matrix-analysis-yields-an-exact-solution-for-the-1d-frustrated-q-state-potts-model': '2025-03-31',
    '2025-09-desi-strong-lens-foundry': '2026-06-11',
    '2025-10-celltransformer-maps-previously-uncatalogued-regions-of-the-mouse-brain': '2024-05-07',
    '2025-10-data-driven-discovery-of-polar-organic-cocrystals-integration-of': '2025-10-30',
    '2025-10-deep-learning-driven-tcr-repertoire-analysis-enhances-diagnosis-and-enables-mining-of-immunolog': '2025-05-02',
    '2025-10-deep-learning-virtual-screening-finds-antibacterial-hits-in-over-one-billion-compounds': '2024-09-14',
    '2025-11-api-vitellogenina': '2024-08-07',
    '2025-11-apob100-colesterolo': '2024-12-11',
    '2025-12-integrative-multi-omics-analysis-proposes-a-metabolic-classificati': '2025-07-30',
    '2025-12-ipernucleo-doppio-lambda': '2025-05-09',
    '2025-12-ml-guided-crispri-isoprenol': '2025-06-16',
    '2026-01-ai-and-developmental-profiling-reveal-conserved-rules-for-microrna-strand-selection': '2025-04-30',
    '2026-01-ai-driven-opportunistic-screening-for-carotid-atheroma-calcificati': '2026-11-09',
    '2026-01-anomalymatch-hubble': '2025-05-06',
    '2026-01-cleavenet-mmp13-substrates': '2025-03-02',
    '2026-01-deepmet-anticipates-and-helps-identify-dozens-of-previously-unrecognized-mammalian-metabolites': '2024-11-15',
    '2026-01-machine-learning-screening-and-experiments-identify-two-new-superconductors-be2hfnb2-and-be2hf2nb': '2025-03-25',
    '2026-03-claude-code-produces-the-first-primary-lund-jet-plane-density-measurement-in-electronpositron-collisions': '2026-06-20',
    '2026-03-horizyn-1-experimentally-identifies-enzymes-for-orphan-and-nonnatural-reactions': '2025-08-22',
    '2026-03-transformer-guided-genetic-search-finds-six-new-champion-linear-error-correcting-codes-over-f8': '2025-07-29',
    '2026-04-aggreprot-linb-solubility': '2024-03-11',
    '2026-04-joint-molecular-modeling-identifies-seven-low-micromolar-kinase-hits-beyond-its-training-chemistry': '2025-08-05',
    '2026-04-self-supervised-imaging-search-identifies-16-spectroscopically-confirmed-quasars-at-z5-946-45': '2026-03-09',
    '2026-04-study-10-21203-rs-3-rs-9316409-v1': '2026-02-18',
    '2026-05-a-machine-learning-assisted-tess-search-confirms-a-previously-unknown-hot-jupiter': '2026-04-28',
    '2026-05-ai-generates-compounds-with-experimentally-validated-pancreatic-cancer-cell-selectivity': '2025-10-15',
    '2026-05-co-scientist-fibrosi-epatica': '2025-05-04',
    '2026-06-deep-learning-lens-search-leads-to-first-confirmed-galaxy-scale-lensed-superluminous-supernova': '2025-10-24',
    '2026-06-fungai-antifungal-peptides': '2026-03-10',
    '2026-07-bayesian-optimization-finds-mild-solvent-free-mechanochemical-conditions-for-cyclopropanation-and-epoxidation': '2025-11-10',
    '2026-07-claude-assisted-analytic-proof-establishes-a-b-1-for-mean-field-jamming-exponents': '2026-06-02',
    '2026-07-machine-learning-triage-identifies-a-dormant-wandering-black-hole-in-a-galaxys-outskirts': '2026-06-02',
    '2026-07-synapseg-a-novel-dataset-and-image-analysis-framework-for-deep-lea': '2026-03-16',
    '2026-08-boosted-decision-tree-enables-first-observation-of-two-simultaneously-longitudinally-polarized-z-bosons': '2026-07-14',
    '2026-09-european-hamster-yolo-monitoring': '2026-02-03',
    '2026-09-external-validation-reveals-distinct-plasma-proteomic-signatures-across-biopsy-proven-primary-glomerular-diseases': '2026-03-04',
    '2026-09-mimochrome-charge-dynamics-ml': '2025-09-26',
    '2026-10-chemistry-infused-bandit-hydrogen-evolution': '2026-06-29',
    '2026-10-machine-learning-guided-photoredox-design-experimentally-enables-three-transformations': '2026-09-24',
    '2026-10-pcan-pie-prodrug-activation-ml': '2025-11-27',
    '2026-11-active-learning-zinc-ion-tri-solvent-electrolyte': '2026-10-27',
    '2026-11-ai-quaternary-ammonium-disinfectants': '2026-10-20',
    '2026-11-biotak-score-takotsubo-diagnosis': '2026-08-31',
    '2026-11-cryptosporidium-inhibitors-active-learning': '2026-10-30',
    '2026-11-ecg-deep-learning-attr-cm': '2026-08-28',
    '2026-11-elife-109861': '2025-07-21',
    '2026-11-epoxy-mcts-bayesian-optimization': '2026-10-27',
    '2026-11-esoralprint-oral-esophageal-transcriptomic-score': '2026-10-05',
    '2026-11-glycated-proteomics-ml-cvd-peritoneal-dialysis': '2026-10-27',
    '2026-11-he-predicted-expression-prognosis-hnsc': '2026-10-25',
    '2026-11-li-ion-conductor-screening-li5sbs3i2': '2026-09-18',
    '2026-11-mitochondrial-interactome-alphafold': '2026-08-25',
    '2026-11-ml-genetic-algorithm-nife-oer-catalysts': '2026-07-31',
    '2026-11-nucleotide-metabolism-signature-hypertrophic-scar': '2026-08-29',
    '2026-11-optimal-scenario-design-climate-emulation': '2026-06-17',
    '2026-11-pcfnet-guided-spectroscopy-confirms-four-protoclusters-at-redshift-3-33-4': '2026-09-28',
    '2026-11-smartphone-3d-reconstruction-ptosis-assessment': '2026-09-24',
    '2026-12-linear-model-ar-color-perception-calibration': '2026-11-17',
    '2026-11-ml-polymer-semiconductor-mobility': '2026-09-18',
    '2026-11-ml-bedside-score-invasive-pulmonary-aspergillosis': '2026-08-12',
    '2026-11-dmuvl-diagnet-lymphadenopathy-us': '2026-09-30',
    '2026-11-ai-guided-focus-ultrasound-aortic-stenosis': '2026-08-28',
    '2026-10-a-transformer-based-deep-learning-model-for-predicting-1093-ehjdh-ztag160': '2026-11-05',
    '2026-07-subtype-specific-artificial-intelligence-modelling-of-c-1093-ehjdh-ztag121': '2026-08-28',
    '2026-06-ai-derived-cardiothoracic-structures-and-coronary-artery-calcification-v': '2026-11-04',
    '2025-04-inferring-protein-from-transcript-abundances-using-convolutional-neural': '2025-02-27',
    '2025-03-machine-learning-and-peptide-array-experiments-reveal-new-substrates-for-protein-modifying-enzymes': '2025-11-07',
    '2023-11-early-detection-of-breast-cancer-in-mri-using-ai': '2024-10-30',
    '2023-05-ml-alerts-epilepsy-surgery-referrals': '2023-04-27',
    '2021-09-machine-learning-for-urodynamic-detection-of-detrusor-overactivity': '2021-10-28',
    '2021-05-deep-epidemiological-modeling-by-black-box-knowledge-distillation-an-a': '2021-01-20',
    '2021-03-scgnn-is-a-novel-graph-neural-network-framework-for-single-cell-rna-se': '2020-08-03',
    '2020-12-ai-derived-symbolic-formula-improves-dark-matter-halo-overdensity-estimates-in-a-cosmological-simulation': '2020-06-19',
    '2020-09-study-10-1021-acsnano-0c01899': '2020-10-26',
    '2020-06-machine-learning-model-demonstrates-stunting-at-birth-and-systemic-inf': '2020-10-30',
    '2022-09-10-1007-s10815-025-03453-1': '2025-03-31',
    '2024-05-study-10-1080-14686996-2024-2346067': '2024-04-25',
    '2024-11-evolvepro': '2025-01-24',
    '2026-10-takotsubo-ecg-deep-learning': '2026-11-08',
    '2026-11-ecg-biomarker-sudden-cardiac-death-deep-learning': '2026-06-24',
    '2026-11-bionic-eye-deep-learning-visual-cortex-stimulation': '2026-08-07',
    '2026-03-ml-screened-w-doped-nifeooh': '2026-01-29',
    '2020-05-acranker-guided-discovery-of-acriia20-and-acriia21-anti-crispr-proteins': '2020-04-14',
    '2024-09-active-learning-discovers-beta-sheet-pentapeptides': '2024-10-10',
    '2026-07-deep-learning-compact-catalogue-adds-116-previously-unreported-galaxy-clusters': '2026-05-19',
    '2026-08-machine-learning-identifies-the-first-enzyme-for-phenazinethiol-conjugation': '2026-07-27',
    '2026-09-ai-guided-natural-product-inspired-molecules-inhibit-two-multidrug-resistance-transporters': '2026-08-14',
    '2026-10-ecografia-materna': '2026-07-09',
    '2026-11-machine-learning-aided-computational-discovery-of-boride-substrates-for-borophene-synt': '2026-10-31',
}


class DataIntegrityTests(unittest.TestCase):
    """Invariants that hold today; a future legitimate exception needs an explicit allowlist and a reason."""

    def test_no_duplicate_source_or_title(self):
        for key, norm in (('source_url', lambda v: v.rstrip('/')), ('title', str.lower)):
            seen = {}
            for r in RECORDS:
                value = norm(r[key])
                self.assertNotIn(value, seen, f'{key} of {r["id"]} duplicates {seen.get(value)}')
                seen[value] = r['id']

    def test_titles_are_text_not_links(self):
        # A harvested record once carried its announcement URL as the title.
        bad = [d['id'] for d in RECORDS if re.match(r'\s*(https?://|www\.)', d['title'])]
        self.assertEqual(bad, [])

    def test_shared_doi_requires_a_documented_result_split(self):
        by_doi = {}
        for record in RECORDS:
            doi = doi_of(record)
            if doi:
                by_doi.setdefault(doi, []).append(record)
        for doi, records in by_doi.items():
            for first, second in combinations(records, 2):
                with self.subTest(doi=doi, ids=(first['id'], second['id'])):
                    self.assertTrue(any(
                        link['type'] == 'shared evidence' and link['target_id'] == other['id']
                        for record, other in ((first, second), (second, first))
                        for link in record.get('relationships', [])
                    ))

    def test_review_scope_is_self_contained(self):
        for record in RECORDS:
            self.assertNotIn('source_checks', record.get('source_review', {}).get('scope', ''), record['id'])

    def test_archived_duplicate_links_to_the_same_active_publication(self):
        active = {record['id']: record for record in RECORDS}
        archived = {record['id']: record for record in
                    json.loads((ROOT / 'data/archived-discoveries.json').read_text())}
        for duplicate, retained in (
            ('2024-07-study-10-1038-s41467-024-50605-5', '2024-07-transfer-learning-oer-perovskites'),
            ('2025-04-study-10-1038-s41467-025-56818-6', '2025-04-ml-predicts-pancreatic-cancer-drug-synergies'),
            ('2026-01-study-10-1038-s41467-026-68735-3', '2026-03-ml-screened-w-doped-nifeooh'),
        ):
            with self.subTest(duplicate=duplicate):
                self.assertNotIn(duplicate, active)
                self.assertIsNotNone(doi_of(active[retained]))
                self.assertEqual(doi_of(archived[duplicate]), doi_of(active[retained]))
                self.assertIn(('same result', retained),
                              {(link['type'], link['target_id']) for link in archived[duplicate]['relationships']})

    def test_dates_and_ids_are_coherent(self):
        for r in RECORDS:
            self.assertGreaterEqual(r['publication_date'], '2020-01-01', r['id'])
            self.assertLessEqual(r['publication_date'], datetime.date.today().isoformat(), r['id'])
            self.assertGreaterEqual(r['added_date'], r['publication_date'], r['id'])
            if r['id'] in CORRECTED_DATES:
                self.assertEqual(r['publication_date'], CORRECTED_DATES[r['id']], r['id'])
            else:
                self.assertTrue(r['id'].startswith(r['publication_date'][:7]), r['id'])

    def test_links_are_https_and_paper_differs_from_source(self):
        for r in RECORDS:
            self.assertTrue(r['source_url'].startswith('https://'), r['id'])
            if r['paper_url']:
                self.assertTrue(r['paper_url'].startswith('https://'), r['id'])
                self.assertNotEqual(r['paper_url'].rstrip('/'), r['source_url'].rstrip('/'), r['id'])


if __name__ == '__main__':
    unittest.main()

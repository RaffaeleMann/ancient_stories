# Metadatazione Automatica di Manifesti Pubblicitari Storici (ICCD / ArCo)

Pipeline di **Digital Humanities, Linked Open Data e Vision-Language Modeling** per la classificazione tematica (**Categoria merceologica**) e la descrizione visiva (**Lettura iconografica / Soggetto**) del corpus di manifesti pubblicitari storici della *Scheda S* (grafo della conoscenza **ArCo - MiC**).

> **Nota sui dati:** Nel rispetto delle licenze e dei limiti di archiviazione, questo repository **non contiene le immagini** dei manifesti, ma esclusivamente gli identificativi univoci ArCo (`arco_uniqueIdentifier`, `uri`), i campi descrittivi, il vocabolario controllato e gli split sperimentali.

---

## 1. Dataset e Vocabolario Controllato

* **Corpus originale:** 19.433 schede catalografiche ArCo (*Scheda S* — Stampe).
* **Dataset validato:** **17.668 record** dotati di immagine verificata e di almeno un descrittore allineato al vocabolario controllato (37.378 assegnazioni totali, media 2,12 etichette per manifesto).
* **Audit standard ICCD-MiBACT:** l'ispezione dei repository ufficiali (`ICCD-MiBACT/Standard-catalografici` e `daf-ontologie-vocabolari-controllati`) ha confermato l'assenza di thesauri chiusi per i sottocampi `DESS` (*Categoria merceologica* e *Lettura iconografica*).
* **Tassonomia controllata:** **163 concetti** gerarchici organizzati sotto **61 macro-categorie radice**, validati tramite allineamento esatto (`skos:exactMatch`) con i thesauri internazionali **EuroVoc** e **Getty AAT** (con URI ufficiali e arricchimento semantico SPARQL su 142/163 concetti).

---

## 2. Partizioni Sperimentali (Zero Data Leakage)

Per valutare i modelli in modalità **Zero-Shot** e **Few-Shot** senza contaminazione tra esempi e test set, i 17.668 manifesti validati sono stati suddivisi in tre partizioni disgiunte (`seed = 42`):

| File (`dataset_metadati/`) | Record | Scopo sperimentale |
| :--- | :---: | :--- |
| `subset_bilanciato.json` | **945** | Campionamento *greedy rare-first* multi-label con copertura del **100% delle classi (163/163)** e almeno 8 esempi per classe (valutazione **Macro-F1** sulla coda lunga). |
| `subset_proporzionale.json` | **1.000** | Campionamento stratificato che riproduce le frequenze reali del catalogo ($r = 0.9984$, 160/163 classi; valutazione **Micro-F1 / Weighted-F1**). |
| `pool_few_shot.json` | **15.723** | Bacino residuo disgiunto da cui campionare gli esempi nei prompt *few-shot*. |

---

## 3. Struttura del Repository

```text
├── dataset_metadati/                  # Metadati sanitizzati (solo ID e campi descrittivi, no immagini)
│   ├── manifesti_metadati_only.json
│   ├── subset_bilanciato.json
│   ├── subset_proporzionale.json
│   └── pool_few_shot.json
├── tassonomia_finale_provenance.json  # Albero gerarchico a 163 concetti con URI EuroVoc e Getty AAT
├── grounding_vocabolario.json         # Formati di grounding (Flat, Gerarchico, KG-Enriched) + JSON Schema
├── conteggio_occorrenze_vocabolario.csv
├── report_iccd_e_occorrenze.json
├── copertura_ateco_pico.csv           # Confronto empirico con ATECO 2007 e PICO 4.3
├── confronto_vocabolari_italiani.json
├── scarica_manifesti.py               # Estrazione schede ArCo e download locale immagini
├── crea_subset.py                     # Generazione partizioni disgiunte (bilanciato, proporzionale, few-shot)
├── verifica_iccd_e_occorrenze.py      # Audit repository ICCD-MiBACT e conteggio frequenze
├── confronta_vocabolari_italiani.py   # Verifica copertura vocabolari standard italiani (ATECO / PICO)
├── prepara_grounding.py               # Estrazione definizioni/relazioni SPARQL e prompt grounding
└── esporta_metadati_github.py         # Rimozione percorsi locali/immagini per pubblicazione GitHub

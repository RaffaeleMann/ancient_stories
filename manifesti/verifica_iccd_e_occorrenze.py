import csv
import json
import re
from collections import Counter
import requests

MANIFESTI_FILE = "manifesti.json"
TAXONOMY_FILE = "tassonomia_finale_provenance.json"
BILANCIATO_FILE = "subset_bilanciato.json"
PROPORZIONALE_FILE = "subset_proporzionale.json"
POOL_FILE = "pool_few_shot.json"

OUT_CSV = "conteggio_occorrenze_vocabolario.csv"
OUT_JSON = "report_iccd_e_occorrenze.json"

GITHUB_HEADERS = {
    "User-Agent": "DigitalHumanities-Research/1.0",
    "Accept": "application/vnd.github+json"
}


def carica_metadati_vocabolario(path):
    """Restituisce dizionario label -> info (livello, radice, vocabolari, web_url)."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    meta = {}

    def visita(sottoalbero, livello=1, radice=None):
        for nome, nodo in sottoalbero.items():
            curr_root = radice if radice is not None else nome
            urls = [a.get("web_url") or a.get("concept_uri", "") for a in nodo.get("alignments", [])]
            meta[nome] = {
                "livello": livello,
                "macro_categoria": curr_root,
                "vocabolari": " + ".join(nodo.get("vocabolari_controllati", [])),
                "urls": " | ".join(dict.fromkeys(u for u in urls if u))
            }
            visita(nodo.get("sottocategorie", {}), livello + 1, curr_root)

    visita(data.get("albero_gerarchico", {}))
    return meta


def estrai_categorie_grezze(record):
    """Estrae le categorie merceologiche normalizzate da un record di manifesti.json."""
    parsed = record.get("dc_description_parsed")
    val = parsed.get("categoria_merceologica") if isinstance(parsed, dict) else None

    if not val:
        desc = record.get("dc_description", "")
        if isinstance(desc, str):
            m = re.search(
                r"Categoria merceologica\s*/\s*tipo evento\s*:\s*(.+?)(?:\.\s*(?:Nomi|Luoghi)\s*:|$)",
                desc,
                flags=re.IGNORECASE,
            )
            if m:
                val = m.group(1)

    if isinstance(val, list):
        tokens = val
    elif isinstance(val, str):
        tokens = val.split(";")
    else:
        return []

    puliti = []
    for t in tokens:
        norm = re.sub(r"\s+", " ", str(t).strip(" .").lower())
        if norm and norm != "none" and norm not in puliti:
            puliti.append(norm)
    return puliti


def ispeziona_account_github(account):
    """Interroga l'endpoint /users/{account}/repos (valido sia per utenti sia per organizzazioni)."""
    url_repos = f"https://api.github.com/users/{account}/repos?per_page=100"
    try:
        r = requests.get(url_repos, headers=GITHUB_HEADERS, timeout=15)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json()
    except Exception as e:
        print(f"  [!] Avviso su {account}: {e}")
        return None


def ispeziona_github_iccd():
    """Verifica i repository e le cartelle dei vocabolari controllati su ICCD-MiBACT."""
    print("=== 1. ISPEZIONE REPOSITORY GITHUB: ICCD-MiBACT ===")
    account_attivo = "ICCD-MiBACT"
    repos = ispeziona_account_github(account_attivo)

    if repos is None:
        account_attivo = "ICCD-MiC"
        repos = ispeziona_account_github(account_attivo)

    if not repos:
        print("[!] Nessun repository pubblico trovato.")
        return {"account": account_attivo, "totale_repository": 0, "repository": []}

    print(f"Account GitHub '{account_attivo}' — Repository pubblici trovati: {len(repos)}\n")

    keywords_repo = (
        "vocabol", "thesaur", "controllat", "normativ", "scheda",
        "arco", "soggetto", "iconograf", "merceolog", "dess", "standard", "ontolog"
    )
    riepilogo_repos = []
    candidati_albero = []

    for repo in sorted(repos, key=lambda x: x.get("name", "").lower()):
        nome = repo.get("name", "")
        descr = repo.get("description") or ""
        branch = repo.get("default_branch", "main")
        html_url = repo.get("html_url", "")
        testo_ricerca = f"{nome} {descr}".lower()
        rilevante = any(k in testo_ricerca for k in keywords_repo)

        print(f"  - {nome} ({html_url})")
        if descr:
            print(f"      Descrizione: {descr}")

        info_repo = {
            "nome": nome,
            "url": html_url,
            "descrizione": descr,
            "default_branch": branch,
            "rilevante": rilevante,
            "cartelle_top": [],
            "file_pertinenti": []
        }
        riepilogo_repos.append(info_repo)
        if rilevante:
            candidati_albero.append(info_repo)

    # Ispeziona la struttura interna dei repository pertinenti
    file_keywords = (
        "scheda-s", "scheda_s", "/s/", "/s_", "dess", "iconograf", "merceolog",
        "soggetto", "vocabol", "thesaur", "iconclass", "categoria", "tipo-evento"
    )
    print("\nIspezione cartelle e file nei repository pertinenti...")
    for info in candidati_albero:
        tree_url = f"https://api.github.com/repos/{account_attivo}/{info['nome']}/git/trees/{info['default_branch']}?recursive=1"
        try:
            tr = requests.get(tree_url, headers=GITHUB_HEADERS, timeout=20)
            if tr.status_code != 200:
                continue
            tree = tr.json().get("tree", [])
            cartelle_top = sorted({
                item["path"].split("/")[0] for item in tree if "/" in item.get("path", "")
            })
            pertinenti = [
                item["path"] for item in tree
                if item.get("type") == "blob" and any(fk in item["path"].lower() for fk in file_keywords)
            ]
            info["cartelle_top"] = cartelle_top
            info["file_pertinenti"] = pertinenti

            print(f"\n  * Repository: {info['nome']}")
            if cartelle_top:
                print(f"    Cartelle principali: {', '.join(cartelle_top[:20])}")
            if pertinenti:
                print(f"    File pertinenti trovati ({len(pertinenti)}):")
                for p in pertinenti[:15]:
                    print(f"      -> {p}")
                if len(pertinenti) > 15:
                    print(f"      ... (+ altri {len(pertinenti) - 15} file salvati in {OUT_JSON})")
            else:
                print("    Nessun file specifico per iconografia/merceologia rilevato.")
        except Exception as e:
            print(f"  [!] Errore ispezione {info['nome']}: {e}")

    return {
        "account": account_attivo,
        "totale_repository": len(repos),
        "repository": riepilogo_repos
    }


def main():
    github_report = ispeziona_github_iccd()

    print("\n=== 2. CONTEGGIO OCCORRENZE TRA VOCABOLARIO E DATASET / SUBSET ===")
    meta_voc = carica_metadati_vocabolario(TAXONOMY_FILE)
    voc_set = set(meta_voc.keys())

    with open(MANIFESTI_FILE, "r", encoding="utf-8") as f:
        raw_full = json.load(f)
    full_records = raw_full if isinstance(raw_full, list) else raw_full.get("manifesti", [])

    with open(BILANCIATO_FILE, "r", encoding="utf-8") as f:
        bil_records = json.load(f)["manifesti"]

    with open(PROPORZIONALE_FILE, "r", encoding="utf-8") as f:
        prop_records = json.load(f)["manifesti"]

    with open(POOL_FILE, "r", encoding="utf-8") as f:
        pool_records = json.load(f)["manifesti"]

    freq_full = Counter()
    for rec in full_records:
        for cat in estrai_categorie_grezze(rec):
            if cat in voc_set:
                freq_full[cat] += 1

    freq_bil = Counter(l for r in bil_records for l in r.get("target_labels", []))
    freq_prop = Counter(l for r in prop_records for l in r.get("target_labels", []))
    freq_pool = Counter(l for r in pool_records for l in r.get("target_labels", []))

    righe = []
    for lbl in sorted(voc_set, key=lambda x: freq_full[x], reverse=True):
        m = meta_voc[lbl]
        n_full = freq_full[lbl]
        n_prop = freq_prop[lbl]
        righe.append({
            "etichetta": lbl,
            "livello": m["livello"],
            "macro_categoria": m["macro_categoria"],
            "vocabolari": m["vocabolari"],
            "occorrenze_dataset_completo": n_full,
            "perc_dataset_completo": round((n_full / len(full_records)) * 100, 3),
            "occorrenze_subset_bilanciato": freq_bil[lbl],
            "occorrenze_subset_proporzionale": n_prop,
            "perc_subset_proporzionale": round((n_prop / len(prop_records)) * 100, 3),
            "occorrenze_pool_few_shot": freq_pool[lbl],
            "url_ufficiale": m["urls"]
        })

    with open(OUT_CSV, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(righe[0].keys()))
        writer.writeheader()
        writer.writerows(righe)

    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(
            {
                "ispezione_github_iccd": github_report,
                "riepilogo_conteggi": {
                    "totale_etichette_controllate": len(righe),
                    "assegnazioni_totali_dataset": sum(freq_full.values()),
                    "assegnazioni_totali_bilanciato": sum(freq_bil.values()),
                    "assegnazioni_totali_proporzionale": sum(freq_prop.values()),
                    "assegnazioni_totali_pool_few_shot": sum(freq_pool.values()),
                },
                "tabella_occorrenze": righe
            },
            f,
            ensure_ascii=False,
            indent=2
        )

    print(f"Assegnazioni totali delle 163 etichette nel dataset completo: {sum(freq_full.values())}")
    print(f"  - In subset_bilanciato.json:    {sum(freq_bil.values())} assegnazioni")
    print(f"  - In subset_proporzionale.json: {sum(freq_prop.values())} assegnazioni")
    print(f"  - In pool_few_shot.json:        {sum(freq_pool.values())} assegnazioni")
    print(f"\nAggiornati '{OUT_CSV}' e '{OUT_JSON}'.")


if __name__ == "__main__":
    main()
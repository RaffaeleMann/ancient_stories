import os
import re
import json
import time
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# --- CONFIGURAZIONE (nella cartella ~/manifesti/progetto) ---
LIMITE_MANIFESTI = None    # Imposta a None per scaricare tutti i 19.433 manifesti
SPARQL_ENDPOINT = "https://dati.cultura.gov.it/sparql"
IDS_CACHE_FILE = "ids_manifesti.json"
OUTPUT_JSON = "manifesti.json"
OUTPUT_DIR_IMG = "immagini"

BATCH_SIZE_SPARQL = 10    # Blocchi piccoli per evitare errori 502 del server
SPARQL_SAVE_EVERY = 50    # Salva manifesti.json ogni 50 record
IMG_WORKERS = 4           # Download simultanei delle immagini
IMG_SAVE_EVERY = 50       # Salva manifesti.json ogni 50 immagini

os.makedirs(OUTPUT_DIR_IMG, exist_ok=True)

# URI completi dei predicati ArCo / Dublin Core / FOAF
P_UNIQUE_ID = "https://w3id.org/arco/ontology/arco/uniqueIdentifier"
P_LABEL = "http://www.w3.org/2000/01/rdf-schema#label"
P_TYPE = "http://purl.org/dc/elements/1.1/type"
P_DATE = "http://purl.org/dc/elements/1.1/date"
P_CREATOR = "http://purl.org/dc/elements/1.1/creator"
P_DESC = "http://purl.org/dc/elements/1.1/description"
P_HIST = "https://w3id.org/arco/ontology/context-description/historicalInformation"
P_DEPICTION = "http://xmlns.com/foaf/0.1/depiction"
P_AFFIXED = "https://w3id.org/arco/ontology/denotative-description/hasAffixedElement"

P_RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
P_TRANSCRIPT = "https://w3id.org/arco/ontology/denotative-description/transcript"
P_POSITION = "https://w3id.org/arco/ontology/denotative-description/positionOnCulturalProperty"

# Sessione HTTP con retry automatici
session = requests.Session()
retries = Retry(total=4, backoff_factor=2, status_forcelist=[429, 500, 502, 503, 504])
session.mount("https://", HTTPAdapter(max_retries=retries))
session.mount("http://", HTTPAdapter(max_retries=retries))
session.headers.update({"User-Agent": "Mozilla/5.0 (DigitalHumanities-Research/1.0)"})


def save_json_atomic(filepath, data):
    """Salvataggio atomico su disco per evitare file corrotti in caso di interruzione."""
    tmp_file = filepath + ".tmp"
    with open(tmp_file, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp_file, filepath)


def run_sparql(query):
    """Esegue una query SELECT tramite GET sull'endpoint SPARQL del MiC."""
    headers = {"Accept": "application/sparql-results+json"}
    resp = session.get(
        SPARQL_ENDPOINT,
        params={"query": query, "format": "json"},
        headers=headers,
        timeout=30
    )
    resp.raise_for_status()
    return resp.json().get("results", {}).get("bindings", [])


def get_all_poster_ids():
    """Carica gli ID da ids_manifesti.json o li raccoglie tramite paginazione a cursore."""
    all_ids = []
    seen = set()
    last_id = None

    if os.path.exists(IDS_CACHE_FILE):
        with open(IDS_CACHE_FILE, "r", encoding="utf-8") as f:
            cache_data = json.load(f)
        if isinstance(cache_data, dict):
            all_ids = cache_data.get("ids", [])
            if cache_data.get("completato", False):
                print(f"Caricati {len(all_ids)} ID completi da '{IDS_CACHE_FILE}'.")
                return all_ids
        else:
            all_ids = cache_data

        seen = set(all_ids)
        if all_ids:
            last_id = all_ids[-1]

    print("Raccolgo gli ID mancanti dall'endpoint SPARQL...")
    page_size = 1000
    while True:
        filter_clause = ""
        if last_id:
            safe_last = last_id.replace('"', '\\"')
            filter_clause = f'FILTER(STR(?id) > "{safe_last}")'

        query = f"""
        PREFIX arco: <https://w3id.org/arco/ontology/arco/>
        PREFIX dc: <http://purl.org/dc/elements/1.1/>
        PREFIX foaf: <http://xmlns.com/foaf/0.1/>

        SELECT DISTINCT ?id WHERE {{
          ?entity dc:type "manifesto pubblicitario" ;
                  arco:uniqueIdentifier ?id ;
                  foaf:depiction ?img .
          {filter_clause}
        }}
        ORDER BY STR(?id)
        LIMIT {page_size}
        """
        bindings = run_sparql(query)
        if not bindings:
            save_json_atomic(IDS_CACHE_FILE, {"completato": True, "ids": all_ids})
            break

        for b in bindings:
            val = b.get("id", {}).get("value", "").strip()
            if val and val not in seen:
                seen.add(val)
                all_ids.append(val)

        last_id = bindings[-1].get("id", {}).get("value", "").strip()
        is_done = len(bindings) < page_size
        save_json_atomic(IDS_CACHE_FILE, {"completato": is_done, "ids": all_ids})
        print(f"  -> Raccolti {len(all_ids)} ID finora...")

        if is_done:
            break
        time.sleep(0.4)

    return all_ids


def fetch_triples_for_uris(uris, predicates, chunk_size=10):
    """Recupera triple dirette (?s ?p ?o) con singola clausola VALUES e fallback singolo."""
    if not uris:
        return []
    all_rows = []
    preds_in = ", ".join(f"<{p}>" for p in predicates)

    def query_subset(sub_uris):
        uris_block = " ".join(f"<{u}>" for u in sub_uris)
        query = f"""
        SELECT ?s ?p ?o WHERE {{
          VALUES ?s {{ {uris_block} }}
          ?s ?p ?o .
          FILTER(?p IN ({preds_in}))
        }}
        """
        return run_sparql(query)

    for i in range(0, len(uris), chunk_size):
        sub_uris = uris[i:i + chunk_size]
        try:
            all_rows.extend(query_subset(sub_uris))
        except Exception:
            for single_uri in sub_uris:
                try:
                    all_rows.extend(query_subset([single_uri]))
                except Exception as e_single:
                    print(f"    [!] Salto URI non raggiungibile ({single_uri}): {e_single}")
                time.sleep(0.3)
    return all_rows


def parse_dc_description(desc_text):
    """Scompone dc:description nelle 4 sotto-etichette ICCD standard."""
    if not desc_text:
        return None

    patterns = {
        "lettura_iconografica": r"Lettura iconografica:\s*(.*?)(?=\.\s*(?:Categoria merceologica|Nomi|Luoghi)|$)",
        "categoria_merceologica": r"Categoria merceologica(?:/\s*tipo evento)?:\s*(.*?)(?=\.\s*(?:Nomi|Luoghi)|$)",
        "nomi": r"Nomi:\s*(.*?)(?=\.\s*Luoghi|$)",
        "luoghi": r"Luoghi:\s*(.*?)(?:\.|$)"
    }
    parsed = {}
    for key, pat in patterns.items():
        match = re.search(pat, desc_text, flags=re.IGNORECASE | re.DOTALL)
        parsed[key] = match.group(1).strip().rstrip(".") if match else None
    return parsed


def fetch_batch_metadata(batch_ids):
    """Estrae metadati, autori ed elementi apposti per un blocco di ID."""
    manifesto_uris = [f"https://w3id.org/arco/resource/HistoricOrArtisticProperty/{i}" for i in batch_ids]

    main_preds = [
        P_UNIQUE_ID, P_LABEL, P_TYPE, P_DATE,
        P_CREATOR, P_DESC, P_HIST, P_DEPICTION, P_AFFIXED
    ]
    rows_main = fetch_triples_for_uris(manifesto_uris, main_preds, chunk_size=10)

    agg = {}
    for item_id in batch_ids:
        uri = f"https://w3id.org/arco/resource/HistoricOrArtisticProperty/{item_id}"
        agg[uri] = {
            "arco_uniqueIdentifier": item_id,
            "uri": uri,
            "rdfs_label": None,
            "rdfs_label_it": None,
            "dc_type": None,
            "dc_date": None,
            "creator_raw": [],
            "dc_description": None,
            "acd_historicalInformation": None,
            "depictions": [],
            "affixed_uris": []
        }

    creator_uris_to_resolve = set()
    affixed_uris_to_resolve = set()

    for r in rows_main:
        s = r.get("s", {}).get("value")
        p = r.get("p", {}).get("value")
        o_obj = r.get("o", {})
        o = o_obj.get("value", "").strip()
        lang = o_obj.get("xml:lang", "")

        if s not in agg or not o:
            continue
        rec = agg[s]

        if p == P_UNIQUE_ID:
            rec["arco_uniqueIdentifier"] = o
        elif p == P_LABEL:
            if lang == "it":
                rec["rdfs_label_it"] = o
            elif not rec["rdfs_label"]:
                rec["rdfs_label"] = o
        elif p == P_TYPE and not rec["dc_type"]:
            rec["dc_type"] = o
        elif p == P_DATE and not rec["dc_date"]:
            rec["dc_date"] = o
        elif p == P_DESC and not rec["dc_description"]:
            rec["dc_description"] = o
        elif p == P_HIST and not rec["acd_historicalInformation"]:
            rec["acd_historicalInformation"] = o
        elif p == P_CREATOR:
            if o not in rec["creator_raw"]:
                rec["creator_raw"].append(o)
            if o.startswith("http"):
                creator_uris_to_resolve.add(o)
        elif p == P_DEPICTION:
            if o not in rec["depictions"]:
                rec["depictions"].append(o)
        elif p == P_AFFIXED:
            if o not in rec["affixed_uris"]:
                rec["affixed_uris"].append(o)
            affixed_uris_to_resolve.add(o)

    # Risolve i nomi degli autori (Agent -> rdfs:label)
    creator_labels = {}
    if creator_uris_to_resolve:
        rows_creators = fetch_triples_for_uris(list(creator_uris_to_resolve), [P_LABEL], chunk_size=15)
        for r in rows_creators:
            s = r.get("s", {}).get("value")
            o = r.get("o", {}).get("value", "").strip()
            if s and o and s not in creator_labels:
                creator_labels[s] = o

    # Dereferenzia a-dd:hasAffixedElement tenendo solo Inscription e Brand
    affixed_details = {}
    if affixed_uris_to_resolve:
        aff_preds = [P_RDF_TYPE, P_LABEL, P_TRANSCRIPT, P_POSITION]
        rows_aff = fetch_triples_for_uris(list(affixed_uris_to_resolve), aff_preds, chunk_size=15)
        temp_aff = {}
        for r in rows_aff:
            s = r.get("s", {}).get("value")
            p = r.get("p", {}).get("value")
            o = r.get("o", {}).get("value", "").strip()
            if not s or not o:
                continue
            if s not in temp_aff:
                temp_aff[s] = {"uri": s, "types": [], "label": None, "transcript": None, "position": None}
            if p == P_RDF_TYPE:
                temp_aff[s]["types"].append(o.split("/")[-1].split("#")[-1])
            elif p == P_LABEL and not temp_aff[s]["label"]:
                temp_aff[s]["label"] = o
            elif p == P_TRANSCRIPT and not temp_aff[s]["transcript"]:
                temp_aff[s]["transcript"] = o
            elif p == P_POSITION and not temp_aff[s]["position"]:
                temp_aff[s]["position"] = o

        for s, info in temp_aff.items():
            valid_types = [t for t in info["types"] if t in ("Inscription", "Brand")]
            if valid_types:
                affixed_details[s] = {
                    "uri": info["uri"],
                    "tipo": valid_types[0],
                    "label": info["label"],
                    "transcript": info["transcript"],
                    "position": info["position"]
                }

    results = []
    for item_id in batch_ids:
        uri = f"https://w3id.org/arco/resource/HistoricOrArtisticProperty/{item_id}"
        rec = agg[uri]

        resolved_creators = []
        for c in rec["creator_raw"]:
            name = creator_labels.get(c, c) if c.startswith("http") else c
            if name and name not in resolved_creators:
                resolved_creators.append(name)

        depictions = rec["depictions"]
        depiction_url = next((u for u in depictions if "fullsize" in u), depictions[0] if depictions else None)

        local_path = os.path.join(OUTPUT_DIR_IMG, f"{rec['arco_uniqueIdentifier']}.jpg")
        img_locale = local_path if os.path.exists(local_path) else None

        affixed_list = [affixed_details[u] for u in rec["affixed_uris"] if u in affixed_details]

        results.append({
            "arco_uniqueIdentifier": rec["arco_uniqueIdentifier"],
            "uri": rec["uri"],
            "rdfs_label": rec["rdfs_label_it"] or rec["rdfs_label"],
            "dc_type": rec["dc_type"],
            "dc_date": rec["dc_date"],
            "dc_creator": resolved_creators if resolved_creators else None,
            "dc_description": rec["dc_description"],
            "dc_description_parsed": parse_dc_description(rec["dc_description"]),
            "acd_historicalInformation": rec["acd_historicalInformation"],
            "add_hasAffixedElement": affixed_list,
            "foaf_depiction": depiction_url,
            "immagine_locale": img_locale
        })

    return results


def download_single_image(record):
    """Scarica la singola immagine per un record e restituisce (id, percorso_locale)."""
    item_id = record["arco_uniqueIdentifier"]
    url = record["foaf_depiction"]
    dest_path = os.path.join(OUTPUT_DIR_IMG, f"{item_id}.jpg")

    if os.path.exists(dest_path):
        return item_id, dest_path

    try:
        r = session.get(url, stream=True, timeout=30)
        r.raise_for_status()
        with open(dest_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)
        return item_id, dest_path
    except Exception:
        return item_id, None


def main():
    all_ids = get_all_poster_ids()
    totale_catalogo = len(all_ids)

    if LIMITE_MANIFESTI is not None:
        target_ids = all_ids[:LIMITE_MANIFESTI]
        print(f"Modalità campione: elaboro i primi {len(target_ids)} manifesti su {totale_catalogo} totali.")
    else:
        target_ids = all_ids
        print(f"Modalità completa: elaboro tutti i {len(target_ids)} manifesti.")

    total = len(target_ids)

    # FASE 1: Estrazione metadati JSON via SPARQL
    dataset = []
    if os.path.exists(OUTPUT_JSON):
        with open(OUTPUT_JSON, "r", encoding="utf-8") as f:
            dataset = json.load(f)

    existing_map = {item["arco_uniqueIdentifier"]: item for item in dataset}
    missing_ids = [i for i in target_ids if i not in existing_map]

    if missing_ids:
        print(f"\n--- FASE 1: Estrazione metadati SPARQL ({len(missing_ids)} mancanti su {total}) ---")
        try:
            for start in range(0, len(missing_ids), BATCH_SIZE_SPARQL):
                batch = missing_ids[start:start + BATCH_SIZE_SPARQL]
                batch_records = fetch_batch_metadata(batch)
                for rec in batch_records:
                    existing_map[rec["arco_uniqueIdentifier"]] = rec

                dataset = [existing_map[i] for i in target_ids if i in existing_map]
                if len(dataset) % SPARQL_SAVE_EVERY == 0 or len(dataset) == total:
                    save_json_atomic(OUTPUT_JSON, dataset)
                print(f"  -> Metadati elaborati: {len(dataset)}/{total}")
                time.sleep(0.4)
        except KeyboardInterrupt:
            print("\nInterruzione manuale durante Fase 1. Salvataggio...")
            save_json_atomic(OUTPUT_JSON, dataset)
            return

        save_json_atomic(OUTPUT_JSON, dataset)
        print(f"Fase 1 completata! '{OUTPUT_JSON}' contiene {len(dataset)} record.\n")
    else:
        dataset = [existing_map[i] for i in target_ids]
        print(f"\nFase 1 già completata per questi {len(dataset)} manifesti.\n")

    # FASE 2: Download parallelo delle immagini mancanti
    records_by_id = {item["arco_uniqueIdentifier"]: item for item in dataset}
    for item in dataset:
        p = os.path.join(OUTPUT_DIR_IMG, f"{item['arco_uniqueIdentifier']}.jpg")
        if os.path.exists(p):
            item["immagine_locale"] = p

    to_download = [
        item for item in dataset
        if item.get("foaf_depiction") and not item.get("immagine_locale")
    ]

    print(f"--- FASE 2: Download immagini ({total - len(to_download)} già presenti, {len(to_download)} da scaricare) ---")
    if not to_download:
        save_json_atomic(OUTPUT_JSON, dataset)
        print("Tutte le immagini del campione sono già state scaricate!")
        return

    downloaded_count = 0
    try:
        for chunk_start in range(0, len(to_download), IMG_SAVE_EVERY):
            chunk = to_download[chunk_start:chunk_start + IMG_SAVE_EVERY]
            with ThreadPoolExecutor(max_workers=IMG_WORKERS) as executor:
                futures = [executor.submit(download_single_image, rec) for rec in chunk]
                for future in as_completed(futures):
                    item_id, local_path = future.result()
                    if local_path:
                        records_by_id[item_id]["immagine_locale"] = local_path
                        downloaded_count += 1

            save_json_atomic(OUTPUT_JSON, dataset)
            tot_presenti = (total - len(to_download)) + downloaded_count
            print(f"  -> Immagini salvate su disco: {tot_presenti}/{total}")

    except KeyboardInterrupt:
        print("\nInterruzione manuale rilevata. Salvataggio dello stato in corso...")
    finally:
        save_json_atomic(OUTPUT_JSON, dataset)
        print(f"Salvataggio completato in '{OUTPUT_JSON}'.")


if __name__ == "__main__":
    main()
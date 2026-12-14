import json
import time
import requests

INPUT_TASSONOMIA = "tassonomia_categorie.json"
OUTPUT_ALIGN = "allineamento_vocabolari.json"
TOP_N = 500  # Prime 100 keyword (67% delle occorrenze totali)

HEADERS = {
    "User-Agent": "DigitalHumanities-Research/1.0 (VocabularyAlignment)",
    "Accept": "application/sparql-results+json"
}


def format_values_it(labels_batch):
    """Formatta le label come letterali @it per sfruttare gli indici SPARQL."""
    items = []
    for l in labels_batch:
        clean = l.replace("\\", "\\\\").replace('"', '\\"')
        items.append(f'"{clean}"@it')
    return " ".join(items)


def query_getty_aat(labels_batch):
    """Cerca corrispondenze indicizzate (@it) nel Getty Art & Architecture Thesaurus."""
    values_str = format_values_it(labels_batch)
    query = f"""
    PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    SELECT DISTINCT ?label ?uri WHERE {{
      VALUES ?label {{ {values_str} }}
      ?uri rdfs:label|skos:prefLabel|skos:altLabel ?label .
      FILTER(STRSTARTS(STR(?uri), "http://vocab.getty.edu/aat/"))
    }}
    """
    matches = {}
    try:
        r = requests.get(
            "https://vocab.getty.edu/sparql.json",
            params={"query": query},
            headers=HEADERS,
            timeout=15
        )
        r.raise_for_status()
        for b in r.json().get("results", {}).get("bindings", []):
            lbl = b["label"]["value"].strip().lower()
            uri = b["uri"]["value"]
            if uri not in matches.get(lbl, []):
                matches.setdefault(lbl, []).append(uri)
    except Exception as e:
        print(f"  [!] Getty AAT saltato per questo blocco: {e}")
    return matches


def query_eurovoc(labels_batch):
    """Cerca corrispondenze indicizzate (@it) nel thesaurus europeo EuroVoc."""
    values_str = format_values_it(labels_batch)
    query = f"""
    PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
    SELECT DISTINCT ?label ?uri WHERE {{
      VALUES ?label {{ {values_str} }}
      ?uri a skos:Concept ;
           skos:prefLabel|skos:altLabel ?label .
      FILTER(STRSTARTS(STR(?uri), "http://eurovoc.europa.eu/"))
    }}
    """
    matches = {}
    try:
        r = requests.get(
            "https://publications.europa.eu/webapi/rdf/sparql",
            params={"query": query, "format": "json"},
            headers=HEADERS,
            timeout=15
        )
        r.raise_for_status()
        for b in r.json().get("results", {}).get("bindings", []):
            lbl = b["label"]["value"].strip().lower()
            uri = b["uri"]["value"]
            if uri not in matches.get(lbl, []):
                matches.setdefault(lbl, []).append(uri)
    except Exception as e:
        print(f"  [!] EuroVoc saltato per questo blocco: {e}")
    return matches


def query_schema_gov(labels_batch, stato_endpoint):
    """Tenta schema.gov.it (@it) ma si disattiva subito se il server è in 503."""
    if not stato_endpoint["attivo"]:
        return {}
    values_str = format_values_it(labels_batch)
    query = f"""
    PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
    SELECT DISTINCT ?label ?uri WHERE {{
      VALUES ?label {{ {values_str} }}
      ?uri a skos:Concept ;
           skos:prefLabel ?label .
    }}
    """
    matches = {}
    try:
        r = requests.get(
            "https://schema.gov.it/sparql",
            params={"query": query, "format": "json"},
            headers=HEADERS,
            timeout=8
        )
        r.raise_for_status()
        for b in r.json().get("results", {}).get("bindings", []):
            lbl = b["label"]["value"].strip().lower()
            uri = b["uri"]["value"]
            if uri not in matches.get(lbl, []):
                matches.setdefault(lbl, []).append(uri)
    except Exception:
        stato_endpoint["attivo"] = False
        print("  [!] schema.gov.it non raggiungibile (503/timeout): disattivato per i blocchi successivi.")
    return matches


def query_wikidata_single(label):
    """Cerca corrispondenza esatta su Wikidata in lingua italiana."""
    try:
        r = requests.get(
            "https://www.wikidata.org/w/api.php",
            params={
                "action": "wbsearchentities",
                "search": label,
                "language": "it",
                "uselang": "it",
                "format": "json",
                "limit": 3
            },
            headers={"User-Agent": HEADERS["User-Agent"]},
            timeout=10
        )
        r.raise_for_status()
        for item in r.json().get("search", []):
            if item.get("label", "").strip().lower() == label:
                return {
                    "qid": item["id"],
                    "uri": item["concepturi"],
                    "descrizione": item.get("description")
                }
    except Exception:
        pass
    return None


def main():
    with open(INPUT_TASSONOMIA, "r", encoding="utf-8") as f:
        tass = json.load(f)

    top_items = tass["vocabolario_frequenze"][:TOP_N]
    labels = [x["label"] for x in top_items]

    print(f"Verifica allineamento sulle prime {len(labels)} label...\n")

    aat_hits = {}
    eurovoc_hits = {}
    schema_hits = {}
    stato_schema = {"attivo": True}

    for i in range(0, len(labels), 25):
        batch = labels[i:i + 25]
        print(f"  -> Interrogazione thesauri SPARQL: blocco {i // 25 + 1}/{(len(labels) - 1) // 25 + 1}...")
        aat_hits.update(query_getty_aat(batch))
        eurovoc_hits.update(query_eurovoc(batch))
        schema_hits.update(query_schema_gov(batch, stato_schema))
        time.sleep(0.3)

    print("  -> Verifica corrispondenze su Wikidata (@it)...")
    wd_hits = {}
    for lbl in labels:
        hit = query_wikidata_single(lbl)
        if hit:
            wd_hits[lbl] = hit
        time.sleep(0.1)

    risultati = []
    for item in top_items:
        lbl = item["label"]
        risultati.append({
            "label": lbl,
            "frequenza": item["frequenza"],
            "getty_aat": aat_hits.get(lbl, []),
            "eurovoc": eurovoc_hits.get(lbl, []),
            "schema_gov_it": schema_hits.get(lbl, []),
            "wikidata": wd_hits.get(lbl)
        })

    c_aat = sum(1 for r in risultati if r["getty_aat"])
    c_euro = sum(1 for r in risultati if r["eurovoc"])
    c_schema = sum(1 for r in risultati if r["schema_gov_it"])
    c_wd = sum(1 for r in risultati if r["wikidata"])
    c_any = sum(1 for r in risultati if r["getty_aat"] or r["eurovoc"] or r["schema_gov_it"] or r["wikidata"])

    print("\n=== RISULTATI ALLINEAMENTO (TOP 100 LABEL) ===")
    print(f"Corrispondenze su Getty AAT (@it):          {c_aat}/{TOP_N}")
    print(f"Corrispondenze su EuroVoc (@it):            {c_euro}/{TOP_N}")
    print(f"Corrispondenze su Schema.gov.it (@it):      {c_schema}/{TOP_N}")
    print(f"Corrispondenze su Wikidata (@it):           {c_wd}/{TOP_N}")
    print(f"Copertura combinata (almeno 1 fonte):       {c_any}/{TOP_N}\n")

    unmatched = [r["label"] for r in risultati if not (r["getty_aat"] or r["eurovoc"] or r["schema_gov_it"] or r["wikidata"])]
    print("Esempi di label NON presenti come match esatto (locuzioni specifiche ICCD):")
    for u in unmatched[:15]:
        print(f"  - {u}")

    with open(OUTPUT_ALIGN, "w", encoding="utf-8") as f:
        json.dump({
            "riepilogo": {
                "label_analizzate": TOP_N,
                "match_getty_aat": c_aat,
                "match_eurovoc": c_euro,
                "match_schema_gov": c_schema,
                "match_wikidata": c_wd,
                "copertura_combinata": c_any
            },
            "dettaglio_allineamento": risultati
        }, f, ensure_ascii=False, indent=2)

    print(f"\nReport salvato in '{OUTPUT_ALIGN}'.")


if __name__ == "__main__":
    main()
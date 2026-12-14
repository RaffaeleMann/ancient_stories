import json
import requests

TAXONOMY_FILE = "tassonomia_finale_provenance.json"
REPORT_FILE = "report_iccd_e_occorrenze.json"
OUT_GROUNDING = "grounding_vocabolario.json"

HEADERS_SPARQL = {
    "User-Agent": "DigitalHumanities-Research/1.0 (GroundingBuilder)",
    "Accept": "application/sparql-results+json"
}


def fetch_info_eurovoc(uris):
    """Recupera definizioni, concetti broader (@it) e microthesaurus (@it) da EuroVoc via POST."""
    if not uris:
        return {}
    info_map = {u: {"def": None, "broader": set(), "domini": set()} for u in uris}
    uri_list = list(uris)

    for i in range(0, len(uri_list), 20):
        batch = uri_list[i:i + 20]
        values_str = " ".join(f"<{u}>" for u in batch)
        query = f"""
        PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
        PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
        SELECT DISTINCT ?uri ?nota ?broaderLbl ?domainLbl WHERE {{
          VALUES ?uri {{ {values_str} }}
          OPTIONAL {{
            ?uri skos:definition|skos:scopeNote ?nota .
            FILTER(LANG(?nota) IN ("it", "en"))
          }}
          OPTIONAL {{
            ?uri skos:broader ?b .
            ?b skos:prefLabel ?broaderLbl .
            FILTER(LANG(?broaderLbl) = "it")
          }}
          OPTIONAL {{
            ?uri skos:inScheme ?s .
            ?s skos:prefLabel|rdfs:label ?domainLbl .
            FILTER(LANG(?domainLbl) = "it")
            FILTER(?s != <http://eurovoc.europa.eu/100141>)
          }}
        }}
        """
        try:
            r = requests.post(
                "https://publications.europa.eu/webapi/rdf/sparql",
                data={"query": query},
                headers=HEADERS_SPARQL,
                timeout=20
            )
            r.raise_for_status()
            for b in r.json().get("results", {}).get("bindings", []):
                u = b["uri"]["value"]
                if "nota" in b:
                    txt = b["nota"]["value"].strip()
                    lang = b["nota"].get("xml:lang", "")
                    if info_map[u]["def"] is None or lang == "it":
                        info_map[u]["def"] = txt
                if "broaderLbl" in b:
                    info_map[u]["broader"].add(b["broaderLbl"]["value"].strip())
                if "domainLbl" in b:
                    info_map[u]["domini"].add(b["domainLbl"]["value"].strip())
        except Exception as e:
            print(f"  [!] Avviso EuroVoc: {e}")

    risultato = {}
    for u, dati in info_map.items():
        parti = []
        if dati["def"]:
            parti.append(dati["def"])
        if dati["broader"]:
            parti.append(f"concetto padre: {', '.join(sorted(dati['broader']))}")
        if dati["domini"]:
            parti.append(f"ambito: {', '.join(sorted(dati['domini'])[:2])}")
        if parti:
            risultato[u] = "; ".join(parti)
    return risultato


def fetch_info_getty(uris):
    """Recupera scopeNote e concetti broader da Getty AAT via POST."""
    if not uris:
        return {}
    info_map = {u: {"def": None, "broader": set()} for u in uris}
    uri_list = list(uris)

    for i in range(0, len(uri_list), 15):
        batch = uri_list[i:i + 15]
        values_str = " ".join(f"<{u}>" for u in batch)
        query = f"""
        PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
        PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
        PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
        SELECT DISTINCT ?uri ?nota ?broaderLbl WHERE {{
          VALUES ?uri {{ {values_str} }}
          OPTIONAL {{
            ?uri skos:scopeNote/rdf:value ?nota .
            FILTER(LANG(?nota) IN ("it", "en"))
          }}
          OPTIONAL {{
            ?uri skos:broader ?b .
            ?b rdfs:label|skos:prefLabel ?broaderLbl .
            FILTER(LANG(?broaderLbl) IN ("it", "en"))
          }}
        }}
        """
        try:
            r = requests.post(
                "https://vocab.getty.edu/sparql",
                data={"query": query},
                headers=HEADERS_SPARQL,
                timeout=20
            )
            r.raise_for_status()
            for b in r.json().get("results", {}).get("bindings", []):
                u = b["uri"]["value"]
                if "nota" in b:
                    txt = b["nota"]["value"].strip()
                    lang = b["nota"].get("xml:lang", "")
                    if info_map[u]["def"] is None or lang == "it":
                        info_map[u]["def"] = txt
                if "broaderLbl" in b:
                    info_map[u]["broader"].add(b["broaderLbl"]["value"].strip())
        except Exception as e:
            print(f"  [!] Avviso Getty AAT: {e}")

    risultato = {}
    for u, dati in info_map.items():
        parti = []
        if dati["def"]:
            parti.append(dati["def"])
        elif dati["broader"]:
            parti.append(f"broader AAT: {', '.join(sorted(dati['broader'])[:2])}")
        if parti:
            risultato[u] = "; ".join(parti)
    return risultato


def main():
    with open(TAXONOMY_FILE, "r", encoding="utf-8") as f:
        tass = json.load(f)

    with open(REPORT_FILE, "r", encoding="utf-8") as f:
        rep = json.load(f)

    freq_map = {
        r["etichetta"]: r["occorrenze_dataset_completo"]
        for r in rep.get("tabella_occorrenze", [])
    }

    eurovoc_uris = set()
    getty_uris = set()

    def raccogli_uri(sottoalbero):
        for nodo in sottoalbero.values():
            for a in nodo.get("alignments", []):
                if a["vocabulary"] == "EuroVoc":
                    eurovoc_uris.add(a["concept_uri"])
                elif a["vocabulary"] == "Getty AAT":
                    getty_uris.add(a["concept_uri"])
            raccogli_uri(nodo.get("sottocategorie", {}))

    raccogli_uri(tass.get("albero_gerarchico", {}))

    print("Arricchimento semantico da Knowledge Graph (EuroVoc & Getty AAT)...")
    def_euro = fetch_info_eurovoc(eurovoc_uris)
    def_getty = fetch_info_getty(getty_uris)
    print(f"  - Schede semantiche recuperate: {len(def_euro)}/{len(eurovoc_uris)} da EuroVoc, {len(def_getty)}/{len(getty_uris)} da Getty AAT")

    lista_flat = []
    mappa_gerarchica = {}
    schede_kg = {}

    def estrai_nota_nodo(nodo):
        parti = []
        for a in nodo.get("alignments", []):
            u = a["concept_uri"]
            if a["vocabulary"] == "Getty AAT" and u in def_getty:
                parti.append(f"[Getty AAT] {def_getty[u]}")
            elif a["vocabulary"] == "EuroVoc" and u in def_euro:
                parti.append(f"[EuroVoc] {def_euro[u]}")
        return " | ".join(dict.fromkeys(parti)) if parti else None

    def raccogli_discendenti(sottoalbero):
        voci = []
        for nome, nodo in sottoalbero.items():
            voci.append(nome)
            voci.extend(raccogli_discendenti(nodo.get("sottocategorie", {})))
        return voci

    def visita(sottoalbero, percorso=None):
        percorso = percorso or []
        for nome, nodo in sottoalbero.items():
            lista_flat.append(nome)
            nota = estrai_nota_nodo(nodo)
            nuovo_percorso = percorso + [nome]

            schede_kg[nome] = {
                "etichetta": nome,
                "percorso_gerarchico": " > ".join(nuovo_percorso),
                "frequenza_catalogo": freq_map.get(nome, 0),
                "fonti": nodo.get("vocabolari_controllati", []),
                "uri_ufficiali": [a["concept_uri"] for a in nodo.get("alignments", [])],
                "definizione_kg": nota
            }
            visita(nodo.get("sottocategorie", {}), nuovo_percorso)

    albero = tass.get("albero_gerarchico", {})
    visita(albero)

    for radice, nodo in albero.items():
        mappa_gerarchica[radice] = raccogli_discendenti(nodo.get("sottocategorie", {}))

    lista_flat_ordinata = sorted(lista_flat, key=lambda x: freq_map.get(x, 0), reverse=True)

    testo_gerarchico = []
    for radice, figli in mappa_gerarchica.items():
        if figli:
            testo_gerarchico.append(f"- {radice}: {', '.join(figli)}")
        else:
            testo_gerarchico.append(f"- {radice}")

    testo_kg = []
    for lbl in lista_flat_ordinata:
        info = schede_kg[lbl]
        if info["definizione_kg"]:
            testo_kg.append(f"- {lbl} ({info['percorso_gerarchico']}): {info['definizione_kg']}")
        else:
            testo_kg.append(f"- {lbl} ({info['percorso_gerarchico']})")

    output = {
        "descrizione": "Formati di grounding del vocabolario controllato per esperimenti Zero-Shot e Few-Shot",
        "totale_etichette": len(lista_flat_ordinata),
        "json_schema_output": {
            "type": "object",
            "properties": {
                "target_labels": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": lista_flat_ordinata
                    },
                    "minItems": 1,
                    "description": "Una o più categorie merceologiche selezionate esclusivamente dal vocabolario controllato."
                }
            },
            "required": ["target_labels"]
        },
        "formato_1_flat": {
            "etichette_ordinate_per_frequenza": lista_flat_ordinata,
            "prompt_block": ", ".join(lista_flat_ordinata)
        },
        "formato_2_gerarchico": {
            "macro_categorie_e_figli": mappa_gerarchica,
            "prompt_block": "\n".join(testo_gerarchico)
        },
        "formato_3_kg_enriched": {
            "schede_concetti": schede_kg,
            "prompt_block": "\n".join(testo_kg)
        }
    }

    with open(OUT_GROUNDING, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    con_def = sum(1 for v in schede_kg.values() if v["definizione_kg"])
    print(f"\nGenerato '{OUT_GROUNDING}' con 3 strategie di grounding ({con_def}/{len(schede_kg)} concetti arricchiti con contesto KG).")


if __name__ == "__main__":
    main()
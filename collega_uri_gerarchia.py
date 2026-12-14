import json

HIERARCHY_FILE = "gerarchia_etichette.json"
ALIGN_FILE = "allineamento_vocabolari.json"
OUTPUT_FILE = "gerarchia_etichette_allineata.json"


def main():
    with open(HIERARCHY_FILE, "r", encoding="utf-8") as f:
        gerarchia = json.load(f)

    with open(ALIGN_FILE, "r", encoding="utf-8") as f:
        allineamento = json.load(f)

    uri_map = {}
    for item in allineamento.get("dettaglio_allineamento", []):
        lbl = item["label"]
        links = {}
        if item.get("eurovoc"):
            links["eurovoc"] = item["eurovoc"]
        if item.get("getty_aat"):
            links["getty_aat"] = item["getty_aat"]
        if item.get("wikidata"):
            links["wikidata"] = item["wikidata"]["uri"]
        if links:
            uri_map[lbl] = links

    nodi_arricchiti = 0

    def arricchisci_nodo(nome, nodo):
        nonlocal nodi_arricchiti
        if nome in uri_map:
            nodo["exact_match"] = uri_map[nome]
            nodi_arricchiti += 1
        for figlio_nome, figlio_nodo in nodo.get("sottocategorie", {}).items():
            arricchisci_nodo(figlio_nome, figlio_nodo)

    for radice_nome, radice_nodo in gerarchia.get("albero_gerarchico", {}).items():
        arricchisci_nodo(radice_nome, radice_nodo)

    gerarchia["allineamento_esterno"] = {
        "fonti": ["EuroVoc (@it)", "Getty AAT (@it)", "Wikidata (@it)"],
        "nodi_gerarchia_con_exact_match": nodi_arricchiti
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(gerarchia, f, ensure_ascii=False, indent=2)

    print(f"Creato '{OUTPUT_FILE}' con {nodi_arricchiti} nodi collegati a URI esterni.")


if __name__ == "__main__":
    main()
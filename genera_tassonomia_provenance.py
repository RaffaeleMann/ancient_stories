import json

HIERARCHY_FILE = "gerarchia_etichette.json"
ALIGN_FILE = "allineamento_vocabolari.json"
OUTPUT_FILE = "tassonomia_finale_provenance.json"

# Solo vocabolari controllati ufficiali selezionati
FONTI_ATTIVE = {"EuroVoc", "Getty AAT"}

SCHEMI_URI = {
    "EuroVoc": "http://eurovoc.europa.eu/",
    "Getty AAT": "http://vocab.getty.edu/aat/",
}


def main():
    with open(HIERARCHY_FILE, "r", encoding="utf-8") as f:
        gerarchia = json.load(f)

    with open(ALIGN_FILE, "r", encoding="utf-8") as f:
        allineamento = json.load(f)

    # Mappa esclusivamente le label presenti in EuroVoc e/o Getty AAT
    provenance_map = {}
    for item in allineamento.get("dettaglio_allineamento", []):
        lbl = item["label"]
        alignments = []

        if "EuroVoc" in FONTI_ATTIVE and item.get("eurovoc"):
            for uri in item["eurovoc"]:
                alignments.append({
                    "vocabulary": "EuroVoc",
                    "scheme_uri": SCHEMI_URI["EuroVoc"],
                    "concept_uri": uri,
                    "relation": "skos:exactMatch"
                })

        if "Getty AAT" in FONTI_ATTIVE and item.get("getty_aat"):
            for uri in item["getty_aat"]:
                alignments.append({
                    "vocabulary": "Getty AAT",
                    "scheme_uri": SCHEMI_URI["Getty AAT"],
                    "concept_uri": uri,
                    "relation": "skos:exactMatch"
                })

        if alignments:
            provenance_map[lbl] = alignments

    stats = {
        "nodi_controllati_totali": 0,
        "radici_controllate": 0,
        "solo_eurovoc": 0,
        "solo_getty_aat": 0,
        "entrambi": 0
    }

    def filtra_albero(sottoalbero, padre_controllato=None):
        """Mantiene solo i nodi presenti nei vocabolari ufficiali, promuovendo i discendenti validi."""
        risultato = {}
        nodi_ordinati = sorted(
            sottoalbero.items(),
            key=lambda item: item[1]["frequenza"],
            reverse=True
        )

        for nome, nodo in nodi_ordinati:
            esterni = provenance_map.get(nome)

            if esterni:
                stats["nodi_controllati_totali"] += 1
                if padre_controllato is None:
                    stats["radici_controllate"] += 1

                fonti_usate = sorted({a["vocabulary"] for a in esterni})
                if fonti_usate == ["EuroVoc"]:
                    stats["solo_eurovoc"] += 1
                elif fonti_usate == ["Getty AAT"]:
                    stats["solo_getty_aat"] += 1
                else:
                    stats["entrambi"] += 1

                figli_filtrati = filtra_albero(
                    nodo.get("sottocategorie", {}),
                    padre_controllato=nome
                )

                risultato[nome] = {
                    "frequenza": nodo["frequenza"],
                    "padre_controllato": padre_controllato,
                    "vocabolari_controllati": fonti_usate,
                    "alignments": esterni,
                    "sottocategorie": figli_filtrati
                }
            else:
                # Scarta il nodo non controllato e aggancia gli eventuali figli validi all'antenato superiore
                figli_promossi = filtra_albero(
                    nodo.get("sottocategorie", {}),
                    padre_controllato=padre_controllato
                )
                risultato.update(figli_promossi)

        return risultato

    albero_controllato = filtra_albero(gerarchia.get("albero_gerarchico", {}))

    output_data = {
        "descrizione": "Tassonomia gerarchica filtrata: esclusivamente concetti allineati a vocabolari controllati ufficiali",
        "vocabolari_controllati": sorted(FONTI_ATTIVE),
        "statistiche": stats,
        "albero_gerarchico": albero_controllato
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    print(f"Aggiornato '{OUTPUT_FILE}' con soli termini da vocabolari controllati ufficiali.")
    print(
        f"Totale concetti: {stats['nodi_controllati_totali']} "
        f"(Radici: {stats['radici_controllate']} | "
        f"Solo EuroVoc: {stats['solo_eurovoc']} | "
        f"Solo Getty AAT: {stats['solo_getty_aat']} | "
        f"Entrambi: {stats['entrambi']})"
    )


if __name__ == "__main__":
    main()
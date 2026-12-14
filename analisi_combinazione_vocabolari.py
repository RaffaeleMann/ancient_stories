import json

ALIGN_FILE = "allineamento_vocabolari.json"
TASSONOMIA_FILE = "tassonomia_categorie.json"


def main():
    with open(ALIGN_FILE, "r", encoding="utf-8") as f:
        align_data = json.load(f)

    with open(TASSONOMIA_FILE, "r", encoding="utf-8") as f:
        tass_data = json.load(f)

    tot_occorrenze_catalogo = tass_data["statistiche_vocabolario"]["occorrenze_totali"]
    dettagli = align_data["dettaglio_allineamento"]
    freq_map = {x["label"]: x["frequenza"] for x in dettagli}

    # Costruisce gli insiemi di label coperte da ciascuna fonte attiva
    fonti = {
        "EuroVoc": {x["label"] for x in dettagli if x.get("eurovoc")},
        "Getty AAT": {x["label"] for x in dettagli if x.get("getty_aat")},
        "Wikidata": {x["label"] for x in dettagli if x.get("wikidata")},
    }
    # Rimuove eventuali fonti con 0 match
    fonti = {k: v for k, v in fonti.items() if v}

    print("=== 1. COPERTURA SINGOLA (LABEL DISTINTE E OCCORRENZE NEL CATALOGO) ===")
    for nome, labels in sorted(fonti.items(), key=lambda item: len(item[1]), reverse=True):
        occ = sum(freq_map[l] for l in labels)
        perc_occ = (occ / tot_occorrenze_catalogo) * 100
        print(f"  * {nome:12s}: {len(labels):3d}/500 label  |  {occ:6d} occorrenze ({perc_occ:5.2f}% del catalogo)")

    print("\n=== 2. ANALISI RIDONDANZA VS. CONTRIBUTO ESCLUSIVO ===")
    for nome, labels in sorted(fonti.items(), key=lambda item: len(item[1]), reverse=True):
        altre_fonti = set().union(*(v for k, v in fonti.items() if k != nome))
        esclusive = sorted(labels - altre_fonti, key=lambda l: freq_map[l], reverse=True)
        ridondanti = labels & altre_fonti
        occ_esclusive = sum(freq_map[l] for l in esclusive)
        perc_ridondanza = (len(ridondanti) / len(labels)) * 100 if labels else 0

        print(f"\n[{nome}] (totale: {len(labels)} match)")
        print(f"  - Già coperte da altre fonti (ridondanti): {len(ridondanti)}/{len(labels)} ({perc_ridondanza:.1f}%)")
        print(f"  - Coperte SOLO da {nome} (esclusive):     {len(esclusive)} label ({occ_esclusive} occorrenze)")
        if esclusive:
            esempi = ", ".join(f"{l} ({freq_map[l]})" for l in esclusive[:10])
            print(f"  - Top esclusive: {esempi}")

    print("\n=== 3. COMBINAZIONE OTTIMALE INCREMENTALE (GREEDY SET COVER) ===")
    coperte = set()
    rimanenti = dict(fonti)
    step = 1

    while rimanenti:
        # Sceglie la fonte che aggiunge più label NUOVE
        migliore_nome, migliori_labels = max(
            rimanenti.items(),
            key=lambda item: (len(item[1] - coperte), sum(freq_map[l] for l in (item[1] - coperte)))
        )
        nuove = sorted(migliori_labels - coperte, key=lambda l: freq_map[l], reverse=True)
        coperte |= migliori_labels
        del rimanenti[migliore_nome]

        occ_tot = sum(freq_map[l] for l in coperte)
        occ_nuove = sum(freq_map[l] for l in nuove)
        perc_tot = (occ_tot / tot_occorrenze_catalogo) * 100
        perc_nuove = (occ_nuove / tot_occorrenze_catalogo) * 100

        print(f"Step {step}: + {migliore_nome}")
        print(f"   Guadagno netto: +{len(nuove)} nuove label (+{occ_nuove} occorrenze, +{perc_nuove:.2f}%)")
        print(f"   Totale cumulato: {len(coperte)}/500 label ({occ_tot} occorrenze, {perc_tot:.2f}% del catalogo)")
        step += 1


if __name__ == "__main__":
    main()
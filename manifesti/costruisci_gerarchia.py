import json
from collections import Counter, defaultdict

INPUT_JSON = "manifesti.json"
OUT_HIERARCHY = "gerarchia_etichette.json"
OUT_TEMP_DATASET = "manifesti_gerarchia.json"

# Mappa trasparente per accorpare le varianti ortografiche/grammaticali emerse
ALIAS_MAP = {
    "mostre d'arte": "mostra d'arte",
    "esposizioni d'arte": "esposizione d'arte",
    "rievocazioni": "rievocazione storica",
    "settimanale": "periodico settimanale",
}


def normalizza_termine(raw_term):
    t = raw_term.replace("’", "'").replace("‘", "'")
    t = " ".join(t.strip().lower().split())
    return ALIAS_MAP.get(t, t)


def main():
    with open(INPUT_JSON, "r", encoding="utf-8") as f:
        data = json.load(f)

    freq = Counter()
    precedenze = Counter()
    termini_per_record = []

    for x in data:
        raw_cat = ((x.get("dc_description_parsed") or {}).get("categoria_merceologica")) or ""
        norm_list = []
        for part in raw_cat.split(";"):
            if not part.strip():
                continue
            t = normalizza_termine(part)
            if t and t not in norm_list:
                norm_list.append(t)
                freq[t] += 1

        termini_per_record.append(norm_list)
        for i in range(len(norm_list)):
            for j in range(i + 1, len(norm_list)):
                precedenze[(norm_list[i], norm_list[j])] += 1

    # Calcola il padre più specifico per ogni termine con almeno 15 occorrenze
    candidati = []
    for (padre, figlio), count_ab in precedenze.items():
        if freq[figlio] < 15 or freq[padre] <= freq[figlio]:
            continue
        conf = count_ab / freq[figlio]
        if conf >= 0.70:
            candidati.append((figlio, freq[padre], padre, round(conf, 3)))

    best_parent = {}
    parent_conf = {}
    for figlio, _, padre, conf in sorted(candidati, key=lambda r: (r[0], r[1])):
        if figlio not in best_parent:
            best_parent[figlio] = padre
            parent_conf[figlio] = conf

    children_map = defaultdict(list)
    for figlio, padre in best_parent.items():
        children_map[padre].append(figlio)

    # Costruisce l'albero ricorsivo multilivello (Livello 1 -> Livello 2 -> Livello 3)
    def build_subtree(node):
        figli_ordinati = sorted(children_map.get(node, []), key=lambda c: freq[c], reverse=True)
        return {
            "frequenza": freq[node],
            "confidenza_padre": parent_conf.get(node),
            "sottocategorie": {child: build_subtree(child) for child in figli_ordinati}
        }

    radici = sorted(
        [n for n in children_map.keys() if n not in best_parent],
        key=lambda r: freq[r],
        reverse=True
    )
    albero_multilivello = {r: build_subtree(r) for r in radici}

    # Risale alla macro-categoria radice per arricchire solo la copia temporanea
    def trova_radice(termine):
        curr = termine
        visitati = set()
        while curr in best_parent and curr not in visitati:
            visitati.add(curr)
            curr = best_parent[curr]
        return curr

    for x, norm_list in zip(data, termini_per_record):
        macro = []
        for t in norm_list:
            r = trova_radice(t)
            if r not in macro:
                macro.append(r)
        x["categorie_normalizzate"] = norm_list if norm_list else None
        x["macro_categorie"] = macro if macro else None

    # Salva esclusivamente i due nuovi file senza toccare manifesti.json
    with open(OUT_TEMP_DATASET, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    hierarchy_export = {
        "metodo": "Tassonomia estratta empiricamente da dc:description (soglia P(Padre|Figlio) >= 0.70, freq >= 15)",
        "totale_termini_normalizzati": len(freq),
        "nodi_in_gerarchia": len(best_parent) + len(radici),
        "alias_applicati": ALIAS_MAP,
        "albero_gerarchico": albero_multilivello
    }
    with open(OUT_HIERARCHY, "w", encoding="utf-8") as f:
        json.dump(hierarchy_export, f, ensure_ascii=False, indent=2)

    print(f"File originale '{INPUT_JSON}' lasciato intatto.")
    print(f"Creato dataset temporaneo: '{OUT_TEMP_DATASET}'")
    print(f"Creato albero gerarchia:   '{OUT_HIERARCHY}' ({len(radici)} macro-categorie radice).\n")

    print("Anteprima rami a 3 livelli:")
    for r in radici[:10]:
        sub = albero_multilivello[r]["sottocategorie"]
        dettagli = []
        for s_name, s_data in list(sub.items())[:4]:
            nipoti = list(s_data["sottocategorie"].keys())[:3]
            if nipoti:
                dettagli.append(f"{s_name} [{', '.join(nipoti)}...]")
            else:
                dettagli.append(s_name)
        print(f"  * {r} ({freq[r]}) -> {'; '.join(dettagli)}")


if __name__ == "__main__":
    main()
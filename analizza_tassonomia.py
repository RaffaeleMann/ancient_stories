import re
import json
from collections import Counter, defaultdict

INPUT_JSON = "manifesti.json"
OUTPUT_TASSONOMIA = "tassonomia_categorie.json"


def parse_dc_description_completo(desc_text):
    """Include anche la variante 'Categoria merceologica/evento:' emersa dall'ispezione."""
    if not desc_text:
        return None
    patterns = {
        "lettura_iconografica": r"Lettura iconografica:\s*(.*?)(?=\.\s*(?:Categoria merceologica|Nomi|Luoghi)|$)",
        "categoria_merceologica": r"Categoria merceologica(?:/\s*(?:tipo\s*)?evento)?:\s*(.*?)(?=\.\s*(?:Nomi|Luoghi)|$)",
        "nomi": r"Nomi:\s*(.*?)(?=\.\s*Luoghi|$)",
        "luoghi": r"Luoghi:\s*(.*?)(?:\.|$)"
    }
    parsed = {}
    for key, pat in patterns.items():
        match = re.search(pat, desc_text, flags=re.IGNORECASE | re.DOTALL)
        parsed[key] = match.group(1).strip().rstrip(".") if match else None
    return parsed


def main():
    with open(INPUT_JSON, "r", encoding="utf-8") as f:
        data = json.load(f)

    # 1. Aggiorna offline eventuali categorie mancate per la variante '/evento:'
    recuperate = 0
    for x in data:
        parsed = x.get("dc_description_parsed") or {}
        if not parsed.get("categoria_merceologica") and x.get("dc_description"):
            nuovo_parsed = parse_dc_description_completo(x["dc_description"])
            if nuovo_parsed and nuovo_parsed.get("categoria_merceologica"):
                x["dc_description_parsed"] = nuovo_parsed
                recuperate += 1

    if recuperate > 0:
        with open(INPUT_JSON, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(f"Aggiornato '{INPUT_JSON}': recuperate {recuperate} categorie aggiuntive.\n")

    # 2. Calcola frequenze e curva di copertura del vocabolario
    freq = Counter()
    precedenze = Counter()  # (A, B) dove A appare prima di B nello stesso manifesto
    liste_per_scheda = []

    for x in data:
        raw_cat = ((x.get("dc_description_parsed") or {}).get("categoria_merceologica")) or ""
        if not raw_cat:
            continue
        termini = []
        for t in raw_cat.split(";"):
            t_norm = " ".join(t.strip().lower().split())
            if t_norm and t_norm not in termini:
                termini.append(t_norm)
                freq[t_norm] += 1
        liste_per_scheda.append(termini)

        for i in range(len(termini)):
            for j in range(i + 1, len(termini)):
                precedenze[(termini[i], termini[j])] += 1

    tot_occorrenze = sum(freq.values())
    ordinati = freq.most_common()

    print("=== 1. CURVA DI COPERTURA (VERIFICA VOCABOLARIO CONTROLLATO) ===")
    print(f"Occorrenze totali: {tot_occorrenze} | Termini distinti: {len(ordinati)}")
    for k in [25, 50, 100, 150, 250, 500]:
        copertura = sum(c for _, c in ordinati[:k]) / tot_occorrenze * 100
        print(f"  Top {k:3d} keyword coprono il {copertura:5.2f}% di tutte le occorrenze")

    # 3. Estrae relazioni gerarchiche ad alta confidenza: P(A prima di B | B) >= 0.70
    gerarchia = defaultdict(list)
    relazioni_validate = []

    for (padre, figlio), count_ab in precedenze.items():
        if freq[figlio] < 15 or freq[padre] <= freq[figlio]:
            continue
        confidenza = count_ab / freq[figlio]  # Quanto spesso 'figlio' è preceduto da 'padre'
        if confidenza >= 0.70:
            relazioni_validate.append({
                "padre": padre,
                "figlio": figlio,
                "freq_padre": freq[padre],
                "freq_figlio": freq[figlio],
                "co_occorrenze": count_ab,
                "confidenza_P_padre_dato_figlio": round(confidenza, 3)
            })

    # Per ogni figlio tiene il padre più specifico (quello con frequenza minore tra i padri validi)
    miglior_padre = {}
    for rel in sorted(relazioni_validate, key=lambda r: (r["figlio"], r["freq_padre"])):
        figlio = rel["figlio"]
        if figlio not in miglior_padre:
            miglior_padre[figlio] = rel
            gerarchia[rel["padre"]].append({
                "figlio": figlio,
                "freq": rel["freq_figlio"],
                "confidenza": rel["confidenza_P_padre_dato_figlio"]
            })

    print("\n=== 2. ALBERO GERARCHICO ESTRATTO (P(Padre | Figlio) >= 70%) ===")
    for padre in sorted(gerarchia.keys(), key=lambda p: freq[p], reverse=True)[:20]:
        figli_str = ", ".join(
            f"{f['figlio']} ({f['freq']}, {int(f['confidenza']*100)}%)"
            for f in sorted(gerarchia[padre], key=lambda x: x["freq"], reverse=True)[:8]
        )
        print(f"  [{padre}] ({freq[padre]}) -> {figli_str}")

    output_data = {
        "statistiche_vocabolario": {
            "totale_manifesti_con_categoria": len(liste_per_scheda),
            "occorrenze_totali": tot_occorrenze,
            "termini_distinti": len(ordinati),
            "copertura_top_50_perc": round(sum(c for _, c in ordinati[:50]) / tot_occorrenze * 100, 2),
            "copertura_top_100_perc": round(sum(c for _, c in ordinati[:100]) / tot_occorrenze * 100, 2),
            "copertura_top_250_perc": round(sum(c for _, c in ordinati[:250]) / tot_occorrenze * 100, 2)
        },
        "albero_gerarchico": {
            padre: sorted(figli, key=lambda x: x["freq"], reverse=True)
            for padre, figli in sorted(gerarchia.items(), key=lambda item: freq[item[0]], reverse=True)
        },
        "vocabolario_frequenze": [{"label": l, "frequenza": c} for l, c in ordinati]
    }

    with open(OUTPUT_TASSONOMIA, "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    print(f"\nTassonomia salvata in '{OUTPUT_TASSONOMIA}'.")


if __name__ == "__main__":
    main()
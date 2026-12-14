import os
import json
from collections import Counter, defaultdict

JSON_FILE = "manifesti.json"
IDS_FILE = "ids_manifesti.json"
IMG_DIR = "immagini"
OUT_VOCAB = "vocabolario_categorie.json"


def main():
    with open(JSON_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    with open(IDS_FILE, "r", encoding="utf-8") as f:
        raw_ids = json.load(f)
    all_ids = raw_ids.get("ids", []) if isinstance(raw_ids, dict) else raw_ids

    # --- 1. VERIFICA INTEGRITÀ RECORD E IMMAGINI ---
    ids_nel_json = [x["arco_uniqueIdentifier"] for x in data]
    ids_unici = set(ids_nel_json)

    img_ok = 0
    img_mancanti = []
    img_vuote = []

    for x in data:
        uid = x["arco_uniqueIdentifier"]
        path = x.get("immagine_locale") or os.path.join(IMG_DIR, f"{uid}.jpg")
        if not os.path.exists(path):
            img_mancanti.append(uid)
        elif os.path.getsize(path) == 0:
            img_vuote.append(uid)
        else:
            img_ok += 1

    print("=== 1. INTEGRITÀ DEL DATASET SCARICATO ===")
    print(f"ID attesi (ids_manifesti.json): {len(all_ids)}")
    print(f"Record in manifesti.json:       {len(data)} (unici: {len(ids_unici)})")
    print(f"Immagini valide su disco:       {img_ok}/{len(data)}")
    print(f"Immagini mancanti:              {len(img_mancanti)}")
    print(f"Immagini corrotte (0 byte):     {len(img_vuote)}")

    # --- 2. COPERTURA DEI CAMPI E ANOMALIE PARSING ---
    con_autore = sum(1 for x in data if x.get("dc_creator"))
    con_data = sum(1 for x in data if x.get("dc_date"))
    con_desc = sum(1 for x in data if x.get("dc_description"))
    con_hist = sum(1 for x in data if x.get("acd_historicalInformation"))
    con_affixed = sum(1 for x in data if x.get("add_hasAffixedElement"))

    con_cat = 0
    desc_senza_cat = []
    for x in data:
        parsed = x.get("dc_description_parsed") or {}
        if parsed.get("categoria_merceologica"):
            con_cat += 1
        elif x.get("dc_description"):
            desc_senza_cat.append({
                "id": x["arco_uniqueIdentifier"],
                "dc_description": x["dc_description"]
            })

    print("\n=== 2. COPERTURA METADATI ===")
    print(f"Con autore (dc_creator):           {con_autore}/{len(data)}")
    print(f"Con datazione (dc_date):           {con_data}/{len(data)}")
    print(f"Con descrizione (dc_description):  {con_desc}/{len(data)}")
    print(f"Con categoria_merceologica:        {con_cat}/{len(data)}")
    print(f"Con note storiche:                 {con_hist}/{len(data)}")
    print(f"Con iscrizioni/marchi:             {con_affixed}/{len(data)}")
    print(f"Descrizioni senza categoria:       {len(desc_senza_cat)}")

    if desc_senza_cat:
        print("\nEsempi di dc_description in cui categoria_merceologica è risultata None:")
        for ex in desc_senza_cat[:5]:
            print(f"  - [{ex['id']}]: {ex['dc_description'][:180]}...")

    # --- 3. ANALISI VOCABOLARIO E GERARCHIA CATEGORIA MERCEOLOGICA ---
    freq_norm = Counter()
    varianti_raw = defaultdict(Counter)
    coppie_ordinate = Counter()
    multi_label_count = 0

    for x in data:
        parsed = x.get("dc_description_parsed") or {}
        raw_cat = parsed.get("categoria_merceologica")
        if not raw_cat:
            continue

        # Divide sul punto e virgola standard ICCD
        parti = [p.strip() for p in raw_cat.split(";") if p.strip()]
        if len(parti) > 1:
            multi_label_count += 1

        norm_parti = []
        for p in parti:
            p_norm = " ".join(p.lower().split())
            freq_norm[p_norm] += 1
            varianti_raw[p_norm][p] += 1
            norm_parti.append(p_norm)

        # Registra coppie adiacenti (primo -> secondo) per verificare gerarchie
        for i in range(len(norm_parti) - 1):
            coppie_ordinate[(norm_parti[i], norm_parti[i + 1])] += 1

    print("\n=== 3. ANALISI VOCABOLARIO 'CATEGORIA MERCEOLOGICA' ===")
    print(f"Manifesti con categoria:           {con_cat}")
    print(f"Manifesti con più keyword (;):     {multi_label_count}")
    print(f"Occorrenze totali di keyword:      {sum(freq_norm.values())}")
    print(f"Keyword distinte (normalizzate):   {len(freq_norm)}")
    print(f"Keyword con frequenza = 1:         {sum(1 for v in freq_norm.values() if v == 1)}")

    print("\nTop 35 keyword più frequenti:")
    for label, count in freq_norm.most_common(35):
        print(f"  {count:5d} | {label}")

    print("\nTop 20 coppie ordinate (candidati Padre -> Figlio / Contesto):")
    for (padre, figlio), count in coppie_ordinate.most_common(20):
        print(f"  {count:5d} | {padre}  -->  {figlio}")

    # Salva report completo su disco
    report = {
        "riepilogo": {
            "totale_manifesti": len(data),
            "immagini_valide": img_ok,
            "immagini_mancanti": len(img_mancanti),
            "manifesti_con_categoria": con_cat,
            "manifesti_multi_label": multi_label_count,
            "occorrenze_totali_keyword": sum(freq_norm.values()),
            "keyword_distinte": len(freq_norm)
        },
        "vocabolario": [
            {
                "label": label,
                "frequenza": count,
                "varianti_originali": dict(varianti_raw[label])
            }
            for label, count in freq_norm.most_common()
        ],
        "coppie_ordinate": [
            {"primo_termine": p, "secondo_termine": f, "frequenza": c}
            for (p, f), c in coppie_ordinate.most_common()
        ],
        "esempi_descrizioni_senza_categoria": desc_senza_cat[:30]
    }

    with open(OUT_VOCAB, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"\nReport completo salvato in '{OUT_VOCAB}'.")


if __name__ == "__main__":
    main()
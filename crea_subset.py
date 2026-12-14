import json
import math
import os
import random
import re
from collections import Counter, defaultdict

MANIFESTI_FILE = "manifesti.json"
TAXONOMY_FILE = "tassonomia_finale_provenance.json"

OUT_BILANCIATO = "subset_bilanciato.json"
OUT_PROPORZIONALE = "subset_proporzionale.json"
OUT_POOL_FEW_SHOT = "pool_few_shot.json"

TARGET_PER_CLASSE_BILANCIATO = 8   # 8 manifesti per ciascuna delle 163 classi (lascia >= 7-9 esempi per few-shot)
DIMENSIONE_PROPORZIONALE = 1000    # Dimensione del campione stratificato proporzionale
SEED = 42


def carica_vocabolario_controllato(path):
    """Estrae tutte le 163 label controllate e la rispettiva macro-categoria radice."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    label_to_root = {}

    def visita(sottoalbero, radice=None):
        for nome, nodo in sottoalbero.items():
            curr_root = radice if radice is not None else nome
            label_to_root[nome] = curr_root
            visita(nodo.get("sottocategorie", {}), curr_root)

    visita(data.get("albero_gerarchico", {}))
    return label_to_root


def estrai_categorie_grezze(record):
    """Legge le categorie merceologiche da dc_description_parsed o dc_description."""
    parsed = record.get("dc_description_parsed")
    val = None
    if isinstance(parsed, dict):
        val = parsed.get("categoria_merceologica")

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


def trova_percorso_immagine(record):
    """Verifica l'esistenza su disco di immagine_locale (o fallback su arco_uniqueIdentifier)."""
    candidati = []
    img_loc = record.get("immagine_locale")
    if isinstance(img_loc, str) and img_loc.strip():
        candidati.append(img_loc.strip())

    arco_id = record.get("arco_uniqueIdentifier")
    if isinstance(arco_id, str) and arco_id.strip():
        candidati.append(f"immagini/{arco_id.strip()}.jpg")

    for p in candidati:
        if os.path.isfile(p):
            return p
    return None


def main():
    rng = random.Random(SEED)
    label_to_root = carica_vocabolario_controllato(TAXONOMY_FILE)
    vocabolario_set = set(label_to_root.keys())

    with open(MANIFESTI_FILE, "r", encoding="utf-8") as f:
        raw = json.load(f)

    records = raw if isinstance(raw, list) else raw.get("manifesti", raw.get("records", []))
    print(f"Schede totali lette da '{MANIFESTI_FILE}': {len(records)}")

    # 1. Filtro: immagine presente su disco + almeno 1 etichetta nel vocabolario controllato
    dataset_valido = []
    freq_globale = Counter()
    scartati_no_img = 0
    scartati_no_label = 0

    for idx, rec in enumerate(records):
        img_path = trova_percorso_immagine(rec)
        if not img_path:
            scartati_no_img += 1
            continue

        grezze = estrai_categorie_grezze(rec)
        controllate = [c for c in grezze if c in vocabolario_set]
        if not controllate:
            scartati_no_label += 1
            continue

        macro = sorted({label_to_root[c] for c in controllate})
        for c in controllate:
            freq_globale[c] += 1

        record_arricchito = dict(rec)
        record_arricchito["_uid"] = idx
        record_arricchito["immagine_verificata"] = img_path
        record_arricchito["target_labels"] = controllate
        record_arricchito["target_macro_categorie"] = macro
        dataset_valido.append(record_arricchito)

    print(f"Manifesti validi (immagine su disco + >=1 label controllata): {len(dataset_valido)}")
    print(f"  (Esclusi: {scartati_no_img} senza immagine locale, {scartati_no_label} senza label tra le 163 controllate)")

    if not dataset_valido:
        return

    # 2. SUBSET BILANCIATO (Campionamento greedy rare-first multi-label)
    indici_per_classe = defaultdict(list)
    for i, item in enumerate(dataset_valido):
        for lbl in item["target_labels"]:
            indici_per_classe[lbl].append(i)

    classi_ordinate = sorted(vocabolario_set, key=lambda l: len(indici_per_classe[l]))
    selezionati_bil = set()
    conteggio_bil = Counter()

    for lbl in classi_ordinate:
        mancanti = TARGET_PER_CLASSE_BILANCIATO - conteggio_bil[lbl]
        if mancanti <= 0:
            continue

        candidati = [i for i in indici_per_classe[lbl] if i not in selezionati_bil]
        rng.shuffle(candidati)
        candidati.sort(key=lambda i: len(dataset_valido[i]["target_labels"]))

        for i in candidati[:mancanti]:
            selezionati_bil.add(i)
            for l_item in dataset_valido[i]["target_labels"]:
                conteggio_bil[l_item] += 1

    subset_bilanciato = [dataset_valido[i] for i in sorted(selezionati_bil)]

    # 3. SUBSET PROPORZIONALE (Stratificato sui manifesti rimanenti)
    rimanenti_idx = [i for i in range(len(dataset_valido)) if i not in selezionati_bil]

    strati = defaultdict(list)
    for i in rimanenti_idx:
        lbl_piu_rara = min(dataset_valido[i]["target_labels"], key=lambda l: freq_globale[l])
        strati[lbl_piu_rara].append(i)

    frazione = min(1.0, DIMENSIONE_PROPORZIONALE / len(rimanenti_idx))
    selezionati_prop = set()
    resti_frazionari = []

    for lbl, idxs in strati.items():
        rng.shuffle(idxs)
        quota_esatta = len(idxs) * frazione
        quota_intera = int(math.floor(quota_esatta))
        selezionati_prop.update(idxs[:quota_intera])
        if quota_intera < len(idxs):
            resti_frazionari.append((quota_esatta - quota_intera, idxs[quota_intera]))

    posti_mancanti = DIMENSIONE_PROPORZIONALE - len(selezionati_prop)
    if posti_mancanti > 0:
        resti_frazionari.sort(key=lambda x: x[0], reverse=True)
        for _, idx_extra in resti_frazionari[:posti_mancanti]:
            selezionati_prop.add(idx_extra)

    subset_proporzionale = [dataset_valido[i] for i in sorted(selezionati_prop)]

    # 4. POOL RESIDUO PER FEW-SHOT (Zero data leakage)
    usati_test = selezionati_bil | selezionati_prop
    pool_few_shot = [dataset_valido[i] for i in range(len(dataset_valido)) if i not in usati_test]

    # Correlazione di Pearson tra distribuzioni di frequenza (Catalogo vs Proporzionale)
    freq_prop = Counter(l for item in subset_proporzionale for l in item["target_labels"])
    labels_all = sorted(vocabolario_set)
    xs = [freq_globale[l] for l in labels_all]
    ys = [freq_prop[l] for l in labels_all]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    pearson_r = num / den if den else 0.0

    for nome_file, dati, descr in [
        (OUT_BILANCIATO, subset_bilanciato, f"Subset bilanciato (target >= {TARGET_PER_CLASSE_BILANCIATO} esempi per classe)"),
        (OUT_PROPORZIONALE, subset_proporzionale, "Subset stratificato proporzionale alle frequenze reali del catalogo"),
        (OUT_POOL_FEW_SHOT, pool_few_shot, "Manifesti residui disgiunti per campionamento esempi few-shot"),
    ]:
        with open(nome_file, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "descrizione": descr,
                    "seed": SEED,
                    "totale_manifesti": len(dati),
                    "manifesti": dati,
                },
                f,
                ensure_ascii=False,
                indent=2,
            )

    classi_coperte_bil = sum(1 for l in vocabolario_set if conteggio_bil[l] >= TARGET_PER_CLASSE_BILANCIATO)
    min_bil = min(conteggio_bil[l] for l in vocabolario_set)
    max_bil = max(conteggio_bil[l] for l in vocabolario_set)

    print("\n=== RIEPILOGO PARTIZIONI GENERATE (DISGIUNTE, ZERO DATA LEAKAGE) ===")
    print(f"1. {OUT_BILANCIATO:26s}: {len(subset_bilanciato):5d} manifesti | Classi >= {TARGET_PER_CLASSE_BILANCIATO} esempi: {classi_coperte_bil}/{len(vocabolario_set)} (min={min_bil}, max={max_bil})")
    print(f"2. {OUT_PROPORZIONALE:26s}: {len(subset_proporzionale):5d} manifesti | Classi rappresentate: {len(freq_prop)}/{len(vocabolario_set)} | Correlazione Pearson col catalogo: r = {pearson_r:.4f}")
    print(f"3. {OUT_POOL_FEW_SHOT:26s}: {len(pool_few_shot):5d} manifesti riservati per esempi few-shot")


if __name__ == "__main__":
    main()
import json
import os

OUT_DIR = "dataset_metadati"
os.makedirs(OUT_DIR, exist_ok=True)

CAMPI_AMMESSI = [
    "arco_uniqueIdentifier",
    "uri",
    "rdfs_label",
    "dc_type",
    "dc_date",
    "dc_creator",
    "dc_description",
    "target_labels",
    "target_macro_categorie",
]


def pulisci_record(rec):
    return {k: rec[k] for k in CAMPI_AMMESSI if k in rec}


def main():
    # 1. Esporta manifesti completi solo con ID e campi descrittivi
    with open("manifesti.json", "r", encoding="utf-8") as f:
        raw = json.load(f)
    records = raw if isinstance(raw, list) else raw.get("manifesti", [])
    clean_full = [pulisci_record(r) for r in records]

    with open(os.path.join(OUT_DIR, "manifesti_metadati_only.json"), "w", encoding="utf-8") as f:
        json.dump(clean_full, f, ensure_ascii=False, indent=2)

    # 2. Esporta i tre split (bilanciato, proporzionale, pool_few_shot) senza percorsi immagine
    for nome in ["subset_bilanciato.json", "subset_proporzionale.json", "pool_few_shot.json"]:
        if not os.path.exists(nome):
            continue
        with open(nome, "r", encoding="utf-8") as f:
            data = json.load(f)
        out_data = {
            "descrizione": data.get("descrizione", ""),
            "seed": data.get("seed", 42),
            "totale_manifesti": data.get("totale_manifesti", 0),
            "manifesti": [pulisci_record(r) for r in data.get("manifesti", [])],
        }
        with open(os.path.join(OUT_DIR, nome), "w", encoding="utf-8") as f:
            json.dump(out_data, f, ensure_ascii=False, indent=2)

    print(f"Esportati i file di soli ID e campi descrittivi nella cartella '{OUT_DIR}/'.")


if __name__ == "__main__":
    main()
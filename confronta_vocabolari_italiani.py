import csv
import io
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
import requests

MANIFESTI_FILE = "manifesti.json"
TAXONOMY_FILE = "tassonomia_finale_provenance.json"

ATECO_RAW_URL = "https://raw.githubusercontent.com/ICCD-MiBACT/daf-ontologie-vocabolari-controllati/master/VocabolariControllati/classifications-for-organizations/ateco-2007/ateco-2007.csv"
PICO_SKOS_URL = "https://www.culturaitalia.it/pico/thesaurus/4.3/thesaurus_4.3.0.skos.xml"

OUT_JSON = "confronto_vocabolari_italiani.json"
OUT_CSV = "copertura_ateco_pico.csv"

HEADERS = {"User-Agent": "DigitalHumanities-Research/1.0"}


def normalizza(testo):
    t = re.sub(r"\s+", " ", str(testo).strip(" .;,:()[]\"'").lower())
    return t if t and t != "none" else ""


def carica_ateco():
    """Scarica e indicizza le voci di ATECO 2007 dal repository ICCD-MiBACT."""
    print("Scaricamento ATECO 2007...")
    r = requests.get(ATECO_RAW_URL, headers=HEADERS, timeout=20)
    r.raise_for_status()
    testo = r.content.decode("utf-8-sig", errors="replace")

    delim = ";" if testo.splitlines()[0].count(";") > testo.splitlines()[0].count(",") else ","
    reader = csv.DictReader(io.StringIO(testo), delimiter=delim)

    voci = {}  # label_normalizzata -> codice/titolo originale
    for row in reader:
        codice = ""
        for k, v in row.items():
            if k and "cod" in k.lower() and v:
                codice = v.strip()
                break
        for k, v in row.items():
            if not v or (k and "cod" in k.lower()):
                continue
            pulito = re.sub(r"^[A-Z0-9.\-]+\s+", "", v.strip())
            norm = normalizza(pulito)
            if norm and len(norm) > 2:
                voci.setdefault(norm, {"codice": codice, "etichetta_originale": pulito})

    print(f"  -> ATECO 2007 indicizzato: {len(voci)} descrittori distinti")
    return voci


def carica_pico():
    """Scarica e indicizza i concetti SKOS (prefLabel + altLabel) del Thesaurus PICO 4.3."""
    print("Scaricamento Thesaurus PICO 4.3 (CulturaItalia)...")
    r = requests.get(PICO_SKOS_URL, headers=HEADERS, timeout=30)
    r.raise_for_status()

    root = ET.fromstring(r.content)
    voci = {}  # label_normalizzata -> {uri, prefLabel, tipo_match}
    totale_concetti = 0

    for elem in root.iter():
        if not elem.tag.endswith("Concept"):
            continue
        uri = ""
        for attr_k, attr_v in elem.attrib.items():
            if attr_k.endswith("about"):
                uri = attr_v
                break
        if not uri:
            continue

        totale_concetti += 1
        pref_it = None
        alt_it = []

        for child in elem:
            tag_name = child.tag.split("}")[-1]
            lang = ""
            for ak, av in child.attrib.items():
                if ak.endswith("lang"):
                    lang = av.lower()
            if tag_name == "prefLabel" and child.text and (lang in ("", "it")):
                pref_it = child.text.strip()
            elif tag_name == "altLabel" and child.text and (lang in ("", "it")):
                alt_it.append(child.text.strip())

        if pref_it:
            norm_p = normalizza(pref_it)
            if norm_p:
                voci[norm_p] = {"uri": uri, "prefLabel": pref_it, "match": "prefLabel"}
            for alt in alt_it:
                norm_a = normalizza(alt)
                if norm_a and norm_a not in voci:
                    voci[norm_a] = {"uri": uri, "prefLabel": pref_it, "match": "altLabel"}

    print(f"  -> PICO 4.3 indicizzato: {totale_concetti} concetti SKOS ({len(voci)} forme linguistiche italiane)")
    return voci


def estrai_campi_dess(record):
    """Estrae sia le keyword di Categoria merceologica sia i token di Lettura iconografica."""
    desc = record.get("dc_description", "")
    cat_str, ico_str = "", ""

    if isinstance(desc, str):
        m_cat = re.search(
            r"Categoria merceologica\s*/\s*tipo evento\s*:\s*(.+?)(?:\.\s*(?:Nomi|Luoghi)\s*:|$)",
            desc,
            flags=re.IGNORECASE,
        )
        if m_cat:
            cat_str = m_cat.group(1)

        m_ico = re.search(
            r"Lettura iconografica\s*:\s*(.+?)(?:\.\s*(?:Categoria merceologica|Nomi|Luoghi)\s*:|$)",
            desc,
            flags=re.IGNORECASE,
        )
        if m_ico:
            ico_str = m_ico.group(1)

    cats = []
    for t in cat_str.split(";"):
        n = normalizza(t)
        if n and n not in cats:
            cats.append(n)

    icos = []
    for t in re.split(r"[;,]", ico_str):
        n = normalizza(t)
        if n and n not in icos:
            icos.append(n)

    return cats, icos


def main():
    ateco = carica_ateco()
    pico = carica_pico()

    with open(TAXONOMY_FILE, "r", encoding="utf-8") as f:
        tass = json.load(f)

    euro_getty = set()

    def visita(albero):
        for k, v in albero.items():
            euro_getty.add(k)
            visita(v.get("sottocategorie", {}))

    visita(tass.get("albero_gerarchico", {}))

    with open(MANIFESTI_FILE, "r", encoding="utf-8") as f:
        raw = json.load(f)
    records = raw if isinstance(raw, list) else raw.get("manifesti", [])

    freq_cat = Counter()
    freq_ico = Counter()
    schede_con_cat_ateco = 0
    schede_con_cat_pico = 0
    schede_con_cat_nostro = 0
    schede_con_ico_pico = 0

    for rec in records:
        cats, icos = estrai_campi_dess(rec)
        for c in cats:
            freq_cat[c] += 1
        for i in icos:
            freq_ico[i] += 1

        if any(c in ateco for c in cats):
            schede_con_cat_ateco += 1
        if any(c in pico for c in cats):
            schede_con_cat_pico += 1
        if any(c in euro_getty for c in cats):
            schede_con_cat_nostro += 1
        if any(i in pico for i in icos):
            schede_con_ico_pico += 1

    # Analisi copertura su Categoria merceologica
    cat_in_ateco = {t: n for t, n in freq_cat.items() if t in ateco}
    cat_in_pico = {t: n for t, n in freq_cat.items() if t in pico}
    cat_in_nostro = {t: n for t, n in freq_cat.items() if t in euro_getty}
    cat_solo_pico = {t: n for t, n in cat_in_pico.items() if t not in euro_getty}

    # Analisi copertura su Lettura iconografica
    ico_in_pico = {t: n for t, n in freq_ico.items() if t in pico}

    print("\n=== CONFRONTO COPERTURA SU 'CATEGORIA MERCEOLOGICA' (19.433 schede) ===")
    print(f"  * Nostro vocabolario (EuroVoc + Getty AAT): {len(cat_in_nostro):4d} termini | {sum(cat_in_nostro.values()):6d} occorrenze | {schede_con_cat_nostro:5d} schede coperte")
    print(f"  * Thesaurus PICO 4.3 (CulturaItalia)      : {len(cat_in_pico):4d} termini | {sum(cat_in_pico.values()):6d} occorrenze | {schede_con_cat_pico:5d} schede coperte")
    print(f"  * ATECO 2007 (ISTAT / ICCD-MiBACT)        : {len(cat_in_ateco):4d} termini | {sum(cat_in_ateco.values()):6d} occorrenze | {schede_con_cat_ateco:5d} schede coperte")
    print(f"  -> Termini di Categoria merceologica presenti in PICO ma NON in EuroVoc/Getty: {len(cat_solo_pico)}")
    for t, n in sorted(cat_solo_pico.items(), key=lambda x: x[1], reverse=True)[:10]:
        print(f"       - {t} ({n} occ.) -> PICO: {pico[t]['prefLabel']} [{pico[t]['uri']}]")

    print("\n=== CONFRONTO COPERTURA SU 'LETTURA ICONOGRAFICA' ===")
    print(f"  * Token iconografici distinti nel dataset : {len(freq_ico)}")
    print(f"  * Match esatti in Thesaurus PICO 4.3      : {len(ico_in_pico)} termini | {sum(ico_in_pico.values())} occorrenze | {schede_con_ico_pico} schede coperte")
    print("  -> Top 10 descrittori iconografici trovati in PICO 4.3:")
    for t, n in sorted(ico_in_pico.items(), key=lambda x: x[1], reverse=True)[:10]:
        print(f"       - {t} ({n} occ.) -> PICO: {pico[t]['prefLabel']}")

    # Esporta CSV delle corrispondenze trovate
    righe_csv = []
    for t, n in freq_cat.most_common():
        in_eg = t in euro_getty
        in_p = t in pico
        in_a = t in ateco
        if in_eg or in_p or in_a:
            righe_csv.append({
                "campo_dess": "categoria_merceologica",
                "termine_dataset": t,
                "occorrenze": n,
                "in_eurovoc_getty": "SI" if in_eg else "NO",
                "in_pico_4_3": "SI" if in_p else "NO",
                "pico_uri": pico[t]["uri"] if in_p else "",
                "in_ateco_2007": "SI" if in_a else "NO",
                "ateco_codice": ateco[t]["codice"] if in_a else ""
            })

    with open(OUT_CSV, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(righe_csv[0].keys()))
        writer.writeheader()
        writer.writerows(righe_csv)

    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(
            {
                "riepilogo": {
                    "categoria_merceologica": {
                        "termini_distinti_dataset": len(freq_cat),
                        "eurovoc_getty": {"termini": len(cat_in_nostro), "occorrenze": sum(cat_in_nostro.values()), "schede": schede_con_cat_nostro},
                        "pico_4_3": {"termini": len(cat_in_pico), "occorrenze": sum(cat_in_pico.values()), "schede": schede_con_cat_pico},
                        "ateco_2007": {"termini": len(cat_in_ateco), "occorrenze": sum(cat_in_ateco.values()), "schede": schede_con_cat_ateco},
                    },
                    "lettura_iconografica": {
                        "token_distinti_dataset": len(freq_ico),
                        "pico_4_3": {"termini": len(ico_in_pico), "occorrenze": sum(ico_in_pico.values()), "schede": schede_con_ico_pico},
                    }
                },
                "top_categoria_solo_pico": [
                    {"termine": t, "occorrenze": n, "pico": pico[t]}
                    for t, n in sorted(cat_solo_pico.items(), key=lambda x: x[1], reverse=True)[:50]
                ],
                "top_iconografia_in_pico": [
                    {"termine": t, "occorrenze": n, "pico": pico[t]}
                    for t, n in sorted(ico_in_pico.items(), key=lambda x: x[1], reverse=True)[:50]
                ],
                "top_iconografia_non_in_pico_per_bncf": [
                    {"termine": t, "occorrenze": n}
                    for t, n in freq_ico.most_common(100) if t not in pico
                ]
            },
            f,
            ensure_ascii=False,
            indent=2
        )

    print(f"\nEsportati '{OUT_CSV}' e '{OUT_JSON}'.")


if __name__ == "__main__":
    main()
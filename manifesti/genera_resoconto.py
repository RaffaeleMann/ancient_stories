import json

INPUT_FILE = "tassonomia_finale_provenance.json"
OUTPUT_MD = "resoconto_vocabolario.md"


def format_fonte_badge(fonti):
    if len(fonti) > 1:
        return "EuroVoc + Getty AAT"
    return fonti[0] if fonti else "N/D"


def format_uris_md(alignments):
    links = []
    for a in alignments:
        vocab = a["vocabulary"]
        uri = a["concept_uri"]
        links.append(f"[{vocab}]({uri})")
    return ", ".join(links)


def main():
    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    stats = data.get("statistiche", {})
    albero = data.get("albero_gerarchico", {})

    righe_tabella = []
    righe_albero = []
    termini_sovrapposti = []
    solo_eurovoc = []
    solo_getty = []

    def visita_nodo(nome, nodo, livello=1, percorso_padre="—"):
        freq = nodo["frequenza"]
        fonti = nodo.get("vocabolari_controllati", [])
        alignments = nodo.get("alignments", [])
        badge = format_fonte_badge(fonti)
        uris_md = format_uris_md(alignments)

        if len(fonti) > 1:
            termini_sovrapposti.append((nome, freq, uris_md))
        elif fonti == ["EuroVoc"]:
            solo_eurovoc.append((nome, freq))
        elif fonti == ["Getty AAT"]:
            solo_getty.append((nome, freq))

        # Costruisce la vista ad albero indentata
        indent = "  " * (livello - 1)
        if livello == 1:
            righe_albero.append(f"\n### {nome} (`{freq}` occorrenze) — **{badge}** ({uris_md})")
        else:
            righe_albero.append(f"{indent}- **{nome}** (`{freq}`) — *{badge}* ({uris_md})")

        # Costruisce la riga per la tabella riassuntiva
        righe_tabella.append(
            f"| {nome} | Livello {livello} | {percorso_padre} | {freq} | **{badge}** | {uris_md} |"
        )

        sottocat = nodo.get("sottocategorie", {})
        if livello == 1 and not sottocat:
            righe_albero.append("- *(Nessuna sottocategoria controllata)*")

        for figlio_nome, figlio_nodo in sottocat.items():
            nuovo_percorso = nome if percorso_padre == "—" else f"{percorso_padre} > {nome}"
            visita_nodo(figlio_nome, figlio_nodo, livello=livello + 1, percorso_padre=nuovo_percorso)

    for radice_nome, radice_nodo in albero.items():
        visita_nodo(radice_nome, radice_nodo, livello=1, percorso_padre="—")

    md_lines = [
        "# Resoconto Vocabolario Controllato e Gerarchia (ArCo Manifesti)",
        "",
        "Questo documento schematizza le **etichette controllate** estratte dal catalogo dei manifesti ArCo e allineate esclusivamente a thesauri ufficiali (**EuroVoc** e **Getty AAT**).",
        "",
        "## 1. Distribuzione delle Fonti, Sovrapposizioni e Differenze",
        "",
        "| Metrica | Valore | Note |",
        "| :--- | :---: | :--- |",
        f"| **Concetti controllati totali** | **{stats.get('nodi_controllati_totali', 0)}** | Tutti ancorati tramite `skos:exactMatch` a URI esterni |",
        f"| **Macro-categorie radice (Livello 1)** | **{stats.get('radici_controllate', 0)}** | Nodi principali dell'albero gerarchico |",
        f"| **Esclusivi EuroVoc** | **{stats.get('solo_eurovoc', 0)}** | Settori economici, industriali, trasporti, amministrazione |",
        f"| **Esclusivi Getty AAT** | **{stats.get('solo_getty_aat', 0)}** | Patrimonio culturale, arti, eventi, cultura materiale |",
        f"| **Presenti in ENTRAMBI (sovrapposti)** | **{stats.get('entrambi', 0)}** | Concetti trasversali validati da entrambi i thesauri |",
        "",
        "### Differenze e complementarità tra i due vocabolari",
        "- **EuroVoc** costituisce l'ossatura socio-economica e settoriale del catalogo (industria, commercio, trasporti, istituzioni, sport, geografia).",
        "- **Getty AAT** completa EuroVoc sul versante storico-artistico e della cultura materiale (esposizioni, arti applicate, feste, moda, musei, tessuti).",
        "",
        f"### Termini sovrapposti (presenti in entrambi i vocabolari: {len(termini_sovrapposti)})",
    ]

    if termini_sovrapposti:
        for nome, freq, uris_md in sorted(termini_sovrapposti, key=lambda x: x[1], reverse=True):
            md_lines.append(f"- **{nome}** (`{freq}` occorrenze): {uris_md}")
    else:
        md_lines.append("- Nessun termine sovrapposto.")

    md_lines.extend([
        "",
        "---",
        "",
        "## 2. Elenco Gerarchico Completo (Voci Principali e Sottocategorie)",
        "",
        "Per ciascuna macro-categoria sono elencate tutte le sottocategorie controllate con frequenza nel catalogo e fonte di provenienza:"
    ])
    md_lines.extend(righe_albero)

    md_lines.extend([
        "",
        "---",
        "",
        "## 3. Tabella Schematizzata di Riferimento (Tutti i Concetti)",
        "",
        "| Termine Controllato | Livello | Categoria Padre | Frequenza | Provenienza | URI Ufficiale |",
        "| :--- | :---: | :--- | :---: | :--- | :--- |"
    ])
    md_lines.extend(righe_tabella)
    md_lines.append("")

    with open(OUTPUT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines))

    print(f"Report schematico salvato in '{OUTPUT_MD}'.")
    print("Riepilogo rapido:")
    print(f"  - Solo EuroVoc:           {len(solo_eurovoc)} termini")
    print(f"  - Solo Getty AAT:         {len(solo_getty)} termini")
    print(f"  - Sovrapposti (entrambi): {len(termini_sovrapposti)} termini -> {[t[0] for t in termini_sovrapposti]}")


if __name__ == "__main__":
    main()
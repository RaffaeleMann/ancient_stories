import json

INPUT_FILE = "tassonomia_finale_provenance.json"


def format_fonte_e_link(nodo):
    alignments = nodo.get("alignments", [])
    if not alignments:
        return ""

    per_vocab = {}
    for a in alignments:
        vocab = a.get("vocabulary", "N/D")
        uri = a.get("concept_uri", "")
        if uri and uri not in per_vocab.setdefault(vocab, []):
            per_vocab[vocab].append(uri)

    parti = [f"{vocab}: {', '.join(uris)}" for vocab, uris in per_vocab.items()]
    return f" ({' | '.join(parti)})"


def stampa_sottoalbero(sottocategorie, prefisso=""):
    voci = list(sottocategorie.items())
    for idx, (nome, nodo) in enumerate(voci):
        is_ultimo = idx == len(voci) - 1
        ramo = "└── " if is_ultimo else "├── "
        print(f"{prefisso}{ramo}{nome}{format_fonte_e_link(nodo)}")

        figli = nodo.get("sottocategorie", {})
        if figli:
            nuovo_prefisso = prefisso + ("    " if is_ultimo else "│   ")
            stampa_sottoalbero(figli, nuovo_prefisso)


def main():
    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    albero = data.get("albero_gerarchico", {})
    stats = data.get("statistiche", {})

    print(f"VOCABOLARIO CONTROLLATO ({stats.get('nodi_controllati_totali', 0)} etichette, {len(albero)} categorie principali)\n")

    for nome, nodo in albero.items():
        print(f"• {nome}{format_fonte_e_link(nodo)}")
        figli = nodo.get("sottocategorie", {})
        if figli:
            stampa_sottoalbero(figli, "  ")
        print()


if __name__ == "__main__":
    main()
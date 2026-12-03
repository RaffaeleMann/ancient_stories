# Test Set — Manifesti Pubblicitari (Catalogo Generale dei Beni Culturali / ArCo)

Campione di **200 manifesti pubblicitari** estratti dal grafo Linked Open Data del Ministero della Cultura (`dati.cultura.gov.it`, ontologia **ArCo**), filtrati per `dc:type = "manifesto pubblicitario"` e provvisti di risorsa visiva pubblica.

## Contenuto della cartella
* **`manifesti.json`**: metadati strutturati dei 200 manifesti (codifica UTF-8).
* **`immagini/`**: 200 immagini ad alta risoluzione (`<arco_uniqueIdentifier>.jpg`) scaricate da `foaf:depiction`.

## Schema dei metadati (`manifesti.json`)
Per ciascun manifesto sono stati estratti i seguenti campi dal grafo RDF:
* `arco_uniqueIdentifier` e `uri`: identificativo univoco ICCD/ArCo e URI della risorsa.
* `rdfs_label`: etichetta sintetica del catalogo (soggetto, ambito culturale, secolo).
* `dc_type`: tipologia controllata (`"manifesto pubblicitario"`).
* `dc_date`: datazione sintetica dell'opera.
* `dc_creator`: lista dei nomi degli autori/illustratori risolti dai nodi `Agent` (`null` se anonimo).
* `dc_description` e `dc_description_parsed`: descrizione completa e versione scomposta nelle sotto-etichette ICCD (`lettura_iconografica`, `categoria_merceologica`, `nomi`, `luoghi`).
* `acd_historicalInformation`: note storico-critiche su committenti, stampatori e agenzie pubblicitarie (`null` se assenti).
* `add_hasAffixedElement`: nodi dereferenziati di tipo `Inscription` (trascrizione `a-dd:transcript` e posizione sul foglio) e `Brand` (marchi tipografici/agenzie), esclusi i timbri inventariali museali (`Stamp`).
* `foaf_depiction` e `immagine_locale`: URL originale sul server MiC e percorso relativo del file in `immagini/`.

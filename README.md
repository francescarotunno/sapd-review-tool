# sapd-review — strumento di supporto alla revisione PRISMA 2020

Progetto SAPD, Gruppo 10 (Francesca Rotunno, Annalaura Ascatigno), Politecnico di Bari.

Uno strumento a riga di comando in Python, senza servizi esterni, che:

1. importa i risultati esportati dalle banche dati in BibTeX, RIS e CSV (RF1);
2. elimina i duplicati per DOI e, in sua assenza, per titolo normalizzato con soglia configurabile (RF2);
3. registra per ogni record, revisore e fase lo stato di selezione: da valutare, incluso, escluso con motivo (RF3);
4. elenca i disaccordi tra i revisori e calcola il kappa di Cohen (RF4);
5. calcola i conteggi PRISMA 2020 (RF5);
6. esporta il foglio di estrazione (CSV), la bibliografia degli inclusi (BibTeX con DOI) e i conteggi (RF6).

Tutti i dati stanno in file JSON e CSV leggibili. Lo strumento usa solo la libreria standard di Python; `pytest` serve solo per i test.

## Installazione

Serve Python 3.10 o successivo.

```bash
python -m venv .venv
source .venv/bin/activate          # su Windows: .venv\Scripts\activate
pip install -r requirements.txt    # pytest, versione fissata
pip install -e .                   # installa il comando sapd-review
```

Senza installare, gli stessi comandi funzionano con `python -m sapd_review ...` dalla cartella del repository.

### Con Docker

```bash
docker build -t sapd-review .
docker run --rm -v "$PWD/lavoro:/data" sapd-review --project review init
docker run --rm --entrypoint python sapd-review -m pytest /app/tests
```

## Uso: una revisione dall'inizio alla fine

Ogni comando accetta `--project CARTELLA` (predefinita: `./review`).

```bash
# 1. creare il progetto (copia settings.json con soglia, revisori, motivi di esclusione)
sapd-review init

# 2. importare TUTTI i file esportati, indicando la fonte
sapd-review import export/scopus.csv --source scopus
sapd-review import export/ieee.csv   --source ieee
sapd-review import export/acm.bib    --source acm
sapd-review import export/arxiv.bib  --source arxiv

# 3. eliminare i duplicati (dopo questo comando non si importa più)
sapd-review dedup

# 4. selezione su titolo e abstract: ogni revisora riceve il suo foglio
sapd-review export screening R1_ta.csv --reviewer R1 --stage ta
sapd-review export screening R2_ta.csv --reviewer R2 --stage ta
#    ognuna compila da sola le colonne decision (include/exclude) e reason, poi:
sapd-review screen --from-csv R1_ta.csv --reviewer R1 --stage ta
sapd-review screen --from-csv R2_ta.csv --reviewer R2 --stage ta

# 5. accordo e disaccordi
sapd-review kappa --stage ta
sapd-review disagreements --stage ta
sapd-review resolve R00042 --stage ta --include --note "usa un Jetson, rientra in RQ1"

# 6. testo integrale (solo per i record inclusi in consenso al punto 5)
sapd-review export screening R1_ft.csv --reviewer R1 --stage ft
sapd-review screen R00042 --reviewer R1 --stage ft --exclude NO_RESULTS
sapd-review resolve R00077 --stage ft --exclude NOT_RETRIEVED --note "testo non accessibile"

# 7. conteggi e file finali
sapd-review counts
sapd-review export prisma results/prisma_counts.csv
sapd-review export extraction results/extraction_sheet.csv
sapd-review export bibliography results/included.bib
```

Regole che lo strumento fa rispettare:

- un motivo di esclusione è obbligatorio e deve essere uno dei codici di `settings.json`
  (`TOPIC`, `NO_RESULTS`, `SOURCE_TYPE`, `PERIOD_LANGUAGE`; `NOT_RETRIEVED` solo nella fase `ft`);
- la decisione di **consenso** si crea da sola quando le due revisori concordano (stessa decisione e stesso motivo);
  in caso di disaccordo resta aperta finché non si usa `resolve`, che richiede una nota;
- la fase `ft` è aperta solo per i record inclusi in consenso nella fase `ta`;
- lo stesso file non si può importare due volte; `dedup` non si può rilanciare dopo l'inizio della selezione;
- un errore in un file o in una riga ferma il comando e **non salva nulla**; il comando termina con codice 1.

## Riprodurre i risultati

I conteggi PRISMA e i file finali dipendono solo dai file della cartella del progetto.
Per rigenerarli basta rilanciare il passo 7: gli stessi file danno sempre gli stessi risultati
(lo verifica il test `test_counts_are_regenerated_identically_from_the_files`).

| File del progetto | Contenuto |
|---|---|
| `settings.json` | soglia dei titoli (0,9), ordine delle strategie, revisori, motivi di esclusione, colonne dei CSV di Scopus e IEEE, campi del modulo di estrazione |
| `imports.json` | ogni file importato: nome, fonte, numero di record, SHA-256 |
| `imported.json` | tutti i record importati, con id `R00001`... (gli identificati del diagramma PRISMA) |
| `records.json` | i record unici dopo la deduplicazione (i selezionati) |
| `duplicates.json` | ogni record tolto, con il record tenuto, il criterio (`doi` o `title`) e il punteggio |
| `decisions.json` | ogni decisione, per revisore e fase, con la storia delle modifiche e le note |

## Test

```bash
python -m pytest
```

Ci sono test unitari per importazione, deduplicazione, stati di selezione, kappa, conteggi ed esportazione,
e test di integrazione che eseguono l'intera catena su tre piccoli file scritti a mano (`tests/data`),
con conteggi verificati a mano: 9 record identificati, 3 duplicati, 6 selezionati, kappa = 0,3333, 1 incluso.

## Struttura delle cartelle

```
sapd_review/
  cli.py                 Cli: la facciata (Facade) e il parser della riga di comando
  importing/
    parsers.py           lettori BibTeX e RIS (gli adaptee)
    adapters.py          RecordAdapter, BibtexAdapter, RisAdapter, CsvAdapter (Adapter)
    importer.py          Importer: sceglie l'adapter e dà gli id
  dedup.py               DuplicateStrategy, DoiStrategy, TitleStrategy, Deduplicator (Strategy)
  selection/
    states.py            ScreeningState, ToEvaluate, Included, Excluded (State)
    decision.py          Decision (contesto dello State), Stage
    selection.py         Selection: consenso, disaccordi, fasi
  kappa.py               KappaCalculator
  counts.py              PrismaCounter, PrismaCounts
  exporters.py           Exporter e sottoclassi (Template Method)
  store.py               ProjectStore: lettura e scrittura dei file JSON
  settings.py            Settings: lettura e controllo di settings.json
  default_settings.json  impostazioni predefinite
  record.py              Record, il modello comune
  errors.py              gli errori dello strumento
tests/                   test pytest e file di esempio
```

## Note e limiti

- La deduplicazione per titolo confronta tutte le coppie: con circa 3000 record richiede circa un minuto.
- Due record con due DOI editoriali diversi non vengono mai uniti, anche con lo stesso titolo.
  Un preprint arXiv e la sua versione pubblicata vengono uniti per titolo, tenendo la versione pubblicata.
- I CSV di Scopus e IEEE Xplore sono letti con le colonne indicate in `settings.json`; per un'altra
  esportazione CSV basta aggiungere una voce a `csv_mappings`. ACM e arXiv si importano in BibTeX.

## Licenza

MIT, vedi `LICENSE`.

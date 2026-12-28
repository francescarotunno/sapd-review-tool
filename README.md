# sapd-review — strumento di supporto alla revisione PRISMA 2020

Progetto SAPD, Gruppo 10 (Francesca Rotunno, Annalaura Ascatigno), Politecnico di Bari.

Uno strumento a riga di comando in Python, senza servizi esterni, che:

1. importa i risultati esportati dalle banche dati in BibTeX, RIS e CSV, e il file XML dell'API di arXiv (RF1);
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

## Prima della revisione: eseguire le ricerche

Le quattro stringhe finali sono nella cartella `queries/`, una per fonte; le versioni precedenti
sono in `queries/history/` e il motivo di ogni modifica è in `queries/search_history.md`.
Per ogni ricerca scrivete in `queries/search_log.csv` la data, il numero di risultati e i file
esportati, e salvate i file esportati nella cartella `exports/`.

**La cartella `exports/` non va su GitHub** (è nel `.gitignore`): i file contengono gli abstract,
che appartengono agli editori, e le banche dati non permettono di ridistribuirli.
Per lo stesso motivo restano fuori anche `review/imported.json` e `review/records.json`.

| Fonte | Dove si incolla la stringa | Come si esportano i risultati |
|---|---|---|
| Scopus | *Advanced document search* | CSV, con autori, titolo, anno, fonte, DOI e abstract |
| IEEE Xplore | *Command Search*, filtro anni 2020–2026 | 100 risultati per pagina, *Select All on Page*, *Export → Citations → RIS → Citation and Abstract*, una pagina alla volta (*Export → Results → CSV* richiede un account IEEE) |
| ACM Digital Library | *Advanced Search*, filtro date 2020–2026 | L'export in blocco richiede l'accesso Premium: salvate i risultati in una collezione di Zotero con Zotero Connector (10 per pagina) ed esportate la collezione in RIS |
| arXiv | URL dell'API in `queries/arxiv_api_urls.txt` | Il file XML restituito dall'API |

**arXiv** non ha un'esportazione dei risultati in BibTeX, RIS o CSV: i risultati si scaricano
dall'API come file XML. Ogni URL restituisce al massimo 2000 risultati; il primo file dice quanti
risultati ha in tutto la ricerca (`<opensearch:totalResults>`), e servono tante pagine quante ne
servono per arrivarci. Tra una richiesta e l'altra aspettate almeno 3 secondi. Da PowerShell:

```powershell
New-Item -ItemType Directory -Force exports | Out-Null
$urls = Get-Content queries\arxiv_api_urls.txt | Where-Object { $_ -like "https*" }
Invoke-WebRequest -Uri $urls[0] -OutFile exports\arxiv_0.xml
Start-Sleep -Seconds 3
Invoke-WebRequest -Uri $urls[1] -OutFile exports\arxiv_2000.xml   # solo se servono più di 2000 risultati
```

In alternativa aprite l'URL nel browser e salvate la pagina con `Ctrl+S` come file `.xml`.
Quando importate un file di arXiv lo strumento stampa il totale della ricerca, e `counts` avvisa
se mancano delle pagine.

## Uso: una revisione dall'inizio alla fine

L'opzione `--project CARTELLA` (predefinita: `./review`) va scritta prima del comando, per esempio `sapd-review --project review2 init`. I fogli di selezione contengono gli abstract: salvateli in `exports/`, che non va su GitHub.

```bash
# 1. creare il progetto (copia settings.json con soglia, revisori, motivi di esclusione)
sapd-review init

# 2. importare TUTTI i file esportati, indicando la fonte
sapd-review import exports/scopus.csv --source scopus
sapd-review import exports/ieee_1.ris exports/ieee_2.ris exports/ieee_3.ris exports/ieee_4.ris exports/ieee_5.ris --source ieee
sapd-review import exports/acm.ris    --source acm
sapd-review import exports/arxiv_0.xml --source arxiv

# 3. eliminare i duplicati (dopo questo comando non si importa più)
sapd-review dedup

# 4. selezione su titolo e abstract: ogni revisora riceve il suo foglio
sapd-review export screening exports/R1_ta.csv --reviewer R1 --stage ta
sapd-review export screening exports/R2_ta.csv --reviewer R2 --stage ta
#    ognuna compila da sola le colonne decision (include/exclude) e reason, poi:
sapd-review screen --from-csv exports/R1_ta.csv --reviewer R1 --stage ta
sapd-review screen --from-csv exports/R2_ta.csv --reviewer R2 --stage ta

# 5. accordo e disaccordi
sapd-review kappa --stage ta
sapd-review disagreements --stage ta
sapd-review resolve R00042 --stage ta --include --note "usa un Jetson, rientra in RQ1"

# 6. testo integrale (solo per i record inclusi in consenso al punto 5)
sapd-review export screening exports/R1_ft.csv --reviewer R1 --stage ft
sapd-review screen R00042 --reviewer R1 --stage ft --exclude NO_RESULTS
sapd-review resolve R00077 --stage ft --exclude NOT_RETRIEVED --note "testo non accessibile"
#    (variante con la lettura divisa tra le revisori: vedi "Testo integrale diviso" sotto)

# 7. conteggi e file finali
sapd-review counts
sapd-review export prisma results/prisma_counts.csv
sapd-review export extraction results/extraction_sheet.csv
sapd-review export bibliography results/included.bib
```

### Testo integrale diviso tra le revisori

Con molti testi da leggere, ogni articolo può essere letto da una sola revisora, tranne un campione
letto da entrambe su cui si calcola il kappa. La divisione si dà con `assign` **prima** di cominciare
la fase:

```bash
# divisione riproducibile: metà a testa, bilanciata per editore, campione del 10% (seme fisso)
python scripts/assegna_ft.py exports/inclusi_ft.csv docs/m3/assegnazione_ft.csv
sapd-review assign --stage ft --from-file docs/m3/assegnazione_ft.csv

# un foglio Excel di lettura per revisora: decisione ed estrazione (serve openpyxl, vedi scripts/requirements.txt)
python scripts/fogli_lettura_ft.py exports/inclusi_ft.csv docs/m3/assegnazione_ft.csv exports

# i fogli compilati si caricano così come sono, in .xlsx (o salvati in CSV)
sapd-review screen --from-file exports/Lettura_testo_integrale_R1_Francesca.xlsx --reviewer R1 --stage ft
sapd-review screen --from-file exports/Lettura_testo_integrale_R2_Annalaura.xlsx --reviewer R2 --stage ft
sapd-review kappa --stage ft            # solo sugli articoli letti da entrambe
sapd-review disagreements --stage ft    # solo sugli articoli letti da entrambe
sapd-review resolve R00042 --stage ft --exclude NO_RESULTS --note "..."

# foglio di estrazione con i valori presi dai fogli di lettura
sapd-review export extraction results/extraction_sheet.csv \
    --sheet R1 exports/Lettura_testo_integrale_R1_Francesca.xlsx \
    --sheet R2 exports/Lettura_testo_integrale_R2_Annalaura.xlsx
```

Il file di `assign` ha le colonne `record_id` e `reviewers` (`R1`, `R2` oppure `R1+R2`) e va in
`review/assignments.json`. In una fase divisa:

- un articolo letto da una sola revisora prende la sua decisione come consenso;
- solo le revisori assegnate possono decidere un articolo;
- gli articoli letti da entrambe seguono le regole di sempre (accordo o `resolve`) e sono gli unici
  usati per il kappa e per l'elenco dei disaccordi;
- la divisione non si può più cambiare dopo la prima decisione della fase;
- nel foglio di estrazione, un articolo letto da entrambe prende i valori della prima revisora che
  l'ha incluso.

Regole che lo strumento fa rispettare:

- un motivo di esclusione è obbligatorio e deve essere uno dei codici di `settings.json`
  (`TOPIC`, `NO_RESULTS`, `SOURCE_TYPE`, `PERIOD_LANGUAGE`; `NOT_RETRIEVED` solo nella fase `ft`);
- la decisione di **consenso** si crea da sola quando le due revisori concordano (stessa decisione e stesso motivo);
  in caso di disaccordo resta aperta finché non si usa `resolve`, che richiede una nota;
- la fase `ft` è aperta solo per i record inclusi in consenso nella fase `ta`;
- lo stesso file non si può importare due volte; `dedup` non si può rilanciare dopo l'inizio della selezione;
- un errore in un file o in una riga ferma il comando e **non salva nulla**; il comando termina con codice 1.
- i fogli di selezione e di estrazione usano il punto e virgola e la codifica UTF-8 con BOM, quindi si
  aprono con un doppio clic in Excel con le impostazioni italiane; salvateli con *Ctrl+S* lasciandoli in
  formato CSV. `screen --from-csv` (o `--from-file`) legge sia `;` sia `,`, sia *CSV UTF-8* sia *CSV* di
  Excel, sia i file `.xlsx` (il primo foglio con le colonne richieste), accetta la colonna dell'id come
  `record_id` o `id` e i codici dei motivi anche in minuscolo;
- su Windows, in una cartella sincronizzata da OneDrive, la scrittura di un file del progetto viene
  ritentata per qualche secondo; se il file resta bloccato il comando si ferma senza salvare nulla e
  chiede di sospendere la sincronizzazione.

## Riprodurre i risultati

I conteggi PRISMA e i file finali dipendono solo dai file della cartella del progetto.
Per rigenerarli basta rilanciare il passo 7: gli stessi file danno sempre gli stessi risultati
(lo verifica il test `test_counts_are_regenerated_identically_from_the_files`).

| File del progetto | Contenuto |
|---|---|
| `settings.json` | soglia dei titoli (0,9), ordine delle strategie, revisori, motivi di esclusione, colonne dei CSV di Scopus e IEEE, campi del modulo di estrazione |
| `imports.json` | ogni file importato: nome, fonte, numero di record, SHA-256 e, per arXiv, il totale della ricerca |
| `imported.json` | tutti i record importati, con id `R00001`... (gli identificati del diagramma PRISMA); non va su GitHub |
| `records.json` | i record unici dopo la deduplicazione (i selezionati); non va su GitHub |
| `duplicates.json` | ogni record tolto, con il record tenuto, il criterio (`doi` o `title`) e il punteggio |
| `decisions.json` | ogni decisione, per revisore e fase, con la storia delle modifiche e le note |
| `assignments.json` | solo per una fase divisa: chi legge ogni articolo (`R1`, `R2` o entrambe) |

## Test

```bash
python -m pytest
```

Ci sono test unitari per importazione, deduplicazione, stati di selezione, kappa, conteggi ed esportazione,
e test di integrazione che eseguono l'intera catena su tre piccoli file scritti a mano (`tests/data`),
con conteggi verificati a mano: 9 record identificati, 3 duplicati, 6 selezionati, kappa = 0,3333, 1 incluso.
Un altro test aggiunge un file XML di arXiv (`tests/data/arxiv.xml`): 12 identificati, 5 duplicati, 7 unici.
I test della fase divisa (`tests/test_divided_stage.py`) seguono la stessa catena con un foglio `.xlsx`
e un CSV di lettura fino al foglio di estrazione; `tests/test_xlsx_store.py` prova la lettura dei file
`.xlsx` e i nuovi tentativi di scrittura quando un file è bloccato.
In tutto ci sono 91 test.

## Elenchi provvisori della M2

Dopo aver risolto i disaccordi della fase ta, si crea l'elenco dei record ammessi al testo integrale:

```bash
python -m sapd_review export screening exports/inclusi_ft.csv --reviewer R1 --stage ft
```

Lo script `scripts/censimento_m2.py` cerca nei titoli e negli abstract di quei record i nomi di reti, dispositivi, dataset e metriche con espressioni regolari fisse e scrive i file CSV in `docs/m2`.

```bash
python scripts/censimento_m2.py exports/inclusi_ft.csv docs/m2
```

Il file `exports/inclusi_ft.csv` contiene gli abstract e non è su GitHub.

## Tabelle di sintesi della M3

Lo script `scripts/sintesi_m3.py` legge il foglio di estrazione e le decisioni del progetto e scrive
in `docs/m3/sintesi` le prime tabelle di sintesi per RQ1–RQ3, la matrice decisionale e l'elenco dei
testi integrali esclusi. Le categorie (famiglie di reti, dispositivi, dataset, categorie di ostacolo,
metriche, prove con utenti) sono assegnate con espressioni regolari fisse sui campi del foglio; i casi
in cui sbagliano sono corretti a mano nello script, ciascuno con il motivo. Le licenze dei dataset
verificate sulle pagine ufficiali sono in `docs/m3/licenze_dataset.csv`, i parametri e le licenze delle
reti della matrice in `docs/m3/reti_candidate.csv`.

```bash
python scripts/sintesi_m3.py
```

Con il file `exports/inclusi_ft.csv` (che non è su GitHub) l'elenco degli esclusi contiene anche
autore, anno, titolo e DOI; senza, solo l'id e il motivo. Lo script usa solo la libreria standard.

## Risultati della revisione

I file finali sono nella cartella `results/` e si rigenerano con il passo 7.

| File | Contenuto |
|---|---|
| `results/prisma_counts.csv` | conteggi PRISMA 2020 |
| `results/extraction_sheet.csv` | foglio di estrazione dei 189 studi inclusi |
| `results/included.bib` | bibliografia BibTeX dei 189 studi inclusi |

Conteggi della revisione, come li calcola `counts`: 1.489 record identificati (Scopus 912,
IEEE Xplore 441, arXiv 73, ACM 63), 466 duplicati rimossi, 1.023 record selezionati su titolo e
abstract, 679 esclusi (NO_RESULTS 362, TOPIC 317), 344 testi integrali cercati, 45 non reperiti,
299 valutati, 110 esclusi (NO_RESULTS 64, TOPIC 45, SOURCE_TYPE 1) e 189 studi inclusi.
Il kappa di Cohen è 0,394 su titolo e abstract e 0,529 sui 34 testi integrali letti da entrambe.

`results/included.bib` è prodotto con `python -m sapd_review export bibliography results/included.bib`.
Lo studio R00738 (TrackletMapper, atti PMLR 205) non ha un DOI editoriale: in `review/records.json`,
che non è pubblicato, è stato aggiunto a mano il DOI della versione arXiv, `10.48550/arXiv.2209.05247`.

## Struttura delle cartelle

```
sapd_review/
  cli.py                 Cli: la facciata (Facade) e il parser della riga di comando
  importing/
    parsers.py           lettori BibTeX, RIS e XML di arXiv (gli adaptee)
    adapters.py          RecordAdapter, BibtexAdapter, RisAdapter, CsvAdapter, ArxivAdapter (Adapter)
    importer.py          Importer: sceglie l'adapter e dà gli id
  dedup.py               DuplicateStrategy, DoiStrategy, TitleStrategy, Deduplicator (Strategy)
  selection/
    states.py            ScreeningState, ToEvaluate, Included, Excluded (State)
    decision.py          Decision (contesto dello State), Stage
    selection.py         Selection: consenso, disaccordi, fasi, fase divisa tra le revisori
  kappa.py               KappaCalculator
  counts.py              PrismaCounter, PrismaCounts
  exporters.py           Exporter e sottoclassi (Template Method)
  store.py               ProjectStore: lettura e scrittura dei file JSON
  xlsx.py                lettura dei fogli Excel (.xlsx) con la sola libreria standard
  settings.py            Settings: lettura e controllo di settings.json
  default_settings.json  impostazioni predefinite
  record.py              Record, il modello comune
  errors.py              gli errori dello strumento
tests/                   test pytest e file di esempio
queries/                 le quattro stringhe di ricerca, gli URL dell'API di arXiv e il registro delle ricerche
docs/                    protocollo (v3, v4, v5), guida allo screening, risoluzioni dei disaccordi
                         (risoluzioni_ta.csv), elenchi provvisori della M2 (docs/m2/); per la M3 (docs/m3/):
                         divisione della lettura, licenze dei dataset, reti candidate, tabelle di sintesi
                         (docs/m3/sintesi/), stato di avanzamento e allegato B
review/                  file del progetto di revisione: settings.json, imports.json, duplicates.json,
                         decisions.json, assignments.json
scripts/                 censimento_m2.py (elenchi provvisori della M2), assegna_ft.py (divisione del
                         testo integrale), fogli_lettura_ft.py (fogli Excel di lettura), sintesi_m3.py
                         (tabelle di sintesi della M3) e requirements.txt
results/                 file finali: conteggi PRISMA, foglio di estrazione, bibliografia (passo 7)
```

## Note e limiti

- La deduplicazione per titolo confronta tutte le coppie: con circa 3000 record richiede circa un minuto.
- Due record con due DOI editoriali diversi non vengono mai uniti, anche con lo stesso titolo.
  Un preprint arXiv e la sua versione pubblicata vengono uniti per titolo, tenendo la versione pubblicata.
- I CSV di Scopus e IEEE Xplore sono letti con le colonne indicate in `settings.json`; per un'altra
  esportazione CSV basta aggiungere una voce a `csv_mappings`. IEEE e ACM si importano in RIS (o BibTeX), arXiv con il file XML della sua API.
- Un record di arXiv per cui gli autori hanno indicato il DOI della versione pubblicata prende quel DOI
  e non è marcato come preprint; gli altri sono preprint con il DOI di arXiv (`10.48550/arXiv.<id>`).

## Licenza

MIT, vedi `LICENSE`.

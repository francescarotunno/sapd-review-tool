# Storia delle stringhe di ricerca

Tutte le ricerche sono state eseguite l'11/12/2026. Il periodo (2020–2026) e le lingue
(inglese, italiano) sono quelli del protocollo e non sono cambiati.
Le stringhe finali sono in `queries/scopus.txt`, `ieee.txt`, `acm.txt` e `arxiv.txt`;
le versioni precedenti che abbiamo salvato sono in `queries/history/`.
Il numero di risultati di ogni prova è anche in `queries/search_log.csv`.

## Perché abbiamo cambiato le stringhe

La stringa del protocollo (v1) dava 6.683 risultati solo su Scopus: troppi da leggere due volte,
e in gran parte fuori tema (guida autonoma, robot mobili, "blind spot" dei veicoli).
Abbiamo ristretto la ricerca un passo alla volta, controllando a ogni passo che cosa si perdeva.

| Versione | Che cosa cambia | Perché | Scopus | IEEE | ACM | arXiv |
|---|---|---|---|---|---|---|
| v1 | Stringhe del protocollo | — | 6.683 | — | — | — |
| v2 | Contesto: tolti `pedestrian` e `"mobile robot"`; aggiunti `"low vision"`, `"pedestrian navigation"`, `"pedestrian perspective"`, `"pedestrian view"`; `AND NOT "blind spot"` | `pedestrian` e `"mobile robot"` portavano soprattutto guida autonoma e robotica; "blind spot" è l'angolo cieco dei veicoli | 2.178 | — | — | — |
| v3 | `TITLE-ABS` invece di `TITLE-ABS-KEY`; `"assistive technology"` e `"assistive device"` invece di `assistive`; aggiunto `"visual impairment"` | le parole chiave assegnate dagli indicizzatori portavano molti articoli fuori tema; `assistive` da solo è troppo generico | 1.602 | — | — | — |
| v4 | `blind` sostituito da `"blind people"`, `"blind person"`, `"blind user"`, `"blind pedestrian"`, `"blind individual"` (tolto `AND NOT "blind spot"`, non più necessario); su Scopus solo articoli, atti di convegno, review, capitoli e data paper | `blind` da solo prende anche "blind spot" e altri usi della parola che non riguardano le persone | 1.344 | 586 | 135* | 90 |
| v5 | Aggiunto un quarto blocco, *movimento*: `navigation`, `mobility`, `walking`, `obstacle(s)`, `wayfinding`, `cane`, `outdoor`, `street`, `sidewalk`, `pedestrian`, `crosswalk` | la revisione riguarda la mobilità a piedi: il blocco toglie gli articoli su oggetti da riconoscere che non c'entrano con lo spostamento | 995 | 441 | 63 | 73 |
| **v5b (finale)** | Solo su Scopus: `AND (SUBJAREA(COMP) OR SUBJAREA(ENGI))` | IEEE e ACM contengono già solo informatica e ingegneria; i settori medici sono comunque esclusi dal criterio TOPIC | **912** | **441** | **63** | **73** |

\* ACM v4 senza il filtro sugli anni.

Totale finale: **1.489 record** prima della deduplicazione.

## Correzione della sintassi di IEEE Xplore

In *Command Search* il nome del campo va davanti a **ogni** termine:
`("Abstract":"obstacle detection" OR "Abstract":"object detection" ...)`.
La forma raggruppata `"Abstract":("obstacle detection" OR ...)`, usata nella v1 e nella prima
prova della v4, dà "No results". Le stringhe IEEE in questa cartella usano la forma corretta.

## Controlli fatti prima di scegliere la v5

- **Che cosa toglie il blocco *movimento*.** Su arXiv la v4 dà 90 risultati e la v5 73.
  Abbiamo letto i titoli dei 17 tolti: riconoscimento di oggetti sott'acqua, descrizione di
  immagini, domande e risposte su immagini, immagini mediche, slide in aula, aiuto per la spesa.
  Sono tutti articoli che il criterio TOPIC avrebbe escluso.
- **`mAP`.** La ricerca non distingue maiuscole e minuscole, quindi `mAP` trova anche "map"
  ("depth map", mappe). Senza `mAP` arXiv dà 68 risultati invece di 73; fra i 5 in più ci sono due
  articoli forse pertinenti (navigazione all'aperto per persone cieche), quindi `mAP` resta.
- **Alternativa scartata: il contesto solo nel titolo** (`"Document Title"` su IEEE, `ti:` su arXiv).
  Riduce di più (IEEE 348, o 271 insieme al blocco *movimento*; arXiv 43, o 36), ma perde articoli
  che ci servono, per esempio su arXiv *NavAble: A Large-Scale Dataset and Synthetic Data Generation
  Pipeline for Blind Navigation*, *PEDESTRIAN: An Egocentric Vision Dataset for Obstacle Detection
  on Pavements* e *Deep Leaning-Based Ultra-Fast Stair Detection*, tutti utili per RQ2 o RQ1.

## Come sono stati esportati i risultati

| Fonte | File | Come |
|---|---|---|
| Scopus | `exports/scopus.csv` | *Export → CSV*, con le informazioni di citazione e l'abstract |
| IEEE Xplore | `exports/ieee_1.ris` … `ieee_5.ris` | *Export → Citations → RIS → Citation and Abstract*, 100 risultati per pagina (100 + 100 + 100 + 100 + 41). L'export CSV dei risultati (*Export → Results*) richiede di accedere con un account IEEE |
| ACM DL | `exports/acm.ris` | L'export in blocco di ACM richiede l'accesso Premium: i risultati sono stati salvati in una collezione di Zotero con Zotero Connector (10 risultati per pagina) ed esportati da Zotero in RIS |
| arXiv | `exports/arxiv_0.xml` | File XML dell'API (URL in `queries/arxiv_api_urls.txt`), una sola pagina |

I file esportati restano sui computer delle revisori e non vanno su GitHub: contengono gli abstract,
che appartengono agli editori, e le banche dati non permettono di ridistribuirli.

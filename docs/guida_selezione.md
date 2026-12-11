# Guida alla selezione su titolo e abstract (fase `ta`)

**Chi:** R1 = Francesca Rotunno, R2 = Annalaura Ascatigno.
**Ognuna lavora da sola** e non guarda il foglio dell'altra fino al calcolo del kappa:
è questo che rende valida la doppia selezione.

## Il foglio

- Il tuo foglio è `exports/R1_ta.csv` (R1) oppure `exports/R2_ta.csv` (R2): aprilo con un doppio clic in Excel.
- Compila **solo** le colonne `decision` e `reason`.
- Non cancellare righe o colonne e non modificare `record_id`. Puoi ordinare e filtrare.
- Salva con **Ctrl+S**; se Excel chiede il formato, scegli **Mantieni il formato corrente** (CSV).
- Si può salvare e riprendere più tardi: le righe con `decision` vuota restano da fare.

| Colonna | Che cosa scrivere |
|---|---|
| `decision` | `include` oppure `exclude` |
| `reason` | solo se `exclude`: **un** codice della tabella qui sotto |

## Regola d'oro

**Nel dubbio, includi.** In questa fase escludiamo solo quello che è chiaramente fuori.
Gli articoli inclusi vengono riletti sul testo completo, dove si decide in modo definitivo.
Se un record non ha l'abstract, decidi sul titolo; se il titolo non basta, includi.

## Codici di esclusione

Se un record viola più criteri, usa il **primo** nell'ordine della tabella.

| Codice | Escludi quando | Esempi tipici |
|---|---|---|
| `TOPIC` | L'articolo **non** applica rilevamento di oggetti o ostacoli, segmentazione (per esempio dell'area calpestabile), stima della profondità, tracciamento o rilevamento a vocabolario aperto a pedoni, ausili per persone non vedenti, robot mobili o guida autonoma; oppure fa solo classificazione dell'immagine intera; oppure è di un settore lontano (medico, satellitare) | navigazione solo con GPS o mappe, senza visione; interfacce aptiche o audio senza un modello di percezione; interviste o studi con utenti senza un sistema di visione; riconoscimento di testo, banconote o volti; mappe tattili; immagini mediche |
| `NO_RESULTS` | L'abstract dice chiaramente che c'è solo un'idea o un progetto, senza esperimenti né numeri su un dataset dichiarato | "proponiamo un'architettura", "descriviamo il progetto del sistema" senza nessuna valutazione |
| `SOURCE_TYPE` | Non è un articolo con revisione, un preprint di arXiv o un articolo che presenta un dataset | tesi, blog, documentazione commerciale |
| `PERIOD_LANGUAGE` | Pubblicato prima del 2020 o dopo il 2026, oppure non in inglese o in italiano | raro: le ricerche filtrano già |

`NOT_RETRIEVED` **non** si usa in questa fase: serve solo per la lettura del testo completo.

**Rassegne (survey e review).** Non hanno risultati propri: si escludono con `NO_RESULTS`
se il tema è vicino al nostro, con `TOPIC` se il tema è chiaramente un altro.
Non serve segnarle a parte: il protocollo non prevede il controllo delle bibliografie.

Se l'abstract non dice se ci sono esperimenti, **non** usare `NO_RESULTS`: includi e
controlleremo sul testo completo.

## Regole per i casi dubbi

Sono le stesse della sezione 6.1 del protocollo (versione 3). Per ogni record chiediti:
(1) c'è un modello che analizza immagini (rilevamento, segmentazione, profondità, tracciamento)?
(2) serve a qualcuno o a qualcosa che si sposta? (3) fa qualcosa di più che classificare
l'immagine intera?

**Tema: includi**
- una telecamera con rilevamento di oggetti o di ostacoli, anche se il sistema usa anche altri sensori;
- il LiDAR usato insieme a una telecamera, oppure per costruire una nuvola di punti, una mappa di
  profondità o una mappa 3D;
- gli ambienti interni (il modulo di estrazione prevede il punto di vista "interni");
- la guida autonoma con rilevamento o segmentazione di marciapiedi, pedoni o ostacoli;
- il rilevamento di ostacoli al centro dell'articolo anche se i sensori non sono indicati;
- "classificare oggetti" detto in modo generico, che può voler dire rilevarli.

**Tema: escludi con `TOPIC`**
- soli sensori di distanza (ultrasuoni, infrarossi, tempo di volo, LiDAR fra i sensori di un
  bastone), anche con apprendimento automatico sui dati di distanza;
- immagini aeree, satellitari o riprese da droni;
- analisi urbana e ispezione delle infrastrutture (immagini stradali per la pianificazione, difetti
  dei marciapiedi, mappe dei percorsi tattili, conteggio di pedoni o di folle, videosorveglianza):
  il modello deve aiutare qualcuno che si sposta, non studiare la città;
- visione usata solo per leggere testo o banconote o per riconoscere volti o espressioni;
- classificazione dell'immagine intera, quando l'abstract la chiama così;
- "intelligenza artificiale" che riguarda altro (GPS, raccolta di dati dagli utenti, controllo di
  una carrozzina, monitoraggio della salute);
- localizzazione visiva (stima della posizione della telecamera) senza percezione di ostacoli;
- guida della mano verso un oggetto da afferrare, che non aiuta a spostarsi.

Attenzione a "visually impaired environments": vuol dire ambienti con poca visibilità, non persone
non vedenti. Decidi con le altre regole.

**Prove (`NO_RESULTS`)**
- escludi quando l'abstract fa capire che non ci sono esperimenti: è tutto al futuro, i risultati
  sono solo "previsti", oppure descrive soltanto che cosa il sistema potrebbe fare, senza dire di
  averlo realizzato o provato;
- includi quando l'abstract dice che il sistema è stato realizzato o provato ma non dà numeri.

**Tipo di fonte (`SOURCE_TYPE`)**: record che non sono articoli, per esempio le pagine iniziali di
un volume di atti, gli editoriali, le errata corrige e le tesi.

## Come andare veloci senza sbagliare

1. Leggi prima il titolo. Se è chiaramente fuori tema, `exclude` + `TOPIC` e passa oltre.
2. Altrimenti leggi l'abstract e chiediti: c'è un modello di **visione** (rilevamento,
   segmentazione, profondità) applicato a chi **cammina** o a un ausilio per persone non vedenti?
3. Puoi scrivere `include`, `exclude` e i codici in minuscolo: il programma li accetta.
4. Fai una pausa ogni ora: la stanchezza è la prima causa di disaccordo.

## Quando hai finito

- **R1:** `.venv\Scripts\python.exe -m sapd_review screen --from-csv exports/R1_ta.csv --reviewer R1 --stage ta`
- **R2:** manda `R2_ta.csv` a Francesca (Teams o WhatsApp, non GitHub), che lancia lo stesso comando con `R2`.

Poi, insieme: `kappa --stage ta`, `disagreements --stage ta` e, per ogni disaccordo,
una decisione comune con `resolve` e una breve nota.

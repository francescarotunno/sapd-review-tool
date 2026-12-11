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

**Rassegne (survey e review).** Non hanno risultati propri: si escludono con `NO_RESULTS`,
ma segnate a parte titolo e `record_id`, perché servono per trovare altri articoli
(controllo delle bibliografie). *Questa regola va confermata insieme prima di iniziare.*

Se l'abstract non dice se ci sono esperimenti, **non** usare `NO_RESULTS`: includi e
controlleremo sul testo completo.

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

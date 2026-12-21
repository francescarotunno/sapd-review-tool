"""Crea i fogli Excel per la lettura del testo integrale, uno per revisora.

Uso: python scripts/fogli_lettura_ft.py exports/inclusi_ft.csv docs/m3/assegnazione_ft.csv exports

Richiede openpyxl (pip install -r scripts/requirements.txt); lo strumento invece
legge i fogli compilati con la sola libreria standard.
"""
import csv
import sys
from pathlib import Path
from urllib.parse import quote_plus

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

REVIEWERS = {"R1": "Francesca Rotunno", "R2": "Annalaura Ascatigno"}
REASONS = ["TOPIC", "NO_RESULTS", "SOURCE_TYPE", "PERIOD_LANGUAGE", "NOT_RETRIEVED"]

# (colonna, larghezza, descrizione, da compilare)
COLUMNS = [
    ("id", 9, "Codice del record nello strumento.", False),
    ("campione", 10, "sì = l'articolo è letto anche dall'altra revisora (controllo incrociato).", False),
    ("title", 45, "Titolo dell'articolo.", False),
    ("authors_year", 22, "Primo autore e anno.", False),
    ("venue", 26, "Rivista o conferenza.", False),
    ("doi", 24, "DOI dell'articolo (vuoto se non disponibile).", False),
    ("type", 13, "peer-reviewed oppure preprint (arXiv).", False),
    ("link", 7, "Apre l'articolo: pagina del DOI, di arXiv o ricerca su Google Scholar.", False),
    ("decision", 11, "include oppure exclude, dopo la lettura del testo integrale.", True),
    ("reason", 17, "Codice di esclusione, solo con exclude.", True),
    ("task", 20, "Compito: rilevamento, segmentazione, profondità, vocabolario aperto (più di uno separati da virgola).", True),
    ("network", 22, "Nome esatto della rete, con la variante (es. YOLOv8n).", True),
    ("pretrained_models", 26, "Modelli preaddestrati usati e dataset di preaddestramento (es. YOLOv8n preaddestrato su COCO), none se la rete è addestrata da zero, not stated se lo studio non lo dice.", True),
    ("device", 22, "Dispositivo su cui è misurata la latenza.", True),
    ("speed", 18, "Latenza o FPS come riportati nello studio, con pagina o tabella.", True),
    ("speed_conditions", 28, "Condizioni di misura: risoluzione di ingresso, precisione (FP32/FP16/INT8), runtime (TensorRT, TFLite, ONNX…), operazioni incluse.", True),
    ("power_or_battery", 20, "Potenza o autonomia, come dichiarate nello studio.", True),
    ("dataset_name_version", 24, "Nome e versione del dataset (anche più di uno).", True),
    ("viewpoint", 14, "Punto di vista delle immagini: pedone, veicolo, interni.", True),
    ("obstacle_types", 26, "Categorie di ostacolo (gradini, cordoli, buche, pali, ostacoli sospesi, monopattini, biciclette…).", True),
    ("dataset_licence_link", 26, "Licenza del dataset e collegamento.", True),
    ("metrics", 36, "Metriche con nome esatto e valore, con pagina o tabella (es. mAP@50 = 0,812 (Tab. 3)).", True),
    ("user_tests", 22, "Prove con utenti: numero e tipologia, oppure none.", True),
    ("q_hardware_declared", 12, "Qualità: l'hardware delle misure è dichiarato? sì / no", True),
    ("q_baseline", 12, "Qualità: c'è un confronto con una baseline? sì / no", True),
    ("q_public_dataset", 12, "Qualità: il dataset è pubblico? sì / no", True),
    ("q_code_available", 12, "Qualità: il codice è disponibile? sì / no", True),
    ("note", 32, "Dubbi, o motivo della decisione quando non è ovvio.", True),
]
COL = {name: get_column_letter(i + 1) for i, (name, *_rest) in enumerate(COLUMNS)}
FIRST_INPUT = COL["decision"]
FIRST_EXTRACT, LAST_EXTRACT = COL["task"], COL["q_code_available"]

ARIAL = "Arial"
F_BODY = Font(name=ARIAL, size=10)
F_BOLD = Font(name=ARIAL, size=10, bold=True)
F_HEAD = Font(name=ARIAL, size=10, bold=True, color="FFFFFF")
F_TITLE = Font(name=ARIAL, size=14, bold=True)
F_SECTION = Font(name=ARIAL, size=11, bold=True)
F_LINK = Font(name=ARIAL, size=10, color="0563C1", underline="single")
FILL_HEAD = PatternFill("solid", fgColor="44546A")
FILL_INPUT = PatternFill("solid", fgColor="FFF2CC")
FILL_FIXED = PatternFill("solid", fgColor="F2F2F2")
FILL_ERR = PatternFill("solid", fgColor="F8CBAD")
FILL_GREY = PatternFill("solid", fgColor="D9D9D9")
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")


def first_author_year(authors, year):
    names = [a.strip() for a in authors.split(";") if a.strip()]
    if not names:
        return f"not stated ({year})"
    more = " et al." if len(names) > 1 else ""
    return f"{names[0]}{more} ({year})"


def link_of(row):
    doi = row["doi"].strip()
    if doi.lower().startswith("10.48550/arxiv."):
        return f"https://arxiv.org/abs/{doi.split('arxiv.', 1)[1]}"
    if doi:
        return f"https://doi.org/{doi}"
    return f"https://scholar.google.com/scholar?q={quote_plus(row['title'])}"


def type_of(row):
    return "preprint" if row["doi"].lower().startswith("10.48550/arxiv.") or row["venue"].strip().lower() == "arxiv" else "peer-reviewed"


def build_reading_sheet(ws, rows):
    ws.title = "Lettura"
    for i, (name, width, desc, _inp) in enumerate(COLUMNS, start=1):
        c = ws.cell(row=1, column=i, value=name)
        c.font, c.fill, c.border = F_HEAD, FILL_HEAD, BORDER
        c.alignment = Alignment(vertical="center", wrap_text=True)
        c.comment = Comment(desc, "SAPD")
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.row_dimensions[1].height = 30
    for r, row in enumerate(rows, start=2):
        values = {
            "id": row["record_id"], "campione": row["campione"],
            "title": row["title"], "authors_year": first_author_year(row["authors"], row["year"]),
            "venue": row["venue"], "doi": row["doi"], "type": type_of(row), "link": "apri",
        }
        for i, (name, _w, _d, inp) in enumerate(COLUMNS, start=1):
            c = ws.cell(row=r, column=i, value=values.get(name))
            c.font, c.border, c.alignment = F_BODY, BORDER, WRAP
            c.fill = FILL_INPUT if inp else FILL_FIXED
        link = ws[f"{COL['link']}{r}"]
        link.hyperlink, link.font = link_of(row), F_LINK
    last = len(rows) + 1
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = f"A1:{COL['note']}{last}"

    def add_list(cells, items, strict=True, title=None, prompt=None):
        dv = DataValidation(type="list", formula1='"' + ",".join(items) + '"', allow_blank=True,
                            showErrorMessage=strict, showInputMessage=bool(prompt))
        if strict:
            dv.errorTitle, dv.error = "Valore non ammesso", "Scegli un valore dal menu."
        if prompt:
            dv.promptTitle, dv.prompt = title, prompt
        ws.add_data_validation(dv)
        dv.add(cells)

    rng = lambda name: f"{COL[name]}2:{COL[name]}{last}"
    add_list(rng("decision"), ["include", "exclude"])
    add_list(rng("reason"), REASONS, prompt="Solo con exclude: il primo codice che si applica, nell'ordine del menu.", title="Codice")
    add_list(rng("task"), ["rilevamento", "segmentazione", "profondità", "vocabolario aperto"], strict=False)
    add_list(rng("viewpoint"), ["pedone", "veicolo", "interni", "not stated"], strict=False)
    for q in ("q_hardware_declared", "q_baseline", "q_public_dataset", "q_code_available"):
        add_list(rng(q), ["sì", "no"])

    d, rs = COL["decision"], COL["reason"]
    ws.conditional_formatting.add(f"{rs}2:{rs}{last}",
        FormulaRule(formula=[f'OR(AND(${d}2="exclude",${rs}2=""),AND(${d}2="include",${rs}2<>""))'], fill=FILL_ERR))
    ws.conditional_formatting.add(f"{FIRST_EXTRACT}2:{LAST_EXTRACT}{last}",
        FormulaRule(formula=[f'${d}2="exclude"'], fill=FILL_GREY))
    ws.conditional_formatting.add(f"{FIRST_EXTRACT}2:{LAST_EXTRACT}{last}",
        FormulaRule(formula=[f'AND(${d}2="include",{FIRST_EXTRACT}2="")'], fill=FILL_ERR))
    return last


def build_summary(ws, last):
    ws.title = "Riepilogo"
    ws.column_dimensions["A"].width = 42
    ws.column_dimensions["B"].width = 12
    ws["A1"], ws["A1"].font = "Riepilogo della lettura", F_TITLE
    d = f"Lettura!${COL['decision']}$2:${COL['decision']}${last}"
    rs = f"Lettura!${COL['reason']}$2:${COL['reason']}${last}"
    ids = f"Lettura!$A$2:$A${last}"
    camp = f"Lettura!${COL['campione']}$2:${COL['campione']}${last}"
    ext = f"Lettura!${FIRST_EXTRACT}$2:${LAST_EXTRACT}${last}"
    lines = [
        ("Articoli da leggere", f"=COUNTA({ids})"),
        ("di cui nel campione comune", f'=COUNTIF({camp},"sì")'),
        ("Decisi", f'=COUNTIF({d},"include")+COUNTIF({d},"exclude")'),
        ("Ancora da decidere", "=B3-B5"),
        ("Inclusi", f'=COUNTIF({d},"include")'),
        ("Esclusi", f'=COUNTIF({d},"exclude")'),
    ] + [(f"   esclusi con {code}", f'=COUNTIFS({d},"exclude",{rs},"{code}")') for code in REASONS] + [
        ("Controlli (devono essere 0)", None),
        ("   esclusi senza codice", f'=COUNTIFS({d},"exclude",{rs},"")'),
        ("   inclusi con un codice di esclusione", f'=COUNTIFS({d},"include",{rs},"<>")'),
        ("   celle di estrazione vuote negli inclusi",
         f'=SUMPRODUCT(({d}="include")*({ext}=""))'),
    ]
    for i, (label, formula) in enumerate(lines, start=3):
        a = ws.cell(row=i, column=1, value=label)
        a.font = F_SECTION if formula is None else F_BODY
        if formula:
            b = ws.cell(row=i, column=2, value=formula)
            b.font, b.number_format = F_BODY, "0"
    ws.cell(row=len(lines) + 4, column=1,
            value="I numeri si aggiornano da soli mentre compili il foglio Lettura.").font = Font(name=ARIAL, size=9, italic=True)


def build_instructions(ws, code, name, n_rows, n_sample):
    ws.title = "Istruzioni"
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 100
    ws.page_setup.orientation = "landscape"
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    r = 1

    def put(a=None, b=None, font=F_BODY, height=None):
        nonlocal r
        if a is not None:
            ca = ws.cell(row=r, column=1, value=a)
            ca.font = F_BOLD if font is F_BODY else font
            ca.alignment = Alignment(vertical="top")
        if b is not None:
            c = ws.cell(row=r, column=2, value=b)
            c.font, c.alignment = (font if a is None else F_BODY), WRAP
        if height:
            ws.row_dimensions[r].height = height
        r += 1

    put("Lettura del testo integrale", font=F_TITLE)
    put(None, f"Revisora {code} ({name}). Articoli nel foglio Lettura: {n_rows}, di cui {n_sample} nel campione comune.")
    put(None, "Si compilano solo le celle gialle del foglio Lettura. Le celle grigie sono già compilate e non vanno modificate.")
    r += 1
    put("Come procedere", font=F_SECTION)
    steps = [
        "Apri l'articolo con il link della colonna link (serve l'accesso dell'ateneo: rete del Politecnico o VPN).",
        "Salva il PDF con il codice del record come nome (es. R00042.pdf) in una cartella pdf_ft fuori dal repository: i PDF non vanno su GitHub.",
        "Leggi l'articolo e scegli decision: include oppure exclude.",
        "Con exclude scegli reason (il primo codice che si applica, nell'ordine sotto) e passa alla riga successiva.",
        "Con include compila tutte le colonne da task a q_code_available. Se un dato non c'è, scrivi not stated: nessuna cella resta vuota.",
        "Controlla il foglio Riepilogo: le righe sotto «Controlli» devono essere 0.",
    ]
    for i, s in enumerate(steps, start=1):
        put(f"{i}.", s)
    r += 1
    put("Codici di esclusione", font=F_SECTION)
    reasons = [
        ("TOPIC", "Non c'è un modello di analisi delle immagini (rilevamento, segmentazione, profondità, tracciamento) applicato a un soggetto o a un sistema in movimento; oppure classificazione dell'immagine intera; oppure dominio non trasferibile (medico, satellitare)."),
        ("NO_RESULTS", "Nessun risultato quantitativo su un dataset dichiarato."),
        ("SOURCE_TYPE", "Tesi, blog, documentazione commerciale."),
        ("PERIOD_LANGUAGE", "Pubblicato prima del 2020 o in una lingua diversa da inglese e italiano."),
        ("NOT_RETRIEVED", "Testo integrale non reperibile dopo aver provato il link, la biblioteca dell'ateneo e Google Scholar."),
    ]
    for a, b in reasons:
        put(a, b)
    r += 1
    put("Regole per l'estrazione", font=F_SECTION)
    rules = [
        "Ogni valore numerico va seguito dalla pagina o dalla tabella da cui è preso, tra parentesi: (p. 5) oppure (Tab. 3).",
        "Le metriche si scrivono con il nome esatto usato nell'articolo e non si convertono (mAP@50 e mAP@[.5:.95] sono metriche diverse).",
        "Una latenza va sempre accompagnata dal dispositivo (device) e dalle condizioni di misura (speed_conditions).",
        "Se l'articolo valuta più reti, scrivi quella proposta dagli autori; le altre vanno in note.",
        "Usa il punto e virgola per separare più valori nella stessa cella.",
    ]
    for rule in rules:
        put("•", rule)
    r += 1
    put("Campione comune", font=F_SECTION)
    put(None, "Le righe con campione = sì sono lette anche dall'altra revisora, per calcolare il kappa. Non confrontatevi su questi articoli finché entrambe non avete finito.")
    r += 1
    put("Colonne del foglio Lettura", font=F_SECTION)
    for name_, _w, desc, inp in COLUMNS:
        put(name_, desc + ("" if inp else " (già compilata)"))
    r += 1
    put("Esempio di riga compilata", font=F_SECTION)
    put(None, "Riga inventata, solo per mostrare il formato.", font=Font(name=ARIAL, size=9, italic=True))
    example = {
        "decision": "include", "reason": "", "task": "rilevamento", "network": "YOLOv8n",
        "pretrained_models": "YOLOv8n preaddestrato su COCO (p. 4)",
        "device": "NVIDIA Jetson Nano 4 GB", "speed": "22 FPS (Tab. 5)",
        "speed_conditions": "640×640; FP16; TensorRT; solo inferenza",
        "power_or_battery": "10 W (p. 7)", "dataset_name_version": "COCO 2017; dataset proprio (1.200 immagini)",
        "viewpoint": "pedone", "obstacle_types": "pali; gradini; biciclette",
        "dataset_licence_link": "COCO: CC BY 4.0, https://cocodataset.org; dataset proprio: not stated",
        "metrics": "mAP@50 = 0,812 (Tab. 3); recall = 0,77 (Tab. 3)", "user_tests": "8 persone non vedenti, percorso all'aperto",
        "q_hardware_declared": "sì", "q_baseline": "sì", "q_public_dataset": "no", "q_code_available": "no",
        "note": "confronto anche con YOLOv5s (Tab. 4)",
    }
    for k, v in example.items():
        put(k, v if v else "(vuota)")


def main(src, assign, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(src, encoding="utf-8-sig", newline="") as f:
        records = {r["record_id"]: r for r in csv.DictReader(f, delimiter=";")}
    with open(assign, encoding="utf-8", newline="") as f:
        plan = list(csv.DictReader(f, delimiter=";"))
    for code, name in REVIEWERS.items():
        mine = []
        for p in plan:
            readers = p["reviewers"].split("+")
            if code in readers:
                row = dict(records[p["record_id"]])
                row["campione"] = "sì" if len(readers) == 2 else "no"
                mine.append(row)
        mine.sort(key=lambda r: r["record_id"])
        wb = Workbook()
        build_instructions(wb.active, code, name, len(mine), sum(r["campione"] == "sì" for r in mine))
        last = build_reading_sheet(wb.create_sheet(), mine)
        build_summary(wb.create_sheet(), last)
        wb.active = 1
        path = out_dir / f"Lettura_testo_integrale_{code}_{name.split()[0]}.xlsx"
        wb.save(path)
        print(path, len(mine))


if __name__ == "__main__":
    main(*sys.argv[1:4])

"""Prime tabelle di sintesi (milestone M3) dal foglio di estrazione del testo integrale.

Legge il foglio prodotto da
    sapd-review export extraction results/extraction_sheet.csv --sheet R1 ... --sheet R2 ...
le decisioni del progetto (review/decisions.json) e le licenze dei dataset verificate a mano
(docs/m3/licenze_dataset.csv), e scrive nella cartella di uscita questi file CSV
(separatore ';', UTF-8 con BOM, come i fogli dello strumento):

    studi.csv               per ogni studio incluso: compiti, famiglie di reti, dispositivo, misura
                            di velocità su un dispositivo edge, dataset, categorie di ostacolo,
                            metriche, prove con utenti e checklist di qualità
    rq1_reti.csv            famiglia di reti, compito, studi che la usano o la confrontano, studi che
                            riportano una velocità di questa rete misurata su un dispositivo edge
    rq1_dispositivi.csv     categoria di dispositivo, studi con una velocità misurata su di esso
    rq1_misure_edge.csv     gli studi con velocità misurata su un dispositivo edge, con rete,
                            dispositivo, velocità, condizioni e potenza come nel foglio di estrazione
    matrice_decisionale.csv le famiglie con almeno MIN_EDGE studi con velocità su un dispositivo edge, con
                            le evidenze degli studi inclusi e i dati della variante leggera
                            (parametri, licenza, anno) presi da docs/m3/reti_candidate.csv
    rq2_dataset.csv         dataset nominati, punto di vista, studi, licenza e stato della verifica
    rq2_categorie.csv       categorie di ostacolo annotate o valutate, studi
    rq3_metriche.csv        metriche e protocolli di valutazione, studi
    rq3_prove_utenti.csv    tipologia delle prove con utenti, studi
    qualita.csv             esito della checklist di qualità
    esclusi_ft.csv          testi integrali esclusi, con il motivo (titolo e DOI se si passa --records)
    riepilogo.csv           i numeri usati nelle relazioni

Le categorie sono assegnate con espressioni regolari fisse sui campi del foglio di estrazione,
elencate qui sotto, più poche correzioni verificate a mano (CORREZIONI_EDGE, CORREZIONI_RETI_MISURATE, CORREZIONI_UTENTI,
CORREZIONI_POTENZA),
ciascuna con il suo motivo. I valori numerici non sono ricalcolati né convertiti: le tabelle
riportano il testo del foglio di estrazione, con il rimando alla pagina dello studio.

Uso (dalla cartella del repository):
    python scripts/sintesi_m3.py
    python scripts/sintesi_m3.py --sheet results/extraction_sheet.csv --project review \\
        --licences docs/m3/licenze_dataset.csv --candidates docs/m3/reti_candidate.csv \\
        --records exports/inclusi_ft.csv --out docs/m3/sintesi
Solo libreria standard di Python.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

I = re.IGNORECASE
TASKS = ["rilevamento", "segmentazione", "profondità", "vocabolario aperto"]

# ---------------------------------------------------------------- reti (campo network)
# (famiglia, compito, espressione). Le versioni di YOLO sono trattate a parte.
FAMILIES = [
    ("YOLO-World", "vocabolario aperto", re.compile(r"yolo-?world", I)),
    ("SSD (anche MobileNet-SSD)", "rilevamento", re.compile(r"\bssd|single[- ]shot", I)),
    ("EfficientDet", "rilevamento", re.compile(r"efficientdet", I)),
    ("Faster R-CNN", "rilevamento", re.compile(r"faster\s*r-?cnn", I)),
    ("RetinaNet", "rilevamento", re.compile(r"retinanet", I)),
    ("RT-DETR", "rilevamento", re.compile(r"rt-?detr", I)),
    ("DETR", "rilevamento", re.compile(r"(?<![\w-])detr\b", I)),
    ("FOMO", "rilevamento", re.compile(r"\bfomo\b", I)),
    ("Rilevamento 3D su nuvole di punti (3DETR, H3DNet, PointPillars)", "rilevamento",
     re.compile(r"3detr|h3dnet|pointpillars|pointnet", I)),
    ("U-Net", "segmentazione", re.compile(r"\bu-?net\b", I)),
    ("DeepLab", "segmentazione", re.compile(r"deeplab", I)),
    ("SegFormer (encoder MiT)", "segmentazione", re.compile(r"segformer|\bmit-b\d", I)),
    ("PSPNet", "segmentazione", re.compile(r"pspnet", I)),
    ("BiSeNet", "segmentazione", re.compile(r"bisenet", I)),
    ("PIDNet", "segmentazione", re.compile(r"pidnet", I)),
    ("UPerNet", "segmentazione", re.compile(r"upernet", I)),
    ("Mask2Former", "segmentazione", re.compile(r"mask2former", I)),
    ("SegNeXt", "segmentazione", re.compile(r"segnext", I)),
    ("HRNet / OCRNet", "segmentazione", re.compile(r"hrnet|ocrnet", I)),
    ("Altre reti di segmentazione in tempo reale (DDRNet, PP-LiteSeg, STDC, ICNet, RTFormer, TopFormer)",
     "segmentazione", re.compile(r"ddrnet|pp-liteseg|\bstdc|icnet|rtformer|topformer|fast-?scnn|erfnet", I)),
    ("Mask R-CNN", "segmentazione", re.compile(r"mask\s*r-?cnn", I)),
    ("YOLACT", "segmentazione", re.compile(r"yolact", I)),
    ("SAM (Segment Anything) e varianti", "segmentazione",
     re.compile(r"segment anything|\bsam\b|\bsam-?2\b|nanosam|efficientvit-sam", I)),
    ("MiDaS / DPT", "profondità", re.compile(r"midas|\bdpt\b", I)),
    ("Depth Anything", "profondità", re.compile(r"depth[- ]anything", I)),
    ("FastDepth", "profondità", re.compile(r"fastdepth", I)),
    ("Lite-Mono", "profondità", re.compile(r"lite-?mono", I)),
    ("Reti stereo (LightStereo, PSMNet, HSMNet, GwcNet)", "profondità",
     re.compile(r"lightstereo|psmnet|hsmnet|gwcnet", I)),
    ("Stereo classico, non neurale (SGBM, Block Matching)", "profondità",
     re.compile(r"sgbm|block matching", I)),
    ("OWL-ViT / NanoOWL", "vocabolario aperto", re.compile(r"owl-?vit|nanoowl", I)),
    ("Grounding DINO", "vocabolario aperto", re.compile(r"grounding\s*dino", I)),
    ("CLIP e varianti", "vocabolario aperto", re.compile(r"\bclip\b|mobileclip", I)),
    ("Modelli linguistici o linguistico-visivi (descrizioni, dialogo)", "altro",
     re.compile(r"gpt-?4|llama|qwen|gemma|moondream|\bblip|llava|gemini|whisper|\bt5\b", I)),
]
YOLO_VERSION = re.compile(r"\byolo\s*-?\s*v?(\d{1,2})(?!\d)", I)
YOLO_ANY = re.compile(r"\byolo(?![-\s]?(world|nas|x\b))", I)
NO_NETWORK = re.compile(r"nessuna rete neurale|no neural network", I)
BASED_ON = re.compile(r"\([^)]*\bbasat[oa] su[^)]*\)", I)   # «YOLO-World (basato su YOLOv8)»


def yolo_name(v: int) -> str:
    return f"YOLOv{v}" if v <= 10 else f"YOLO{v}"   # nomi ufficiali: YOLOv3 … YOLOv10, poi YOLO11, YOLO12, YOLO26


def families(network: str) -> list[str]:
    text = BASED_ON.sub("", network)
    found = [name for name, _, rx in FAMILIES if rx.search(text)]
    versions = sorted({int(v) for v in YOLO_VERSION.findall(text) if 2 <= int(v) <= 26})
    found += [yolo_name(v) for v in versions]
    if not versions and YOLO_ANY.search(text):
        found.append("YOLO (versione non indicata)")
    return found


COMPARISON = re.compile(r"confront|compar|baseline|linee di base|\bcontro\b|\bvs\.?\b|rispetto a|scelt[ao] fra", I)


# Correzioni verificate a mano: (famiglie da aggiungere, famiglie da togliere, motivo)
CORREZIONI_RETI_MISURATE = {
    "R00148": (["YOLOv8"], [], "i tempi «strisce 50 ms» e «semafori 45 ms» sono dei due modelli YOLOv8"),
    "R00052": ([], ["MiDaS / DPT"], "la velocità riportata è solo quella di YOLOv8l; MiDaS non è cronometrato"),
}


def measured_families(network: str, speed: str, rid: str = "") -> list[str]:
    """Famiglie a cui si riferisce la velocità: quelle nominate nel campo speed più la rete principale
    del campo network (il testo prima di «confronto con», «compared with», «baseline»...).
    Una rete nominata solo come termine di confronto, senza una velocità sua, non conta."""
    main = COMPARISON.split(network, maxsplit=1)[0]
    found = families(speed) + families(main)
    add, drop, _ = CORREZIONI_RETI_MISURATE.get(rid, ([], [], ""))
    found = [f for f in dict.fromkeys(found + add) if f not in drop]
    return [f for f in found if f != "YOLO (versione non indicata)" or f in families(main)]


def family_task(name: str) -> str:
    for fam, task, _ in FAMILIES:
        if fam == name:
            return task
    return "rilevamento"   # YOLO


# ---------------------------------------------------------------- dispositivi (campo device)
EDGE = [
    ("Raspberry Pi", re.compile(r"raspberry|(?<!orange )\bpi zero|(?<!orange )\bpi [345]\b", I)),
    ("NVIDIA Jetson", re.compile(r"jetson|\btx[12]\b|xavier|orin|\btegra\b", I)),
    ("Smartphone", re.compile(r"smartphone|telefono|android|iphone|galaxy|redmi|pixel \d|huawei mate|"
                              r"honor magic|samsung|snapdragon", I)),
    ("Altro dispositivo embedded (NPU, FPGA, microcontrollore, occhiali)",
     re.compile(r"esp32|allwinner|ascend|orange pi|rk3588|kidbright|k210|fpga|zcu102|vuzix|\bnpu\b|"
                r"coral|oak-d|myriad", I)),
]
NOT_EDGE = [
    ("PC, portatile o workstation", re.compile(
        r"laptop|portatile|\bpc\b|desktop|workstation|macbook|computer|core i\d|\bi[3579]-\d|ryzen|xeon|"
        r"\brtx|\bgtx|geforce|quadro|titan|tesla|a100|\bl40|\bt4\b|v100|p100|k40|k80|a2000|\bgpu\b|"
        r"cpu intel|intel core", I)),
    ("Server remoto o cloud", re.compile(r"server|cloud|kaggle|colab", I)),
]
# dispositivo nominato senza il modello («smartphone Android, modello not stated»): per il protocollo
# la latenza conta per RQ1 solo se misurata su hardware specificato
UNSPECIFIED = re.compile(r"modell[oi] not stated|model not named|non specificat|generic|di fascia media|di classe|"
                         r"modello non indicato", I)
ACCELERATOR = re.compile(r"coral|edge ?tpu|hailo|neural compute stick|ncs2|imx500|oak-d|myriad|\bnpu\b", I)
TRAINING = re.compile(r"addestrament|training|per preparare i dati", I)

# Correzioni verificate a mano sul foglio di estrazione, dove il testo dei campi device e speed
# inganna le espressioni: (campo, valore, motivo). I campi sono quelli calcolati qui sotto:
#   dichiarato  il dispositivo su cui sono misurati i tempi è indicato
#   velocita    il campo speed contiene una velocità della rete di percezione
#   edge        la velocità è misurata su un dispositivo edge
CORREZIONI_EDGE = {
    "R00019": ("edge", False, "il Raspberry Pi acquisisce e muove i motori; i tempi sono misurati sul portatile"),
    "R00175": ("dichiarato", False, "il Raspberry Pi acquisisce; l'inferenza avviene tramite un servizio remoto (API)"),
    "R00204": ("edge", False, "l'ESP32 acquisisce; l'inferenza avviene su un server con GPU non indicata"),
    "R00496": ("edge", False, "l'ESP32-CAM invia il flusso a un portatile che esegue i modelli"),
    "R00120": ("dichiarato", False, "gli occhiali Vuzix acquisiscono; il rilevamento gira su un server non indicato"),
    "R00624": ("edge", False, "gli occhiali Vuzix acquisiscono; i modelli girano su un server cloud"),
    "R00816": ("edge", False, "il Jetson TX1 serve solo a registrare i dati; i tempi sono misurati sulla GTX 1080 Ti"),
    "R00873": ("edge", False, "lo smartphone è un client web; l'inferenza avviene su un server remoto"),
    "R01451": ("velocita", False, "l'unico tempo sul Jetson riguarda il tracciamento del dito, non la percezione degli ostacoli"),
    "R00413": ("dichiarato", False, "il dispositivo su cui sono misurati i tempi non è indicato"),
    "R00459": ("dichiarato", False, "il dispositivo su cui sono misurati gli FPS non è indicato"),
    "R00635": ("dichiarato", False, "è indicata solo la macchina di addestramento"),
    "R00278": ("velocita", False, "solo la frequenza di acquisizione della camera; velocità del modello not stated"),
    "R00303": ("velocita", False, "solo il tempo del messaggio di guida, con il modello linguistico remoto"),
    "R00326": ("velocita", False, "solo il tempo del modello linguistico; velocità del rilevamento not stated"),
    "R00358": ("velocita", False, "valore senza unità di misura"),
    "R00614": ("velocita", False, "solo l'intervallo di acquisizione delle immagini; latenza del modello not stated"),
    "R00893": ("velocita", False, "solo il tempo dei comandi vocali"),
}


def device_categories(device: str) -> tuple[bool, list[str], bool, bool]:
    """(dispositivo dichiarato, categorie, acceleratore, modello indicato)."""
    if device.strip().lower().startswith("not stated"):
        return False, [], False, False
    parts = [p for p in device.split(";") if not TRAINING.search(p)] or [device]
    text = ";".join(parts)
    cats = [name for name, rx in EDGE + NOT_EDGE if rx.search(text)]
    return True, cats, bool(ACCELERATOR.search(text)), not UNSPECIFIED.search(text)


# ---------------------------------------------------------------- dataset
# (nome, punto di vista, espressione). Il punto di vista è quello delle immagini del dataset.
DATASETS = [
    # dal punto di vista del pedone (marciapiedi, attraversamenti, percorsi tattili, camminata)
    ("WOTR (Walk On The Road)", "pedone", re.compile(r"\bwotr\b|walk(ing)? on the road", I)),
    ("TrueSight", "pedone", re.compile(r"truesight", I)),
    ("SideGuide", "pedone", re.compile(r"sideguide", I)),
    ("TP-Dataset", "pedone", re.compile(r"(?<!o)\btp-dataset", I)),
    ("TPO-Dataset", "pedone", re.compile(r"tpo-dataset", I)),
    ("MSSP", "pedone", re.compile(r"\bmssp\b", I)),
    ("SafeWalkBD", "pedone", re.compile(r"safewalkbd", I)),
    ("ROD-Dataset", "pedone", re.compile(r"\brod-dataset|\brod:", I)),
    ("SENSATION-DS", "pedone", re.compile(r"sensation-ds", I)),
    ("sidewalk-semantic (Hugging Face)", "pedone", re.compile(r"sidewalk-semantic", I)),
    ("WalkScapes", "pedone", re.compile(r"walkscapes", I)),
    ("TBRSD (termico)", "pedone", re.compile(r"tbrsd", I)),
    ("INDRA", "pedone", re.compile(r"\bindra\b", I)),
    ("Walking on the Sidewalk (AI Hub)", "pedone", re.compile(r"walking on the sidewalk", I)),
    ("ViTAD", "pedone", re.compile(r"vitad", I)),
    ("Footpath Image Dataset (Kaggle)", "pedone", re.compile(r"footpath image dataset", I)),
    ("Tactile Footpath Dataset of Dhaka", "pedone", re.compile(r"tactile footpath", I)),
    ("SETW (Easy-to-Walk)", "pedone", re.compile(r"\bsetw\b", I)),
    ("Freiburg Pedestrian Scenes", "pedone", re.compile(r"freiburg pedestrian", I)),
    ("PLVP3", "pedone", re.compile(r"plvp3", I)),
    ("Blind Roads and Crosswalks", "pedone", re.compile(r"blind[- ]roads?\b", I)),
    ("Obstacle Dataset (OD)", "pedone", re.compile(r"\bod \(obstacle dataset\)|obstacle-dataset\.git", I)),
    ("Sidewalk Obstacle Detection (SOD)", "pedone", re.compile(r"sidewalk obstacle detection", I)),
    ("VIDVIP", "pedone", re.compile(r"vidvip", I)),
    ("Detectra (Kaggle)", "pedone", re.compile(r"detectra|dectectra", I)),
    ("Object for Blind (Kaggle)", "pedone", re.compile(r"object for blind", I)),
    ("Dist-YOLO Public-Space Obstacle", "pedone", re.compile(r"public-space obstacle", I)),
    ("Foresight (video egocentrici)", "pedone", re.compile(r"foresight", I)),
    ("Near-Collision", "pedone", re.compile(r"near-collision", I)),
    ("NAVABLE", "pedone", re.compile(r"navable", I)),
    ("Oggetti pubblici di Macao (Zenodo)", "pedone", re.compile(r"macao|zenodo\.7542910", I)),
    ("BlindData", "pedone", re.compile(r"blinddata", I)),
    ("FPVI-VI", "pedone", re.compile(r"fpvi", I)),
    ("GuideDog-Dyn", "pedone", re.compile(r"guidedog-dyn", I)),
    ("Outdoor Object Detection Dataset", "pedone", re.compile(r"outdoor object detection dataset", I)),
    ("Mapillary Vistas", "strada, punti di vista misti", re.compile(r"mapillary", I)),
    # dal veicolo
    ("Cityscapes", "veicolo", re.compile(r"cityscapes", I)),
    ("KITTI", "veicolo", re.compile(r"\bkitti\b", I)),
    ("CamVid", "veicolo", re.compile(r"camvid", I)),
    ("India Driving Dataset (IDD)", "veicolo", re.compile(r"\bidd\b|india(n)? driving", I)),
    ("RSUD20K", "veicolo", re.compile(r"rsud20k", I)),
    ("R2D (sintetico, CARLA)", "veicolo", re.compile(r"\br2d\b", I)),
    # ambienti interni e profondità
    ("SUN RGB-D", "interni", re.compile(r"sun rgb-?d", I)),
    ("NYU Depth v2", "interni", re.compile(r"\bnyu", I)),
    ("SceneNN", "interni", re.compile(r"scenenn", I)),
    ("IODR", "interni", re.compile(r"\biodr\b", I)),
    ("Indoor Objects Detection (Kaggle)", "interni", re.compile(r"indoor objects? detection", I)),
    ("IndoNav", "interni", re.compile(r"indonav", I)),
    ("ADE20K", "generico", re.compile(r"ade20k", I)),
    ("DIODE", "interni ed esterni", re.compile(r"\bdiode\b", I)),
    # generici (spesso solo preaddestramento)
    ("COCO", "generico", re.compile(r"\bcoco(?!-?stuff)|ms-coco", I)),
    ("COCO-Stuff", "generico", re.compile(r"coco-?stuff", I)),
    ("PASCAL VOC", "generico", re.compile(r"pascal|\bvoc\b", I)),
    ("Open Images", "generico", re.compile(r"open images|\boid\b|oiv7", I)),
    ("ImageNet", "generico", re.compile(r"imagenet", I)),
    ("Dollar Street", "generico", re.compile(r"dollar street", I)),
    # termici
    ("FLIR (termico)", "veicolo", re.compile(r"\bflir\b", I)),
    # raccolte senza un nome di dataset
    ("Raccolte di Roboflow Universe", "vario", re.compile(r"roboflow", I)),
]
OWN_DATASET = re.compile(r"\bpropri[oa]?\b|\bown\b|immagini proprie|foto proprie|dati propri|"
                         r"raccolt[eio] |scattat|\(nuovo", I)
NO_DATASET = re.compile(r"^(nessun dataset|no dataset)", I)

# ---------------------------------------------------------------- categorie di ostacolo
OBSTACLES = [
    ("Gradini e scale", re.compile(r"\bscal[ae]\b|scale mobili|gradin|scalin|stair|\bsteps?\b", I)),
    ("Cordoli, rampe e dislivelli", re.compile(r"cordol|\bcurbs?\b|kerb|dislivell|cunett|\brampe?\b|"
                                               r"\brampa\b|pendenz", I)),
    ("Buche, tombini e pozzanghere", re.compile(r"\bbuch[ae]|pothole|pozzangher|tombin|\bdrains?\b|manhole", I)),
    ("Pali e dissuasori", re.compile(r"\bpal[io]\b|paletti|\bpoles?\b|dissuasor|bollard|lampion", I)),
    ("Ostacoli sospesi o all'altezza della testa", re.compile(r"sospes|overhang|altezza della testa|"
                                                              r"head[- ]level|\brami\b|branch", I)),
    ("Monopattini", re.compile(r"monopattin|e-scooter|kick scooter", I)),
    ("Biciclette", re.compile(r"bicicl|bicycle|\bbikes?\b", I)),
    ("Persone", re.compile(r"person|pedon|people|human", I)),
    ("Veicoli", re.compile(r"\bauto\b|veicol|\bcars?\b|camion|autobus|\bbus\b|\bmoto\b|motocicl|motorcycle|"
                           r"truck|vehicle|tricicl|risci|rickshaw|\btram\b|treno", I)),
    ("Porte", re.compile(r"\bport[ae]\b|\bdoors?\b", I)),
    ("Mobili e oggetti degli interni", re.compile(r"sedi[ae]\b|tavol|divan|\bmobili\b|chairs?|tables?|letto|"
                                                  r"\bletti\b|sofa|furniture", I)),
    ("Semafori e attraversamenti", re.compile(r"semafor|strisce|crosswalk|traffic light|attraversament|zebra", I)),
    ("Percorsi e pavimentazione tattile", re.compile(r"tattil|tactile", I)),
    ("Animali", re.compile(r"\bcan[ei]\b|gatt[io]\b|animal|\bdogs?\b|mucch|bestiame|cavall", I)),
    ("Coni e barriere", re.compile(r"\bcon[oi]\b|barrier|transenn|cantier", I)),
    ("Area percorribile o tipo di superficie", re.compile(r"marciapied|percorribil|sidewalk|pavimentazion|"
                                                          r"superfic|\bstrada\b|\broad\b|terreno|footpath", I)),
]
COCO_ONLY = re.compile(r"classi coco|80 classi|coco generiche|classi del modello preaddestrato", I)

# ---------------------------------------------------------------- metriche (campo metrics)
# (metrica, gruppo, espressione)
METRICS = [
    ("mAP o AP con soglia IoU 0,5", "accuratezza del rilevamento",
     re.compile(r"\bm?ap\s*@?\s*[\[(]?\s*(0?[.,]50?|50)\b(?!\s*[:\-–]\s*(0?[.,]95|95))", I)),
    ("mAP media sulle soglie 0,5-0,95", "accuratezza del rilevamento",
     re.compile(r"0?[.,]50?\s*[:\-–]\s*0?[.,]95|50\s*[:\-–]\s*95|\[\.5:\.95\]", I)),
    ("mAP o AP senza soglia dichiarata", "accuratezza del rilevamento", None),   # vedi metric_names()
    ("Precisione", "accuratezza del rilevamento", re.compile(r"precision|precisione|\bp\s*=", I)),
    ("Richiamo (recall)", "accuratezza del rilevamento", re.compile(r"recall|richiamo|\br\s*=", I)),
    ("F1", "accuratezza del rilevamento", re.compile(r"\bf1\b|f-score|f1-score", I)),
    ("Accuratezza", "accuratezza del rilevamento", re.compile(r"accuracy|accuratezza", I)),
    ("IoU o mIoU", "accuratezza della segmentazione", re.compile(r"\bm?iou\b", I)),
    ("Dice", "accuratezza della segmentazione", re.compile(r"\bdice\b", I)),
    ("Accuratezza dei pixel", "accuratezza della segmentazione",
     re.compile(r"pixel acc|pix\. acc|accuratezza dei pixel", I)),
    ("Errore di profondità (AbsRel, RMSE, δ)", "profondità e distanza",
     re.compile(r"absrel|abs rel|sq rel|δ1|\brmse\b|\brms\b|mare\b|epe\b|d1-error", I)),
    ("Errore nella stima della distanza", "profondità e distanza",
     re.compile(r"errore (medio |assoluto medio |relativo medio )?(di|della|sulla|nella) "
                r"(distanz|stima|posizion|profondit)|errore distanza|errore di distanza|"
                r"\bmae\b|scostamento|distanza quasi|profondità ±|±\s*\d+[,.]?\d*\s*(cm|m)\b", I)),
    ("Risultati riportati per distanza dell'ostacolo", "protocolli oltre la mAP",
     re.compile(r"per distanza|per fascia|\ba \d+(?:[,.]\d+)?\s*m\b.*\ba \d+(?:[,.]\d+)?\s*m\b|"
                r"\(\d{3} ?cm\)|oltre \d+(?:[,.]\d+)?\s*m\b", I)),
    ("Robustezza a condizioni difficili (notte, pioggia, poca luce, sfocatura)", "protocolli oltre la mAP",
     re.compile(r"\bnotte\b|notturn|poca luce|luce fioca|pioggia|\bneve\b|nebbia|mosse|sfocatura|occlusione|"
                r"rumore|low light|\bnight\b|\brain\b", I)),
    ("Falsi allarmi o falsi positivi", "protocolli oltre la mAP",
     re.compile(r"falsi allarmi|falsi positivi|false alarm|false positive|\bfpr\b", I)),
    ("Calibrazione della confidenza", "protocolli oltre la mAP",
     re.compile(r"calibrazione della confidenza|expected calibration|\bece\b|brier", I)),
    ("Tempo alla collisione o tempestività degli avvisi", "protocolli oltre la mAP",
     re.compile(r"tempo alla collisione|\bttc\b|time to collision|tempestiv|tempo di avviso|warning time", I)),
    ("Metriche di navigazione o d'uso (successo, collisioni, SUS, NASA-TLX, tempi)", "protocolli oltre la mAP",
     re.compile(r"\bsus\b|nasa-tlx|successo|collision|evitament|tempo di navigazione|completat|"
                r"decisioni di (navigazione|mobilità)|soddisfazione|fiducia", I)),
    ("Metriche di tracciamento (MOTA, IDF1)", "protocolli oltre la mAP", re.compile(r"mota|idf1|hota", I)),
    ("Metriche linguistiche (BLEU, CIDEr, WER, MOS)", "altro",
     re.compile(r"bleu|cider|\bwer\b|meteor|rouge|\bmos\b", I)),
    ("Dimensione del modello (parametri, MB, GFLOPs)", "efficienza",
     re.compile(r"parametri|\bmb\b|gflops|\bm parametri|params", I)),
]
MAP_ANY = re.compile(r"\bm?ap\b|\bmap\s*[@=(]|\bmap\d|\bap\d|\bmap\s*mask|mapmask", I)


def metric_names(text: str) -> list[str]:
    found = [name for name, _, rx in METRICS if rx is not None and rx.search(text)]
    if MAP_ANY.search(text) and not {"mAP o AP con soglia IoU 0,5", "mAP media sulle soglie 0,5-0,95"} & set(found):
        found.append("mAP o AP senza soglia dichiarata")
    return [name for name, _, _ in METRICS if name in found]   # ordine fisso


# ---------------------------------------------------------------- potenza (campo power_or_battery)
POWER = re.compile(r"\d(?:[,.]\d+)?\s*w\b|consumo (medio |circa )|batteria consumata|% di batteria|% all'ora|"
                   r"mah per image|riduzione dell'energia|j per inferenza", I)
AUTONOMY = re.compile(r"\d\s*(h|ore)\b|autonomia (circa|\d)|h of use|ore di uso|ore di funzionamento", I)
CORREZIONI_POTENZA = {
    "R00441": ("nessun dato misurato", "5-10 W indicati per la scheda, non misurati"),
    "R00428": ("nessun dato misurato", "20 W è la potenza del power bank; autonomia not stated"),
}
POWER_TYPES = ["potenza o consumo misurati", "solo durata della batteria", "nessun dato misurato"]


def power_type(rid: str, text: str) -> str:
    if rid in CORREZIONI_POTENZA:
        return CORREZIONI_POTENZA[rid][0]
    if text.strip().lower().startswith("not stated"):
        return "nessun dato misurato"
    if POWER.search(text):
        return "potenza o consumo misurati"
    if AUTONOMY.search(text):
        return "solo durata della batteria"
    return "nessun dato misurato"


# ---------------------------------------------------------------- prove con utenti (campo user_tests)
VI = re.compile(r"disabilit[àa] visiva|\bciech|\bciec[oa]\b|non vedent|ipoveden|visually impaired|\bblind\b", I)
SIGHTED = re.compile(r"vedenti|bendat|volontari|ricercatori|sperimentator|non ipoveden", I)
# Correzioni verificate a mano: tipologia assegnata quando le espressioni sbagliano.
CORREZIONI_UTENTI = {
    "R00103": ("solo partecipanti vedenti o bendati",
               "le prove sul percorso sono svolte da 5 ricercatori; le persone non vedenti rispondono solo a un questionario"),
    "R00734": ("altro (questionari, valutazione della voce, raccolta di dati)",
               "6 volontari vedenti indossano il dispositivo solo per registrare i dati"),
}
USER_TYPES = [
    "con persone con disabilità visiva",
    "solo partecipanti vedenti o bendati",
    "partecipanti non descritti",
    "altro (questionari, valutazione della voce, raccolta di dati)",
    "nessuna",
]


def user_test_type(rid: str, text: str) -> str:
    if rid in CORREZIONI_UTENTI:
        return CORREZIONI_UTENTI[rid][0]
    t = text.strip()
    if t.lower().startswith("none"):
        return "nessuna"
    if re.search(r"questionario con \d+ partecipanti su|\bmos\b", t, I):
        return "altro (questionari, valutazione della voce, raccolta di dati)"
    if re.search(r"non ipoveden|non è detto se", t, I):
        return "solo partecipanti vedenti o bendati" if re.search(r"non ipoveden", t, I) else "partecipanti non descritti"
    if VI.search(t):
        return "con persone con disabilità visiva"
    if SIGHTED.search(t):
        return "solo partecipanti vedenti o bendati"
    return "partecipanti non descritti"


# ---------------------------------------------------------------- lettura e scrittura
def read_csv(path: Path) -> list[dict[str, str]]:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    first = text.splitlines()[0]
    sep = max((",", ";", "\t"), key=first.count)
    return [{k: (v or "") for k, v in row.items()} for row in csv.DictReader(io.StringIO(text), delimiter=sep)]


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow(header)
    w.writerows(rows)
    path.write_bytes(b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8"))


def norm_tasks(task: str) -> list[str]:
    out = set()
    for tok in re.split(r"[;,]", task):
        tok = tok.strip().lower()
        for t in TASKS:
            if tok.startswith(t[:4]):
                out.add(t)
    return [t for t in TASKS if t in out]


def year_of(authors_year: str) -> str:
    m = re.search(r"\((\d{4})\)", authors_year)
    return m.group(1) if m else ""


def is_yes(v: str) -> bool:
    return v.strip().lower() in ("sì", "si", "yes", "y", "s")


def ids(values) -> str:
    return ", ".join(sorted(values))


# ---------------------------------------------------------------- principale
MIN_EDGE = 3   # soglia della matrice decisionale: studi con velocità misurata su un dispositivo edge
NOT_CANDIDATES = {"YOLO (versione non indicata)", "Modelli linguistici o linguistico-visivi (descrizioni, dialogo)"}


def build(sheet: Path, project: Path, licences: Path, records: Path | None, out: Path,
          candidates: Path | None = None) -> dict[str, str]:
    rows = read_csv(sheet)
    out.mkdir(parents=True, exist_ok=True)
    lic = {r["dataset"]: r for r in read_csv(licences)} if licences.exists() else {}

    studies = []
    for r in rows:
        rid = r["id"]
        declared, cats, accel, model = device_categories(r["device"])
        speed = not r["speed"].strip().lower().startswith("not stated")
        edge_cats = [c for c in cats if c in {n for n, _ in EDGE}]
        fix = CORREZIONI_EDGE.get(rid)
        if fix and fix[0] == "dichiarato":
            declared, cats, accel = fix[1], ([] if not fix[1] else cats), (accel if fix[1] else False)
        if fix and fix[0] == "velocita":
            speed = fix[1]
        on_edge = declared and speed and bool(edge_cats)
        if fix and fix[0] == "edge":
            on_edge = fix[1] and declared and speed
            if not fix[1]:
                cats = [c for c in cats if c not in {n for n, _ in EDGE}]
        ds_text = f"{r['dataset_name_version']} {r['dataset_licence_link']}"
        named = [name for name, _, rx in DATASETS if rx.search(ds_text)]
        studies.append({
            "row": r, "id": rid, "year": year_of(r["authors_year"]), "type": r["type"].strip(),
            "tasks": norm_tasks(r["task"]),
            "families": families(r["network"]),
            "measured": measured_families(r["network"], r["speed"], rid),
            "no_network": bool(NO_NETWORK.search(r["network"])),
            "declared": declared, "cats": cats, "accel": accel, "model": declared and model,
            "speed": speed, "on_edge": on_edge,
            "datasets": named,
            "own": bool(OWN_DATASET.search(r["dataset_name_version"])),
            "no_dataset": bool(NO_DATASET.search(r["dataset_name_version"].strip())),
            "obstacles": [name for name, rx in OBSTACLES if rx.search(r["obstacle_types"])],
            "coco_only": bool(COCO_ONLY.search(r["obstacle_types"])),
            "metrics": metric_names(r["metrics"]),
            "users": user_test_type(rid, r["user_tests"]),
            "power": power_type(rid, r["power_or_battery"]),
            "viewpoint": r["viewpoint"].strip(),
            "q": {k: is_yes(r[k]) for k in ("q_hardware_declared", "q_baseline", "q_public_dataset",
                                             "q_code_available")},
        })
    n = len(studies)

    # studi.csv
    write_csv(out / "studi.csv",
              ["id", "autori_anno", "anno", "tipo", "compiti", "famiglie_reti", "dispositivo_dichiarato",
               "modello_indicato", "categorie_dispositivo", "acceleratore", "velocita_misurata", "velocita_su_edge", "punto_di_vista",
               "dataset_nominati", "dataset_proprio", "categorie_ostacolo", "metriche", "prove_utenti",
               "potenza", "q_hardware_declared", "q_baseline", "q_public_dataset", "q_code_available"],
              [[s["id"], s["row"]["authors_year"], s["year"], s["type"], "; ".join(s["tasks"]),
                "; ".join(s["families"]) or ("nessuna rete neurale" if s["no_network"] else "altra architettura"),
                "sì" if s["declared"] else "no", "sì" if s["model"] else "no", "; ".join(s["cats"]),
                "sì" if s["accel"] else "no",
                "sì" if s["speed"] else "no", "sì" if s["on_edge"] else "no", s["viewpoint"],
                "; ".join(s["datasets"]), "sì" if s["own"] else "no", "; ".join(s["obstacles"]),
                "; ".join(s["metrics"]), s["users"], s["power"],
                *("sì" if s["q"][k] else "no" for k in ("q_hardware_declared", "q_baseline", "q_public_dataset",
                                                       "q_code_available"))] for s in studies])

    # RQ1: famiglie di reti
    by_fam, by_fam_edge = defaultdict(set), defaultdict(set)
    for s in studies:
        for f in s["families"]:
            by_fam[f].add(s["id"])
        if s["on_edge"]:
            for f in s["measured"]:
                by_fam_edge[f].add(s["id"])
    order = {t: i for i, t in enumerate(TASKS + ["altro"])}
    write_csv(out / "rq1_reti.csv", ["compito", "famiglia", "studi", "studi_con_velocita_su_edge_di_questa_rete",
                                     "record_id", "record_id_edge"],
              sorted(([family_task(f), f, len(v), len(by_fam_edge[f]), ids(v), ids(by_fam_edge[f])]
                      for f, v in by_fam.items()), key=lambda x: (order[x[0]], -x[3], -x[2], x[1])))

    # matrice decisionale: famiglie con almeno MIN_EDGE studi con velocità su un dispositivo edge
    cand = {r["famiglia"]: r for r in read_csv(candidates)} if candidates and candidates.exists() else {}
    by_id = {s["id"]: s for s in studies}
    matrix = []
    for f, v in by_fam.items():
        if f in NOT_CANDIDATES or len(by_fam_edge[f]) < MIN_EDGE:
            continue
        edge_ids = by_fam_edge[f]
        devs = Counter(c for i in sorted(edge_ids) for c in by_id[i]["cats"] if c in {e for e, _ in EDGE})
        c = cand.get(f, {})
        matrix.append([family_task(f), f, len(v), sum(by_id[i]["viewpoint"] == "pedone" for i in v),
                       len(edge_ids), "; ".join(f"{d} {n}" for d, n in sorted(devs.items(), key=lambda kv: (-kv[1], kv[0]))),
                       sum(by_id[i]["accel"] for i in edge_ids),
                       c.get("variante_leggera", ""), c.get("parametri_milioni", "") or "da verificare",
                       c.get("fonte_parametri", ""), c.get("licenza_codice_e_pesi", "da verificare"),
                       c.get("fonte_licenza", ""), c.get("anno_di_rilascio", ""), ids(edge_ids)])
    matrix.sort(key=lambda x: (order[x[0]], -x[4], x[1]))
    write_csv(out / "matrice_decisionale.csv",
              ["compito", "famiglia", "studi", "studi_con_punto_di_vista_del_pedone", "studi_con_velocita_su_edge",
               "dispositivi_edge", "studi_edge_con_acceleratore", "variante_leggera", "parametri_milioni",
               "fonte_parametri", "licenza", "fonte_licenza", "anno_di_rilascio", "record_id_edge"], matrix)

    # RQ1: dispositivi (solo studi con velocità misurata su un dispositivo dichiarato)
    measured = [s for s in studies if s["declared"] and s["speed"]]
    by_dev = defaultdict(set)
    for s in measured:
        for c in s["cats"] or ["non classificato"]:
            by_dev[c].add(s["id"])
    edge_names = {e for e, _ in EDGE}
    write_csv(out / "rq1_dispositivi.csv", ["categoria", "edge", "studi_con_velocita_misurata", "record_id"],
              sorted(([c, "sì" if c in edge_names else "no", len(v), ids(v)] for c, v in by_dev.items()),
                     key=lambda x: (x[1] != "sì", -x[2], x[0])))

    edge_rows = [s for s in studies if s["on_edge"]]
    write_csv(out / "rq1_misure_edge.csv",
              ["id", "autori_anno", "compiti", "categorie_dispositivo", "modello_indicato", "acceleratore",
               "network", "device",
               "speed", "speed_conditions", "power_or_battery"],
              [[s["id"], s["row"]["authors_year"], "; ".join(s["tasks"]),
                "; ".join(c for c in s["cats"] if c in edge_names), "sì" if s["model"] else "no",
                "sì" if s["accel"] else "no",
                s["row"]["network"], s["row"]["device"], s["row"]["speed"], s["row"]["speed_conditions"],
                s["row"]["power_or_battery"]] for s in edge_rows])

    # RQ2: dataset
    by_ds, vp_of = defaultdict(set), {name: vp for name, vp, _ in DATASETS}
    for s in studies:
        for d in s["datasets"]:
            by_ds[d].add(s["id"])
    vp_order = ["pedone", "strada, punti di vista misti", "veicolo", "interni", "interni ed esterni", "generico", "vario"]
    write_csv(out / "rq2_dataset.csv",
              ["dataset", "punto_di_vista", "studi", "licenza", "fonte_licenza", "stato_verifica", "record_id"],
              sorted(([d, vp_of[d], len(v), lic.get(d, {}).get("licenza", "da verificare"),
                       lic.get(d, {}).get("fonte_licenza", ""), lic.get(d, {}).get("stato", "da verificare"),
                       ids(v)] for d, v in by_ds.items()),
                     key=lambda x: (vp_order.index(x[1]) if x[1] in vp_order else 99, -x[2], x[0])))
    missing = sorted(d for d in by_ds if d not in lic)

    by_obs = defaultdict(set)
    for s in studies:
        for o in s["obstacles"]:
            by_obs[o].add(s["id"])
    write_csv(out / "rq2_categorie.csv", ["categoria", "studi", "record_id"],
              [[o, len(by_obs[o]), ids(by_obs[o])] for o, _ in OBSTACLES])

    # RQ3: metriche e prove con utenti
    by_met = defaultdict(set)
    for s in studies:
        for m in s["metrics"]:
            by_met[m].add(s["id"])
    write_csv(out / "rq3_metriche.csv", ["metrica", "gruppo", "studi", "record_id"],
              [[m, g, len(by_met[m]), ids(by_met[m])] for m, g, _ in METRICS])
    by_user = defaultdict(set)
    for s in studies:
        by_user[s["users"]].add(s["id"])
    write_csv(out / "rq3_prove_utenti.csv", ["tipologia", "studi", "record_id"],
              [[u, len(by_user[u]), ids(by_user[u])] for u in USER_TYPES])

    # qualità
    q_names = {"q_hardware_declared": "Hardware delle misure dichiarato",
               "q_baseline": "Confronto con una baseline",
               "q_public_dataset": "Dataset pubblico",
               "q_code_available": "Codice disponibile"}
    write_csv(out / "qualita.csv", ["voce", "colonna", "sì", "no"],
              [[label, k, sum(s["q"][k] for s in studies), sum(not s["q"][k] for s in studies)]
               for k, label in q_names.items()])
    score = Counter(sum(s["q"].values()) for s in studies)

    # testi integrali esclusi
    decisions = json.loads((project / "decisions.json").read_text(encoding="utf-8"))
    ft = defaultdict(dict)
    for d in decisions:
        if d["stage"] == "ft":
            ft[d["record_id"]][d["reviewer"]] = d
    meta = {r["record_id"]: r for r in read_csv(records)} if records and records.exists() else {}
    excluded = []
    for rid in sorted(ft):
        c = ft[rid].get("consensus")
        if c and c["state"] == "excluded":
            who = "+".join(sorted(k for k in ft[rid] if k != "consensus"))
            m = meta.get(rid, {})
            excluded.append([rid, c["reason"], who, c.get("note", ""), m.get("authors", "").split(";")[0].strip(),
                             m.get("year", ""), m.get("title", ""), m.get("doi", "")])
    write_csv(out / "esclusi_ft.csv",
              ["record_id", "motivo", "lettura", "nota", "primo_autore", "anno", "titolo", "doi"], excluded)

    # riepilogo
    summary = {
        "studi_inclusi": n,
        "studi_preprint": sum(s["type"] == "preprint" for s in studies),
        "studi_revisione_paritaria": sum(s["type"] == "peer-reviewed" for s in studies),
        **{f"anno_{y}": c for y, c in sorted(Counter(s["year"] for s in studies).items())},
        **{f"compito_{t}": sum(t in s["tasks"] for s in studies) for t in TASKS},
        "studi_con_piu_compiti": sum(len(s["tasks"]) > 1 for s in studies),
        **{f"punto_di_vista_{v}": c for v, c in sorted(Counter(s["viewpoint"] for s in studies).items(),
                                                        key=lambda kv: (-kv[1], kv[0]))},
        "studi_senza_rete_neurale": sum(s["no_network"] for s in studies),
        "studi_con_dispositivo_dichiarato": sum(s["declared"] for s in studies),
        "studi_con_velocita_misurata_su_dispositivo_dichiarato": len(measured),
        "studi_con_velocita_su_edge": len(edge_rows),
        "studi_con_velocita_su_edge_modello_indicato": sum(s["model"] for s in edge_rows),
        "studi_con_velocita_misurata_modello_indicato": sum(s["model"] for s in measured),
        "studi_con_velocita_su_edge_con_acceleratore": sum(s["accel"] for s in edge_rows),
        "studi_con_velocita_solo_su_pc_o_server": len(measured) - len(edge_rows),
        **{f"potenza_{p}": sum(s["power"] == p for s in studies) for p in POWER_TYPES},
        **{f"potenza_{p}_tra_gli_studi_edge": sum(s["power"] == p for s in edge_rows) for p in POWER_TYPES},
        "studi_con_dataset_proprio": sum(s["own"] for s in studies),
        "studi_senza_dataset_di_immagini": sum(s["no_dataset"] for s in studies),
        "studi_con_dataset_dal_punto_di_vista_del_pedone": sum(
            any(vp_of[d] == "pedone" for d in s["datasets"]) for s in studies),
        "dataset_nominati": len(by_ds),
        "dataset_nominati_dal_punto_di_vista_del_pedone": sum(vp_of[d] == "pedone" for d in by_ds),
        "studi_con_sole_classi_coco": sum(s["coco_only"] for s in studies),
        **{f"prove_utenti_{u}": len(by_user[u]) for u in USER_TYPES},
        **{f"qualita_{k}_si": sum(s["q"][k] for s in studies) for k in q_names},
        **{f"qualita_voci_si_{k}": score.get(k, 0) for k in range(5)},
        "testi_integrali_esclusi": len(excluded),
        **{f"esclusi_{m}": c for m, c in sorted(Counter(e[1] for e in excluded).items(), key=lambda kv: (-kv[1], kv[0]))},
    }
    write_csv(out / "riepilogo.csv", ["voce", "valore"], [[k, v] for k, v in summary.items()])
    if missing:
        print("dataset senza riga in", licences, ":", ", ".join(missing))
    return {k: str(v) for k, v in summary.items()}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Prime tabelle di sintesi della milestone M3")
    p.add_argument("--sheet", default="results/extraction_sheet.csv")
    p.add_argument("--project", default="review")
    p.add_argument("--licences", default="docs/m3/licenze_dataset.csv")
    p.add_argument("--records", default="exports/inclusi_ft.csv",
                   help="foglio con titolo, autori e DOI (facoltativo: serve solo per esclusi_ft.csv)")
    p.add_argument("--candidates", default="docs/m3/reti_candidate.csv")
    p.add_argument("--out", default="docs/m3/sintesi")
    a = p.parse_args(argv)
    sheet = Path(a.sheet)
    if not sheet.exists():
        sys.exit(f"manca il foglio di estrazione {sheet}")
    summary = build(sheet, Path(a.project), Path(a.licences), Path(a.records), Path(a.out), Path(a.candidates))
    print(f"studi inclusi: {summary['studi_inclusi']}; con velocità misurata su un dispositivo edge: "
          f"{summary['studi_con_velocita_su_edge']}; testi integrali esclusi: {summary['testi_integrali_esclusi']}")
    print(f"file scritti in {a.out}")


if __name__ == "__main__":
    main()

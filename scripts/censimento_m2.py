"""Censimento provvisorio (milestone M2) dagli abstract degli studi inclusi su titolo e abstract.

Legge il foglio prodotto da
    sapd-review export screening exports/inclusi_ft.csv --reviewer R1 --stage ft
e cerca nel titolo e nell'abstract di ogni record i nomi di reti, dispositivi, dataset e metriche
con espressioni regolari fisse (elencate qui sotto). Scrive cinque file CSV (separatore ';',
UTF-8 con BOM, come i fogli dello strumento):

    reti.csv        rete, compito, record che la citano, record con dispositivo e velocità
    hardware.csv    dispositivo, record che lo citano
    dataset.csv     dataset, record che lo citano (le licenze si aggiungono a mano)
    metriche.csv    metrica, domanda di ricerca, record che la citano
    per_record.csv  per ogni record, che cosa è stato trovato

È un censimento PROVVISORIO: un nome trovato nell'abstract non dice come è stato usato.
I valori definitivi vengono dal foglio di estrazione, compilato sul testo integrale.

Uso:  python scripts/censimento_m2.py exports/inclusi_ft.csv docs/m2
Solo libreria standard di Python.
"""
from __future__ import annotations

import csv
import io
import re
import sys
from collections import defaultdict
from pathlib import Path

I = re.IGNORECASE

# (nome, compito, espressione). Compiti: rilevamento, segmentazione, profondità,
# vocabolario aperto, modello linguistico-visivo, backbone.
NETWORKS = [
    ("YOLO-World", "vocabolario aperto", re.compile(r"\byolo[- ]?world", I)),
    ("YOLO-NAS", "rilevamento", re.compile(r"\byolo[- ]?nas", I)),
    ("PP-YOLO", "rilevamento", re.compile(r"\bpp-?yolo", I)),
    ("YOLOX", "rilevamento", re.compile(r"\byolox\b", I)),
    ("SSD", "rilevamento", re.compile(r"\bssd(lite)?\b|single[- ]shot (multi ?box )?detector", I)),
    ("Faster R-CNN", "rilevamento", re.compile(r"faster\s*r-?cnn", I)),
    ("Mask R-CNN", "segmentazione", re.compile(r"mask\s*r-?cnn", I)),
    ("R-FCN", "rilevamento", re.compile(r"\br-?fcn\b", I)),
    ("RetinaNet", "rilevamento", re.compile(r"retinanet", I)),
    ("EfficientDet", "rilevamento", re.compile(r"efficientdet", I)),
    ("RT-DETR", "rilevamento", re.compile(r"\brt-?detr", I)),
    ("Deformable DETR", "rilevamento", re.compile(r"deformable\s*detr", I)),
    ("DETR", "rilevamento", re.compile(r"(?<![-\w])detr\b(?!-)", I)),
    ("CenterNet", "rilevamento", re.compile(r"centernet", I)),
    ("FOMO", "rilevamento", re.compile(r"\bfomo\b", I)),
    ("U-Net", "segmentazione", re.compile(r"\bu-?net\b", I)),
    ("DeepLab", "segmentazione", re.compile(r"deeplab", I)),
    ("PSPNet", "segmentazione", re.compile(r"pspnet", I)),
    ("BiSeNet", "segmentazione", re.compile(r"bisenet", I)),
    ("SegFormer", "segmentazione", re.compile(r"segformer", I)),
    ("HRNet", "segmentazione", re.compile(r"hrnet", I)),
    ("ERFNet", "segmentazione", re.compile(r"erfnet", I)),
    ("Fast-SCNN", "segmentazione", re.compile(r"fast-?scnn", I)),
    ("SegNet", "segmentazione", re.compile(r"\bsegnet\b", I)),
    ("YOLACT", "segmentazione", re.compile(r"\byolact", I)),
    ("PointNet", "segmentazione", re.compile(r"pointnet|pointpillars", I)),
    ("SAM (Segment Anything)", "segmentazione", re.compile(r"segment anything|\bSAM2?\b|efficientvit-sam")),
    ("MiDaS", "profondità", re.compile(r"\bmidas\b", I)),
    ("Monodepth", "profondità", re.compile(r"monodepth", I)),
    ("DPT", "profondità", re.compile(r"\bdpt\b", I)),
    ("Depth Anything", "profondità", re.compile(r"depth[- ]anything", I)),
    ("ZoeDepth", "profondità", re.compile(r"zoedepth", I)),
    ("Stereo SGBM", "profondità", re.compile(r"\bsgbm\b|semi-global (block )?matching", I)),
    ("OWL-ViT", "vocabolario aperto", re.compile(r"owl-?vit", I)),
    ("Grounding DINO", "vocabolario aperto", re.compile(r"grounding[- ]?dino", I)),
    ("CLIP", "vocabolario aperto", re.compile(r"\bclip\b", I)),
    ("Florence-2", "modello linguistico-visivo", re.compile(r"florence", I)),
    ("GPT-4 / GPT-4o", "modello linguistico-visivo", re.compile(r"\bgpt-?4|chatgpt", I)),
    ("Gemini", "modello linguistico-visivo", re.compile(r"\bgemini\b", I)),
    ("LLaVA", "modello linguistico-visivo", re.compile(r"llava", I)),
    ("BLIP", "modello linguistico-visivo", re.compile(r"\bblip", I)),
    ("Moondream", "modello linguistico-visivo", re.compile(r"moondream", I)),
    ("PaliGemma", "modello linguistico-visivo", re.compile(r"paligemma", I)),
    ("MobileNet", "backbone", re.compile(r"mobilenet", I)),
    ("EfficientNet", "backbone", re.compile(r"efficientnet", I)),
    ("ResNet / ResNeXt", "backbone", re.compile(r"resne(x)?t", I)),
    ("VGG", "backbone", re.compile(r"\bvgg", I)),
    ("Swin Transformer", "backbone", re.compile(r"\bswin\b", I)),
]
# YOLO con il numero di versione (YOLOv8, YOLO11, YOLO26…); "YOLO" senza versione solo se manca.
YOLO_VERSION = re.compile(r"\byolo\s*-?\s*v?(\d{1,2})(?!\d)", I)
YOLO_ANY = re.compile(r"\byolo(?![-\s]?(world|nas|x\b))", I)

HARDWARE = [
    ("Raspberry Pi", re.compile(r"raspberry\s*pi", I)),
    ("NVIDIA Jetson", re.compile(r"\bjetson", I)),
    ("Google Coral / Edge TPU", re.compile(r"\bcoral\b|edge\s*tpu", I)),
    ("Hailo", re.compile(r"\bhailo", I)),
    ("Intel Movidius / NCS", re.compile(r"movidius|neural compute stick", I)),
    ("OAK-D", re.compile(r"\boak-?d", I)),
    ("Intel RealSense", re.compile(r"realsense", I)),
    ("ESP32", re.compile(r"\besp-?32", I)),
    ("FPGA", re.compile(r"\bfpga|\bzcu\s*\d", I)),
    ("Smartphone (Android / iPhone)", re.compile(r"smart\s*phone|\bandroid\b|\biphone|mobile phone|cell ?phone", I)),
    ("Arduino", re.compile(r"arduino", I)),
    ("GPU da desktop o portatile", re.compile(r"\brtx\b|\bgtx\b|geforce", I)),
]
SPEED = re.compile(r"\d+(?:[.,]\d+)?\s*(?:fps\b|frames? per second|ms\b|milli-?seconds?)", I)

DATASETS = [
    ("COCO", re.compile(r"\bms[- ]?coco\b|\bcoco\b(?!-?stuff)|common objects in context", I)),
    ("COCO-Stuff", re.compile(r"coco-?stuff", I)),
    ("PASCAL VOC", re.compile(r"pascal|\bvoc\b", I)),
    ("ImageNet", re.compile(r"imagenet", I)),
    ("Open Images", re.compile(r"open\s*images", I)),
    ("LVIS", re.compile(r"\blvis\b", I)),
    ("Cityscapes", re.compile(r"cityscapes", I)),
    ("KITTI", re.compile(r"\bkitti\b", I)),
    ("CamVid", re.compile(r"camvid", I)),
    ("ADE20K", re.compile(r"ade-?20k", I)),
    ("Mapillary", re.compile(r"mapillary", I)),
    ("BDD100K", re.compile(r"bdd-?100k", I)),
    ("nuScenes", re.compile(r"nuscenes", I)),
    ("GTA5 / SYNTHIA (sintetici)", re.compile(r"\bgta\s*-?5?\b|synthia", I)),
    ("NYU Depth v2", re.compile(r"\bnyu", I)),
    ("SUN RGB-D", re.compile(r"sun\s*rgb-?d", I)),
    ("DIODE", re.compile(r"\bdiode\b", I)),
    ("FLIR (termico)", re.compile(r"\bflir\b", I)),
    ("TrueSight", re.compile(r"truesight", I)),
    ("TBRSD / TI-Cityscapes (termici)", re.compile(r"tbrsd|ti-cityscapes", I)),
    ("WOTR (Walking On The Road)", re.compile(r"\bwotr\b|walking on the road", I)),
    ("SideGuide", re.compile(r"sideguide", I)),
    ("PEDESTRIAN (egocentrico)", re.compile(r"\bPEDESTRIAN\b(?=[:\s]+(an|dataset))|pedestrian dataset, comprising egocentric")),
    ("NavAble", re.compile(r"navable", I)),
    ("IODR (oggetti al chiuso)", re.compile(r"\biodr\b|indoor object(s)? detection (and recognition )?(\(iodr\) )?dataset", I)),
    ("VIDVIP", re.compile(r"vidvip", I)),
    ("SETW (Easy-to-Walk)", re.compile(r"\bsetw\b|easy-to-walk", I)),
    ("TPO-Dataset", re.compile(r"tpo-?dataset", I)),
    ("MSSP", re.compile(r"\bmssp\b", I)),
    ("PMMA", re.compile(r"\bpmma\b", I)),
    ("MicroVision", re.compile(r"microvision", I)),
    ("SafeWalkBD", re.compile(r"safewalkbd", I)),
    ("ROD (Real-time Obstacle Detection)", re.compile(r"\(ROD\)|\bROD dataset")),
    ("IndoNav", re.compile(r"indonav", I)),
    ("SurDis", re.compile(r"surdis", I)),
    ("Roboflow (raccolte pubbliche)", re.compile(r"roboflow", I)),
    ("Kaggle (raccolte pubbliche)", re.compile(r"kaggle", I)),
]
# Licenze controllate sulle pagine ufficiali il 15/12/2026; gli altri dataset sono "da verificare".
LICENSES = {
    "COCO": ("annotazioni CC BY 4.0; immagini soggette ai termini d'uso di Flickr",
             "https://cocodataset.org/#termsofuse"),
    "Cityscapes": ("licenza propria: solo uso non commerciale, registrazione obbligatoria",
                   "https://www.cityscapes-dataset.com/license/"),
    "KITTI": ("CC BY-NC-SA 3.0", "https://www.cvlibs.net/datasets/kitti/"),
    "PASCAL VOC": ("immagini soggette ai termini d'uso di Flickr", "http://host.robots.ox.ac.uk/pascal/VOC/"),
    "Open Images": ("annotazioni CC BY 4.0; immagini indicate come CC BY 2.0",
                    "https://github.com/openimages/dataset"),
}

NEW_DATASET = re.compile(
    r"(custom|self-(?:constructed|built|collected)|our own|own|new|novel|proposed|curated|annotated)"
    r"(?:\s+[\w-]+){0,4}\s+dataset", I)

# (metrica, domanda di ricerca a cui serve, espressione)
METRICS = [
    ("mAP", "RQ1/RQ3", re.compile(r"\bmAP|\bMaP\b|mean average precision", 0)),
    ("AP (average precision)", "RQ1/RQ3", re.compile(r"(?<!mean )\baverage precision\b|\bAP\b(?!I)", 0)),
    ("mIoU", "RQ1/RQ3", re.compile(r"\bmiou\b|mean intersection[- ]over[- ]union", I)),
    ("IoU", "RQ1/RQ3", re.compile(r"(?<!m)\biou\b|(?<!mean )intersection[- ]over[- ]union", I)),
    ("Precisione", "RQ3", re.compile(r"\bprecision\b", I)),
    ("Richiamo (recall)", "RQ3", re.compile(r"\brecall\b", I)),
    ("F1", "RQ3", re.compile(r"\bf1\b|f-?score|f-measure|maxf", I)),
    ("Accuratezza", "RQ3", re.compile(r"\baccura(cy|cies)\b", I)),
    ("FPS / frame rate", "RQ1", re.compile(r"\bfps\b|frames? per second|frame rate", I)),
    ("Latenza / tempo di inferenza", "RQ1", re.compile(r"latenc|inference time|processing time|response time|execution time", I)),
    ("Errore di profondità o distanza (MAE, RMSE, AbsRel)", "RQ3",
     re.compile(r"\bmae\b|mean absolute error|rmse|root mean squared? error|absrel|absolute relative error", I)),
    ("Panoptic Quality", "RQ3", re.compile(r"panoptic quality", I)),
    ("Potenza / energia / batteria", "RQ1", re.compile(r"power consumption|energy consumption|\bwatts?\b|\d\s?W\b|battery", 0)),
    ("Calibrazione della confidenza", "RQ3", re.compile(r"confidence calibration|expected calibration error|\bECE\b", 0)),
    ("Tempo alla collisione / di allerta", "RQ3", re.compile(r"time[- ]to[- ](collision|warning)", I)),
    ("Prove con utenti", "RQ3", re.compile(r"\bparticipants?\b|user (study|studies|test|trials?)|\bvolunteers?\b|blindfolded|field test", I)),
    ("Questionari di usabilità (SUS, NASA-TLX)", "RQ3", re.compile(r"system usability scale|\bSUS\b|nasa-?tlx", 0)),
]


def read_sheet(path: Path) -> list[dict[str, str]]:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    first = text.splitlines()[0]
    sep = max((",", ";", "\t"), key=first.count)
    return list(csv.DictReader(io.StringIO(text), delimiter=sep))


def find(rows: list[dict[str, str]]):
    per_record = []
    for r in rows:
        text = f"{r['title']}. {r['abstract']}"
        nets = {}
        for name, task, rx in NETWORKS:
            if rx.search(text):
                nets[name] = task
        versions = sorted({int(v) for v in YOLO_VERSION.findall(text)})
        for v in versions:  # nomi ufficiali: YOLOv3 … YOLOv10, poi YOLO11, YOLO12, YOLO26
            nets[f"YOLOv{v}" if v <= 10 else f"YOLO{v}"] = "rilevamento"
        if not versions and YOLO_ANY.search(text):
            nets["YOLO (versione non indicata)"] = "rilevamento"
        hw = [name for name, rx in HARDWARE if rx.search(text)]
        ds = [name for name, rx in DATASETS if rx.search(text)]
        mt = [name for name, _, rx in METRICS if rx.search(text)]
        per_record.append({
            "record_id": r["record_id"], "year": r["year"], "title": r["title"],
            "nets": nets, "hardware": hw, "datasets": ds, "metrics": mt,
            "speed_number": bool(SPEED.search(text)),
            "new_dataset": bool(NEW_DATASET.search(text)),
        })
    return per_record


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow(header)
    w.writerows(rows)
    path.write_bytes(b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8"))


def main(sheet: str, out_dir: str) -> None:
    rows = read_sheet(Path(sheet))
    recs = find(rows)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    edge = {"Raspberry Pi", "NVIDIA Jetson", "Google Coral / Edge TPU", "Hailo", "Intel Movidius / NCS",
            "OAK-D", "ESP32", "FPGA", "Smartphone (Android / iPhone)"}
    by_net, by_net_edge, task_of = defaultdict(list), defaultdict(list), {}
    for rec in recs:
        on_edge = rec["speed_number"] and any(h in edge for h in rec["hardware"])
        for name, task in rec["nets"].items():
            by_net[name].append(rec["record_id"])
            task_of[name] = task
            if on_edge:
                by_net_edge[name].append(rec["record_id"])
    net_rows = sorted(([task_of[n], n, len(ids), len(by_net_edge[n]), ", ".join(ids)] for n, ids in by_net.items()),
                      key=lambda x: (x[0], -x[3], -x[2], x[1]))
    write_csv(out / "reti.csv", ["compito", "rete", "record", "record_con_dispositivo_edge_e_velocita", "record_id"],
              net_rows)

    by_hw = defaultdict(list)
    for rec in recs:
        for h in rec["hardware"]:
            by_hw[h].append(rec["record_id"])
    write_csv(out / "hardware.csv", ["dispositivo", "record", "record_id"],
              sorted(([h, len(ids), ", ".join(ids)] for h, ids in by_hw.items()), key=lambda x: -x[1]))

    by_ds = defaultdict(list)
    for rec in recs:
        for d in rec["datasets"]:
            by_ds[d].append(rec["record_id"])
    write_csv(out / "dataset.csv", ["dataset", "record", "licenza", "fonte_licenza", "record_id"],
              sorted(([d, len(ids), *LICENSES.get(d, ("da verificare", "")), ", ".join(ids)]
                      for d, ids in by_ds.items()), key=lambda x: (-x[1], x[0])))

    group = {name: rq for name, rq, _ in METRICS}
    by_mt = defaultdict(list)
    for rec in recs:
        for m in rec["metrics"]:
            by_mt[m].append(rec["record_id"])
    write_csv(out / "metriche.csv", ["metrica", "domanda", "record", "record_id"],
              sorted(([m, group[m], len(ids), ", ".join(ids)] for m, ids in by_mt.items()), key=lambda x: -x[2]))

    write_csv(out / "per_record.csv",
              ["record_id", "anno", "titolo", "reti", "dispositivi", "dataset", "metriche",
               "velocita_con_numero", "nuovo_dataset"],
              [[r["record_id"], r["year"], r["title"], ", ".join(r["nets"]), ", ".join(r["hardware"]),
                ", ".join(r["datasets"]), ", ".join(r["metrics"]),
                "si" if r["speed_number"] else "no", "si" if r["new_dataset"] else "no"] for r in recs])

    n = len(recs)
    print(f"record letti: {n}")
    print(f"con almeno una rete nominata: {sum(1 for r in recs if r['nets'])}")
    print(f"con un dispositivo edge e una velocità con numero: "
          f"{sum(1 for r in recs if r['speed_number'] and any(h in edge for h in r['hardware']))}")
    print(f"che dichiarano un dataset nuovo o proprio: {sum(1 for r in recs if r['new_dataset'])}")
    print(f"file scritti in {out}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("uso: python scripts/censimento_m2.py exports/inclusi_ft.csv docs/m2")
    main(sys.argv[1], sys.argv[2])

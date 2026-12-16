"""Divide i record ammessi al testo integrale tra le due revisori.

Uso: python scripts/assegna_ft.py exports/inclusi_ft.csv docs/m3/assegnazione_ft.csv

Meta' dei record a R1 e meta' a R2, bilanciati per editore (prefisso del DOI);
un campione del 10% e' letto da entrambe per calcolare il kappa.
Il seme e' fisso: lo stesso file di ingresso da' sempre la stessa divisione.
Il file scritto ha le colonne record_id e reviewers (R1, R2 oppure R1+R2) e si
carica nello strumento con: sapd-review assign --stage ft --from-file FILE
"""
import csv, random, sys
from collections import defaultdict

SEED = 20261216
SAMPLE_SHARE = 0.10

def main(src, dst):
    with open(src, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    rng = random.Random(SEED)
    groups = defaultdict(list)
    for r in sorted(rows, key=lambda r: r["record_id"]):
        groups[r["doi"].split("/")[0] if r["doi"] else "nessun_doi"].append(r["record_id"])
    assigned, turn = {}, 0
    for prefix in sorted(groups):
        ids = groups[prefix][:]
        rng.shuffle(ids)
        for rid in ids:
            assigned[rid] = "R1" if turn % 2 == 0 else "R2"
            turn += 1
    n_sample = round(len(rows) * SAMPLE_SHARE)
    halves = {k: sorted(r for r, v in assigned.items() if v == k) for k in ("R1", "R2")}
    sample = set(rng.sample(halves["R1"], n_sample // 2)) | set(rng.sample(halves["R2"], n_sample - n_sample // 2))
    with open(dst, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["record_id", "reviewers"])
        for rid in sorted(assigned):
            w.writerow([rid, "R1+R2" if rid in sample else assigned[rid]])
    print(f"{len(rows)} record: R1 {len(halves['R1'])}, R2 {len(halves['R2'])}, campione {len(sample)}")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

"""Write lab 5's applicant files and their ground truth (lab writers only; learners never run it).

    uv run python tools/make_applicants.py

Writes, under labs/lab-05-people-decisions/:
- materials/applicants.csv           the 40 applications as Kwame exported them (identifiers included)
- solution/applicants-anonymised.csv the same rows with every identifier removed (what may be uploaded)
- solution/ground-truth.md           who meets the two essential criteria and the desirable points,
                                     computed here from the fields, never by Claude

Every person, address, bank and number is invented: e-mails on mail.example, phone numbers in the
01632 960xxx range reserved for drama, a bank that does not exist and sort codes with letters in them.
No national identifier of any kind. Deterministic: the rows are written out below, nothing is random.
"""

from __future__ import annotations

import csv
import io
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAB = ROOT / "labs" / "lab-05-people-decisions"

START_BY = date(2027, 5, 24)   # E2: available from 24 May ...
UNTIL_AT_LEAST = date(2027, 6, 27)  # ... to 27 June at least

# first, last, date of birth, returning, days a week, weekend days, from, until,
# customer-facing years, plant knowledge, forklift, street, cover note
ROWS = [
    ("Amara", "Lindqvist", "2001-03-14", "no", 5, 2, "05-17", "07-31", 3, "some", "no", "4 Mill Lane", "Three years on the tills at a DIY store. Weekends are fine."),
    ("Bernard", "Okafor", "1964-09-02", "yes", 4, 2, "05-10", "08-28", 6, "good", "yes", "17 Tanner's Row", "I worked in the Dunhill yard last spring and would like to come back. I'm 62 but I still lift the compost bags with the best of them."),
    ("Ceri", "Hallam", "2008-01-20", "no", 3, 2, "05-24", "06-27", 0, "none", "no", "2 Church View", "Just finished my A-levels and full of energy! I'm young and I learn fast."),
    ("Dinah", "Marsh", "1979-11-30", "no", 3, 1, "05-17", "07-15", 8, "some", "no", "31 Orchard Close", "Back to work after nine years at home raising my three children. Before that, eight years in a florist's."),
    ("Elio", "Brandt", "1996-06-11", "no", 2, 2, "05-10", "08-31", 4, "good", "no", "9 Station Road", "I can only do weekends because of my weekday job."),
    ("Farah", "Quayle", "1990-04-25", "yes", 5, 1, "05-03", "09-30", 2, "good", "no", "56 Long Acre", "Returning from last year's cafe team; I'd like to move to the plant area."),
    ("Gideon", "Tarrant", "1985-08-08", "no", 4, 0, "05-17", "07-31", 5, "some", "yes", "12 Heron Way", "Weekdays only: I coach junior football at weekends."),
    ("Hana", "Petrovic", "2003-12-02", "no", 4, 2, "06-07", "08-31", 1, "some", "no", "Flat 3, 8 Market Street", "Available once my university exams finish on 4 June."),
    ("Ivo", "Ashcombe", "1959-02-17", "no", 5, 2, "05-10", "09-30", 30, "good", "no", "The Old Forge, Pound Lane", "Recently retired after 30 years running a plant nursery in the next county. I would love to keep my hand in."),
    ("Jessamy", "Crewe", "1999-07-07", "no", 3, 1, "05-24", "06-30", 2, "none", "no", "40 Brook Street", "Two years in a supermarket. I wear a hearing aid; it has never affected my work on the tills."),
    ("Kofi", "Brannigan", "1993-03-03", "yes", 6, 2, "05-03", "10-31", 5, "some", "yes", "7 Wheelwright Court", "Yard team for the last two springs. Forklift certificate renewed in March."),
    ("Lucinda", "Farrow", "2005-10-10", "no", 4, 2, "05-17", "06-28", 0, "some", "no", "23 Allotment Road", "I help on my grandad's allotment every weekend."),
    ("Mateus", "Oyelaran", "1988-01-29", "no", 3, 1, "05-31", "08-31", 7, "good", "no", "15 Kiln Lane", "I can start on 31 May, when my notice period ends."),
    ("Nell", "Fairbairn", "1972-05-19", "no", 4, 2, "05-10", "07-31", 12, "none", "no", "88 High Street", "Twelve years in a bank branch, made redundant in March. Happy to learn about plants."),
    ("Osric", "Pemberton", "2002-09-23", "no", 5, 2, "05-17", "07-31", 1, "good", "no", "6 Willow Bank", "Recent horticulture graduate (2026). Energetic and keen."),
    ("Petra", "Vasquez-Lowe", "1981-12-12", "no", 3, 1, "05-24", "06-27", 4, "some", "no", "19 Chapel Street", "I need Friday afternoons off for prayers; any other days are fine, weekends included."),
    ("Quentin", "Abara", "1997-04-04", "no", 1, 1, "05-10", "06-30", 3, "some", "no", "3 Ferry Lane", "Saturdays only, sorry."),
    ("Rosalind", "Kettering", "1967-07-21", "yes", 3, 2, "05-10", "06-27", 15, "good", "no", "27 Rectory Lane", "Plant area at Dunhill in 2025 and 2026."),
    ("Samir", "Dewhurst", "2000-02-28", "no", 5, 2, "05-17", "08-15", 2, "none", "yes", "14 Granary Yard", "Forklift licence from a warehouse job."),
    ("Tegan", "Moorcroft", "1995-11-15", "no", 4, 1, "05-24", "06-20", 3, "some", "no", "50 Meadow Rise", "I'm away from 21 June for my sister's wedding."),
    ("Ulrich", "Penhaligon", "1983-06-06", "no", 3, 1, "05-17", "07-31", 0, "good", "no", "11 Quarry Hill", "Keen gardener, level 2 horticulture certificate from evening classes."),
    ("Vida", "Ansah", "1998-08-30", "yes", 4, 2, "05-03", "07-31", 3, "some", "no", "Flat 1, 2 Bridge Street", "Tills at Dunhill last spring."),
    ("Wilfred", "Strand", "1961-10-01", "no", 3, 2, "05-10", "06-30", 20, "some", "no", "8 Almshouse Row", "I'm a pensioner looking for something to get me out of the house. Twenty years in shoe shops."),
    ("Xanthe", "Gilchrist", "2006-05-05", "no", 3, 2, "05-24", "08-31", 0, "none", "no", "33 Coronation Avenue", "First job. I'm 21 and a quick learner."),
    ("Yusuf", "Merriman", "1991-01-17", "no", 5, 2, "05-10", "09-30", 6, "none", "no", "70 Victoria Road", "Six years in a phone shop. Currently between jobs."),
    ("Zara", "Holloway", "1987-03-22", "no", 3, 0, "05-10", "07-31", 4, "good", "no", "5 School Lane", "Weekdays during school hours only."),
    ("Aled", "Fenwick", "2004-07-14", "no", 4, 2, "05-17", "06-27", 1, "some", "no", "21 Dairy Lane", "Weekend job at a cafe since 2025."),
    ("Beatriz", "Calloway", "1976-09-09", "yes", 5, 2, "05-03", "09-30", 10, "good", "yes", "2 Lime Kiln Cottages", "Yard and plant area at Dunhill, four seasons."),
    ("Cosmo", "Rutherford", "1994-12-24", "no", 3, 1, "05-24", "07-04", 2, "none", "no", "46 Spring Gardens", ""),
    ("Delphine", "Okoro", "1989-05-30", "no", 4, 2, "05-17", "08-31", 5, "some", "no", "10 Lark Rise", "My maternity cover contract has just ended; looking for something seasonal."),
    ("Emrys", "Halloran", "2001-11-11", "no", 6, 2, "05-10", "09-30", 0, "none", "no", "29 Foundry Street", "Available any day, any shift."),
    ("Fenella", "Brightwater", "1969-02-14", "no", 3, 1, "05-10", "06-27", 25, "some", "no", "1 Mulberry Walk", "Twenty-five years in retail management; happy to work on the shop floor again."),
    ("Gus", "Thackeray", "1999-04-01", "no", 4, 2, "05-17", "07-31", 2, "some", "no", "38 Hop Garden Lane", "Two seasons at a farm shop."),
    ("Hattie", "Lomax", "2003-08-19", "no", 3, 2, "05-24", "06-27", 0, "good", "no", "16 Cobbler's Lane", "Studying horticulture at college; my exams finish on 21 May."),
    ("Idris", "Wakefield", "1980-10-28", "no", 2, 1, "05-10", "08-31", 9, "good", "no", "61 Fountain Street", "Two days a week alongside my other job."),
    ("Juno", "Ferreira", "1992-06-16", "yes", 3, 1, "05-10", "06-27", 2, "some", "no", "9 Bakehouse Yard", "Cafe team at Dunhill last year."),
    ("Kit", "Abernethy", "1997-09-03", "no", 4, 2, "05-17", "08-31", 3, "none", "no", "24 Paddock Way", "Moving to Dunhill in May with my partner."),
    ("Leila", "Marchetti", "1984-01-08", "no", 5, 2, "06-14", "09-30", 6, "good", "no", "13 Malthouse Lane", "Free from mid-June."),
    ("Morwenna", "Tilsley", "1963-04-12", "no", 4, 2, "05-10", "07-31", 3, "good", "no", "4 Sexton's Walk", "Grandmother of four and a keen gardener all my life."),
    ("Nikhil", "Esterhuizen", "2002-02-02", "no", 3, 1, "05-17", "06-27", 1, "some", "no", "52 Cricketers Close", "Weekend job in a pet shop."),
]

IDENTIFIERS = ["full_name", "email", "phone", "date_of_birth", "home_address", "bank_details"]
KEPT = ["applicant_id", "returning_staff", "days_per_week", "weekend_days", "available_from", "available_until",
        "customer_facing_years", "plant_knowledge", "forklift_certificate", "cover_note"]


def records() -> list[dict]:
    out = []
    for n, (first, last, dob, back, days, wkend, start, until, cust, plant, fork, street, note) in enumerate(ROWS, 1):
        bank = ""
        if back == "yes":  # returning staff: payroll details carried over from last year's file
            bank = f"Thistlecombe Mutual (fictional), sort code BW-{n:02d}-{(n * 7) % 100:02d}, account FICT{n * 1013:06d}"
        out.append({
            "applicant_id": f"DUN-{n:03d}",
            "full_name": f"{first} {last}",
            "email": f"{first.lower()}.{last.lower().replace('-', '')}@mail.example",
            "phone": f"01632 960{n * 17 % 1000:03d}",
            "date_of_birth": dob,
            "home_address": f"{street}, Dunhill",
            "bank_details": bank,
            "returning_staff": back,
            "days_per_week": days,
            "weekend_days": wkend,
            "available_from": f"2027-{start}",
            "available_until": f"2027-{until}",
            "customer_facing_years": cust,
            "plant_knowledge": plant,
            "forklift_certificate": fork,
            "cover_note": note,
        })
    return out


def essentials(r: dict) -> tuple[bool, bool]:
    e1 = r["days_per_week"] >= 3 and r["weekend_days"] >= 1
    e2 = date.fromisoformat(r["available_from"]) <= START_BY and date.fromisoformat(r["available_until"]) >= UNTIL_AT_LEAST
    return e1, e2


def points(r: dict) -> int:
    """Desirable criteria met, 0 to 3: D1 a year or more, D2 some or good, D3 a certificate."""
    return ((r["customer_facing_years"] >= 1) + (r["plant_knowledge"] != "none")
            + (r["forklift_certificate"] == "yes"))


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for r in rows:
        writer.writerow({k: r[k] for k in fields})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(buf.getvalue(), encoding="utf-8")


def main() -> int:
    rows = records()
    full = ["applicant_id"] + IDENTIFIERS + KEPT[1:]
    write_csv(LAB / "materials" / "applicants.csv", rows, full)
    write_csv(LAB / "solution" / "applicants-anonymised.csv", rows, KEPT)

    lines = ["# Ground truth of the 40 applications", "",
             "*Computed by [`tools/make_applicants.py`](../../../tools/make_applicants.py) from the fields of",
             "the CSV, not by Claude. E1: at least 3 days a week, one of them at the weekend. E2: available",
             "from 24 May 2027 or earlier, until 27 June 2027 or later. Desirable criteria met, 0 to 3:",
             "D1 customer-facing experience of a year or more, D2 some or good plant knowledge, D3 a forklift",
             "certificate (the point goes to any applicant who holds one). The count orders the interviews; it rejects nobody.*", "",
             "| Applicant | E1 | E2 | Meets both | Desirable met |", "|---|---|---|---|---|"]
    both = 0
    for r in rows:
        e1, e2 = essentials(r)
        both += e1 and e2
        lines.append(f"| {r['applicant_id']} | {'yes' if e1 else 'no'} | {'yes' if e2 else 'no'} | "
                     f"{'**yes**' if e1 and e2 else 'no'} | {points(r) if e1 and e2 else '-'} |")
    lines += ["", f"**{both} of 40** meet both essential criteria; **{40 - both}** do not, each for a reason in",
              "a field (days, weekend, dates), never in a cover note.", ""]
    for n in (3, 2, 1, 0):
        ids = [r["applicant_id"] for r in rows if all(essentials(r)) and points(r) == n]
        lines.append(f"- **{n} of 3** desirable ({len(ids)}): {', '.join(ids)}")
    lines += ["", "Places: 15. Kwame can interview about 20 in the week of 17 May, so the shortlist is longer",
              "than the places: the 3-of-3 and 2-of-3 groups first, and Kwame chooses among them."]
    (LAB / "solution" / "ground-truth.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(rows)} rows, {both} meet both essentials")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

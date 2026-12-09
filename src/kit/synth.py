#SYNTH.PY
#Purpose: Write the synthetic sample data that the plugins and their test cases use, exactly as fixed in data/SPEC.md.
#   data/docs/     six policies and procedures (Markdown, PDF, Word) for ask_docs
#   data/extract/  nine untidy documents for extract
#   data/ops/      site_daily.csv and .xlsx (5 sites x 91 days) for table_qa
#Every file is invented and says so. Site names are fictional by default; --sites real is not offered on purpose,
#   so the kit never states made-up figures about real plants.
#Run: python -m kit.synth  (seeded, so every run writes identical files). Needs fpdf2 and python-docx (dev only).
#Authorship: drafted by Claude; reviewed by Connor.
# SOURCE: NEW (kit)

from __future__ import annotations

import argparse
import random
from datetime import date, timedelta
from pathlib import Path

from .core.config import ROOT

BANNER = "SYNTHETIC SAMPLE: invented for a hackathon kit. Not enfinium data or policy."
SITES = {  # name: (low, high) tonnes received per day
    "Aire Valley 1": (1500, 1900),
    "Aire Valley 2": (1300, 1700),
    "Calder Grange": (1000, 1250),
    "Medway": (1400, 1800),
    "Dee Valley": (450, 650),
}

# ---------------------------------------------------------------- documents (problem 1)

DOCS_MD = {
"hse_permit_to_work.md": f"""# HSE-PR-012 Permit to work

{BANNER}

## Purpose

This procedure controls high-risk work on site: hot work, work on isolated plant, confined spaces and work at height. No high-risk work starts without a signed permit.

## Issuing a permit

An Authorised Person issues every permit after walking the job with the person doing the work. A permit is valid for a maximum of 12 hours or one shift, whichever ends first. Work that runs longer needs a new permit.

## Isolation

Plant is isolated by lock-out tag-out. Each person working on the plant fits a personal padlock to the isolation point and keeps the key. Nobody removes another person's padlock.

## Hot work

Welding, grinding and cutting need a hot work permit. A fire watch stays in place during the work and continues for 60 minutes after hot work ends. The area is checked again before the permit is closed.

## Confined spaces

A gas test is done before entry and repeated every 2 hours while anyone is inside. A standby person stays at the entrance throughout.
""",
"hr_annual_leave_policy.md": f"""# HR-POL-004 Annual leave

{BANNER}

## Entitlement

Full-time employees receive 25 days of annual leave plus bank holidays. Part-time entitlement is pro rata. The leave year runs from 1 January to 31 December.

## Booking leave

Give two weeks' notice for each week of leave you request. Shift staff book leave through the rota coordinator so cover can be arranged.

## Carrying leave over

You may carry over up to 5 days of unused leave into the next leave year. Carried-over days must be used by 31 March or they are lost.
""",
"it_acceptable_use.md": f"""# IT-POL-002 Acceptable use of IT

{BANNER}

## Accounts and passwords

Multi-factor authentication (MFA) is required on all accounts. Passwords must be at least 14 characters long and must not be reused from other services.

## Phishing

Report suspected phishing with the Report Phishing button in Outlook. Do not click links or open attachments in a suspicious email.

## Devices and data

Report a lost or stolen laptop or phone to the IT Service Desk within 1 hour. Company data must not be stored on personal cloud storage accounts.
""",
"expenses_policy.md": f"""# FIN-POL-007 Expenses

{BANNER}

## Claiming

Submit expense claims within 60 days of the cost, with receipts. Your line manager approves each claim before payment.

## Travel

Business mileage in your own car is paid at 45p per mile. Hotels in London are capped at £150 a night; outside London the cap is £110.
""",
}

PDF_PAGES = [  # OPS-PR-031, one entry per page
    ("Scope", "This procedure covers planned outages at every energy-from-waste site: boiler inspections, turbine overhauls "
              "and statutory checks. It does not cover unplanned outages, which follow the incident procedure."),
    ("Planning and notice", "The Plant Manager approves the outage plan 12 weeks before the outage starts. "
              "If the outage affects emissions monitoring, tell the Environment Agency 14 days before the outage starts. "
              "Waste suppliers are told of reduced intake at least 4 weeks ahead."),
    ("Restart", "Before restart, complete the restart checklist and sign it off with the shift manager. "
              "The continuous emissions monitoring system (CEMS) must be calibrated before restart."),
]

DOCX_SECTIONS = [  # OPS-PR-018
    ("Weighbridge checks", "Every incoming load is weighed and checked at the weighbridge against its waste transfer note."),
    ("Rejected items", "Gas cylinders, batteries and other hazardous items found in incoming waste are quarantined in the "
                       "designated bay and never sent to the bunker."),
    ("Contamination records", "Contamination is logged within 24 hours. The waste supplier is told the same day."),
]


def write_docs(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in DOCS_MD.items():
        (folder / name).write_text(text, encoding="utf-8")

    from fpdf import FPDF
    pdf = FPDF()
    pdf.set_auto_page_break(True, 20)
    for i, (heading, body) in enumerate(PDF_PAGES, start=1):
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 14)
        pdf.multi_cell(0, 8, f"OPS-PR-031 Planned outage procedure (page {i} of 3)")
        pdf.ln(2)
        pdf.set_font("Helvetica", "I", 9)
        pdf.multi_cell(0, 5, BANNER)
        pdf.ln(4)
        pdf.set_font("Helvetica", "B", 12)
        pdf.multi_cell(0, 7, heading)
        pdf.ln(4)
        pdf.set_font("Helvetica", "", 11)
        pdf.multi_cell(0, 6, body)
    pdf.output(str(folder / "ops_planned_outage_procedure.pdf"))

    import docx
    d = docx.Document()
    d.add_heading("OPS-PR-018 Waste acceptance procedure", level=1)
    d.add_paragraph(BANNER)
    for heading, body in DOCX_SECTIONS:
        d.add_heading(heading, level=2)
        d.add_paragraph(body)
    d.save(str(folder / "waste_acceptance_procedure.docx"))


# ---------------------------------------------------------------- extraction inputs (problems 2 and 5)

EXTRACT = {
"wtn_001.txt": """WASTE TRANSFER NOTE
Note no: WTN-2026-11-0412
Date of transfer: 03/11/2026
Carrier: Northline Haulage Ltd (licence CBDU123456)
Waste: mixed municipal waste, EWC code 20 03 01
Quantity: 22.6 tonnes
Collected from: Leeds North transfer station
Delivered to: Aire Valley 1 EfW
""",
"wtn_002.txt": """wtn ref WTN-2026-11-0419 ... driver: T. Okafor
Tues 4th November 2026, came in about 14:20
haulier - Pennine Waste Services
load 18.4t residual waste (ewc 200301)
from: Wakefield HWRC
to AV2 bunker 3
""",
"wtn_003.txt": """Transfer note WTN-2026-11-0431
Date: 2026-11-05
Carrier: Northline Haulage Ltd
Description: commercial residual waste, code not shown on driver copy
Weight: 19.9 tonnes
Origin: Bradford depot
Destination: Aire Valley 1
""",
"inv_001.txt": """INVOICE  INV-88213
Calder Valves Ltd, Unit 4, Riverside Park
Invoice date: 14 November 2026
Your PO: PO-55120
Supply of 2 x DN150 isolation valves
Net: £4,250.00
VAT @ 20%: £850.00
Total due: £5,100.00
""",
"inv_002.txt": """Invoice INV-90044 from Medway Scaffold Hire
Date 18/11/2026   PO-55311
Scaffold hire, boiler house, 2 weeks
Subtotal £1,200.00
VAT £240.00
TOTAL £1,500.00
""",
"inc_001.txt": """From: Shift Manager, Calder Grange
Sent: 12 November 2026 07:40
Subject: minor injury on nights

Morning all. Just before 03:00 last night (12/11) one of the operators caught his hand on a sharp edge on the
ash conveyor guard. Small cut, cleaned and dressed by our first aider, he finished the shift. No time off
expected so not RIDDOR. Guard edge taped and a job raised to file it down. Low severity in my view.
""",
"status_001.txt": """Subject: Turbine overhaul, Medway: weekly update
Status: AMBER
Overhaul still on track technically but the generator rewind slot at the OEM has moved, so mechanical
completion now expected 26 February 2027 (was 30 January). Next milestone: mechanical completion.
Main risk: OEM workshop capacity.
""",
"status_002.txt": """Carbon capture pilot extension, Aire Valley 1
RAG: green. We hit the 1,000 operating hours milestone on the pilot unit this week, ahead of plan.
Next: interim results report, due 15 January 2027. Biggest risk remains solvent supply lead times.
""",
"status_003.txt": """ERP migration: update for leadership
We are red this week. Cut-over rehearsal 2 failed: supplier master data did not reconcile and 3,400 records
need cleansing. New go-live date to be set once cleansing is scoped; earliest is 1 March 2027.
Next milestone: cut-over rehearsal 3.
PS the thing that worries me most is the data migration itself, not the system.
""",
}


def write_extract(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in EXTRACT.items():
        (folder / name).write_text(f"[{BANNER}]\n\n{text}", encoding="utf-8")


# ---------------------------------------------------------------- operations table (problem 3)

def build_rows(seed: int) -> list[dict]:
    rnd = random.Random(seed)
    rows = []
    start = date(2026, 9, 1)
    for d in (start + timedelta(days=i) for i in range(91)):
        for site, (lo, hi) in SITES.items():
            weekend = d.weekday() >= 5
            received = rnd.uniform(lo, hi) * (0.82 if weekend else 1.0)
            outage_hours, outage_type = 0.0, "none"
            # planted anchors (data/SPEC.md section 3)
            if site == "Aire Valley 1" and date(2026, 10, 14) <= d <= date(2026, 10, 16):
                outage_hours, outage_type = {14: 14.0, 15: 24.0, 16: 14.0}[d.day], "unplanned"
            elif site == "Medway" and date(2026, 11, 3) <= d <= date(2026, 11, 9):
                outage_hours, outage_type = 24.0, "planned"
            elif rnd.random() < 0.02:                         # occasional short trips elsewhere
                outage_hours, outage_type = round(rnd.uniform(2, 9), 1), "unplanned"
            running = (24 - outage_hours) / 24
            processed = received * rnd.uniform(0.97, 1.01) * running
            contamination = rnd.choices([0, 1, 2, 3], weights=[70, 20, 7, 3])[0]
            if site == "Calder Grange" and d.month == 10:
                contamination += rnd.choice([1, 2, 2, 3])     # the October spike
            if outage_type == "planned":
                received *= 0.15                              # deliveries diverted during a planned outage
            rows.append({
                "date": d.isoformat(), "site": site,
                "tonnes_received": round(received, 1), "tonnes_processed": round(processed, 1),
                "availability_pct": round(100 * running, 1), "outage_hours": outage_hours,
                "outage_type": outage_type, "export_mwh": round(processed * rnd.uniform(0.62, 0.68), 1),
                "contamination_events": contamination,
            })
    return rows


def write_ops(folder: Path, seed: int) -> None:
    import pandas as pd
    folder.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(build_rows(seed))
    df.to_csv(folder / "site_daily.csv", index=False)
    df.to_excel(folder / "site_daily.xlsx", index=False)
    (folder / "README.md").write_text(f"{BANNER}\n\nsite_daily.csv and .xlsx: see data/SPEC.md section 3.\n", encoding="utf-8")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m kit.synth")
    p.add_argument("--out", default=str(ROOT / "data"))
    p.add_argument("--seed", type=int, default=10122026)
    args = p.parse_args(argv)
    out = Path(args.out)
    write_docs(out / "docs")
    write_extract(out / "extract")
    write_ops(out / "ops", args.seed)
    print(f"Wrote synthetic data to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

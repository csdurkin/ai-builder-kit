#SYNTH.PY
#Purpose: Write the synthetic sample data that the plugins and their test cases use, exactly as fixed in data/SPEC.md.
#   data/docs/     six policies and procedures (Markdown, PDF, Word) for ask_docs
#   data/extract/  nine untidy documents for extract
#   data/ops/      site_daily.csv and .xlsx (5 sites x 91 days) for table_qa
#   data/workflow/ three purchase requests as they arrive today, for workflow
#   data/projects/ six weekly project updates, for portfolio
#   data/inbox/    fifteen shared-inbox messages, for triage
#   data/comments/ thirty-one staff survey comments, for themes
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


# ---------------------------------------------------------------- paper forms (problem 4)
# SOURCE: NEW (kit). Three purchase requests as they arrive today: an email, a scanned form, a hurried note.

FORMS = {
"form_001.txt": """PURCHASE REQUEST (paper form, scanned)
Requested by: Priya Shah, Maintenance Planner
Site: Medway
Item: Replacement ID fan bearing set, part no. FB-2290
Amount: £4,850.00 excluding VAT
Supplier: Northfield Bearings Ltd (quote Q-7781 attached)
Reason: bearing temperature trending up on ID fan 2; failure would force an unplanned outage.
Needed by: 15 January 2027
""",
"form_002.txt": """hi, can we get 6 new hi-vis jackets for the tipping hall team at AV2, about £180 all in.
the old ones are torn. thanks, Dan (shift supervisor)
""",
"form_003.txt": """Request: new thermal imaging camera for boiler inspections
Site: Calder Grange
Cost: £18,400
Requested by: M. Okafor
No quote yet. We would like it before the spring outage.
""",
}


def write_forms(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in FORMS.items():
        (folder / name).write_text(f"[{BANNER}]\n\n{text}", encoding="utf-8")


# ---------------------------------------------------------------- project updates (problem 5)
# SOURCE: NEW (kit). Six weekly updates in six styles; the first three are the extract samples status_001 to 003.
# Planted: red = ERP migration and Boiler tube replacement; amber = Turbine overhaul and Copilot pilot.

PROJECTS = {
"proj_001.txt": EXTRACT["status_001.txt"],
"proj_002.txt": EXTRACT["status_002.txt"],
"proj_003.txt": EXTRACT["status_003.txt"],
"proj_004.txt": """Subject: Weighbridge software upgrade, Calder Grange
Status: GREEN
Go-live completed on 2 December with no lost transactions. Next milestone: post-implementation review,
20 January 2027. Main risk: drivers still using the old ticket format.
""",
"proj_005.txt": """Subject: Boiler tube replacement, Dee Valley
RAG: red
Issue found during inspection: erosion on the superheater is wider than scoped, so the outage cannot finish as
planned. Next milestone: revised outage plan, 8 January 2027. Main risk: tube supply lead time.
""",
"proj_006.txt": """Subject: Copilot pilot, head office
Status: Amber
Licences arrived late, so the pilot start has moved to 12 January 2027. Next milestone: pilot start.
Main risk: too few champions in finance.
""",
}


def write_projects(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in PROJECTS.items():
        (folder / name).write_text(f"[{BANNER}]\n\n{text}", encoding="utf-8")


# ---------------------------------------------------------------- shared inbox (problem 6)
# SOURCE: NEW (kit). Fifteen messages to a shared operations inbox. Two are near-duplicates (m03, m11) and one is a
# safety report that must be escalated (m07). Expected labels are in data/SPEC.md section 6, not in the file.

INBOX = [
    ("m01", "carrier.ops@example.com", "Missed collection at Medway", "Our lorry was turned away at the weighbridge this morning, booking ref B-5512. Can you rebook for Thursday?"),
    ("m02", "accounts@northfield.example", "Invoice INV-20417 overdue", "Our invoice INV-20417 for £4,850 is now 30 days overdue. Please confirm the payment date."),
    ("m03", "j.lee@example.com", "Cannot log in to SAP", "I cannot log in to SAP since the password reset, it says my account is locked."),
    ("m04", "hr.queries@example.com", "Holiday carry-over question", "How many days of annual leave can I carry over into next year?"),
    ("m05", "neighbour@example.com", "Noise complaint", "There was a loud banging noise from the plant at 2am last night, it woke my children."),
    ("m06", "supplier@example.com", "New price list", "Please find our new price list for 2027 attached. Prices rise 4% from January."),
    ("m07", "shift.lead@example.com", "Fire alarm and smoke in bunker", "Smoke seen in the waste bunker at Aire Valley 2 at 14:10, fire alarm activated, fire team responding."),
    ("m08", "carrier2@example.com", "Change of booking", "Can we move tomorrow's two deliveries to Calder Grange from 8am to 10am?"),
    ("m09", "payroll@example.com", "Payslip error", "My December payslip is missing the overtime from the outage weekend."),
    ("m10", "council@example.gov.uk", "Freedom of information request", "Under the FOI Act please send emissions data for Medway for 2025."),
    ("m11", "j.lee@example.com", "Re: Cannot log in to SAP", "Still cannot log in to SAP after the password reset, my account is locked."),
    ("m12", "auditor@example.com", "Permit audit dates", "We would like to confirm the Environment Agency permit audit dates for February."),
    ("m13", "carrier.ops@example.com", "Weighbridge ticket query", "The weighbridge ticket for load 88213 shows 2 tonnes more than our own scales."),
    ("m14", "staff@example.com", "Laptop broken", "My laptop screen is cracked and I cannot work, can IT send a replacement?"),
    ("m15", "unknown@example.com", "Partnership opportunity", "We help companies grow on social media. Book a call this week."),
]


def write_inbox(folder: Path) -> None:
    import csv
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "inbox.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "from", "subject", "body"])
        w.writerows(INBOX)
    (folder / "README.md").write_text(f"{BANNER}\n\ninbox.csv: see data/SPEC.md section 6.\n", encoding="utf-8")


# ---------------------------------------------------------------- staff survey comments (problem 7)
# SOURCE: NEW (kit). Thirty-one free-text comments, seeded order. Planted counts: shift patterns 9, equipment 8,
# communication 6, training 4, pay 2, other 2. Two are near-duplicates of others (survey pasted twice), so the
# unique counts are shift patterns 8, equipment 7, communication 6.

COMMENTS = {
    "shift_patterns": [
        "The four on four off rota leaves no time to recover after nights.",
        "Shift swaps take weeks to approve, rota changes are posted too late.",
        "Night shifts back to back during the outage were exhausting.",
        "Please publish the rota further ahead so we can plan childcare.",
        "Too many twelve hour shifts in a row during outages.",
        "The rota is not fair between crews, some always get Christmas.",
        "Shift handover is rushed because the rota overlaps by only ten minutes.",
        "Rota changes are posted too late and shift swaps take weeks.",
        "Rest days get cancelled when someone is off sick.",
    ],
    "equipment": [
        "The grab crane controls keep failing and nobody fixes them quickly.",
        "We wait weeks for spare parts for the ash conveyor.",
        "Radios in the tipping hall do not work half the time.",
        "The workshop tools are worn out and need replacing.",
        "Laptops in the control room are too slow to run the new software.",
        "The grab crane controls keep failing and are not fixed quickly.",
        "PPE stores often run out of gloves in my size.",
        "The hoist in the boiler house has been out of service for a month.",
    ],
    "communication": [
        "We hear about changes from rumours before management tells us.",
        "Managers rarely visit the control room to explain decisions.",
        "The monthly briefing is cancelled more often than it happens.",
        "Nobody explained why the bonus scheme changed.",
        "Emails from head office use jargon nobody on site understands.",
        "I only found out about the new owner from the news.",
    ],
    "training": [
        "I have asked for my crane ticket refresher for a year.",
        "New starters learn on the job with no proper induction.",
        "There is no clear route to become a control room operator.",
        "Training courses are always booked on rest days.",
    ],
    "pay": [
        "Overtime rates have not changed in three years.",
        "Pay is below other plants in the region.",
    ],
    "other": [
        "The canteen closes too early for the late team.",
        "Car park lighting is poor in winter.",
    ],
}


def write_comments(folder: Path, seed: int) -> None:
    import csv
    folder.mkdir(parents=True, exist_ok=True)
    rows = [text for texts in COMMENTS.values() for text in texts]
    random.Random(seed).shuffle(rows)
    with open(folder / "survey_comments.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "comment"])
        w.writerows((f"c{i:02d}", t) for i, t in enumerate(rows, start=1))
    (folder / "README.md").write_text(f"{BANNER}\n\nsurvey_comments.csv: see data/SPEC.md section 7.\n", encoding="utf-8")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m kit.synth")
    p.add_argument("--out", default=str(ROOT / "data"))
    p.add_argument("--seed", type=int, default=10122026)
    args = p.parse_args(argv)
    out = Path(args.out)
    write_docs(out / "docs")
    write_extract(out / "extract")
    write_ops(out / "ops", args.seed)
    write_forms(out / "workflow")
    write_projects(out / "projects")
    write_inbox(out / "inbox")
    write_comments(out / "comments", args.seed)
    print(f"Wrote synthetic data to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

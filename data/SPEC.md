# Sample data specification (problems 1 to 3)

Status: specification only, 9 Dec 2026. `src/kit/synth.py` produces these files at build step 4.
The eval cases in `src/kit/plugins/*.cases.yaml` depend on the facts fixed below, so change both together.

**Every file is synthetic.** Each one opens with the banner:
`SYNTHETIC SAMPLE: invented for a hackathon kit. Not enfinium data or policy.`

Site names are fictional by default (`--sites fictional`). They stand in for an EfW fleet without stating invented figures about real plants.

| Fictional site | Status | Throughput band (t/day) |
|---|---|---|
| Aire Valley 1 | Operating | 1,500 to 1,900 |
| Aire Valley 2 | Operating | 1,300 to 1,700 |
| Calder Grange | Operating | 1,000 to 1,250 |
| Medway | Operating | 1,400 to 1,800 |
| Dee Valley | Operating | 450 to 650 |
| Trentside | Under construction: no operating data | 0 |

Generator is seeded (`--seed 10122026`) so every run writes identical files.

---

## 1. Documents for `ask_docs` (data/docs/)

Six policies and procedures in four formats, so every loader is exercised. Each fact below must appear in the named file in plain words, because the cases test for it.

| File | Format | Doc ID | Facts that must appear (case id) |
|---|---|---|---|
| `hse_permit_to_work.md` | Markdown | HSE-PR-012 | Permit valid for a maximum of **12 hours** or one shift (`hse-permit-validity`). Fire watch continues for **60 minutes** after hot work ends (`hse-hot-work-firewatch`). Isolations use lock-out tag-out with a personal padlock. Confined space: gas test before entry and every 2 hours |
| `hr_annual_leave_policy.md` | Markdown | HR-POL-004 | 25 days plus bank holidays. Carry over up to **5 days**, used by 31 March (`hr-carry-over`). Two weeks' notice per week of leave. Shift staff book through the rota coordinator |
| `it_acceptable_use.md` | Markdown | IT-POL-002 | MFA on all accounts. Passwords at least **14 characters** (`it-password-length`). Report phishing with the Report Phishing button. Lost laptop reported to IT Service Desk within 1 hour. No company data on personal cloud storage |
| `ops_planned_outage_procedure.pdf` | PDF, 3 pages | OPS-PR-031 | Page 1: scope. Page 2: outage plan approved by the Plant Manager 12 weeks ahead; tell the Environment Agency **14 days** before if emissions monitoring is affected (`ops-outage-ea-notice`). Page 3: restart checklist; CEMS calibration before restart |
| `waste_acceptance_procedure.docx` | Word | OPS-PR-018 | Loads checked at the weighbridge. Gas cylinders, batteries and hazardous items **quarantined** in the designated bay (`ops-waste-reject-batteries`). Contamination logged within 24 hours; supplier told the same day |
| `expenses_policy.md` | Markdown | FIN-POL-007 | Claims within 60 days. Mileage **45p per mile** (`fin-mileage`). Manager approval. London hotel cap £150 a night |

Facts deliberately **absent** from every document (abstain cases): pension contribution, Trentside start date, staff parking.

PDF is written with `fpdf2` and Word with `python-docx`, both dev-only. The committed files mean the kit itself needs only `pypdf` and `python-docx` to read them.

---

## 2. Documents for `extract` (data/extract/)

Short, untidy text files as a person would paste or scan them. Expected values sit in `extract.cases.yaml`.

| File | Schema | What makes it hard |
|---|---|---|
| `wtn_001.txt` | waste_transfer_note | Clean baseline |
| `wtn_002.txt` | waste_transfer_note | Date in words ("Tues 4th November 2026"), tonnage as "18.4t", EWC as "200301", site as "AV2" |
| `wtn_003.txt` | waste_transfer_note | EWC code missing: must return null and flag it |
| `inv_001.txt` | invoice | Clean baseline |
| `inv_002.txt` | invoice | Net plus VAT does not equal total: must flag `total_gbp` |
| `inc_001.txt` | incident | Free-text email from a shift manager |
| `status_001.txt` | project_status | Amber, deadline moved |
| `status_002.txt` | project_status | Green, milestone reached |
| `status_003.txt` | project_status | Red, issue reported; risk buried in the last line |

### Schemas (Pydantic models in `plugins/extract.py`)

| Schema | Fields |
|---|---|
| waste_transfer_note | note_id, date (ISO), carrier, ewc_code ("20 03 01" format), description, tonnes (float), origin, destination_site |
| invoice | invoice_no, supplier, invoice_date (ISO), po_number, net_gbp, vat_gbp, total_gbp |
| incident | date (ISO), site, category (near_miss, first_aid, lost_time, environmental, property), severity (low, medium, high), injury (bool), riddor_reportable (bool or null), summary |
| project_status | project, site, rag (green, amber, red), update_type, next_milestone, milestone_date (ISO), top_risk |

`update_type` values follow the pattern of `UpdateSubject` in csdurkin/WebProgramming_NodeExpressMongo_GraphQLRedis_ResearchPlatform (team project): MILESTONE_REACHED, PROGRESS_REPORT, DEADLINE_UPDATE, ISSUE_REPORTED, FUNDING_UPDATE.

Validation rules: dates parse; tonnes 0 to 40 per load; EWC matches `\d\d \d\d \d\d`; net + VAT = total within £0.01; any field under the review threshold (0.7) is flagged.

---

## 3. Table for `table_qa` (data/ops/)

| File | Content |
|---|---|
| `site_daily.csv` | One row per operating site per day, 1 Sep to 30 Nov 2026: 5 sites x 91 days = 455 rows |
| `site_daily.xlsx` | Same rows, to exercise the Excel loader |

| Column | Type | Rule |
|---|---|---|
| date | ISO date | 2026-09-01 to 2026-11-30 |
| site | text | One of the five operating sites |
| tonnes_received | float | Within the site's band, weekday higher than weekend |
| tonnes_processed | float | Received x 0.97 to 1.01; near 0 on full outage days |
| availability_pct | float | 100 x (24 - outage_hours) / 24 |
| outage_hours | float | 0 most days |
| outage_type | text | none, planned or unplanned |
| export_mwh | float | Processed x 0.62 to 0.68 |
| contamination_events | int | 0 to 3 a day |

Planted anchors (the demo story; cases compute answers from the data, so they do not hard-code these):

| Anchor | Detail |
|---|---|
| Unplanned outage | Aire Valley 1, 14 to 16 Oct 2026, 52 hours in total |
| Planned outage | Medway, 3 to 9 Nov 2026, 168 hours |
| Contamination spike | Calder Grange has the most contamination events in October |
| Trentside | No rows at all (under construction) |

# Demo walk-through: one request from idea to first milestone

Example: **Digital visitor sign-in for the site gatehouse** (synthetic). The AI steps are 1 (assessment and risks), 6 (milestones and tasks) and 11 (closeout review). Offline, the AI step uses a fixed reply behind
the same model interface the live call uses (`src/kit/change/draft.py`); with an Azure OpenAI key the same code calls the model.

Before starting: click **Reset demo** in the header.

| # | Viewing as | Do | Input to use | What to point out |
|---|---|---|---|---|
| 1 | 1 · Requester | Click **Fill walk-through example**, then **Submit request** | Title: Digital visitor sign-in for the site gatehouse. Description: Visitors and contractors sign a paper book at the gatehouse. The book is hard to search during an evacuation and holds personal data with no retention rule. Replace it with tablet sign-in linked to each visitor's induction record. Work area: IT. Type: New project. Impact: High. Urgency: Medium. Goal: Company: safe, reliable operations at every site | Browser checks every field. Owner (IT owner) and priority (high) are set **by rule**. The AI drafts the impact assessment and two risks at once, each with a source quote; the request is pinned at the top for every role |
| 2 | 2 · IT owner (press **Switch**) | Read the draft; open **+ Add risk**; then **Confirm for the board** | Risk: Gatehouse staff not trained before go-live. Category: People. Likelihood: Medium. Impact: Medium. Mitigation: Train each shift in the week before go-live (lesson from CR-011) | AI drafts, a person confirms. Until then the board cannot approve |
| 3 | 3 · Decision Board approver | **Approve** | Notes: Proceed to scoping. | Approve was blocked before step 2. Return and reject need a reason |
| 4 | 4 · Project Board approver | **Approve** | Notes: Budget agreed; tablets from existing IT stock. | Decisions build up on the record |
| 5 | 5 · Quarterly Tech Board approver | **Approve** | Notes: Schedule for Q1. | Request moves to change management |
| 5a | 1 · Requester | Look at the **Alerts** panel at the top | None | Each board approval is a milestone; everyone on the record (requester, owner, earlier boards) sees it. Production: Power Automate to Teams or Outlook |
| 6 | 2 · IT owner | **Propose milestones and tasks** | None | The AI tailors the template: six milestones (goal posts, each with "done when") and suggested tasks, each given to the best-placed area (IT, HR, Site). Dates come **by rule**, not from the model. Next step points to the Site team |
| 7 | 6 · Site team member (press **Switch**) | On the task board, set "Agree sign-in fields with the HSE lead" to **Done**. Then on "Print the fallback visitor list" choose **Hand to… IT** | None | Work passed between areas; it now sits on IT's board |
| 8 | 6 · IT team member | Set "Agree the retention period with the data protection lead" to **Done**. Optionally rename a milestone or open **+ Add milestone** | Optional milestone: Data protection impact assessment signed (any date this month) | Teams own the plan: AI proposals are marked until a person edits them |
| 9 | 2 · IT owner | On the first milestone, enter evidence, click **Mark done and notify** | Evidence: Sign-in fields and retention period approved by the HSE and data protection leads | Stakeholder notice built from a fixed template (Power Automate to Teams or Outlook in production) |
| 10 | 7 · Leadership overview | Click the new request's row | None | Every request: tiles, pipeline, RAG, overdue, decisions; the row opens the full record and its audit history |
| 11 | 2 · IT owner | On **CR-013** (Teams calling, all milestones met), click **Draft closeout review with AI**, read it, then **Confirm and close request** | None | AI drafts from facts on the record only (milestone dates, evidence, logged risks): it spots the late milestone and turns the logged risk into a lesson. The owner confirms |
| 12 | 8 · Monthly review | Scroll; optionally **Print or save as PDF** | None | Status, decisions, overdue actions, milestones met and closures for the month, all calculated from the register; no AI summary. Production: scheduled Power BI report |

## Talking points

- **Rules before models:** owner, priority, routing, milestone dates and RAG are rules in `config/change.yaml`.
- **Anchored AI:** the model only drafts; categories and levels must come from fixed lists; each risk must quote the request word for word or it is dropped.
- **People decide:** AI drafts stay marked until the owner confirms; boards see only confirmed content.
- **Enterprise path:** roles are named after Entra ID groups; register to Dataverse or SharePoint; notices via Power Automate; overview in Power BI; model via Azure OpenAI in the tenant.

# Demo walk-through: one request from idea to first milestone

Example: **Digital visitor sign-in for the site gatehouse** (synthetic). Offline, the AI step uses a fixed reply behind
the same model interface the live call uses (`src/kit/change/draft.py`); with an Azure OpenAI key the same code calls the model.

Before starting: click **Reset demo** in the header.

| # | Viewing as | Do | Input to use | What to point out |
|---|---|---|---|---|
| 1 | 1 · Requester | Click **Fill walk-through example**, then **Submit request** | Title: Digital visitor sign-in for the site gatehouse. Description: Visitors and contractors sign a paper book at the gatehouse. The book is hard to search during an evacuation and holds personal data with no retention rule. Replace it with tablet sign-in linked to each visitor's induction record. Work area: IT. Type: New project. Impact: High. Urgency: Medium. Goal: Company: safe, reliable operations at every site | Browser checks every field. Owner (IT owner) and priority (high) are set **by rule**. The AI drafts the impact assessment and two risks at once, each with a source quote; the request is pinned at the top for every role |
| 2 | 2 · IT owner (press **Switch**) | Read the draft; open **+ Add risk**; then **Confirm for the board** | Risk: Gatehouse staff not trained before go-live. Category: People. Likelihood: Medium. Impact: Medium. Mitigation: Train each shift in the week before go-live (lesson from CR-011) | AI drafts, a person confirms. Until then the board cannot approve |
| 3 | 3 · Decision Board approver | **Approve** | Notes: Proceed to scoping. | Approve was blocked before step 2. Return and reject need a reason |
| 4 | 4 · Project Board approver | **Approve** | Notes: Budget agreed; tablets from existing IT stock. | Decisions build up on the record |
| 5 | 5 · Quarterly Tech Board approver | **Approve** | Notes: Schedule for Q1. | Request moves to change management |
| 6 | 2 · IT owner | **Create milestones from template** | None | Milestone names from the new-project template; dates **by rule**, not by the model |
| 7 | 6 · IT team member | Under "Break a milestone into tasks", add two tasks to **Design agreed** | Task 1: Agree retention period with the data protection lead (any date this month). Task 2: Mount tablet at the gatehouse (any date this month) | Teams break milestones into tasks themselves |
| 8 | 6 · IT team member | On the task board, set task 1 to **Done**; on task 2 choose **Hand to… Site** | None | Hand-off to another work area |
| 9 | 6 · Site team member | Set "Mount tablet at the gatehouse" to **Done** | None | The handed task is on Site's board |
| 10 | 2 · IT owner | On **Design agreed**, enter evidence, click **Mark done and notify** | Evidence: Sign-in fields and retention period approved by the HSE and data protection leads | Stakeholder notice built from a fixed template (Power Automate to Teams or Outlook in production) |

## Talking points

- **Rules before models:** owner, priority, routing, milestone dates and RAG are rules in `config/change.yaml`.
- **Anchored AI:** the model only drafts; categories and levels must come from fixed lists; each risk must quote the request word for word or it is dropped.
- **People decide:** AI drafts stay marked until the owner confirms; boards see only confirmed content.
- **Enterprise path:** roles are named after Entra ID groups; register to Dataverse or SharePoint; notices via Power Automate; overview in Power BI; model via Azure OpenAI in the tenant.

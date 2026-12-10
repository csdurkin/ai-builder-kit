#SEED.PY
#Purpose: Load 13 synthetic change requests into the store so every view has data: at least one per stage, all four
#   work areas, every request type, green, amber and red delivery, plus returned, rejected and closed requests.
#   Dates are relative to the day it runs, so overdue and RAG stay meaningful.
#Run: make seed   (writes results/state/store/changes.json; replaces any earlier seed)
#Preliminary: SYNTHETIC SAMPLE. Invented names and projects; not enfinium data.
#Authorship: drafted by Claude; reviewed by Connor.
# SOURCE: NEW (kit)

from __future__ import annotations

from datetime import date, timedelta

from kit.change.model import (Approval, ChangeRequest, Milestone, Reference, Risk, Task, apply_intake_rules,
                              milestones_from_template)

KIND = "changes"


def build(today: date | None = None) -> list[ChangeRequest]:
    today = today or date.today()
    d = lambda n: today + timedelta(days=n)                                  # noqa: E731
    ok = lambda board, who, n, note=None: Approval(board=board, approver=who, decision="approved",  # noqa: E731
                                                   date=d(n), notes=note)
    out: list[ChangeRequest] = []

    def add(**kw) -> ChangeRequest:
        cr = ChangeRequest(**kw)
        if cr.stage != "idea_submitted":
            apply_intake_rules(cr)
        out.append(cr)
        return cr

    # 1. Just submitted: only the form fields exist
    add(id="CR-001", title="Self-service password reset for site laptops",
        description="Site staff wait up to a day for IT to reset locked laptop passwords. Add self-service reset.",
        requester="Requester", work_area="IT", type="new_project", impact="medium", urgency="medium",
        created_at=d(-1))

    # 2. Decision Board: assessed, AI drafts awaiting the owner's confirmation; a related risk item is shown to the board
    add(id="CR-002", title="Move file shares to a managed document system",
        description="Team file shares have no version history or retention rules. Move active folders to a managed document system.",
        requester="Requester", work_area="IT", type="change", impact="high", urgency="medium",
        linked_goal="Company: modern, secure IT estate", stage="decision_board",
        impact_assessment="Affects all office staff. Improves version control and retention. Needs folder owners to tidy content first.",
        risks=[Risk(risk="Folders migrated with broken permissions", category="data_security", likelihood="medium",
                    impact="high", mitigation="Permission report signed off by folder owners before each move")],
        references=[Reference(field="impact_assessment", source="CR-002 description",
                              quote="Team file shares have no version history or retention rules")],
        ai_drafted=["impact_assessment", "risks"], related_items=["CR-009"], created_at=d(-12))

    # 3. Project Board: one approval so far
    add(id="CR-003", title="Single intake form for all technology requests",
        description="Requests reach IT and PMO by email, Teams and in person. Replace them with one intake form and register.",
        requester="Requester", work_area="PMO", type="new_project", impact="high", urgency="high",
        linked_goal="Divisional: retire unsupported spreadsheets and paper processes by Q2 2027", stage="project_board",
        impact_assessment="Affects everyone who raises a technology request, and the IT and PMO teams who triage them.",
        risks=[Risk(risk="Staff keep emailing requests", category="people", likelihood="high", impact="medium",
                    mitigation="Auto-reply to the old mailbox pointing to the form")],
        confirmed_by="Decision Board approver", approvals=[ok("decision_board", "Project Board approver", -6, "Proceed to scoping")],
        created_at=d(-20))

    # 4. In delivery, RED: pilot milestone and one task overdue (the worked example)
    cr4 = add(id="CR-004", title="Replace legacy shift handover spreadsheet with a digital log",
              description="Shift handovers at the site are recorded in a shared spreadsheet that locks when two people edit it. Move to a digital log with structured fields.",
              requester="Requester", work_area="IT", type="new_project", impact="high", urgency="high",
              owner="IT owner", linked_goal="Divisional: retire unsupported spreadsheets and paper processes by Q2 2027",
              stage="in_delivery", confirmed_by="IT owner",
              impact_assessment="Affects about 40 operators across four shifts. Reduces handover errors and lost entries.",
              risks=[Risk(risk="Operators revert to the spreadsheet", category="people", likelihood="medium",
                          impact="high", mitigation="Retire the spreadsheet on go-live day")],
              approvals=[ok("decision_board", "Decision Board approver", -87, "Proceed to scoping"),
                         ok("project_board", "Project Board approver", -69, "Budget agreed"),
                         ok("quarterly_tech_board", "Quarterly Tech Board approver", -51, "Scheduled for this quarter")],
              created_at=d(-93), updated_at=d(-9))
    cr4.milestones = [
        Milestone(name="Pilot on one shift", owner="IT owner", due=d(-10), status="in_progress", tasks=[
            Task(title="Configure log fields", assignee="IT team member", work_area="IT", due=d(-20), status="done"),
            Task(title="Train pilot shift", assignee="Site owner", work_area="Site", due=d(-12))]),
        Milestone(name="Go-live on all shifts", owner="IT owner", due=d(36))]

    # 5. People lane, in delivery, AMBER: next milestone due within 14 days, not started
    cr5 = add(id="CR-005", title="Digital new-starter checklist",
              description="New-starter tasks are tracked on a paper checklist passed between HR, IT and line managers.",
              requester="HR owner", work_area="HR", type="change", impact="medium", urgency="medium",
              linked_goal="HR: simpler self-service for staff", stage="in_delivery", confirmed_by="HR owner",
              approvals=[ok("decision_board", "Decision Board approver", -40), ok("project_board", "Project Board approver", -30),
                         ok("quarterly_tech_board", "Quarterly Tech Board approver", -21)],
              created_at=d(-45))
    cr5.milestones = [
        Milestone(name="Change plan approved", owner="HR owner", due=d(-5), status="done",
                  readiness_evidence=["Plan signed off by HR lead"], stakeholders_notified=True),
        Milestone(name="Change implemented", owner="HR owner", due=d(9), tasks=[
            Task(title="Create laptop request step", assignee="IT team member", work_area="IT", due=d(6))]),
        Milestone(name="Post-implementation check", owner="HR owner", due=d(23))]

    # 6. Site (EAM) lane, in delivery, RED: task handed to IT is overdue
    cr6 = add(id="CR-006", title="Link maintenance work orders to spare parts stock",
              description="Engineers cannot see spare parts stock when raising work orders in the asset management system.",
              requester="Site owner", work_area="Site", type="change", impact="high", urgency="medium",
              linked_goal="Site: reduce unplanned downtime", stage="in_delivery", confirmed_by="Site owner",
              approvals=[ok("decision_board", "Decision Board approver", -60), ok("project_board", "Project Board approver", -50),
                         ok("quarterly_tech_board", "Quarterly Tech Board approver", -35)],
              created_at=d(-65))
    cr6.milestones = [
        Milestone(name="Change plan approved", owner="Site owner", due=d(-28), status="done",
                  readiness_evidence=["Plan approved at site meeting"], stakeholders_notified=True),
        Milestone(name="Change implemented", owner="Site owner", due=d(4), status="in_progress", tasks=[
            Task(title="Build stock lookup integration", assignee="IT team member", work_area="IT", due=d(-3),
                 status="in_progress")]),
        Milestone(name="Post-implementation check", owner="Site owner", due=d(18))]

    # 7. Returned by the Decision Board for missing information
    add(id="CR-007", title="New reporting tool for IT tickets",
        description="IT wants better reporting on ticket volumes and resolution times across all sites.",
        requester="IT team member", work_area="IT", type="new_project", impact="low", urgency="low",
        stage="decision_board", status="returned",
        approvals=[Approval(board="decision_board", approver="Decision Board approver", decision="returned", date=d(-2),
                            notes="Add expected users and current reporting cost")],
        created_at=d(-9))

    # 8. People lane, rejected at the Project Board
    add(id="CR-008", title="Bespoke staff recognition app",
        description="Build an in-house app for staff to recognise colleagues' good work.",
        requester="Requester", work_area="HR", type="new_project", impact="low", urgency="low",
        stage="project_board", status="rejected",
        approvals=[ok("decision_board", "Decision Board approver", -25),
                   Approval(board="project_board", approver="Project Board approver", decision="rejected", date=d(-14),
                            notes="Existing HR platform already offers this")],
        created_at=d(-30))

    # 9. Technical risk scoring 9: escalated straight to the Quarterly Tech Board
    add(id="CR-009", title="Unsupported operating system on control room PCs",
        description="Four control room PCs run an operating system that no longer receives security updates.",
        requester="IT owner", work_area="IT", type="technical_risk", impact="high", urgency="high",
        linked_goal="Company: modern, secure IT estate", confirmed_by="IT owner",
        impact_assessment="Affects control room operations at one site. An exploit could disrupt plant monitoring.",
        risks=[Risk(risk="Security exploit on an unpatched control room PC", category="technical",
                    likelihood="high", impact="high", mitigation="Isolate from the office network until upgraded")],
        created_at=d(-4), stage="idea_submitted")
    apply_intake_rules(out[-1])

    # 10. Tech debt: skips the boards, in change management with template milestones (GREEN once started)
    cr10 = add(id="CR-010", title="Retire duplicate asset spreadsheets",
               description="Three spreadsheets hold overlapping asset data that now lives in the asset management system.",
               requester="Requester", work_area="IT", type="tech_debt", impact="medium", urgency="low",
               linked_goal="Divisional: one source of truth for asset and maintenance data", confirmed_by="IT owner",
               stage="change_management",
               created_at=d(-6))
    cr10.milestones = milestones_from_template(cr10, start=d(-5))
    cr10.milestones[0].status = "in_progress"

    # 11. Site lane, closed with a closeout review
    add(id="CR-011", title="Digital permit-to-work log",
        description="Permits to work were logged on paper at the gatehouse and re-typed weekly.",
        requester="Site owner", work_area="Site", type="new_project", impact="high", urgency="high",
        linked_goal="Company: safe, reliable operations at every site", stage="closed", confirmed_by="Site owner",
        approvals=[ok("decision_board", "Decision Board approver", -200), ok("project_board", "Project Board approver", -185),
                   ok("quarterly_tech_board", "Quarterly Tech Board approver", -170)],
        milestones=[Milestone(name="Go-live", owner="Site owner", due=d(-60), status="done",
                              readiness_evidence=["Gatehouse staff trained"], stakeholders_notified=True)],
        closed_at=d(-20), closeout_review="Delivered two weeks late. Re-typing eliminated. Lesson: train gatehouse staff before go-live.",
        created_at=d(-210))

    # 12. IT change, closed
    add(id="CR-012", title="Multi-factor sign-in for remote access",
        description="Remote access used passwords only. Add multi-factor sign-in for all remote users.",
        requester="Requester", work_area="IT", type="change", impact="high", urgency="high",
        linked_goal="Company: modern, secure IT estate", stage="closed", confirmed_by="IT owner",
        approvals=[ok("decision_board", "Decision Board approver", -120), ok("project_board", "Project Board approver", -110),
                   ok("quarterly_tech_board", "Quarterly Tech Board approver", -100)],
        milestones=[Milestone(name="Change implemented", owner="IT owner", due=d(-45), status="done",
                              stakeholders_notified=True)],
        closed_at=d(-30), closeout_review="All remote users enrolled. Two support calls per day in week one, then none.",
        created_at=d(-125))

    # 13. All milestones met, ready for the owner to close (demo of the AI-drafted closeout)
    add(id="CR-013", title="Replace site office desk phones with Teams calling",
        description="Desk phones at two site offices are out of support. Move staff to Teams calling with headsets.",
        requester="Requester", work_area="IT", type="change", impact="medium", urgency="medium",
        linked_goal="Company: modern, secure IT estate", stage="in_delivery", confirmed_by="IT owner",
        impact_assessment="Affects about 30 office staff at two sites. Removes unsupported hardware.",
        risks=[Risk(risk="Calls drop on weak site Wi-Fi", category="technical", likelihood="medium", impact="medium",
                    mitigation="Survey Wi-Fi before go-live and add access points")],
        approvals=[ok("decision_board", "Decision Board approver", -80), ok("project_board", "Project Board approver", -70),
                   ok("quarterly_tech_board", "Quarterly Tech Board approver", -60)],
        milestones=[
            Milestone(name="Change plan approved", owner="IT owner", due=d(-50), done_on=d(-50), status="done",
                      readiness_evidence=["Plan approved by IT lead"], stakeholders_notified=True),
            Milestone(name="Change implemented", owner="IT owner", due=d(-20), done_on=d(-13), status="done",
                      readiness_evidence=["Both offices on Teams calling; old phones collected"], stakeholders_notified=True),
            Milestone(name="Post-implementation check", owner="IT owner", due=d(-5), done_on=d(-6), status="done",
                      readiness_evidence=["Call quality survey: 27 of 30 staff satisfied"], stakeholders_notified=True)],
        created_at=d(-85))
    return out


def seed(store, today: date | None = None) -> list[str]:
    """Replace the changes kind in the store with the seed set."""
    path = store._file(KIND)
    if path.exists():
        path.unlink()
    return [store.add(KIND, cr.model_dump(mode="json")) for cr in build(today)]


def main() -> None:
    from kit.change.model import ChangeRequest, overdue, rag
    from kit.core.config import load_settings
    from kit.core.storage import Store
    store = Store(load_settings().state_dir / "store")
    ids = seed(store)
    today = date.today()
    print(f"Seeded {len(ids)} change requests into {store._file(KIND)}\n")
    print(f"{'id':7} {'area':5} {'type':15} {'stage':21} {'status':9} {'RAG':6} overdue")
    for rec in store.list(KIND):
        cr = ChangeRequest(**rec)
        print(f"{cr.id:7} {cr.work_area:5} {cr.type:15} {cr.stage:21} {cr.status:9} {rag(cr, today) or '-':6} "
              f"{len(overdue(cr, today))}")


if __name__ == "__main__":
    main()

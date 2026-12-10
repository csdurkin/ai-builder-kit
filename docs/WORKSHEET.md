# Problem worksheet (fill in at 13:00)

A scaffold for thinking, not a script. Fill the blanks, tick the boxes, keep to the time boxes.

| Time | Section |
|---|---|
| 13:00 to 13:15 | 1 to 3: understand, ask, choose |
| 13:15 to 13:30 | 4 to 6: shape, rules, cases |
| 13:30 to 14:30 | 7: build |
| 14:30 to 14:45 | 8: risks, check scores |
| 14:45 to 15:00 | 9 to 10: demo and landing story |

---

## 1. Understand the problem (5 min)

| Question | Answer |
|---|---|
| Who has the problem (role, team, site)? | |
| What do they do today, step by step? | |
| Where does time or money go? | |
| How often does it happen (a day, a week)? | |
| What does "fixed" look like? One number. | |
| What data exists (documents, tables, emails, forms)? | |
| Who must sign off before anything changes? | |

Problem in one sentence: ______________________________________________

## 2. Clarifying questions to ask them (5 min)

- [ ] Who is the user, and who is the decision-maker?
- [ ] What does a good answer look like? Can you show me one?
- [ ] What must never happen (wrong figure, leaked data, unsafe advice)?
- [ ] Is a human always in the loop, or can it act on its own?
- [ ] Which systems would it sit beside (SharePoint, Teams, Outlook, ERP)?
- [ ] How will we know it worked in a month?

Answers: ______________________________________________

## 3. Pick the nearest plugin (5 min)

| If the problem is... | Start from | Tab |
|---|---|---|
| Finding answers in documents and policies | `ask_docs` | Ask the documents |
| Re-typing fields from notes, invoices, reports | `extract` | Extract fields |
| Questions about numbers in a table | `table_qa` | Ask the data |
| A form or request that needs checking and routing | `workflow` | Digitise a process |
| Many updates rolled into one view | `portfolio` | Project rollup |
| Sorting or routing incoming messages | `triage` | Triage the inbox |
| Making sense of free-text comments | `themes` | Comment themes |

Chosen: __________  Why: ______________________________________________

## 4. Inputs and outputs (5 min)

| | Fill in |
|---|---|
| Input (form fields, file, text) | |
| Output fields | |
| Which standard fields? (answer, citations, fields, confidence, flags, label, value, rows, chart, code) | |
| Sample data: real, or synthetic I make now? | |

## 5. What code owns and what the AI does (5 min)

| Plain code owns (rules, limits, safety) | The AI does (reading, judging, writing) |
|---|---|
| | |
| | |
| | |

Rule of thumb: anything with a legal, safety or money threshold goes in code, not the prompt.

## 6. Eval cases first (5 min)

Write these into `<plugin>.cases.yaml` before building.

| # | Input | Expected | Kind (answer, abstain, refuse) |
|---|---|---|---|
| 1 | | | answer |
| 2 | | | answer |
| 3 | | | abstain |
| 4 | | | refuse or edge case |
| 5 | | | |

## 7. Build plan (60 min)

- [ ] 13:30 Copy the nearest plugin; rename NAME, TITLE, DESCRIPTION, RANK
- [ ] 13:40 Input and Output models; prompt; rules in code
- [ ] 13:55 `mock_reply` so it runs offline; `make eval PLUGIN=<name>`
- [ ] 14:10 Switch to the real model (`.env`); run the cases; fix the worst failure
- [ ] 14:25 Tidy the VIEW; load samples for the Example buttons
- [ ] 14:30 Stop building. Commit.

Fallback if stuck at 14:10: demo on the mock and explain the real-model step.

## 8. Risks and safeguards (10 min)

| Risk | Guard in the build |
|---|---|
| Invents an answer | Answers only from given sources; fixed abstain phrase |
| No evidence | Citation or quote checked against the source |
| Wrong action taken | Rules and limits in code; flags for a person to check |
| Bad data in | Schema validation; required fields flagged |
| Cost or misuse | Rate limit, spend cap, refusal phrase |
| Personal data | ______________________ |

Scores after the real run: accuracy ____ safety ____ cost per case ____

## 9. Demo (3 minutes; see DEMO_SCRIPT.md)

- [ ] The problem, in their words (20 s)
- [ ] Live run on one example (40 s)
- [ ] A flag or an abstain: it knows its limits (30 s)
- [ ] Eval scores, and one failure kept on purpose (30 s)
- [ ] How it lands here (30 s)
- [ ] Next steps (20 s)
- [ ] Say once: "The kit was prepared in advance; this plugin was built today."

## 10. How it would land on the Microsoft stack

| Piece today | Would become |
|---|---|
| The page | Copilot Studio agent or a Teams tab |
| The workflow steps | Power Automate flow, with approval in Teams or Outlook |
| The model | Azure OpenAI in their tenant |
| The documents | SharePoint as the source |
| The evals | The same cases run before every change |

First step to make it real: ______________________________________________
Who owns it: ______________  What I would need from them: ______________

# Prototype changes from the client feedback

Changes we could make in the prototype right away, before the reply goes out.
The feedback and our replies are in the doc "Console prototype: client feedback"
(https://claude.ai/artifact/Xzi1Ewx5etEvQ8qn8Fvucj). The numbers below are the
feedback numbers in that doc. Entries are added as each feedback is reviewed.

Tick an entry once it is built and checked in the browser.

In the doc, the reply to each feedback listed here ends with "Changes now live
in prototype" in red. That line is only true once the entry is ticked, so every
entry must be ticked (or the line removed from its reply) before the reply is sent.

## Frameworks

- [x] **Feedback 2: type "Delete" to delete a framework.** Built and browser-checked 2026-11-30.
  The confirm dialog gets a text field, and "Delete framework" stays disabled
  until the word "Delete" is typed. Today it is a plain confirm dialog.
  - Where: `frontend/src/app/admin/frameworks/page.tsx` (the dialog at line 177).
  - "Delete version" on the version page gets the same field (user, 2026-11-30).
    Shared field: `frontend/src/components/app/confirm-word.tsx`. The word is
    case-sensitive ("delete" does not enable the button); the field is cleared
    when the dialog is reopened.
  - Unchanged: a framework still can't be deleted while requirements are linked
    to its clauses.

## Control library

- [x] **Feedback 7: find controls by framework (GDPR, NIST).** Built and browser-checked 2026-11-30.
  A framework filter next to the search field: choosing a framework shows the
  controls with at least one requirement linked to it. The filter combines with
  the domain selection and the search text. The search field itself is not
  changed: it keeps matching control code and title only.
  - Where: `frontend/src/app/admin/library/page.tsx` (the `visible` filter, and
    the filter control beside the search field). No backend change: each control
    in the list already carries its framework codes (`ControlSummary.frameworks`);
    framework names come from `/frameworks`.
  - One framework at a time ("All frameworks" or one). Lists every framework,
    also ones without a published version. With a search or framework chosen and
    nothing matching, the list says "No matching controls".
  - The user first asked for the filter only in the clause picker, then said the
    control library should get it as well (2026-11-30).

- [x] **Feedback 12: clause picker shows every clause of a chosen framework.** Built and browser-checked 2026-11-30.
  The "Map clause" picker on a requirement gets a framework selector; the clause
  list below it shows the clauses of the selected framework. Both lists are
  searchable. Today the picker loads at most 40 clauses sorted by framework
  code, so before typing only the first framework or two appear, and the search
  matches clause number and title only.
  - Where: `ClausePicker` in `frontend/src/components/library/control-editor.tsx`;
    `GET /frameworks/clauses/search` in `backend/app/api/frameworks.py` already
    takes `framework_id`, but its `limit` is capped at 100 and one framework has
    up to 123 linkable clauses, so the cap has to go up for a chosen framework.
  - Unchanged: heading clauses that can't be assessed stay hidden.
  - As built: the selector lists only frameworks with a published version; with
    one chosen, the picker lists all its assessable clauses of the published
    version (endpoint `limit` up to 1000 when `framework_id` is given, still 100
    across all frameworks). "All frameworks" keeps the first 40 and says to choose
    a framework to see them all. Checked: GDPR 99/99, ISO 27001 123/123.

- [x] **Feedback 13: "Earlier imports" shows the 15 most recent.** Built 2026-11-30 (one-line backend change).
  The list on the import page shows the newest 15 instead of the newest 50.
  Older imports stay stored; they are just not listed.
  - Where: `list_imports` in `backend/app/api/library_import.py` (`.limit(50)`).
  - Unchanged: the list still counts every upload, also previews that were never
    applied.

## Assessments

- [x] **Feedback 14: regenerating questions keeps hand-written ones.** Built, tested and browser-checked 2026-11-30.
  - "Regenerate all questions" keeps questions added by hand (origin `manual`)
    and the requirements chosen for them. It replaces only what the AI wrote.
  - A confirmation first, saying how many questions will be replaced.
  - An AI question the admin edited (origin `ai_generated_edited`) is replaced
    too, and the confirmation says how many edited questions will be lost.
    (My proposal; the user answered "ok" to it on 2026-11-25.)
  - "Rewrite affected domain questions" never overwrites a hand-written
    question. Today it rewrites whichever question is first in the domain.
  Today "Regenerate all questions" deletes every question in the draft with no
  confirmation.
  - Where: `generate` in `backend/app/services/question_gen.py` (the delete in
    mode `all`, and the "first question" pick in mode `uncovered`); the menu
    item and the coverage card button in
    `frontend/src/app/admin/assessments/[versionId]/page.tsx`.
  - Not in this entry: editing a question's text makes the AI re-pick its
    requirements, which drops hand-picked ones (`edit_question` in
    `backend/app/api/assessments.py`). Seen while reading the code; not reported
    by the client.
  - Check against the client's video when it arrives: the cause was read from
    the code, not reproduced.
  - As built: in both modes the AI question of a domain covers only the
    requirements no hand-written question covers; a domain fully covered by hand
    gets no AI question. The AI is told it writes for part of the domain
    (`GenerateQuestionIn.part_of_domain`), so the question stays on those
    requirements. Tests: `backend/tests/test_question_gen.py`.

- [x] **Feedback 15: regenerate one question at a time.** Built, tested and browser-checked 2026-11-30.
  - A "Regenerate" entry in each question's menu, next to Edit, Adjust
    requirements and Delete.
  - It rewrites only that question's text and help text, for the requirements
    currently linked to it. The links stay; no other question changes.
  - It runs on the spot (a few seconds), like the AI tagging when a question is
    added. No background job.
  - Offered on hand-written questions too, with a confirmation, because it
    replaces the admin's own text. (My proposal; the user answered "ok" to it
    on 2026-11-25.)
  - No preview: the new text replaces the old one directly. A side-by-side
    accept or discard step is a note for the real app only.
  - Where: a new endpoint next to `edit_question` in
    `backend/app/api/assessments.py`; a single-question function in
    `backend/app/services/question_gen.py` that reuses `_generate_for` with a
    scope narrowed to the question's requirements; the question menu in
    `frontend/src/app/admin/assessments/[versionId]/page.tsx`.
  - Origin label: unchanged after regenerating (user, 2026-11-30: not needed now,
    to look at when it becomes relevant). So a regenerated hand-written question
    stays "Manual" and is still kept by "Regenerate all".
  - No linked requirements: "Regenerate" is disabled ("link requirements
    first"); the endpoint answers 409.
  - As built: `POST /assessments/questions/{id}/regenerate`,
    `question_gen.regenerate_question`. The confirmation is also shown for
    "AI · edited" questions (they hold an admin's wording too); plain AI
    questions regenerate without asking.

## Waiting on the client

- **Feedback 11** (action items and risks proposed by AI during the assessment):
  still under discussion on their side. The reply asks them for the fields an
  action item and a risk need; having the AI propose them comes after those
  details are final. Nothing to change until they answer.
  For our own reference (not in the reply): the prototype already does both. It
  adapts templates where a requirement has them, and writes its own items where
  it has none (`backend/app/services/outputs.py`, `generate`).

## Agreed, not built in the prototype

- **Feedback 9** (asterisk on mandatory fields): the reply is "Agreed"; the
  prototype is not changed.
- **Feedback 10** (multi-language as on the console): the real app keeps the
  console's English and German; the prototype stays English only.

## Removed from the doc

- **Feedback 16** ("In general it looks really good", where they stopped) and
  **feedback 17** (what can be done after 15.12.), with its "Timing" heading:
  removed from the doc on 2026-11-25 at the user's request. The doc now ends
  with feedback 15.

## Not answered for now

- **Feedback 8** (full text search): no reply in the doc for now, and nothing
  built in the prototype.

## No change needed

- **Feedback 1** (frameworks hold structure only, no controls): answered in the reply.
- **Feedback 3** (master data layout from staging): the real app keeps the staging
  screens; the prototype's master data page is not changed.

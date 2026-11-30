# Framework handling: the model and flow verified in the TrustUp prototype

A developer-to-developer reference for the FHNW team. We built a functional prototype of
TrustUp and used it to work out, and confirm with CISS, how frameworks should ideally be
handled: how a framework enters the system, what is stored for it, how requirements map to
it, and how that carries into assessments. This document records that behaviour and the
fields behind it, and states what we expect from the AI service so the API can be built to
match.

Section 4 is the part that asks something of FHNW. The prototype calls the parser once and
waits for the result; the job, polling and result shapes in 4.1 are the form we would like
for the real app.

---

## 1. Model at a glance

```
Framework -> Version -> Clause (tree)
                           ^
Requirement version -------+   (many-to-many mapping)
```

Decision: mappings are at **requirement** level, not control level, because the requirement
is the unit we evaluate and score. A control reaches several frameworks through its
requirements. Frameworks are reference data only; they are never assessed directly.

---

## 2. Data model (prototype)

### Framework (the standard itself)

| Field | Type | Why |
|---|---|---|
| `id` | uuid, primary key | Internal key that versions point to. |
| `code` | text, unique, `^[A-Z0-9][A-Z0-9_-]*$` | Short stable key used in imports and exports: `ISO-27001`, `NIST-CSF`. Never changes. |
| `name` | text | Display name. |
| `publisher` | text, optional | NIST, ISO/IEC, European Union. Shown to admins. |

### Framework version (one edition)

| Field | Type | Why |
|---|---|---|
| `id` | uuid, primary key | Internal key that clauses point to. |
| `framework_id` | FK → `framework.id`, on delete cascade | The framework this edition belongs to. |
| `version` | int, unique per framework (`framework_id`, `version`) | Internal order: 1, 2, 3. |
| `version_label` | text | The edition as people say it: `2.0`, `2022`, `2016/679`. |
| `status` | `draft` / `published` / `deprecated` | Only one `published` version per framework. A new version starts as a draft. |
| `source_storage_key` | text, optional | The uploaded source document (kept so we can re-parse). |
| `parse_status` | `none` / `pending` / `processing` / `done` / `failed` | State of the AI parse of the source. |
| `parse_error` | text, optional | Why a parse failed, shown to the admin. |
| `published_at`, `published_by` | timestamp; FK → `app_user.id`, optional | Who made it live and when. |

Why versions: ISO 27001:2013 and 2022 are different clause lists. Published control
versions never change, so a mapping to a 2013 clause must keep working after 2022 arrives.

### Framework clause (one point of the standard)

| Field | Type | Why |
|---|---|---|
| `id` | uuid, primary key | Internal key that mappings and child clauses point to. |
| `framework_version_id` | FK → `framework_version.id`, on delete cascade | The edition this clause belongs to. |
| `ref` | text, unique per version (`framework_version_id`, `ref`) | The identifier **exactly as the standard writes it**: `A.5.15`, `PR.AA-01`, `Art. 32`. Always text, never a number (`5.3` and `A.5.3` are different clauses). |
| `title` | text | Short title; for clauses without a title, the statement. |
| `description` | text, optional | Longer text. **Empty for copyrighted standards** (ISO): we store refs and titles only. |
| `parent_id` | FK → `framework_clause.id` (same table), optional, on delete cascade | Builds the tree: function > category > subcategory, chapter > section > article. |
| `level` | int | Depth in the tree, 0 = top. Derived from the parent. |
| `sort_order` | int | Document order, so the tree reads like the source. |
| `is_assessable` | bool | `false` for grouping headings (chapters, functions, categories). Only assessable clauses can be mapped to and counted in coverage. |

### Requirement to clause mapping

| Field | Type | Why |
|---|---|---|
| `requirement_version_id` | FK → `requirement_version.id`, on delete cascade; part of the primary key | Mappings belong to a requirement version, so they freeze with it when published. |
| `framework_clause_id` | FK → `framework_clause.id`, on delete cascade; part of the primary key | The clause. The primary key (`requirement_version_id`, `framework_clause_id`) means a requirement version links to a clause at most once. |
| `source` | `manual` / `ai_suggested` / `ai_confirmed` | Who proposed the link. AI proposes, a human confirms. Imported client mappings (678) are stored as `ai_suggested`. In the prototype nothing sets `ai_confirmed` yet. |

## 3. Flow

### 3.1 Add a framework (Super Admin)

1. Create the framework: code, name, publisher.
2. Upload a source document for a new version, plus a version label. Accepted: PDF, DOCX,
   XLSX, CSV, Markdown, text; max 30 MB; the file content is checked against its type.
3. A **draft** version is created with `parse_status = pending` and a background job calls
   the AI parser. The UI polls until it is `done` or `failed`.
4. The AI returns a clause tree. We store it in the draft.
5. The admin **reviews and edits** the draft: remove anything that is not a real clause,
   correct titles, switch grouping headings to not assessable. Changes save immediately.
   The admin can **re-parse** from the same file (replaces all clauses of the draft).
6. **Publish.** Allowed only when parsing is finished and there is at least one clause.
   The previously published version becomes `deprecated`.

Rules: one draft per framework at a time; a draft can be discarded.

### 3.2 Map requirements to clauses (Super Admin, in the control library)

- A requirement picks clauses from **published, assessable** clauses only, through a picker
  that searches by ref or title and can be limited to one framework. (Feedback 12 asks for
  a per-framework clause list in that picker.)
- Mapping happens while editing a **draft** control version. Once published, the mapping is
  frozen with it. A new control version copies and may change the mappings.
- Bulk path: the control workbook has a `clauses` column written as `FRAMEWORK:ref`
  (`ISO27001:A.5.15`), several separated by `;`. On import an unknown framework, a
  framework without a published version, or an unknown ref **blocks the whole import** and
  suggests the closest match. Nothing is created automatically.

### 3.3 Use in assessments and runs

- When an assessment is published, a **snapshot** copies the framework versions, **all
  clauses of each**, and the mappings used by its requirements. Later edits to the library
  or to frameworks cannot change a running assessment.
- After a run, **framework coverage** is calculated per framework version and
  shown to the tenant and fed to the AI report.

### 3.4 Delete, deprecate

- A framework or version **cannot be deleted while any requirement version maps to one of
  its clauses**, because published control versions never change. The error says how many
  control versions are involved. The application enforces this check, not the database: the
  foreign keys cascade, so a delete that bypassed the check would remove the mappings too.
- Drafts and unused versions can be deleted; the source file is removed with them.
- Deleting a framework needs typed confirmation ("Delete") (Feedback 2, not built yet).

## 4. What we need from the AI API (FHNW)

### 4.1 Parse a framework document

In the prototype this is one call that returns the finished clause list, and our side tracks
the job status (`pending`, `processing`, `done`, `failed`). Parsing a long standard can take
minutes, so for the real app we want it as a **job**: start it, poll it, read the result. The
examples below show the shape we would like. The clause fields are the ones the prototype
already uses; the job wrapper and `stage` are what we are asking for.

#### Start the parse

`POST /framework/parse`

```json
{
  "framework_name": "NIST Cybersecurity Framework",
  "version_label": "2.0",
  "file": {
    "filename": "NIST.CSWP.29.pdf",
    "content_type": "application/pdf",
    "data_b64": "JVBERi0xLjcKJeLjz9MK..."
  }
}
```

| Field | Meaning |
|---|---|
| `framework_name` | The standard's name, as we store it. |
| `version_label` | The edition, as people say it: `2.0`, `2022`, `2016/679`. |
| `file.filename`, `file.content_type` | Original name and type. We accept PDF, DOCX, XLSX, CSV, Markdown and text, up to 30 MB. |
| `file.data_b64` | The file itself, base64, for PDFs. |
| `file.text` | For every other type we send already extracted text here instead of `data_b64`. |

The reply is immediate:

```json
{ "job_id": "9f1c2d7e-4b8a-4c55-9a0e-5d3f7a1b2c44", "status": "queued" }
```

#### Poll the job

`GET /framework/parse/{job_id}` while it runs:

```json
{
  "job_id": "9f1c2d7e-4b8a-4c55-9a0e-5d3f7a1b2c44",
  "status": "running",
  "stage": "extracting_clauses",
  "started_at": "2026-11-25T14:02:11Z",
  "updated_at": "2026-11-25T14:02:48Z"
}
```

| Field | Meaning |
|---|---|
| `status` | `queued`, `running`, `done` or `failed`. We show these as pending, processing, done and failed. |
| `stage` | `reading_document`, `extracting_clauses` or `checking_hierarchy`. Shown to the admin so a long wait is not silent. |
| `started_at`, `updated_at` | We use `updated_at` to detect a job that has stopped making progress. |

We poll about every 3 seconds. Once `status` is `done` or `failed` we stop.

#### Result

`GET /framework/parse/{job_id}` when finished:

```json
{
  "job_id": "9f1c2d7e-4b8a-4c55-9a0e-5d3f7a1b2c44",
  "status": "done",
  "result": {
    "clauses": [
      { "ref": "GV", "title": "Govern (GV)",
        "description": "The organization's cybersecurity risk management strategy, expectations, and policy are established, communicated, and monitored.",
        "parent_ref": null, "is_assessable": false },
      { "ref": "GV.OC", "title": "Organizational Context (GV.OC)",
        "description": "The circumstances surrounding the organization's cybersecurity risk management decisions are understood.",
        "parent_ref": "GV", "is_assessable": false },
      { "ref": "GV.OC-01",
        "title": "The organizational mission is understood and informs cybersecurity risk management",
        "description": null, "parent_ref": "GV.OC", "is_assessable": true },
      { "ref": "GV.OC-02",
        "title": "Internal and external stakeholders are understood, and their needs and expectations regarding cybersecurity risk management are understood and considered",
        "description": null, "parent_ref": "GV.OC", "is_assessable": true },
      { "ref": "GV.RM", "title": "Risk Management Strategy (GV.RM)",
        "description": "The organization's priorities, constraints, risk tolerance and appetite statements, and assumptions are established, communicated, and used to support operational risk decisions.",
        "parent_ref": "GV", "is_assessable": false },
      { "ref": "GV.RM-01",
        "title": "Risk management objectives are established and agreed to by organizational stakeholders",
        "description": null, "parent_ref": "GV.RM", "is_assessable": true },
      { "ref": "PR", "title": "Protect (PR)",
        "description": "Safeguards to manage the organization's cybersecurity risks are used.",
        "parent_ref": null, "is_assessable": false },
      { "ref": "PR.AA", "title": "Identity Management, Authentication, and Access Control (PR.AA)",
        "description": "Access to physical and logical assets is limited to authorized users, services, and hardware and managed commensurate with the assessed risk of unauthorized access.",
        "parent_ref": "PR", "is_assessable": false },
      { "ref": "PR.AA-01",
        "title": "Identities and credentials for authorized users, services, and hardware are managed by the organization",
        "description": null, "parent_ref": "PR.AA", "is_assessable": true }
    ]
  },
  "started_at": "2026-11-25T14:02:11Z",
  "updated_at": "2026-11-25T14:03:20Z"
}
```

The wording above is illustrative; the real list is the whole document, in order.

If the job fails, `status` is `failed` and there is no `result`:

```json
{
  "job_id": "9f1c2d7e-4b8a-4c55-9a0e-5d3f7a1b2c44",
  "status": "failed",
  "error": { "code": "unreadable_document",
             "message": "The PDF has no extractable text. Upload a text-based copy." }
}
```

We show `message` to the admin as it is, and the admin can always re-parse.

#### Clause fields

| Field | Rule |
|---|---|
| `ref` | Exactly as written in the document. Never invent one. If a grouping has no ref, derive a short stable one from its parent and position. |
| `title` | Concise; for clauses without a title, the full statement. |
| `description` | Supporting text, or `null`. |
| `parent_ref` | `ref` of the parent; `null` for top level. The parent must appear before its children. |
| `is_assessable` | `true` for points an organisation can be assessed against; `false` for pure grouping headings. |

#### Behaviour we expect

- List clauses in **document order, parents before children**.
- Include every requirement-bearing clause and every grouping heading above it.
- Leave out front matter, forewords, glossaries, bibliographies, change logs, and
  informative examples or references to other documents.
- Our side handles bad output safely: an unknown `parent_ref` becomes top level, and a
  duplicate `ref` is dropped (first wins). The API should still not rely on that.
- A failure always carries a clear message, because the admin sees it.

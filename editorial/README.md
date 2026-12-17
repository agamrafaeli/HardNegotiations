# Editorial source of truth

## Source files and generated layer

`data/characters.json` contains the sixteen stable identities M01–M08 and F01–F08, with husband/wife roles. `data/couples.json` associates each C01–C08 with its M/F pair of matching number. These are ID allocations, not invented personal details. Keep names, professions, ages, histories and protagonist flags in independent decision records. Missing values mean undecided, never an invitation to invent facts.

`data/decisions.json` is the append-only decision register. `data/corrections.json` is the cumulative **Correction Ledger**, initialized with binding correction HN-001. `data/requirements.json` lists the development attributes checked by the `missing` report; extend it deliberately as the project develops. It describes editorial completeness, not canon.

`schemas/editorial.schema.json` is a JSON Schema 2020-12 description of the assembled source object, whose keys correspond to the five JSON file stems. `tools/schema_check.py` implements the schema keywords this project uses without dependencies; it rejects unsupported schema keywords. If expanding the schema, expand and test that checker or adopt a full JSON Schema implementation. Source validation runs before semantic validation and database generation.

`schema.sql` defines the generated SQLite tables, foreign keys and temporal canon views. Source records remain the authority. The SQLite file is ignored and rebuilt, with JSON values canonicalized to avoid object-key-order conflicts. Do not commit SQLite files or maintain competing prose copies of decisions or corrections.

## Independent decisions

Every decision contains:

| Field | Meaning |
| --- | --- |
| `id` | Unique permanent uppercase identifier, e.g. D001. Never recycle it. |
| `subject` | Character ID, couple ID, or `book`, `retreat`, `husbands`, `wives`. |
| `attribute` | One independently decidable fact, such as `profession`. |
| `value` | JSON value; use `null` only for `undecided`. |
| `status` | `undecided`, `proposed`, `committed`, `rejected`, or `superseded`. |
| `provenance` | `{ "kind": "author" or "ai" or "research", "source": "precise attribution" }`. |
| `effective_from`, `effective_to` | Inclusive fictional ISO dates (`YYYY-MM-DD`), or `null` for an open bound. |
| `supersedes` | Prior decision ID or `null`; predecessor must share subject and attribute. |
| `depends_on` | Decision IDs whose changes would require reconsideration of this record. |

Keep authorial approval distinct from fictional time. `effective_*` describes when a fact holds **in the story**, not when the author approved it. Use provenance to identify the instruction, conversation, research source or approval. A committed fact requires `kind: author` with a concrete author source. Agents may only use that attribution for facts the author actually established; changing a label is not authorization.

An AI suggestion starts as `proposed` with `kind: ai`. To accept, reject, correct or retract an existing record, append a new record with a new ID and `supersedes` pointing to the old record. Do not edit the old record's value or status. An author-approved acceptance uses `committed` and the explicit approval as provenance. A `null` committed value is invalid. An `undecided` successor can record reopened uncertainty, but does not withdraw existing committed canon. Ask the author for a concrete replacement assertion when changing committed canon. If the book needs explicit retraction semantics later, add and test them before using them.

Only **committed** successors suppress committed predecessors, and only over the successor's effective interval. Proposed, undecided, rejected and superseded records are historical/non-canon records. Their status does not silently alter existing committed canon. A record's originally committed status stays intact when a successor replaces it; the temporal views derive current applicability. `superseded` is available for explicitly imported historical records but is not set by mutating existing records.

For an ordinary career transition, use nonoverlapping effective periods; no supersession is needed if both facts remain true in their respective periods. When revising an earlier assertion, a successor overrides it only where their intervals overlap. Earlier canon remains in force outside that overlap, including through transitive successor chains. If a correction changes interval boundaries, explicitly supersede the old assertion over every span that needs replacement. Do not interpret an open-ended fact as evidence of a specific date.

Two active committed values for the same subject and attribute cannot differ during overlapping periods. Use one structured value for genuinely simultaneous roles instead of contradictory competing assertions. `active_decisions` and `active_corrections` expose nonoverlapping fragments of each record's surviving period; a source ID can consequently appear in more than one result row. The raw tables preserve all original records and periods.

## Initial canon and remaining decisions

The independent initial decisions preserve the title, historical period (October 2002–October 2027), self-organized retreat attended by the husbands, husbands' age range and professional context, sectors, minimum female protagonist share, marriage-negotiation themes, and eight Israeli couples. Their authoritative values and provenance are in `data/decisions.json`. The retreat's 2030 year is author-proposed rather than committed because it is provisional. Individual character details are now recorded as working proposals; actual financial circumstances and the timing of negotiations remain unassigned.

The age range is stored as `husbands.age_range_at_retreat`. Record individual retreat ages under `age_at_retreat`, not timeless `age`; date-specific birth information belongs in `birth_date`. The checker compares committed male ages and `career_sector` values against applicable group limits. It checks `protagonist` boolean flags against the female fraction at each snapshot, rejecting a partial cast only if even its best possible completion cannot satisfy the quota. Unfinished flags appear in the `missing` report; no women or men are automatically designated protagonists.

## Correction Ledger

Each correction has a permanent ID, exact author statement, status, provenance, fictional effective bounds and `supersedes`. Its `subjects` specify affected entities; `forbids` contains an attribute and JSON value pattern. Preserve the complete cumulative ledger. Change a binding correction only through an explicitly author-approved successor.

HN-001 applies to all eight couples throughout the timeline. For structured financing facts use `property_refinance_for_husband_startup`, with a JSON value containing `amount` (number, in shekels) and `currency` (`ILS`). The validator matches correction object patterns as subsets, so adding another key cannot evade a correction. Equality and overlap are tested against active committed decisions. Store a permitted alternative as its own clearly attributed decision, never by rewriting the correction.

Automated rules do not scan narrative meaning. For example, an indirect financing arrangement in prose or a nested fact in a general financial summary needs manual inspection against HN-001. Do not claim that a passing validator proves manuscript canon compliance. Proposals may be recorded for discussion even if they conflict; they do not become canon. Call out such conflicts and normally record the author's rejection rather than quietly accepting them.

## Reports and plot changes

See the root README for commands. SQL templates expose profession and financial snapshots, missing decisions, conflicting commitments, and transitive impact. Use ISO dates to avoid guessing what “at that time” means. Report undecided cells visibly and include decision IDs so an author can trace every established value.

Before changing a plot point, inspect its decision, `impact`, linked decisions, relevant subjects and periods, and applicable corrections. Search `src/` manually for affected passages. An empty impact result means no recorded dependency edges, not proof of no literary consequences. Add `depends_on` when recording a genuinely dependent assertion. Dependencies are decision references, not literary text.

Put optional reports under `generated/` (ignored). Put research and evidence under `editorial/`, with provenance and any privacy constraints; no research files are initialized because none were supplied. Keep all literary prose exclusively in `src/`.

## Character development conversation, 2026-12-17

The supplied character-development request is recorded as D015–D173. D015–D032 capture context and binding group constraints; D033–D048 establish all sixteen protagonists. D049–D134 hold the provisional individual roster, D135–D158 the provisional relationship/negotiation starting points, D159–D161 the unapproved reserve-cessation reasons, and D162–D173 the twelve open questions and historical checks. Existing identities, prior decisions and HN-001 are preserved. No existing confirmed assertion conflicted with the handoff. The retreat year remains proposed under D003.

The existing source schema and SQLite tables are unchanged. Each independently decidable attribute remains a decision with its own status, provenance, effective interval, supersession and dependencies. `committed` corresponds to confirmed, `proposed` to provisional; `undecided`, `rejected` and `superseded` retain their existing meanings. Individual names, professions, assignments, service status, ranks and relationship details require approval. The explicit group totals and protagonist designations are committed. No surname, birth date, child count, medical diagnosis, historical posting, transition date or negotiation outcome has been inferred.

`service` distinguishes `active_reserve`, `inactive_reserve`, `career_officer` and `civilian`. `military_assignment` contains `unit`, `category` and `tenure`; inactive reservists retain historical appointments, while active appointments are current only within the unplaced working roster. A profession and military service can coexist. Assignments do not establish verified institutional names or a service chronology. `military_post` and `rank` are independent decisions. Household participation is derived from both partners' service decisions and includes career military service as well as active reserves. A separated couple remains linked editorially; its marital status is a separate proposal.

Open effective bounds on the provisional roster mean that its fictional timing has not been placed. They do not assert that a job, marriage dynamic or service arrangement lasted throughout 2002–2027 or began on the conversation date. Date-specific historical assertions can be appended when approved. Working snapshots retain temporal warnings, decision IDs, provenance and competing proposals; canon queries continue to use committed decisions only. A rejected proposal does not retract committed canon. The financial negotiation topic is separate from actual `financial_circumstances`, which remain unknown.

Generate all nine private reference reports and a human-readable Markdown matrix bundle:

```sh
python3 editorial/tools/editorial.py reports
# Outputs editorial/generated/character-matrices.md and nine JSON reports.
python3 editorial/tools/editorial.py query roster
python3 editorial/tools/editorial.py query couples
python3 editorial/tools/editorial.py query civilian
python3 editorial/tools/editorial.py query military
python3 editorial/tools/editorial.py query households
python3 editorial/tools/editorial.py query negotiations
python3 editorial/tools/editorial.py query relationships
python3 editorial/tools/editorial.py query unresolved
python3 editorial/tools/editorial.py query constraints
python3 editorial/tools/editorial.py query military --at 2010-01-01
```

The new reports default to an undated working roster. `--at` selects a fictional snapshot and does not confirm the timing of an undated proposal. Existing SQL queries retain their default date of 2030-01-01. The `unresolved` report includes proposals and status history alongside the twelve explicit questions; `constraints` includes binding group decisions and the complete Correction Ledger. Generated files are disposable, ignored, and never read by the public site builder.

Validation checks the working cast against the committed totals, military background categories, reserve and career service counts, profession coverage, couple membership and HN-001. Checking a provisional roster against binding constraints does not approve the roster or verify military history. Ranks, appointment plausibility, liaison designation, exact dates and the relationship between Yael's proposed business and military pension remain open for author decisions/research.

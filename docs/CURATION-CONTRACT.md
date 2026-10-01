# Manual resolution: propose → second-person approval (contract v1)

This lets a reviewer fix an unresolved or conflicted district or category string from the NLP Inspector. A fix is only a
**proposal** until a *different* person approves it. Approved fixes are layered on top of the generated mapping files and
never edit them in place, because `geo/add_missing_districts.py` and `ontology/extend_category_map.py` regenerate those
files and would silently wipe hand edits.

## Identity (not authentication)
The app has no login. The client sends a free-text reviewer name in the `X-CHIP-Reviewer` header, which the dashboard
stores in localStorage. The server **refuses approval when approver == proposer**, comparing case- and whitespace-
insensitively. This is attribution plus a four-eyes convention. It is NOT security, and the UI says so.

## Storage (all under the repo; plain text, diffable)
- `curation/resolution_ledger.jsonl` is append-only. It has one JSON event per line, and lines are never rewritten or
  deleted. Proposal state is derived by replaying it.
  Event: `{event_id, proposal_id, type: 'proposed'|'approved'|'rejected'|'withdrawn', at (ISO UTC), by, comment, payload?}`
- `geo/district_crosswalk_overrides.csv` holds approved district decisions. It uses the **same columns as
  district_crosswalk.csv** plus `proposal_id, approved_by, approved_at`. `match_method` is `manual` or `manual-excluded`.
- `ontology/category_map_overrides.csv` holds approved category decisions. It uses the **same columns as
  surveillance_category_map.csv** plus `proposal_id, approved_by, approved_at`. The `notes` field holds the
  proposal_id.
- Both override files are rewritten from the ledger on every approval, so they are a derived view of the ledger: they can
  be regenerated, and they are never edited by hand.

## Override semantics
- **District key:** `(raw_string, source, province_context)`. This is exactly the crosswalk key, including NULL
  province_context. An override **replaces** the crosswalk row with that key, or adds one if none exists. It never matches
  on raw_string alone; this is the cross-province name trap.
  - The resolution is either a `matched_pcode` from `geo/district_gazetteer.csv` (`match_method='manual'`),
  - or `exclude` (`match_method='manual-excluded'`, matched_pcode NULL), meaning "this string is not a district",
    e.g. "Outside Punjab".
- **Category key:** the normalized `reported_label`, using build.py's `_normalize_expr`. This mapping is global by design.
  - The resolution is either an **existing** canonical_category from the map (no new categories invented here; its
    category_kind, doid_id and so on are copied from an existing row of that canonical category),
  - or `out_of_scope` (category_kind 'OutOfScope').
- **One shared merge implementation:** `curation/overrides.py` exposes `effective_crosswalk_sql(con, base_path,
  override_path)` and `effective_category_map_sql(...)`, or equivalent functions. build.py uses them, and any pipeline
  reader that should honour approvals can use them too.
- **Validation at propose time:**
  - The pcode exists in the gazetteer, and the canonical category exists.
  - Only one *pending* proposal per key is allowed (409 otherwise).
  - If the pcode's province differs from the source table's province context, `province_mismatch_ack: true` is required,
    otherwise the request is rejected with 422.

## API (all under /api/curation; POST needs the X-CHIP-Reviewer header, 400 if it is missing or blank)
- `GET  /districts` returns `[{pcode, name, province_pcode, province_name}]` from the gazetteer. It is for the picker.
- `GET  /categories` returns `[{canonical_category, category_id, category_kind}]`.
- `GET  /proposals?status=pending|approved|rejected|withdrawn|all` returns a list of Proposal.
- `POST /proposals` with body:
  ```
  { kind: 'district'|'category',
    key: {raw_string, source, province_context} | {reported_label},
    resolution: {pcode} | {exclude: true} | {canonical_category} | {out_of_scope: true},
    evidence: {source_file, table_idx, cell_row, cell_col},   // where the reviewer saw it
    comment, province_mismatch_ack? }
  ```
  It returns 201 with a Proposal.
- `POST /proposals/{id}/approve` with `{comment?}`. It returns 403 if the approver is the proposer, and 409 if the
  proposal is not pending. On success it rewrites the override files, **rebuilds the real-mode DB**, and returns
  `{proposal, rebuild: {ok, seconds, before: stats, after: stats}}`.
- `POST /proposals/{id}/reject` with `{comment}` (a comment is required).
- `POST /proposals/{id}/withdraw` (proposer only).

Proposal:
```
{ proposal_id, kind, key, resolution, evidence, status,
  proposed_by, proposed_at, comment,
  decided_by?, decided_at?, decision_comment?,
  previous: {matched_pcode, match_method} | {canonical_category} | null,  // what the base mapping said when proposed
  affected_rows: number }   // district_mapped rows with this key, at proposal time
```

## Effect on the Inspector
- Annotations gain `pending_proposal_id: string | null`. Cells resolved by an approved override keep
  match_method `manual`/`manual-excluded` and gain `override: {proposal_id, approved_by, approved_at}`.
- Summary counts treat `manual-excluded` as its own bucket, not as unmatched.

## Rebuild
Only the real-mode DB is rebuilt. Build the new connection fully, then swap it atomically under a lock. Never leave the
app serving a half-built DB. If the rebuild fails, the approval is still recorded in the ledger, the old DB keeps
serving, and the response says `rebuild.ok=false` with the error.

## Reverting
To undo an approved override, file a new proposal for the same key; it supersedes the old one once approved. The ledger
keeps both.

## v1.1 additions

**Annotation keys (the client never derives a key).** In `/api/nlp/document`, every `district` and `category`
cell annotation carries the exact curation key the server matches on; POST `/proposals` takes it verbatim.
- district: `key: {raw_string, source, province_context}` = the cell's rows' `district_raw`, `source` and
  `province` (the values build.py's crosswalk join used; `province_context` is NULL when the c2 NULL-province
  fallback applies). If rows on one cell carry different keys: `key: null` and
  `keys: [{raw_string, source, province_context, n_rows}, ...]`; the reviewer picks one. Real data currently has
  **0** such cells (and 0 conflicts).
- category: `key: {reported_label}` = the stored `category_raw` verbatim (including any PITB section prefix and
  any ` [col N]` suffix). `key` is null on conflicted cells.
- The ` [col N]` suffix **survives** `normalize_expr` (`SARI [col 2]` -> `sari col 2`), so an override for
  `SARI [col 2]` never matches plain `SARI` rows. This is correct: the key is the stored label.

**Resolved shapes after approval.**
- `manual-excluded` district: `resolved: true`, `match_method: 'manual-excluded'`, `resolved_pcode: null`,
  `override` set. Counted in its own summary bucket and left out of `unresolved_district_strings` and
  `unmatched_district_rows`.
- Out-of-scope category: `resolved: true`, `canonical_category` = the stored label `Out of scope (manual)`,
  `category_id: null`, `override` set.
- Value cells in those rows stay `resolved: false` (they are not resolved data).

**Implementation interpretations the contract left open.**
- `GET /proposals` defaults to `status=pending`, newest first. Decision fields are omitted until decided.
- Approve checks run in order 404 unknown, 409 not pending, 403 self-approval. Any reviewer may reject
  (comment required, else 400); only the proposer may withdraw.
- Province mismatch: a `province_context`'s expected provinces are those of the base crosswalk's own matched rows
  with that context plus a direct gazetteer province-name match. A NULL or evidence-free context is never a
  mismatch. Only `{pcode}` resolutions are checked.
- Only the real DB applies overrides; synthetic never does. Override CSV `frequency` = `affected_rows` at propose
  time; category override rows copy their metadata from an existing row of the chosen category (stored in the
  ledger payload, so replay needs no other file); `out_of_scope` uses canonical_category `Out of scope (manual)`.
- `previous` is null when the key matches no rows (district) or no map entry (category). A key matching zero rows is
  still accepted (affected_rows 0).

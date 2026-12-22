# Stage policy file: `rc-lab-stage-policy/1`

The Workbench reports two separate results for a candidate:

| Result | Question | Where it comes from |
|---|---|---|
| **Capability** | Is this candidate valid for this firmware? | `milestone-e/backend/candidates.py` and the firmware's own bounds (CAPS). Nothing else |
| **Stage** | May it be transmitted in the stage that is loaded? | a stage policy file, given at start. Without one the result is `not_checked` |

A stage result never refuses, hides or changes a candidate in the editor, in saved work or in emulation. It authorizes nothing: `serial` stays refused without an authorization record. The code knows only the rule *kinds* below. Every value is in the file, so a file without a rule, or a later stage, opens that case with no code change.

## Loading

- `hdng_app.py --stage-policy PATH`, or the environment variable `HDNG_STAGE_POLICY=PATH`. The file is read at start and again when it changes.
- Nothing given: no policy. The GUI says "no stage policy loaded", and every stage result is `not_checked`, never "inside".
- The example in this repository (`stage_policy.example.json`) is used only when it is named explicitly: `--stage-policy example`.

## File

```json
{
  "format": "rc-lab-stage-policy/1",
  "stage": "Example stage",
  "version": "1",
  "example": true,
  "description": "free text, shown with every result",
  "plan": {"path": "stage_plan.example.json", "sha256": "<hex of that file>"},
  "configurations": ["X1", "X2"],
  "rules": [ ... ]
}
```

| Field | Meaning |
|---|---|
| `stage`, `version` | shown with every result, and written into run records |
| `example` | `true` for an invented example; the GUI then labels every result "example policy" |
| `plan` | optional. The experiment plan that **defines** configurations, by path relative to this file and its SHA-256. A hash that differs means the policy is not loaded |
| `configurations` | the names from the plan that this stage **selects**. The policy never defines or changes their values |
| | A plan is read as the bench script's plan file (`rc-lab-bench-plan-checks/1`), or as `rc-lab-experiment-plan/1` with the same shape: a `configurations` object whose entries carry at least `address`, `hops` and `digest` |
| `rules` | a list; each rule is evaluated alone, and the result lists every rule a candidate is outside of |

### Rules

Every rule has `id`, `kind`, `text` (shown to the operator), `lifted_by` (what lifts it), `basis` (for example "decision" or "recommendation"), and `effect`: `"outside"` (the candidate is outside the stage) or `"note"` (shown, changes nothing). It may also have `when`, a condition on a field: `{"set": "overrides.hops"}` (the field is not empty) or `{"set": "bind_s"}`.

| `kind` | Arguments | Outside, or noted, when |
|---|---|---|
| `in` | `field`, `values` | the field's value is not in `values` |
| `at_most` | `field`, `value` | the field's value is greater than `value` |
| `selected_configuration` | `fields` | no configuration selected in `configurations` has the same values for all of `fields` |
| `always` | — | always (useful with `when`, for a go-ahead that every case needs) |

**Fields** a rule may name: `identity.id`, `identity.a0`, `overrides.crc`, `overrides.row`, `overrides.order`, `overrides.hops`, `bind.a1_count`, the derived `address`, `hops` and `digest`, and `bind_s` (the bind window of an apply). A rule that names any other field, or an unknown kind, means the policy is not loaded, and the GUI says which rule it is.

### Result

The host answers `POST /api/stage/check` with `{candidate, bind_s}`, and `GET /api/stage/policy` with the loaded policy (`stage`, `version`, `example`, `file`, `sha256`, `plan_sha256`, its rules), or with why none is loaded. A `bind_s` that is not a whole number gives `not_checked`. The plan's SHA-256 is checked on every use. An identity is compared without regard to case. A run record carries the same policy identity and the candidate's result in `stage`.

```json
{"capability": {"valid": true, "errors": [], "source": "candidates.py"},
 "stage": {"checked": true, "stage": "Example stage", "version": "1", "example": true,
           "result": "inside" | "outside" | "not_checked",
           "outside": [{"rule": "X-1", "text": "...", "lifted_by": "...", "basis": "..."}],
           "notes":   [{"rule": "X-3", "text": "...", "lifted_by": "...", "basis": "..."}]}}
```

The GUI words it as "Outside <stage>" or "Inside <stage>", never "not allowed" or "blocked".

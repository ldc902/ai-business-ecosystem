# CSV Validation Pilot — Buyer Intake Template

**Internal template only. Do not commit completed buyer responses or real customer information to this repository.**

## 1. File scope
- File format: UTF-8 CSV / UTF-8 with BOM only
- Delimiter: comma / semicolon / tab / pipe
- Header row present: yes / no
- Approximate nonblank data rows:
- Number of columns:
- Maximum pilot scope: 5,000 nonblank rows and 30 columns
- Confirmed no personal/contact, financial, health, identity, credential, or confidential data: yes / no

## 2. Required headers
List the exact column names that must exist. Matching is exact after trimming header-edge whitespace.

| Column | Required header? | Explanation |
|---|---|---|
|  |  |  |

## 3. Required values
List the exact fields that must be non-empty for each nonblank record.

| Column | Blank allowed? | Explanation |
|---|---|---|
|  |  |  |

## 4. Duplicate keys
List one or more single/composite keys. Matching trims leading/trailing whitespace and is case-sensitive. Incomplete keys are skipped unless their components are also listed under Required values.

| Key group | Columns in order | Case sensitive? | Blank components allowed? |
|---|---|---|---|
| 1 |  | yes | no |

## 5. Numeric ranges
All numeric limits must be finite decimals. Agree whether values are in integer units, decimal units, or scaled units before writing the rule.

| Column | Minimum | Maximum | Units / meaning |
|---|---:|---:|---|
|  |  |  |  |

## 6. Allowed values
Specify exact allowed values and case sensitivity.

| Column | Allowed values | Case sensitive? |
|---|---|---|
|  |  | yes |

## 7. Acceptance examples
Provide sanitized or synthetic examples. Never add actual personal values or confidential rows here.

| Example | Expected finding | Expected column / rule |
|---|---|---|
|  |  |  |

## 8. Deliverables and timing
- Deliverable: aggregate JSON summary + row-numbered JSON issue report + written interpretation.
- No cleaned/rejected-row export is included.
- Delivery target: two business days after funded contract, safe file, final rules, and acceptance examples are complete.
- One in-scope correction/rerun:
- Retention/deletion terms agreed:
- Buyer confirms source remains unchanged and is reviewed on their side:

## 9. Seller sign-off
- Scope matches the validation-only service: yes / no
- Rules are unambiguous and fixed: yes / no
- File has passed privacy preflight: yes / no
- Contract/milestone funded: yes / no
- Seller has personally approved the proposal and contract: yes / no

Do not process until every required sign-off above is complete.

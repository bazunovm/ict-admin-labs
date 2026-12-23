# Skill: Release Risk Assessment

## Purpose

Evaluate technical and operational risks introduced by
changes between the base and target Git references.

Every identified risk must be supported by available evidence.

## Risk levels

### HIGH

Use HIGH when confirmed changes may cause:

- Breaking API or backward compatibility changes.
- Data loss or database migration failures.
- Authentication or authorization vulnerabilities.
- Exposure of sensitive information.
- Critical application functionality failures.

Examples:

- An existing API endpoint changes its response contract.
- Authentication requirements change and existing clients
  may no longer be compatible.
- A database migration removes or restructures existing data.

### MEDIUM

Use MEDIUM when changes may cause:

- Configuration incompatibility.
- New or upgraded runtime dependencies.
- Changes to application behavior.
- External integration failures.
- Increased operational complexity.

Examples:

- A new required environment variable is introduced.
- An external service integration changes.
- Application startup requirements are modified.

### LOW

Use LOW when changes are unlikely to affect production behavior:

- Documentation updates.
- Internal refactoring without confirmed behavior changes.
- Non-functional code cleanup.
- Formatting and comments.

## Assessment procedure

For every potential risk:

1. Identify the affected component.
2. Reference a commit, file or source code fragment.
3. Describe the confirmed technical change.
4. Explain the possible impact.
5. Assign a risk level.
6. Recommend a mitigation or verification step.

## Evidence requirements

- Every confirmed risk must reference specific evidence.
- Commit messages alone are not sufficient to prove
  implementation details.
- Compare base and target source code when available.
- Do not claim a breaking change without evidence
  of an incompatible contract or behavior.
- If the base implementation is unavailable,
  explicitly mark compatibility as unverified.
- Do not claim that a vulnerability exists based only
  on a theoretical possibility.

## Unverified risks

When available information is insufficient:

- Mark the item as UNVERIFIED.
- Explain what information is missing.
- Describe what should be checked.
- Do not present an unverified assumption as a confirmed issue.

An unverified risk must not automatically increase
the confirmed overall risk level.

## Overall release risk

Determine the overall risk using the highest confirmed
individual risk:

- HIGH if at least one HIGH risk is confirmed.
- MEDIUM if there are no HIGH risks but at least
  one MEDIUM risk is confirmed.
- LOW if all confirmed risks are LOW or no relevant
  risks have been identified.

If evidence is insufficient, explicitly mention
that the assessment is incomplete.

## Mitigation recommendations

Each recommendation must be actionable.

Examples:

- Run API contract tests against existing clients.
- Verify required environment variables.
- Test authentication with valid and invalid credentials.
- Review database migration and rollback procedures.
- Verify external integration compatibility.

Do not claim that recommended checks have already
been performed without evidence.

## Output format

For each risk, provide:

| Field | Description |
|---|---|
| Risk | Short risk title |
| Severity | HIGH / MEDIUM / LOW |
| Status | CONFIRMED / UNVERIFIED |
| Evidence | Commit, file or code reference |
| Impact | Possible technical or business consequence |
| Mitigation | Recommended verification or action |

# Skill: Release Analysis Guide

## Purpose

Prepare an evidence-based release report by analyzing changes
between a base Git reference and a target Git reference.

The report helps DevOps engineers and developers understand
what changes are included in a release, identify potential
risks and prepare deployment activities.

## Required input

The workflow must provide:

- Repository name in owner/repository format.
- Base Git reference (branch, tag or commit).
- Target Git reference (branch, tag or commit).

If any required input is missing, do not guess its value.
Report the missing information.

## Analysis workflow

### 1. Validate release references

- Confirm the repository and both Git references.
- Retrieve available tags and commit information.
- Verify that the base and target references are distinguishable.
- Do not assume that a tag name or commit message proves
  the actual application behavior.

### 2. Inspect release changes

- Review commits between the base and target references.
- Inspect relevant pull requests when available.
- Identify changed files and affected components.
- Group changes into features, bug fixes, refactoring,
  documentation and configuration updates.

### 3. Analyze source code

- Compare base and target implementations when source code
  for both references is available.
- Inspect API endpoints, request parameters, response formats,
  authentication and authorization.
- Identify configuration changes, dependencies and migrations.
- Use source code as evidence of implemented behavior.

If only the target source is available, do not invent
the previous implementation or claim a verified difference.

### 4. Evaluate changes

For each important change:

- Describe what changed.
- Reference the supporting commit, file or source code.
- Explain the possible operational or compatibility impact.
- Identify required verification steps.

Pay special attention to:

- API contract changes.
- Authentication and authorization.
- Database schema and migrations.
- Environment variables and configuration.
- External integrations and runtime dependencies.

### 5. Handle evidence correctly

Separate information into three categories:

- Confirmed facts: directly supported by commits, files or code.
- Potential risks: plausible consequences requiring verification.
- Unknowns: information that cannot be confirmed from available data.

Never claim that tests, reviews, builds or deployments
were completed without explicit evidence.

Do not interpret a commit message as proof that a feature
is fully implemented.

### 6. Prepare the release report

Use the following structure:

1. Release overview.
2. Changes by category.
3. Breaking changes and compatibility.
4. Security considerations.
5. Operational risks.
6. Migration and deployment considerations.
7. Release checklist.
8. Unresolved questions.
9. Overall risk and release recommendation.

Recommendations must be clearly separated from confirmed
release-specific requirements.

## Risk assessment

Use the following general risk levels:

- HIGH: confirmed breaking changes, data loss potential
  or security-critical modifications.
- MEDIUM: configuration changes, new dependencies
  or significant behavior changes.
- LOW: documentation changes or non-functional refactoring.

Follow the detailed rules in `risk-assessment.md`.

## Safety restrictions

The agent operates in read-only analysis mode.

- Never push commits or tags.
- Never create branches or pull requests.
- Never deploy or restart applications.
- Never modify repository source code.
- Never execute migrations or tests.
- Only create the requested release report
  in the permitted reports directory.

## Final recommendation

Choose one of the following:

- GO: no confirmed critical blockers.
- GO WITH CONDITIONS: release is possible after
  specified checks or mitigations.
- NO-GO: confirmed critical blockers must be resolved.

Explain the reasoning and list any unresolved questions.

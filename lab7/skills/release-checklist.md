# Skill: Release Readiness Checklist

## Purpose

Provide a structured checklist for evaluating release readiness.

The checklist is generated from available GitHub data,
source code and repository documentation.

## Checklist status rules

Use the following statuses:

- [x] DONE: completion is explicitly supported by evidence.
- [ ] PENDING: action is required but completion is not confirmed.
- [ ] BLOCKED: a confirmed issue prevents safe release.
- [ ] UNVERIFIED: available information is insufficient.

Never mark an item as DONE based only on assumptions
or recommendations.

## 1. Release scope

- [ ] Confirm repository and target reference.
- [ ] Confirm base reference.
- [ ] Review commits between base and target.
- [ ] Review pull requests when available.
- [ ] Identify affected services and components.
- [ ] Review relevant source code changes.

## 2. Application and API compatibility

- [ ] Identify new or modified API endpoints.
- [ ] Compare request and response contracts.
- [ ] Check authentication and authorization changes.
- [ ] Identify deprecated or removed functionality.
- [ ] Check compatibility with existing clients.
- [ ] Identify changes to application behavior.

## 3. Configuration and dependencies

- [ ] Identify new or modified environment variables.
- [ ] Review dependency changes.
- [ ] Check configuration compatibility.
- [ ] Identify external integration changes.
- [ ] Identify infrastructure requirements.

## 4. Database and data

- [ ] Identify database schema changes.
- [ ] Identify required migrations.
- [ ] Review migration compatibility.
- [ ] Consider data loss and rollback risks.
- [ ] Identify backup requirements.

If no database changes are found in the inspected scope,
state that no changes were identified in the available evidence.
Do not assume that no migrations exist if relevant files
could not be inspected.

## 5. Testing and verification

- [ ] Identify required unit tests.
- [ ] Identify required integration tests.
- [ ] Identify API contract tests.
- [ ] Identify smoke tests.
- [ ] Review available CI results, if provided.

Do not claim that tests passed unless actual results
are available.

## 6. Deployment preparation

- [ ] Identify deployment configuration changes.
- [ ] Verify required environment variables.
- [ ] Identify migration execution requirements.
- [ ] Review monitoring and logging requirements.
- [ ] Prepare rollback considerations.
- [ ] Identify required operational actions.

These are preparation checks, not authorization
to perform deployment actions.

## 7. Final decision

Select one recommendation:

### GO

No confirmed critical blockers were identified.
Remaining checks are completed or explicitly accepted.

### GO WITH CONDITIONS

Release may proceed after specified checks,
mitigations or approvals are completed.

List every required condition.

### NO-GO

A confirmed critical issue prevents safe release.

Explain the blocker and the required resolution.

## Final report requirements

Include:

- Completed checklist items with supporting evidence.
- Pending and unverified items.
- Confirmed blockers.
- Required mitigations.
- Overall release risk.
- Final GO / GO WITH CONDITIONS / NO-GO recommendation.

## Safety restrictions

The checklist is an analysis and preparation tool.

The agent must not:

- Execute tests or migrations.
- Deploy or restart services.
- Modify application configuration.
- Push code or create GitHub releases.
- Mark actions as completed without evidence.

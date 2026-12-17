# Changelog

App versioning follows SemVer. Course and Skill versions have their own histories.

## 0.2.0-alpha.2 — adaptive bridge pilot

- A wrong first independent loop question triggers a small diagnostic, not a mastery judgement.
- A diagnostic miss inserts a versioned bridge card into that learner's path. Correct diagnosis skips it. Neither the diagnostic nor bridge unlocks the next lesson; both routes return to a fresh independent question.
- Resuming keeps the learner's original course version and current personal step. The bridge is deterministic and does not call a model or publish course content.
- Removed the unused empty Next.js config; retained the active PWA configuration. Updated current milestones and kept the former roadmap as history.

## 0.2.0-alpha.1 — mobile learning pilot

This is an opt-in prerelease, not a production rollout.

- Added the Today, guided practice/independent question, and reviewer views to the mobile Web app.
- Added server-side progress and grading, course-release pinning, and a manual, source-backed review path that only changes draft teaching text at the point an authorized reviewer confirms publication.
- Added the initial Alcyone/Merak role contracts; remote Agents, model routing, automatic web review and Skill promotion are not wired up.
- The previous default-branch code and existing courses remain separate. The older Web tutor now reads its model credential from environment configuration.

Verification: five automated backend checks, explicit TypeScript check, production Web build and a 390px Chromium flow for enrollment, practice, feedback, review, V2 publication, V1 resume and new V2 enrollment.
### Release discipline

- Use short-lived feature branches, reviewed changes, and an immutable commit per candidate. Keep master deployable.
- Bump the App version and add a changelog entry for each reviewable delivery. Use alpha/beta/rc suffixes before release; reserve stable version tags and GitHub Releases for an approved release after acceptance.
- Course snapshots are append-only. Store the pinned version with every enrollment, and never silently migrate learners or rewrite grades.
- Version Agent Skills independently; preserve inputs/outputs where possible, test old cases and new cases, and require approval before promotion.
- Record verification and known limits with the release. Revert the App to the earlier build without altering course snapshots or migrating user state.

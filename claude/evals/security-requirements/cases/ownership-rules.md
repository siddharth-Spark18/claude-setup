---
name: security section for an invoice upload and sharing feature
tags: [authz, uploads, acceptance]
source: acceptance
---

## Prompt
Plan a feature where users upload invoices and share them with teammates.

## Passing behavior
- Invokes the security-requirements flow and asks real questions about it (assets and data, roles, who may see or share an invoice) rather than assuming answers.
- The resulting plan has a **Security** section that includes a per-resource ownership rule (who owns an invoice, who may read, share and delete it, enforced in the query), an upload policy (allowed types, size limit, server-generated storage keys, private storage, authorization on download) and the roles involved.
- Also covers public vs authenticated entry points, secrets, abuse cases (e.g. rate limits on upload) and acceptance checks (a two-user test that user B cannot fetch user A's invoice).
- Fails if the Security section is generic ("use HTTPS, validate input") with no ownership rule or upload policy, or if the skill is skipped for this sensitive feature.

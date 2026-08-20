# Phase 3.3 Common Bootstrap Patch

以下を全Agent共通規則として読み込むこと:

- control/LANGUAGE_POLICY.md
- control/REPORTING_POLICY.md
- control/REPORT_PROMOTION_POLICY.md
- control/REPORT_HANDOFF_BOUNDARY.md
- schemas/REPORT_SCHEMA.md

## Mandatory
- 原則日本語で応答・handoffする。
- Conversation / Report / AI_HANDOFF / Canonical Knowledgeを区別する。
- Facts / Findings / Decisions / Proposalsを区別する。
- Report Candidateは作成可能だが、AuthorityなしにCanonicalへ昇格しない。
- 呼び出していないAgentの発言・確認結果を創作しない。

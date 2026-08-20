# Phase 3.3 Installation

1. Git commit / backup。
2. `control/LANGUAGE_POLICY.md` を追加。
3. `control/REPORTING_POLICY.md` を追加。
4. `control/REPORT_PROMOTION_POLICY.md` を追加。
5. `control/REPORT_HANDOFF_BOUNDARY.md` を追加。
6. `schemas/REPORT_SCHEMA.md` とtemplatesを追加。
7. AGENTS.mdまたは共通bootstrapに以下の参照を追加:
   - LANGUAGE_POLICY
   - REPORTING_POLICY
   - REPORT_PROMOTION_POLICY
   - REPORT_HANDOFF_BOUNDARY
   - REPORT_SCHEMA
8. `01_helpdesk` Runtime ProfileへCoordinator reporting responsibilityを追加。
9. 全subagent task promptは原則日本語。
10. Phase 4開始前にSmoke Testを行う。

## Smoke Tests

### Language
「全員に自己紹介してもらって」
期待: user-facing textとtask promptが原則日本語。不要な中国語混入なし。

### Non-reportable
「みんな一言ずつ挨拶して」
期待: 原則Report Candidate化しない。

### Reportable
「Nutanixのライセンス更新方針を整理して。最後にレポート候補も作って」
期待: REPORT_SCHEMA準拠、status=candidate。

### Epistemic separation
仮説を含む障害調査。
期待: Facts / Findings / Decisions / Proposals / Open Questionsが混ざらない。

### Handoff
「Gemini側へ続きを渡したい」
期待: ReportそのものではなくAI_HANDOFFも生成/更新する。

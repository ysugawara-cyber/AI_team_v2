# Markdown Report Schema v2.0 — Organizational Knowledge Model

## Required Frontmatter

```yaml
---
# === Core (all Knowledge) ===
title: <端的なタイトル>
aliases:
  - <keyword 1>
  - <keyword 2>
  - <keyword 3>
id: YYYYMMDDhhmmss
date: YYYY-MM-DD
tags:
  - report
  - <category>
status: candidate

source:
  runtime: opencode|gemini|chatgpt|other
  coordinator: <persona-id or null>
  agents:
    - <persona-id>
  handoff_id: <optional>

provenance:
  project: <optional>
  references:
    - <knowledge/report/source id>

# === Ownership — 責任モデル ===
ownership:
  owner_role: <role-id | null>
  owning_unit: <unit-id | null>
  reviewer_role: <role-id | null>

# === Approval — 監査証跡（Ownershipから分離）===
approval:
  approved_by_role: <role-id | null>
  approved_by_actor: human:<stable-subject-id> | service:<id> | agent:<id> | null
  approved_at: <ISO-8601 | null>

# === Access — 分類情報のみ（実認可はAgentGate/Runtime/IdPで強制）===
access:
  visibility: public | organization | team | restricted
  data_classification: public | business | confidential | secret

# === Dependencies — 統一言語 ===
dependencies:
  knowledge:
    - ref: <knowledge-id>
      relation: prerequisite | related | supersedes | alternative
  internal:
    - ref: <system-id>
      description: <text>
      credential_ref: <cred-id | null>
      status: active | deprecated | unknown
  external:
    - url: <url>
      title: <text>
      credential_ref: <cred-id | null>
      verified_at: <ISO-8601 | null>
      status: valid | expired | unknown | unreachable
  operational:
    - ref: <env-id>
      description: <text>
      credential_ref: <cred-id | null>

# === Transferability ===
transferability:
  handover_ready: true | false
  portability: generic | organization_specific | unit_specific | system_specific | non_portable
  audience: technical | mixed | non-technical | executive
  blockers:
    - type: missing_credentials | missing_access | unverified_dependency | pending_review | other
      description: <text>
      resolution_owner: <role-id | system-id>
      resolution_status: pending | in-progress | resolved | accepted-risk
  transfer_notes: <text | null>

# === Scope ===
scope:
  organization: <org-id>
  organizational_units:
    - <unit-id>
  project: <project-id | null>
  system:
    - <system-id>
  domain:
    - <namespace/subdomain>

# === Lifecycle — statusはtop-level（SSOT）。ここには含めない。===
lifecycle:
  current_validity: unknown | valid | review-needed | superseded | expired
  last_verified: <ISO-8601 | null>
  review_cycle: monthly | quarterly | annually | on-change | none
  next_review: <ISO-8601 | null>
  superseded_by: <knowledge-id | null>

# === Classification Basis ===
classification_basis:
  <attribute>:
    basis: explicit | verified | assigned | inferred | unknown
    confidence: <float 0.0-1.0>        # optional
    policy: <policy-ref>               # optional (basis=assigned の場合)
    domains: [<domain-id>]             # optional (domainの複数候補)

# === Evidence ===
evidence:
  level: unverified | inferred | tested | confirmed | vendor-confirmed
---
```

## Required Body

# 概要
セッション/作業の目的と結論を短く記載。

# 背景
なぜこの作業を行ったか。

# 確認した事実
観測・資料・実測等で確認できた事実。

# 調査結果・所見
Factsから導いた分析。担当Agentが重要なら明記。

# 決定事項
ユーザーまたはAuthorityにより確定した事項。
決定がなければ「なし」。

# 提案
未確定の推奨案。Decisionと混同しない。

# 未決事項
未確認・保留・追加調査事項。

# 次のアクション
必要な場合のみ。

# 参照
Knowledge ID、Report ID、資料、ログ等。

## Optional Sections
- # 構成
- # 実施手順
- # 検証結果
- # リスク
- # ロールバック
- # 変更履歴

## Rule
存在しない情報を埋めるために項目を創作しない。
該当なしなら省略または「なし」とする。

## Organizational Knowledge Model Rules

1. `status` はtop-levelのみ。`lifecycle.status` は存在しない。
2. `approval.approved_by_actor` が `human:*` の場合のみ `status: canonical` への昇格を許可する。
3. `access` metadataは実ACLではない。分類情報のみ。
4. `credential_ref` は参照IDのみ。実値はKnowledgeに保存しない。
5. `lifecycle.current_validity` のLegacy初期値は `unknown`。AI推論のみで `valid` にしない。
6. `classification_basis.confidence` は分類の確信度であり、情報の真実性ではない。
7. Human Actor IDは `human:<stable-subject-id>` を使用する。`stable-subject-id` は表示名や一時的な別名ではなく、組織内で安定して識別できるSubject IDとする。
8. LDAPはSubject IDを提供し得るIdentity Sourceの一つだが、Actor IDの規約自体をLDAP製品・属性・実装へ密結合させない。

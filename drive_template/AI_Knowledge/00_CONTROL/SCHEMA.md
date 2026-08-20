# AI Knowledge Schema v1

Schema identifier: `aikb/v1`

## 1. Canonical / Candidate Document Frontmatter

```yaml
---
schema: aikb/v1
id: KB-20260820-001
title: 文書タイトル

type: troubleshooting
status: candidate

created: 2026-08-20
updated: 2026-08-20

domain:
  - infrastructure

topics:
  - nutanix
  - lvm

products:
  - Nutanix AHV
  - Rocky Linux 9

project: null

source:
  platform: gemini
  type: report
  references: []

evidence:
  level: unverified
  notes: null

supersedes: []
superseded_by: null

review:
  required: true
  reviewed_by: null
  reviewed_at: null
  notes: null
---
```

## 2. Required Fields

必須：
- `schema`
- `id`
- `title`
- `type`
- `status`
- `created`
- `updated`
- `domain`
- `topics`
- `source`
- `evidence`
- `supersedes`
- `superseded_by`
- `review`

推奨：
- `products`
- `project`

## 3. ID

形式：
`KB-YYYYMMDD-NNN`

同一日の連番は `001` から開始する。
既存文書の旧 `id` は削除せず、必要なら本文または `source.references` に legacy ID として保持する。

## 4. Body Structure

文書種別にかかわらず、可能な範囲で以下を使用する。

```markdown
# 概要

# Scope

# Environment

# Facts

# Findings

# Decisions

# Procedure

# Validation

# Risks / Caveats

# Open Questions

# References
```

不要なセクションは省略可能。

## 5. Facts vs Decisions

`Facts`:
観測、ログ、設定値、一次資料等により確認された事項。

`Findings`:
Factsから導いた分析。推論を含む場合は明示する。

`Decisions`:
採用した設計・運用判断と理由。

この3つを可能な限り混在させない。

## 6. Versioning

同一内容の修正版を新規文書として残す場合：

旧文書：
```yaml
status: superseded
superseded_by: KB-20260820-002
```

新文書：
```yaml
status: canonical
supersedes:
  - KB-20260820-001
```

完全重複コピーは新しいKnowledge IDを発行せず、duplicate archiveへ送る。

## 7. Source

`source.platform` 例：
- chatgpt
- gemini
- opencode
- human
- vendor
- mixed

`source.type` 例：
- report
- conversation
- migration
- official-document
- incident-record
- manual

## 8. Evidence

詳細は `TAXONOMY.md` を参照。
AI生成であること自体はevidenceではない。実機検証、一次資料、ユーザー確認等を評価する。

## 9. Legacy Documents

既存文書にFrontmatterがない場合でも、本文を書き換えて意味を変えてはならない。
移行時は原文を保持しつつ、Frontmatter追加またはCandidateコピーを作成する。

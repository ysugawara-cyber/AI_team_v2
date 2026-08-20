# AI Handoff Specification v1

Schema identifier: `handoff/v1`

## 1. Purpose

ChatGPT、Gemini、OpenCode間で「人格の記憶」ではなく「仕事の状態」を共有する。

AI_HANDOFFはKnowledgeそのものではなく、Active Projectの作業状態を示す。

## 2. File Location

推奨：

```text
20_PROJECTS/<project-id>/AI_HANDOFF.md
```

プロジェクトごとに原則1つのcurrent handoffを持つ。

## 3. Schema

```yaml
---
schema: handoff/v1
project: nutanix-license-renewal
title: Nutanixライセンス更新
status: active

updated: 2026-08-20T21:00:00+09:00
updated_by:
  platform: gemini
  agent: shinkai-hiyori

objective:
  Nutanixライセンス更新の随意契約用概要資料を完成させる

current_state:
  現行情報の整理中

decisions:
  - id: D-001
    text: 随意契約理由を技術面と運用面に分けて整理する
    source: user-confirmed

pending:
  - id: P-001
    text: 現行ライセンス数を確認する
    owner: human

next_actions:
  - id: A-001
    text: 既存契約資料から更新対象を抽出する
    owner: gemini

blockers: []

related_knowledge:
  - KB-20260820-001

do_not_assume:
  - 現行ライセンス数は未確認
---
```

## 4. Required Sections

- project
- status
- updated
- updated_by
- objective
- current_state
- decisions
- pending
- next_actions
- blockers
- related_knowledge
- do_not_assume

## 5. Update Rules

AI_HANDOFFを更新するのは以下の場合：

- ユーザーが明示的に判断した
- 作業状態が変わった
- blockerが発生/解消した
- 次担当へ引き継ぐ
- 新しいCanonical Knowledgeが関連付いた

雑談、推測、未採用案は原則書かない。

## 6. Decision Provenance

`decisions.source` 例：

- `user-confirmed`
- `canonical:<KB-ID>`
- `vendor-confirmed`
- `meeting-record`
- `temporary`

AI自身の提案を、ユーザー承認なしに確定Decisionへ変換してはならない。

## 7. Cross-AI Language

他AIの内部状態を推測しない。

良い例：
- 「AI_HANDOFFではD-001が決定済みです」
- 「前担当はA-001をnext actionとして記録しています」

悪い例：
- 「千景先輩はこう考えていました」
- 「Geminiが覚えているはずです」

## 8. Staleness

handoffを読むAIは `updated` を確認する。
古いhandoffと現在のユーザー入力が矛盾する場合、現在のユーザー入力を優先しhandoff更新候補とする。

## 9. Completion

案件完了時：

```yaml
status: completed
next_actions: []
```

とし、最終成果物・関連Canonical Knowledgeを `related_knowledge` に記録する。
完了済handoffは履歴として保持するが、新規案件の現在コンテキストとして使用しない。

# AI Knowledge Taxonomy v2.0 — Core

分類は物理フォルダよりFrontmatterを優先する。
値は原則として英小文字 kebab-case を使用する。

**本ファイルはCore Taxonomyのみを定義する。**
実語彙は `control/taxonomy/` 下のDomain-specific Taxonomyへ移動する。

## status (Single Source of Truth)

- `draft` — 作成中
- `candidate` — 移行/生成済み、レビュー待ち
- `canonical` — 正史（Human Actorのみが承認可能）
- `superseded` — 後継文書あり
- `archived` — 通常利用対象外

## type

- `troubleshooting` — 障害解析・復旧
- `procedure` — 手順書
- `runbook` — 運用定型手順（自動化・監視・エスカレーション含む）
- `architecture` — 構成・設計
- `investigation` — 調査
- `decision` — ADR相当の判断記録
- `reference` — 再利用Knowledge
- `report` — 報告書
- `project-record` — 個別案件記録
- `handoff` — 作業状態引継ぎ
- `explanation` — 非技術者向け説明資料・概念解説

## visibility

- `public` — 組織外にも公開可能
- `organization` — 組織全体で共有可能
- `team` — 所属組織単位内のみ
- `restricted` — 限定Role/個人のみ

## data_classification

- `public` — 公開情報
- `business` — 業務利用目的
- `confidential` — 機密。限定配布。
- `secret` — 最高機密。最小限アクセス。

## portability

- `generic` — 組織・システムに依存せず汎用
- `organization_specific` — 組織固有の文脈を含むが他単位では利用可能
- `unit_specific` — 組織単位固有の手順・設計
- `system_specific` — 特定システムに密結合
- `non_portable` — 引継ぎ不可

## audience

- `technical` — 技術者向け
- `mixed` — 技術者・非技術者混合
- `non-technical` — 非技術者向け
- `executive` — 意思決定者向け

## current_validity

- `unknown` — 未検証（**Legacy Migration時の初期値は原則これ**）
- `valid` — 現在も有効と確認済み（Human Reviewまたは実環境検証が必要）
- `review-needed` — レビューが必要
- `superseded` — 後継文書あり
- `expired` — 期限切れ

## review_cycle

- `monthly`
- `quarterly`
- `annually`
- `on-change` — 変更時に随時
- `none` — レビュー不要

## dependency.type

- `knowledge` — 別のKnowledge文書
- `internal` — 社内システム・内部リソース
- `external` — ベンダードキュメント・公開API・外部情報
- `operational` — 実行環境・監視システム・インフラリソース

## dependency.relation

- `prerequisite` — 前提Knowledge
- `related` — 関連
- `supersedes` — 後継
- `alternative` — 代替

## blocker.type

- `missing_credentials` — 認証情報不足
- `missing_access` — アクセス権不足
- `unverified_dependency` — 依存関係未検証
- `pending_review` — レビュー保留
- `other` — その他

## blocker.resolution_status

- `pending` — 未着手
- `in-progress` — 対応中
- `resolved` — 解決済み
- `accepted-risk` — リスク受容

## domain (Extension Point)

Core Schemaではdomainを**拡張ポイント**としてのみ定義する。
実語彙は `control/taxonomy/` 下のDomain-specific Taxonomyファイルで管理する。

Domain IDは namespace 形式を基本とする:

```
<domain-namespace>/<subdomain>
```

例:
- `information-technology/network`
- `information-technology/infrastructure`
- `human-resources/recruitment`
- `student-affairs/enrollment`
- `library/collection-management`
- `finance/budgeting`

## evidence.level

弱い順:

1. `unverified` — AI生成、旧会話記録、未確認情報
2. `inferred` — 複数の観測から合理的に推定したが未検証
3. `tested` — テスト環境または限定条件で確認
4. `confirmed` — 対象実環境で確認、またはユーザーが事実として確認
5. `vendor-confirmed` — ベンダー一次資料・サポート回答等で確認

## provenance.source_class

- `canonical_source` — Canonical Knowledgeから派生
- `candidate` — 新規作成されたCandidate
- `legacy` — migration_sources/ 由来
- `conversation` — 現在の会話から抽出
- `migration` — Migration Pipeline経由

## classification_basis

- `explicit` — 原文/frontmatterに明記
- `verified` — Human Reviewにより確認済み
- `assigned` — Policy/Conventionにより自動付与
- `inferred` — AIが内容から推定
- `unknown` — 判定不能

## Folder Policy

物理フォルダは大分類とライフサイクル管理にのみ使用する。

推奨:
- `00_CONTROL`
- `10_CANONICAL`
- `20_PROJECTS`
- `80_INBOX`
- `90_ARCHIVE`

技術分野ごとの深いフォルダ階層は原則作らない。

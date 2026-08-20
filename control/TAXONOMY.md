# AI Knowledge Taxonomy v1

分類は物理フォルダよりFrontmatterを優先する。
値は原則として英小文字 kebab-case を使用する。

## domain

初期許可値：

- `network`
- `infrastructure`
- `security`
- `endpoint`
- `identity`
- `cloud`
- `application`
- `corporate-it`
- `ai`
- `operations`
- `procurement`
- `education`
- `other`

複数指定可。

## type

- `troubleshooting` — 障害解析・復旧
- `procedure` — 手順書
- `architecture` — 構成・設計
- `investigation` — 調査
- `decision` — ADR相当の判断記録
- `reference` — 再利用Knowledge
- `report` — 報告書
- `project-record` — 個別案件記録
- `handoff` — 作業状態引継ぎ

## status

- `draft` — 作成中
- `candidate` — 移行/生成済み、レビュー待ち
- `canonical` — 正史
- `superseded` — 後継文書あり
- `legacy` — 旧会話・旧Knowledge由来
- `archived` — 通常利用対象外

## evidence.level

弱い順：

1. `unverified`
   - AI生成、旧会話記録、未確認情報

2. `inferred`
   - 複数の観測から合理的に推定したが未検証

3. `tested`
   - テスト環境または限定条件で確認

4. `confirmed`
   - 対象実環境で確認、またはユーザーが事実として確認

5. `vendor-confirmed`
   - ベンダー一次資料・サポート回答等で確認

複数の根拠がある場合でも、文書全体を過大評価しない。必要なら本文で項目別に根拠を記載する。

## project status

- `planned`
- `active`
- `blocked`
- `on-hold`
- `completed`
- `archived`

## topic

topicは自由語彙だが、既存語を優先して再利用する。
例：

- `nutanix`
- `lvm`
- `unifi`
- `fortigate`
- `netbox`
- `postfix`
- `google-workspace`
- `intune`
- `dns`
- `vlan`
- `zero-trust`
- `backup`
- `automation`

表記揺れを発見した場合は `TAXONOMY.md` にpreferred termを追加する。

## Product Names

製品名は可能な限り公式表記を使用する。
製品名をtopicの代替としてのみ利用しない。

## Folder Policy

物理フォルダは大分類とライフサイクル管理にのみ使用する。

推奨：
- `00_CONTROL`
- `10_CANONICAL`
- `20_PROJECTS`
- `80_INBOX`
- `90_ARCHIVE`

技術分野ごとの深いフォルダ階層は原則作らない。

## provenance.source_class

Knowledgeがどこから来たかを追跡するための属性。
statusとは独立して管理する。

- `canonical_source` — Canonical Knowledgeから派生
- `candidate` — 新規作成されたCandidate
- `legacy` — migration_sources/ 由来（旧Knowledge・旧会話）
- `conversation` — 現在の会話から抽出
- `migration` — Migration Pipeline経由

`migration_sources/` 由来のKnowledgeは `source_class: legacy` とし、
`status: candidate` で開始する。

status と source_class を混同してはならない。
- `status` はKnowledgeのライフサイクル状態
- `source_class` は情報の出所クラス

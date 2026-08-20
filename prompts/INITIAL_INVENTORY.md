# Initial Knowledge Inventory Job — READ/STAGE ONLY

## Mission
既存Knowledge資産を棚卸しし、統合AI基盤への移行候補を作成する。

## ABSOLUTE PROHIBITIONS
- 元ファイルを削除しない
- 元ファイルを移動しない
- 元ファイルをリネームしない
- 元ファイルを上書きしない
- Canonicalへ昇格しない
- Todoistへ起票しない
- 外部システムへwriteしない

## Sources
利用可能な範囲で以下を棚卸しする。
1. 既存OpenCode `docs/03_reports/`
2. Google Drive既存レポートのローカル同期/エクスポート
3. 未処理Geminiログ
4. Legacy compacted memory
5. Raw conversations（最後。通常は対象外）

## Outputs
`knowledge/migration/` に以下を生成する。

- `inventory.csv`
- `inventory.md`
- `duplicates.md`
- `revision_candidates.md`
- `review_required.md`
- `migration_summary.md`

Candidateを生成する場合：
`knowledge/candidates/`

## Inventory Fields
- source_path
- filename
- source_platform
- legacy_id
- title
- created
- updated
- detected_type
- detected_domain
- detected_topics
- content_hash
- relation
- proposed_action
- confidence
- notes

## Classification
relation:
- unique
- exact-duplicate
- probable-revision
- semantic-related
- legacy-only
- unknown

proposed_action:
- candidate
- duplicate-archive
- revision-review
- retain-project-record
- legacy-review
- human-review

## Rules
`control/KNOWLEDGE_POLICY.md`
`control/SCHEMA.md`
`control/TAXONOMY.md`
`control/MIGRATION_RULES.md`
`control/SIDE_EFFECT_POLICY.md`
を先に読み、矛盾時はより安全な判断を採用する。

## Completion
最後に件数を集計し、何も破壊的変更を行っていないことを明記する。

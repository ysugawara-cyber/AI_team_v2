# AI Knowledge Migration Rules v1

## 1. Objective

既存のGoogle Drive、Gemini/ChatGPT会話資産、OpenCodeレポートを、既存資産を破壊せず `aikb/v1` へ段階移行する。

## 2. Non-Destructive First

初回棚卸しでは以下を禁止する。

- 元ファイル削除
- 元ファイル移動
- 元ファイル名変更
- 元ファイル上書き
- Candidateの自動Canonical化

移行成果物は `80_INBOX` またはローカルstagingへ生成する。

## 3. Pipeline

1. Inventory
2. Parse
3. Fingerprint
4. Duplicate detection
5. Revision / semantic relation detection
6. Metadata normalization
7. Candidate generation
8. Validation
9. Human review
10. Canonical promotion or Archive

## 4. Inventory Record

最低限記録：

- source path / Drive location
- filename
- source type
- created/updated if available
- legacy id if available
- title
- detected domain/topics
- content hash
- migration state

## 5. Exact Duplicate

以下を優先して判定する。

1. 正規化本文hash一致
2. legacy `id` 一致 + title一致 + 内容一致
3. 内容が実質同一でファイル名のみ `(1)` 等が異なる

完全重複は1つをCandidateとして残し、他は `duplicate` と記録する。
元ファイルは初回移行では削除しない。

## 6. Revision / Superseded Candidate

以下は自動確定せず `review-required` とする。

- V2 / V3 / 改訂版
- 同一案件で日付のみ異なる
- titleが近似し本文差分がある
- 同一legacy IDだが本文差分がある

AIは最新版らしさを提示してよいが、`superseded` 関係を確定してはならない。

## 7. Semantic Duplicate

同一テーマでも、以下は別Knowledgeになり得る。

- 個別incident report
- 再利用可能なgeneral procedure
- architecture decision
- project-specific record

単にtopicが同じという理由で統合しない。

## 8. Legacy Compacted Memory

会話compactionは丸ごとCanonicalへ移行しない。

各テーマについて：

1. Candidateとして抽出価値があるか判定
2. 現在も有効か確認が必要か記録
3. sourceを `conversation` / `migration` とする
4. evidenceは原則 `unverified`
5. 既存Canonicalと重複する場合はCanonicalを優先
6. 必要に応じて一次情報または実環境で再検証

## 9. Hallucination Control

移行AIは原文にない情報を補完してはならない。

許可：
- metadata候補の推定（推定であることを記録）
- topic分類
- duplicate候補提示
- 要約

禁止：
- 未記録の実施結果を追加
- 未確認のバージョン/設定値を追加
- 過去の会話相手の意図を創作
- 「以前決定した」と根拠なく記述

## 10. Sensitive Information

秘密情報を検出した場合：
- Candidate本文へコピーしない
- `[REDACTED]` または秘密管理参照へ置換
- migration logに秘密そのものを残さない

## 11. Review Output

各バッチ処理後に以下を生成する。

```text
Migration Summary
- scanned:
- exact_duplicates:
- revision_candidates:
- candidates_created:
- legacy_only:
- review_required:
- errors:
```

さらにreview-required一覧を理由付きで出力する。

## 12. Initial Migration Order

推奨順：

1. 既存の整形式レポート
2. Frontmatterなしの良質レポート
3. V2/V3・重複文書
4. OpenCode既存reports
5. 未レポートGeminiログ
6. compacted legacy memory
7. raw conversation archive

Raw conversationは最後まで通常retrieval対象にしない。

## 13. migration_sources/ Isolation

`migration_sources/` はLegacy Input専用の隔離領域とする。

- 本ディレクトリ配下のファイルは、**Migration Task以外では参照してはならない**。
- 通常のパフォーマンス検索・回答生成・Candidate作成において、migration_sources/は検索対象から除外する。
- 本ディレクトリ内のファイルを書き換え・整理・分類してはならない。read-only inputとして扱う。
- Migration Pipelineで解析した結果は `knowledge/migration/` または `knowledge/candidates/` へ出力し、migration_sources/内のファイルは変更しない。
- `migration_sources/` 由来のファイルを直接 `knowledge/candidates/` へ移動・コピーしてはならない。必ずInventory Pipelineを経る。

### Source Mapping

| サブディレクトリ | 投入対象 |
|---|---|
| `opencode_legacy/` | OpenCode既存reports / 旧ログ |
| `drive_export/original/` | Google Drive Export（元ディレクトリ構造を保持） |
| `gemini_reports/` | Gemini生成Report |
| `gemini_unreported/` | Gemini未レポート会話ログ |
| `compacted_memory/` | Compacted conversation memory |

### drive_export/ の元構造保持

`migration_sources/drive_export/original/` へGoogle Driveの元ディレクトリ構造をそのまま保持する。
整理のために元構造を失わないことを最優先とする。

## 14. Inventory Pipeline — 3段階

MigrationのInventory処理は以下の3段階に分離する。

### Stage 1: Mechanical Inventory（決定論的、LLM不使用）
- path / filename / extension / size / mtime / SHA-256 / source bucket を取得
- LLM判断は一切使用しない
- 出力: `output/inventory_mechanical.{csv,json}`

### Stage 2: Content Analysis（パーサベース、LLM不使用）
- encoding / line count / char count / frontmatter検出 / ファイルタイプ判定
- 正規表現・パーサのみ使用
- 出力: `output/inventory_content_analysis.{csv,json}`

### Stage 3: Classification（LLM使用）
- domain / topic / duplicate候補 / migration状態の判定
- LLM APIを使用
- 出力: `output/inventory_classification.{csv,json}`

Stage 3に進む前に、Stage 1/2の結果を人間が確認してよい。
各段階は独立して実行可能。

## 15. status と Legacy由来の分離

`migration_sources/` 由来のファイルを抽出して生成するKnowledgeは、
`status: candidate` で開始する。

Legacy由来であることを `status` で表現してはならない。
代わりに `provenance.source_class: legacy` 等でLegacy由来を保持する。

`status: legacy` は、migration_sources/内の元ファイルそのものの状態を指す。
パイプラインを通過したCandidate Knowledgeには適用しない。

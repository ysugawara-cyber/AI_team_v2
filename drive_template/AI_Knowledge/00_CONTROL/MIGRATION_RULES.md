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

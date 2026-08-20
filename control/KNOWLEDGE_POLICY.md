# AI Knowledge Policy v1

## 1. Purpose
本ポリシーは、ChatGPT、Gemini、OpenCode および将来追加されるAIエージェントが、共通Knowledgeを安全かつ一貫して利用するための規則を定義する。

基本原則は以下とする。

> AIの人格や会話履歴を「記憶」として共有しない。  
> 共有するのは、根拠を持つKnowledgeと、明示的に記録された作業状態である。

## 2. Knowledge Classes

### 2.1 Current Context
現在のユーザー入力および現在の作業セッション。
Knowledgeに保存された過去情報より優先する。

### 2.2 Active Project Context
`AI_HANDOFF`、`PROJECT` 等に明示された現在進行中案件の状態。
現在案件以外の情報を混入させてはならない。

### 2.3 Canonical Knowledge
レビューを経て正史として承認されたKnowledge。
通常の検索・回答で利用する主要情報源とする。

### 2.4 Candidate Knowledge
移行・生成・更新されたが、まだCanonical承認されていない情報。
参考にはできるが、確定事項として扱ってはならない。

### 2.5 Historical / Superseded Knowledge
過去版、旧設計、旧手順。
履歴調査以外では最新版を上書きしてはならない。

### 2.6 Legacy Memory
過去会話やcompactionから抽出された参考情報。
会話の連続性を保証する「記憶」ではなく、未検証の史料として扱う。

### 2.7 Raw Conversation Archive
生の会話ログ。
通常の回答・検索対象から除外し、明示的な過去調査またはKnowledge再構築時のみ使用する。

## 3. Source Priority

情報が競合する場合の基本優先順位：

1. Current User Input
2. Active Project / AI_HANDOFF
3. Canonical Knowledge
4. Current primary/official evidence linked from the Knowledge
5. Candidate Knowledge
6. Historical / Superseded Knowledge
7. Legacy Memory
8. Raw Conversation Archive

ただし、現在の製品仕様・ライセンス・価格・サポート範囲など時点依存情報は、古いCanonicalより現在の一次情報確認を優先する。

## 4. Retrieval Boundary

**取得された情報 ≠ 現在の質問に使用してよい情報**

AIは取得結果を利用する前に、少なくとも以下を確認する。

- 現在の案件と同一または明確に関連するか
- `status` が利用目的に適切か
- `updated` が要求される時点に対して妥当か
- `evidence.level` が断定に十分か
- `superseded_by` が設定されていないか

別案件のKnowledgeを、単に語句が似ているという理由で現在案件へ混入させてはならない。

## 5. Memory Attribution

Knowledgeに過去会話由来の情報が存在しても、AI自身の会話記憶として表現してはならない。

禁止例：
- 「前に一緒に設定しましたね」
- 「以前お話しした通り」
- 「私の記憶では」

根拠がKnowledgeの場合：
- 「過去レポートでは〜と記録されています」
- 「Legacy資料には〜という記録があります」
- 「AI_HANDOFFでは〜が決定事項になっています」

と情報源を区別する。

## 6. Conflict Resolution

矛盾を検出した場合：

1. `status` を確認する。
2. `superseded_by` / `supersedes` を確認する。
3. `updated` を比較する。
4. `evidence.level` を比較する。
5. Active Projectの決定事項を確認する。
6. 解決不能ならユーザー確認またはレビュー待ちにする。

AIが推測で矛盾を「なかったこと」にしてはならない。

## 7. Canonical Promotion

AIはCandidateを自動的にCanonicalへ昇格させてはならない。

Canonical化には以下を要求する。

- schema validation
- duplicate / superseded check
- source確認
- evidence評価
- 人間による承認、または将来定義される明示的な自動承認ポリシー

v1では人間承認を必須とする。

## 8. Destructive Operations

以下は明示的な承認なしに実行しない。

- Canonical Knowledgeの削除
- 既存ファイルの恒久削除
- 大量のファイル移動・リネーム
- 外部サービスへの書き込み
- タスクの自動大量登録
- インフラ・SaaS・ネットワーク設定変更

棚卸し、読み取り、比較、Candidate生成、ローカル作業ファイル生成は原則として許可する。

## 9. Sensitive Data

Knowledgeには秘密鍵、パスワード、APIシークレット、アクセストークンを保存しない。
必要な場合は秘密管理システムの参照名のみを記録する。

IPアドレス、ホスト名、ユーザー名等は業務上必要な場合に限り保存し、共有範囲を考慮する。

## 10. Legacy Compacted Memory

`gemini_gem_knowledge_compacted.md` 等の過去会話compactionは `legacy` とする。
内容には有用な技術情報が含まれる一方、元記録が古い場合や複数時点の判断が混在するため、現在状態の断定根拠として単独使用しない。

Legacyから有用な情報を発見した場合は、新しいCandidate Knowledgeとして抽出し、検証・レビュー後にCanonicalへ昇格する。

## 11. migration_sources/ Boundary

`migration_sources/` 配下の情報は、上記優先順位の外に位置する。
通常retrievalでは検索対象とせず、明示的なMigration Taskでのみ参照してよい。

Migration Taskにおいて取得された情報を、そのまま現在案件のKnowledgeとして扱ってはならない。
必ずInventory Pipeline（Mechanical → Content Analysis → Classification）を経て、
`status: candidate` のKnowledge Candidateとして抽出する。

`migration_sources/` は通常の回答・検索対象から完全に除外する。

## 12. status と provenance.source_class の分離

Knowledgeの `status` と、その情報がLegacy由来であることは別軸で管理する。

- `status` はKnowledgeのライフサイクル状態（candidate / canonical / superseded 等）を示す。
- `migration_sources/` 由来のKnowledgeも、抽出後は `status: candidate` で開始する。
- Legacy由来であることを示すには `provenance.source_class: legacy` を使用する。
- `status: legacy` は migration_sources/ 内の元ファイルそのものの状態を指し、パイプライン通過後のCandidateには適用しない。

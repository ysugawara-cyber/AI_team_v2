# Side Effect Policy v1

## Principle
読み取り・分析・ローカルstagingと、外部/正史への変更を分離する。

## Tier 0 — Autonomous
- ファイル検索・読み取り
- ログ解析
- 差分・hash・重複候補の計算
- ローカル `knowledge/candidates/` への新規生成
- ローカル `knowledge/migration/` への棚卸し結果生成
- テスト、lint、dry-run

## Tier 1 — Allowed with explicit task scope
- ユーザーが指定した作業ディレクトリ内の新規ファイル生成
- 既存コードの非破壊的修正
- Candidate Knowledgeの生成
- AI_HANDOFFの更新（確定済み事実・決定・状態のみ）

## Tier 2 — Confirmation Required
- Canonical Knowledgeの変更・昇格
- Google Drive上の既存ファイル移動・リネーム
- Todoistの作成・更新・完了
- 外部APIへのwrite
- NetBox等の構成管理DBへのwrite
- Git push / merge
- 既存設定ファイルの本番反映

## Tier 3 — Explicit Confirmation Every Time
- ファイル削除
- 外部システムのdelete
- ネットワーク/FW/ID/クラウド本番設定変更
- アカウント・権限・認証設定変更
- 大量一括変更

## Safety
「便利だから」「以前許可されたから」を継続的な承認と解釈しない。
dry-run/read-only手段がある場合は先にそれを使う。
秘密情報を出力ファイル・ログへ複製しない。

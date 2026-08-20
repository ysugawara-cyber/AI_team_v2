# Report Promotion Policy v1

## Lifecycle
Conversation
  -> Report Candidate
  -> Reviewed Report
  -> Canonical Candidate
  -> Canonical Knowledge

すべてのReportがCanonicalへ進むわけではない。

## Promotion Criteria
Canonical Candidateへの昇格候補:
- 再利用可能
- 現在も有効
- 根拠/出典/検証状態が明確
- 特定セッション固有の雑音が除去済み
- 他Knowledgeとの重複/矛盾を確認済み
- 機密性・保存可否を確認済み

## Do Not Promote
- 一時的な障害ログ
- 個別案件だけの進捗
- 未確認仮説
- 古い製品仕様
- Persona/Smoke Testログ
- 単なる会話要約
- superseded information

## Status
推奨:
- candidate
- reviewed
- canonical_candidate
- promoted
- superseded
- archived

## Provenance
昇格時も元Report IDとsource runtime/agentsを保持する。

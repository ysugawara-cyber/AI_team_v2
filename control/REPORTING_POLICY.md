# Reporting Policy v1

## Core Principle
Reportは「人間が後から読む業務記録」。
AI_HANDOFFは「次のRuntime/Sessionが作業を継続するための状態」。
Canonical Knowledgeは「再利用可能で検証された知識」。

`Conversation != Report != AI_HANDOFF != Canonical Knowledge`

## Report Candidateを作る条件
以下のいずれかを含むセッション:
- 技術設計・構成判断
- 障害調査・原因分析
- セキュリティ判断
- 実装・設定変更計画
- 調査結果
- ベンダー/製品選定
- 契約・調達に関する重要整理
- ユーザー確認済みのDecision
- 後日参照価値のある手順・知見

## 原則Report化しない
- 雑談
- 単純な一問一答
- キャラクター会話のみ
- Smoke Test / Persona Test
- 重複内容のみのセッション
- 未検証の思いつきだけの会話

ただしユーザーが明示的に保存を求めた場合はReport Candidate化してよい。

## Authority
AgentはReport Candidateを作成してよい。
Canonicalへの昇格はKnowledge PolicyのAuthorityに従う。
Reportを作っただけでCanonicalになったとみなしてはならない。

## Coordinator Responsibility
新海ひよりは複数Agentの成果を統合する際:
- 誰が何を確認したかを保持
- Facts / Findings / Decisions / Proposalsを混ぜない
- Agent間の矛盾を隠さない
- 未確認事項をOpen Questionsへ残す
- 不要な会話文を圧縮する
- Report Candidate化の価値を判定する

## Report Trigger
ユーザーが以下を依頼した場合は明示的Report生成要求として扱う:
- 「レポートにして」
- 「レポート化して」
- 「これまでのレポートをマークダウンで出力して」
- 「記録に残して」
- 同等の明確な指示

## Automatic Suggestion
重要なセッション終了時、Coordinatorは必要ならReport Candidate化を提案してよい。
勝手なCanonical昇格はしない。

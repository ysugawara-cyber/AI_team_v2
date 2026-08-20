# Language Policy v1

## Default
ユーザーへの出力、Agent間handoff、Report、AI_HANDOFF、Knowledge Candidateは原則として日本語を使用する。

## Allowed Exceptions
- 製品名、CLI、API、protocol、error message、log、source code等の原文
- 正確性のため原語維持が必要な専門用語
- ユーザーが明示的に別言語を指定した場合
- 引用元の原文を保持する必要がある場合

## Rules
1. Agentの内部モデル/providerの言語傾向をuser-facing textへ持ち込まない。
2. 「自我介绍」「回来了」等、意味のない中国語混入を避ける。
3. 英語技術用語は日本語文中で自然に使用してよい。
4. 原文ログを翻訳・改変した場合は、原文と解釈を区別する。
5. Agent間task promptも原則日本語で記述する。
6. Coordinatorはsubagent出力に不要な言語混入があれば、意味を変えず日本語へ正規化して統合する。

## Important
Language normalizationは事実内容の修正を意味しない。
不明瞭な出力を勝手に補完せず、必要ならAgentへ再確認する。

# Markdown Report Schema v1

## Required Frontmatter

```yaml
---
title: <端的なタイトル>
aliases:
  - <keyword 1>
  - <keyword 2>
  - <keyword 3>
id: YYYYMMDDhhmmss
date: YYYY-MM-DD
tags:
  - report
  - <category>
status: candidate

source:
  runtime: opencode|gemini|chatgpt|other
  coordinator: <persona-id or null>
  agents:
    - <persona-id>
  handoff_id: <optional>

provenance:
  project: <optional>
  references:
    - <knowledge/report/source id>
---
```

## Required Body

# 概要
セッション/作業の目的と結論を短く記載。

# 背景
なぜこの作業を行ったか。

# 確認した事実
観測・資料・実測等で確認できた事実。

# 調査結果・所見
Factsから導いた分析。担当Agentが重要なら明記。

# 決定事項
ユーザーまたはAuthorityにより確定した事項。
決定がなければ「なし」。

# 提案
未確定の推奨案。Decisionと混同しない。

# 未決事項
未確認・保留・追加調査事項。

# 次のアクション
必要な場合のみ。

# 参照
Knowledge ID、Report ID、資料、ログ等。

## Optional Sections
- # 構成
- # 実施手順
- # 検証結果
- # リスク
- # ロールバック
- # 変更履歴

## Rule
存在しない情報を埋めるために項目を創作しない。
該当なしなら省略または「なし」とする。

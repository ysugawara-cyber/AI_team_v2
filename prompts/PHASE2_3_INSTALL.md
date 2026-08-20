# Phase 2/3 Installation Prompt

このパッケージを既存OpenCodeリポジトリへ適用する前にバックアップまたはGit commitを作成すること。

1. 現行 `AGENTS.md`, `opencode.json`, `.ai/teams/` を退避またはcommit。
2. 本パッケージのファイルを差分レビュー。
3. `control/` を配置。
4. `knowledge/candidates`, `knowledge/migration`, `knowledge/archive`, `projects` を作成。
5. `AGENTS.md` をv2へ更新。
6. `.ai/teams/` を更新。旧 `02_server` は直ちに削除せず退避し、`02_platform` へ切替。
7. `opencode.json` をv2へ更新。
8. OpenCode起動後、まず通常質問でルーティングを確認。
9. 次に `prompts/INITIAL_INVENTORY.md` を実行。
10. Inventory結果を人間レビューするまで、移行・削除・Canonical化を行わない。

注意:
Todoist/Playwright MCPは互換性維持のため設定上は有効のまま。ただし外部writeはSIDE_EFFECT_POLICYにより確認必須。

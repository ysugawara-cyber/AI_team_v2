# Technical Debts

## TD-002: Role Vocabulary / Registry Definition
- **Status:** Open
- **Date:** 2026-08-30
- **Description:**
  `infrastructure-engineer` および `security-engineer` というRole IDが、Pilot Human Reviewにおいて `owner_role` として採用された。
  これらは現在 `control/TAXONOMY.md` または `control/taxonomy/` に定義されていない。
  今後のCandidate生成およびアクセス制御の基礎となるため、正式なRole Vocabulary / Registry を整備し、これらのIDを定義する必要がある。
- **Affected Candidates:**
  - `pilot-architecture-20260701153000.md`
  - `pilot-procedure-20260701170000.md`
  - `pilot-explanation-20260703180500.md`
- **Action Required:**
  - `control/taxonomy/roles.md` または同等のファイルを作成し、Role ID一覧を定義する。
  - 既存のPersona ID (`01_helpdesk`等) との関係性も整理する。

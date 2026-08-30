---
title: '秋田公立美術大学サイト 非技術者向け説明資料'
aliases: [20260703180500_秋田公立美術大学サイト_非技術者向け説明資料.md]
id: 20260703180500
date: 2026-07-03
tags: [report, pilot]
status: candidate
source:
  runtime: opencode
  coordinator: null
  agents: [05_coder]
  handoff_id: null
provenance:
  source_class: legacy
  source_bucket: opencode_legacy
  source_path: 'opencode_legacy/03_reports/20260703180500_秋田公立美術大学サイト_非技術者向け説明資料.md'
  source_sha256: 2bd029b3a107ed1d1321d3678d3b3155b1d916f8f2f7a75561785d3fa2bd3171
  import_datetime: 2026-08-30T02:55:52+00:00
  import_batch: pilot_03reports_20260826
  verification: unavailable
ownership:
  owner_role: 'security-engineer'
  owning_unit: '情報センター'
  reviewer_role: null
access:
  visibility: 'organization'
  data_classification: 'business'
dependencies:
  knowledge: []
  internal: []
  external: []
  operational: []
review_metadata:
  dependency_note: 'Stage 3 detected no explicit references in text.'
  content_integrity: 'Unredacted for fidelity (Internal Review)'
  access_status: 'Unapproved / Pending'
  domain_validation: 'Taxonomy Validator check: Unverified'
  technical_notes: 'ensure_ascii=False normalization confirmed. WAF/Tokenizer root cause unconfirmed.'
scope:
  organization: null
  organizational_units: [秋田公立美術大学]
  project: null
  system: [akibi, nginx, openresty, wordpress]
  domain: [information-technology/security, information-technology/application]
unverified:
  domain_candidates:
    - value: 'education/university/arts'
      basis: 'inferred'
      confidence: 0.6
classification_basis:
  document_type:
    basis: 'inferred'
    confidence: 0.88
  domain:
    basis: 'inferred'
    confidence: 0.6
  owner_role:
    basis: 'inferred'
    confidence: 0.55
  audience:
    basis: 'inferred'
    confidence: 0.98
  tags:
    basis: 'explicit'
  visibility:
    basis: 'assigned'
    policy: 'default: organization'
  data_classification:
    basis: 'assigned'
    policy: 'default: business'
lifecycle:
  current_validity: unknown
  last_verified: null
  review_cycle: none
  next_review: null
  superseded_by: null
evidence:
  level: unverified
---

# 秋田公立美術大学 Webサイト セキュリティ改善のお願い

## この資料の目的

Webサイトの運用担当者や、システムに詳しくない部署の方にも伝わるように、
「今何が問題なのか」「何を直してほしいのか」をできるだけ専門用語を使わずにまとめた資料です。

---

## 1. 何が問題なのか？

### 1.1 管理者の「ユーザー名」が誰でも見えてしまう

Webサイトの管理画面に入るための「ユーザー名」が、特別な権限なしでインターネット上の誰でも確認できる状態になっています。

**具体例で言うと…**
> 会社の玄関に「社長室：山田」「経理：田中」のような名札が貼ってある状態です。
> 鍵はかかっていても、「誰がどの部屋にいるか」が丸わかりなので、
> 悪い人が「山田のふりをして鍵を開けよう」と狙うきっかけになります。

**実際に見えている情報**
- 管理者アカウントの名前：`tor@dmin`
- 管理者専用ページ：`https://www.akibi.ac.jp/author/tordmin`
- 他にも6人分のユーザー情報が一覧で取得できます

### 1.2 「著者ページ」でもユーザーがばれる

`https://www.akibi.ac.jp/?author=1` というURLを開くと、管理者の名前が入ったページに飛ばされます。
数字を変えていくと、存在するユーザーと存在しないユーザーでページの表示が変わるため、
「この番号の人は実在する」ということが機械的に調べられてしまいます。

---

## 2. なぜ危険なのか？

### パスワード攻撃の標的になる

ユーザー名がわかると、攻撃者は「そのユーザー名に対してパスワードを次々と試す」攻撃ができます。
特に管理者アカウントがばれている状態は、会社でいうと「社長の名前と部屋番号が公開されている」のと同じくらい危険です。

### 大学サイトは攻撃の格好の標的

WordPress で作られたサイトは世界中で広く使われているため、
攻撃者が自動で「WordPressのサイトを探して、弱点を狙う」ツールを日夜回しています。
「うちは小さな大学だから対象にならない」と思わず、対策をしておくのが大切です。

---

## 3. 何を直してほしいのか？

### 対応①：ユーザー名が見えないようにする（最重要）

保守業者にお願いしたいこと：

1. **WordPress REST API のユーザー一覧を非表示にする**
   - `https://www.akibi.ac.jp/wp-json/wp/v2/users` で誰でも一覧が見えないようにする
2. **著者ページ（author）を無効にする**
   - `https://www.akibi.ac.jp/?author=1` へのアクセスでユーザー名がばれないようにする
3. **管理者アカウントの表示名を変更する**
   - 可能であれば、管理者のログイン名と公開名を別々にする

これらは WordPress の設定ファイルを少し修正するだけで対応できます。

### 対応②：セキュリティヘッダーを追加する

Webサイトに「セキュリティのかばんちょ」的な設定を追加します。
具体的には、Webサーバー（openresty）の設定に以下のような項目を追加するだけです。

**イメージ**
> 建物の入り口に「防犯カメラ作動中」「関係者以外立入禁止」などの看板を貼るようなものです。
> 実際には攻撃を完全に防ぐものではありませんが、
> 「ここは守られている」という印象を与え、一部の攻撃を防ぐことができます。

**追加してほしい項目の例**
- `X-Frame-Options`：他のサイトにうちのサイトを埋め込まれないようにする
- `X-Content-Type-Options`：ファイルの種類を勝手に変えられないようにする
- `Referrer-Policy`：ユーザーがどこから来たかという情報を控えめにする
- `Content-Security-Policy`：悪意のあるスクリプトを実行されにくくする

### 対応③：今後のWAF導入と併せて確認

今年度中に WAF（Web Application Firewall）を導入予定とのことですが、
WAF は大きな攻撃を防いでくれますが、今回の「ユーザー名が見える」問題は
WAF だけでは完全に防げないため、WordPress 側の設定変更も併せてお願いしたいです。

---

## 4. 業者への依頼文例

> いつもお世話になっております。
>
> 今回、外部からのセキュリティチェックで以下2点の改善を指摘されたため、対応をお願いしたく存じます。
>
> 1. **WordPress のユーザー名が外部から見えてしまう状態の修正**
>    - 管理者を含むユーザー名が `https://www.akibi.ac.jp/wp-json/wp/v2/users` で取得できてしまいます。
>    - また `https://www.akibi.ac.jp/?author=1` で管理者の名前が確認できてしまいます。
>    - これらの情報が見えないように、REST API の制限と著者ページの無効化をお願いします。
>
> 2. **セキュリティHTTPヘッダーの追加**
>    - `X-Frame-Options`、`X-Content-Type-Options`、`Referrer-Policy`、`Content-Security-Policy` などの設定を追加してください。
>
> 費用や工数について、まずは見積もりをいただけますでしょうか。
> なお、WAF は今年度導入予定ですが、今回の件は WAF だけでは防げない部分もありますので、併せて対応をお願いします。
>
> よろしくお願いいたします。

---

## 5. まとめ

| 項目 | 現状 | やってほしいこと |
|------|------|----------------|
| ユーザー名の露出 | インターネットの誰でも確認可能 | REST API 制限・著者ページ無効化 |
| セキュリティヘッダー | ほぼ未設定 | nginx/openresty 設定で追加 |
| WAF 導入 | 今年度予定 | WAF と併せて WordPress 側も対応 |

**大事なのは「完璧にしろ」ではなく「最低限の鍵とカギをかけろ」ということです。**
今回指摘された2点は、比較的少ない工数で大きなリスクを減らせる対策なので、優先的に進められるとよいと思います。

---

*作成日: 2026年7月3日*  
*作成: 新海 ひより（01_helpdesk）*

---
title: '秋田公立美術大学 情報センターポータル サーバー構成設計書'
aliases: [20260701153000_情報センターポータル_サーバー構成設計.md]
id: 20260701153000
date: 2026-07-01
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
  source_path: 'opencode_legacy/03_reports/20260701153000_情報センターポータル_サーバー構成設計.md'
  source_sha256: 3bcc7d2be70f17bd9df75d5092982455023410dd8a91979737b5379e65a499fe
  import_datetime: 2026-08-30T02:55:52+00:00
  import_batch: pilot_03reports_20260826
  verification: unavailable
ownership:
  owner_role: 'infrastructure-engineer'
  owning_unit: '情報センター'
  reviewer_role: null
access:
  visibility: 'restricted'
  data_classification: 'confidential'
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
  organizational_units: [秋田公立美術大学, 情報センターポータル]
  project: null
  system: [proxmox, nginx, dns, ssl, tls, linux]
  domain: [information-technology/infrastructure, information-technology/network]
unverified:
  domain_candidates:
    - value: 'education/university'
      basis: 'inferred'
      confidence: 0.6
    - value: 'information_center/portal'
      basis: 'inferred'
      confidence: 0.6
    - value: 'infrastructure/server_configuration'
      basis: 'inferred'
      confidence: 0.6
classification_basis:
  document_type:
    basis: 'inferred'
    confidence: 0.95
  domain:
    basis: 'inferred'
    confidence: 0.6
  owner_role:
    basis: 'inferred'
    confidence: 0.7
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

# 秋田公立美術大学 情報センターポータル サーバー構成設計書

作成者：霧島 千景（02_server）

---

## はじめに

後輩くん、そしてチームの皆さん。今回の情報センターポータルは「Hugo 静的サイト × Nginx × 学内限定」という、とてもシンプルで美しい構成が組める案件ですね。

凪さんのワイヤーフレーム設計書（`20260701000000_情報センターポータル_ワイヤーフレーム設計.md`）と、先日の R7 仕様書レビュー（`20260630182000_R7仕様書レビュー総括.md`）の内容を踏まえ、私からサーバー構成の全体設計を提案します。零くんが IaC 化しやすいよう、具体的な設定値も盛り込んでありますよ。

---

## 1. OS 選定

### 1-1. 候補比較（Rocky Linux 9 vs Ubuntu Server 24.04 LTS）

今回の仮想化基盤は **Proxmox VE 上の LXC コンテナ** となるため、LXC テンプレートの提供状況とコンテナ内動作を前提に比較します。R7 有線系の AlmaLinux 9 互換を考慮し、RHEL 系から **Rocky Linux 9**、Debian 系から **Ubuntu Server 24.04 LTS** の 2 候補に絞りました。

| 観点 | Rocky Linux 9 | Ubuntu Server 24.04 LTS |
|------|--------------|------------------------|
| **Proxmox LXC テンプレート** | ◎ 標準提供（pveam から取得可） | ◎ 標準提供（pveam から取得可） |
| **RHEL 互換性** | ◎ AlmaLinux 9 と 1:1 互換（dnf, SELinux, systemd） | △ 別系統（apt, AppArmor） |
| **既存 R7 環境との整合性** | ◎ 有線系 AlmaLinux 9 と運用知見を共有可能 | △ 運用チームに別系統の習熟が必要 |
| **LXC コンテナ動作実績** | ○ Proxmox 8.x で安定動作 | ◎ コミュニティ実績・チュートリアル豊富 |
| **パッケージマネージャ** | dnf + EPEL（Nginx 最新版が容易） | apt + universe |
| **サポート期間** | 2032年5月まで | 2036年4月まで |
| **セキュリティ機構** | SELinux（LXC Namespacing 対応） | AppArmor（LXC との親和性が高い） |
| **Minimal インストールサイズ** | 約 450MB（コンテナイメージ） | 約 600MB（コンテナイメージ） |
| **日本語ドキュメント** | ○（RHEL/CentOS Stream 系で補完可） | ◎（コミュニティ和文ドキュメント充実） |

### 1-2. 推奨

**推奨：Rocky Linux 9（Minimal）**

理由：
1. 有線系で稼働中の **AlmaLinux 9 と RHEL 9 互換** であるため、運用チームの知見（dnf パッケージ管理、SELinux ポリシー、systemd 管理）をそのまま無線系 LXC コンテナにも流用できます。
2. Proxmox 8.x の LXC テンプレートとして標準提供されており、`pct create` 一発で展開可能。テンプレート管理のメリットを最大限活かせます。
3. 静的サイト配信（Nginx + Hugo）に必要な全パッケージが EPEL 含めて入手可能。`dnf install nginx hugo git` で完結します。
4. Minimal インストールで 450MB 未満と非常に軽量。LXC コンテナの軽量性を最大限活かせます。
5. SELinux は LXC コンテナ内でも Namespacing が有効で、コンテナ単位のセキュリティ分離を維持できます。

> **補足**：Ubuntu Server 24.04 LTS も有力です。特に LXC との親和性（AppArmor のコンテナネイティブ対応、コミュニティの豊富な Proxmox LXC ナレッジ）は魅力的で、サポート期間も 2036 年までと最長です。ただし、既存 R7 管理対象サーバー群（AlmaLinux 9 ベース）との運用統一を優先し、Rocky Linux 9 を推奨とします。Ubuntu の方が運用しやすいと判断された場合は、いつでもご相談ください。

### 1-3. LXC コンテナ内セットアップ方針

```bash
# Proxmox ホスト側：テンプレートからコンテナ展開
pveam update
pveam download local rockylinux-9-default_20240807_amd64.tar.xz

# LXC コンテナ内：追加パッケージのみ必要に応じて導入
dnf install -y epel-release
dnf install -y nginx git curl wget tar gzip logrotate nginx-mod-http-headers-more hugo
```

---

## 2. 必要リソース設計（Proxmox LXC 向け）

### 2-1. リソース見積もり

静的サイト配信が主機能であるため、負荷は極めて軽微です。数千人規模の同時アクセスがあっても、Nginx の静的ファイル配信性能は 1 リクエストあたり数ミリ秒〜数十ミリ秒。LXC コンテナはホストカーネルを共有するため VM と比べてオーバーヘッドが少なく、**さらに小さなスペックで十分**と判断します。

| リソース | 割当値 | 最大拡張目安 | 根拠 |
|----------|--------|-------------|------|
| **vCPU** | 2 cores | 4 cores | Nginx worker 2 プロセス＋OS。LXC は VM のような仮想化オーバーヘッドなし |
| **メモリ** | 1 GB | 2 GB | Nginx＋OS で 512MB 未満。Hugo ビルド用に 512MB の余裕。LXC はカーネル分を含まない |
| **スワップ** | 512 MB | 1 GB | Hugo ビルド時の一時的メモリスパイク対策（通常時は使用なし） |
| **ルートディスク** | 20 GB | 40 GB | OS 2GB＋Nginx ログ 3GB＋Hugo ソース/成果物 5GB＋余裕 10GB |
| **ネットワーク** | 1 vNIC（virtio, veth） | — | 単一セグメント接続。virtio ドライバで高速 |

> **千景からのアドバイス**：「LXC は VM よりずっと軽いの。メモリ 1GB で Nginx＋Hugo が余裕で動くわ。むしろリソースを割きすぎないのがポイント。足りなければ Proxmox のホットプラグでオンライン拡張できるから安心して。」

### 2-2. Proxmox LXC 上の配置

Proxmox VE ホスト（無線系ネットワーク接続）上に以下のコンテナを作成してください。

| 項目 | 設定値 |
|------|--------|
| **コンテナ ID** | 100（R7 規定の ID 体系に合わせて調整可） |
| **ホスト名** | `web-portal` |
| **FQDN** | `portal.akibi.ac.jp` |
| **vCPU** | 2 |
| **メモリ** | 1 GB |
| **スワップ** | 512 MB |
| **ルートディスク** | 20 GB（local-lvm, シンプロ） |
| **OS テンプレート** | `rockylinux-9-default` |
| **非特権コンテナ** | 有効（`unprivileged=1`） |
| **ネットワーク** | `vmbr0`（無線系ブリッジ, VLAN 810）, IP=172.31.10.40/24, GW=172.31.10.254 |
| **Proxmox ノード** | 無線系接続ノード |

### 2-3. VM 時代からのリソース削減根拠

| 項目 | 旧設計（Nutanix VM） | 新設計（Proxmox LXC） | 削減理由 |
|------|---------------------|----------------------|---------|
| メモリ | 2 GB | 1 GB | LXC はホストカーネル共有のため OS メモリ使用量が少ない |
| ディスク | 40 GB | 20 GB | テンプレートベース展開で最小構成。LXC ストレージはシンプロで拡張容易 |
| CPU オーバーヘッド | 仮想化レイヤあり | なし（cgroup 制限のみ） | コンテナはプロセス分離のみで仮想化レイヤ不要 |

---

## 3. Nginx 設定の要点

### 3-1. `/etc/nginx/nginx.conf`（メイン設定）

零くんが Ansible 化しやすいよう、ポイントごとに分けて記載しますね。

```nginx
# /etc/nginx/nginx.conf
user nginx;
worker_processes auto;
worker_rlimit_nofile 65535;
error_log /var/log/nginx/error.log warn;
pid /run/nginx.pid;

events {
    worker_connections 4096;
    use epoll;
    multi_accept on;
}

http {
    include       /etc/nginx/mime.types;
    default_type  application/octet-stream;

    # ── ログフォーマット（アクセス解析用） ──
    log_format main '$remote_addr - $remote_user [$time_local] '
                    '"$request" $status $body_bytes_sent '
                    '"$http_referer" "$http_user_agent" '
                    '$request_time $upstream_response_time';

    access_log /var/log/nginx/access.log main buffer=32k flush=10s;

    # ── パフォーマンスチューニング ──
    sendfile        on;
    tcp_nopush      on;
    tcp_nodelay     on;
    keepalive_timeout 65;
    keepalive_requests 100;

    # ── Gzip 圧縮 ──
    gzip on;
    gzip_vary on;
    gzip_proxied any;
    gzip_comp_level 6;
    gzip_min_length 256;
    gzip_types
        text/plain
        text/css
        text/xml
        text/javascript
        application/javascript
        application/xml+rss
        application/json
        application/ld+json
        image/svg+xml
        font/woff2;

    # ── セキュリティ：サーバー情報の秘匿 ──
    server_tokens off;
    more_clear_headers 'Server';

    # ── リクエスト制限（軽微な DoS 対策） ──
    limit_req_zone $binary_remote_addr zone=perip:10m rate=30r/s;
    limit_req_zone $server_name zone=perserver:10m rate=500r/s;
    limit_conn_zone $binary_remote_addr zone=connperip:10m;

    # ── アップロードサイズ制限（お問い合わせフォーム用） ──
    client_max_body_size 10m;

    include /etc/nginx/conf.d/*.conf;
}
```

### 3-2. `/etc/nginx/conf.d/portal.conf`（バーチャルホスト）

```nginx
# /etc/nginx/conf.d/portal.conf
server {
    listen 80;
    listen [::]:80;
    server_name portal.akibi.ac.jp web-portal.akibi.ac.jp;

    # ── アクセス制限：学内アカウント保有者（全学生・全教職員）のみ許可 ──
    # 本サーバーは無線系ネットワーク（Proxmox LXC, VLAN 810）に配置。
    # 有線系とは分離されているため、以下の無線系帯域を許可。
    allow 10.10.0.0/21;      # WLAN_NET（VLAN 100）学生・教職員Wi-Fi
    allow 10.16.2.0/23;      # CProom_Mac_NET（VLAN 163）コンピューター教室 Mac
    allow 10.30.10.0/24;     # INV_Chromebook（VLAN 300）Chromebook
    allow 172.31.10.0/24;    # VLAN 810 管理セグメント（メンテナンス用）
    allow 172.31.10.254/32;  # DGW
    deny all;

    # ── ドキュメントルート（Hugo ビルド成果物） ──
    root /var/www/portal/public;
    index index.html index.htm;

    # ── 文字コード ──
    charset utf-8;

    # ── リクエスト制限の適用 ──
    limit_req zone=perip burst=50 nodelay;
    limit_conn connperip 20;

    # ── セキュリティヘッダー ──
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;
    add_header Permissions-Policy "camera=(), microphone=(), geolocation=()" always;

    # ── 静的ファイルのキャッシュ制御 ──
    # CSS, JS, フォント：長期キャッシュ（ファイル名にハッシュがつく前提）
    location ~* \.(css|js|woff2?|ttf|eot)$ {
        expires 1y;
        add_header Cache-Control "public, immutable";
        access_log off;
    }

    # 画像・SVG
    location ~* \.(png|jpg|jpeg|gif|ico|svg|webp)$ {
        expires 30d;
        add_header Cache-Control "public";
        access_log off;
    }

    # HTML：キャッシュしない（常に最新を配信）
    location ~* \.html$ {
        expires -1;
        add_header Cache-Control "no-cache, must-revalidate";
    }

    # ── カスタムエラーページ ──
    error_page 404 /404.html;
    error_page 403 /403.html;
    error_page 500 502 503 504 /50x.html;

    # ── セキュリティ：隠しファイル・バックアップファイルの拒否 ──
    location ~ /\. {
        deny all;
        access_log off;
        log_not_found off;
    }
    location ~* ~$ {
        deny all;
        access_log off;
        log_not_found off;
    }

    # ── /well-known/（将来的な HTTPS 対応用） ──
    location ^~ /.well-known/ {
        allow all;
        root /var/www/portal/public;
    }

    # ── 検索エンジンクローラーの拒否（学内限定サイトのため） ──
    location = /robots.txt {
        add_header Content-Type text/plain;
        return 200 "User-agent: *\nDisallow: /\n";
    }
}

# ── HTTPS（オプション：自己署名証明書 or 内部 CA で対応可能な場合） ──
# server {
#     listen 443 ssl http2;
#     listen [::]:443 ssl http2;
#     server_name portal.akibi.ac.jp;
#
#     ssl_certificate     /etc/pki/tls/certs/portal.akibi.ac.jp.crt;
#     ssl_certificate_key /etc/pki/tls/private/portal.akibi.ac.jp.key;
#     ssl_protocols TLSv1.2 TLSv1.3;
#     ssl_ciphers 'ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256';
#     ssl_prefer_server_ciphers on;
#     ssl_session_cache shared:SSL:10m;
#     ssl_session_timeout 10m;
#
#     # HSTS（学内限定だが、誤って外部から HTTPS アクセスされた場合の安全策）
#     add_header Strict-Transport-Security "max-age=63072000" always;
#
#     # （以下、HTTP ブロックと同様の設定を記述）
# }
```

### 3-3. Nginx 設定のポイント解説

後輩くん、ここはちょっと引っかかりやすいポイントがいくつかあるので、ひとつずつ説明しますね。

**① アクセス制限は `allow/deny` で十分**
静的サイト＆学内限定なので、Nginx レイヤでの IP 制限が最もシンプルで確実です。並行して UDM ProMax 側でもフィルタリングをかけてもらう（月音さん＆巌さんの領域ですね）と二重の防御線になります。

**② キャッシュ戦略の使い分け**
- HTML は `no-cache`：更新があったらすぐに反映させたいため。
- CSS/JS は `immutable`＋1年：Hugo がビルド時にファイル名へハッシュを付与するため、内容が変われば URL ごと変わる→キャッシュ破棄の心配なし。
- 画像は 30 日：差し替えの頻度を考慮して中庸に。

**③ `server_tokens off` と `more_clear_headers`**
Nginx 標準の `server_tokens off` だけでは `Server` ヘッダーからバージョン番号が消えるだけです。`ngx_headers_more` モジュールを追加すればヘッダーごと削除できます。OSS 版 Nginx でも EPEL から `nginx-mod-http-headers-more` が入ります。

```bash
dnf install -y nginx-mod-http-headers-more
```

---

## 4. 可用性設計

### 4-1. 基本方針：単一サーバーで十分

情報センターポータルは **静的サイト** であり、以下の条件から **単一 VM 構成** を推奨します。

| 判断軸 | 評価 | 理由 |
|--------|------|------|
| **障害時の影響** | 小 | 教務システムや認証基盤と異なり、ポータル停止が業務停止に直結しない |
| **復旧の容易さ** | ◎ | Hugo ビルド＋Nginx 起動のみ。VM 再作成も 10 分以内 |
| **負荷特性** | 極小 | 静的ファイル配信のみ。数千同時接続でも Nginx は余裕 |
| **コスト** | — | Proxmox ホストのリソースに余裕があれば追加コンテナも可能だが、運用負荷とのトレードオフ |

### 4-2. Proxmox LXC の可用性

LXC コンテナは Proxmox VE ホスト上で動作するため、以下の可用性が確保されます：
- **ホスト障害時**：Proxmox クラスタ構成にしていれば、他ノードへのコンテナ移行が可能（HA 設定要）。単一ノードの場合は手動復旧。
- **コンテナの軽量性**：LXC は VM より起動が圧倒的に速く（数秒〜十数秒）、障害時の復旧が迅速。
- **バックアップ**：Proxmox の vzdump でコンテナ全体のバックアップが容易。

### 4-3. 冗長化が求められる場合の拡張プラン

「どうしても 24 時間 365 日の無停止が必須」となった場合の拡張案も置いておきますね。

```
          ┌──────────────┐
          │ UDM ProMax   │
          │ ロードバランス│
          └──────┬───────┘
                 │
    ┌────────────┼────────────┐
    │            │            │
    ▼            ▼            ▼
┌────────┐ ┌────────┐ ┌──────────┐
│Nginx 1 │ │Nginx 2 │ │ 管理用    │
│(Active)│ │(Active)│ │ デプロイ  │
└────────┘ └────────┘ └──────────┘
    ▲            ▲
    │            │
    └────┬───────┘
         │  rsync / NFS で
         │  コンテンツ同期
```

- UDM ProMax のロードバランス機能で簡易冗長化（要検証）。
- コンテンツは rsync 定期同期、または NFS 共有で一元管理。
- ただし現時点では **過剰設計** と判断します。必要になったらこの図を見ながらやりましょう。

---

## 5. バックアップ戦略

### 5-1. バックアップ対象とポリシー

静的サイトの最大の強みは「**ソースさえあれば何度でも再現できる**」ことです。この特性を活かした階層型バックアップを設計します。

```
┌─────────────────────────────────────────────────────┐
│                    バックアップ階層                    │
├─────────────────────────────────────────────────────┤
│                                                      │
│  L1: Git リポジトリ（最重要）                         │
│  ├─ Hugo ソース（Markdown, config, data, assets）    │
│  ├─ Blowfish テーマ（Git submodule 管理）            │
│  └─ デプロイスクリプト（Ansible Playbook 含む）      │
│                                                      │
│  L2: ビルド成果物 アーカイブ（任意）                  │
│  └─ /var/www/portal/public/ の tar.gz                │
│                                                      │
│  L3: Nginx 設定（構成管理）                           │
│  └─ /etc/nginx/ 配下を Git 管理 or 定期バックアップ   │
│                                                      │
│  L4: VM スナップショット（簡易復旧用）                │
│  └─ Proxmox vzdump バックアップ（週次）                  │
│                                                      │
└─────────────────────────────────────────────────────┘
```

### 5-2. 具体的な実装案

**L1：Git リポジトリ**

R7 環境に Gitea 等のオンプレ Git サーバーが整備される前提で、以下を推奨します。

```bash
# リポジトリ構造（例）
portal/
├── .git/
├── .gitmodules              # Blowfish テーマ（submodule）
├── archetypes/
├── assets/
│   └── css/
│       └── custom.css       # カラーパレット上書き
├── config/
│   └── _default/
│       ├── hugo.toml
│       ├── menus.toml
│       └── params.toml
├── content/
│   ├── news/                # お知らせ記事
│   ├── manuals/             # マニュアル記事
│   ├── security/            # セキュリティ情報
│   ├── faq/                 # FAQ
│   └── contact/             # お問い合わせ
├── data/
│   ├── quick_links.yml      # クイックリンク定義
│   └── security_tips.yml    # セキュリティワンポイント
├── layouts/
│   └── partials/            # カスタムレイアウト
├── static/
│   └── img/                 # 画像・ロゴ等
└── themes/
    └── blowfish/            # Git submodule
```

- **定期 push の自動化**：Hugo のコンテンツ更新者が `git push` すればそれでバックアップ完了。
- **Git サーバー側**：Gitea には別途バックアップポリシー（R7 で規定）を適用。

**L3：Nginx 設定**

```bash
# /etc/nginx/ を Git 管理
cd /etc/nginx
git init
git add .
git commit -m "Initial Nginx config"
git remote add origin git@git.akibi.ac.jp:infra/nginx-portal.git
git push -u origin main
```

**L4：Proxmox vzdump バックアップ**

| 項目 | 設定 |
|------|------|
| **取得頻度** | 週次（日曜 03:00） |
| **保持数** | 4 世代（4 週間） |
| **取得対象** | LXC コンテナ `web-portal` 全体 |
| **リストア手順** | `pct restore` → コンテナ起動 → Nginx 起動確認 → DNS 確認 |

> **千景のひとこと**：「L4 はあくまでお守り代わり。本当の復旧は L1（Git clone → Hugo build → deploy）の手順で行うのが基本です。スナップショットに頼りすぎると、『バックアップはあるけどリストア手順を誰も覚えていない』という罠にハマりますからね。私も昔それで冷や汗をかきました。」

---

## 6. 監視設計

### 6-1. 死活監視

R7 環境では監視対象 987 項目が定義されています（`監視対象項目・プロセス定義一覧シート.xlsx`）。本ポータルサーバーもこれに準拠し、以下の項目を追加してください。

| 監視項目 | 方式 | 閾値 | アラートレベル |
|----------|------|------|---------------|
| **ICMP Ping 応答** | Ping（60 秒間隔） | 3 回連続失敗 | Warning → Critical（5 回） |
| **HTTP 200 応答** | HTTP GET `/`（60 秒間隔） | ステータス ≠ 200 | Critical |
| **HTTP 応答時間** | HTTP GET `/` | 2 秒超 | Warning |
| **ディスク使用率** | SNMP / Agent | 80% 超 | Warning、90% 超 | Critical |
| **メモリ使用率** | SNMP / Agent | 90% 超 | Warning |
| **CPU 使用率** | SNMP / Agent | 90% 超（5 分平均） | Warning |
| **Nginx プロセス** | プロセス監視 | プロセス不在 | Critical |

**監視ツールとの統合**：
- R7 の監視基盤（Zabbix / Prometheus 等、仕様書に準拠）に追加。
- Graylog へのログ転送も設定（後述）。

### 6-2. ログローテーション

```nginx
# /etc/logrotate.d/nginx-portal
/var/log/nginx/portal_access.log
/var/log/nginx/portal_error.log {
    daily
    missingok
    rotate 30
    compress
    delaycompress
    notifempty
    create 640 nginx adm
    sharedscripts
    postrotate
        if [ -f /var/run/nginx.pid ]; then
            kill -USR1 $(cat /var/run/nginx.pid)
        fi
    endscript
}
```

**設計意図**：
- **30 日保持**：学内限定サイトのため、長期ログの法的要請は薄い。容量と相談して 90 日に延ばすのも可。
- **圧縮（compress）＋遅延圧縮（delaycompress）**：前日分は非圧縮のまま残し、当日の `USR1` シグナル後に圧縮。Nginx のログ再オープンとタイミングが被る問題を回避します。
- **アクセスログの要否**：学内限定サイトで個人情報を含まないため、アクセスログは取得して構いません。ただし「誰がいつどこを見たか」のプライバシー観点から、長期保存する場合は利用者への明示が望ましいです（凪さんがフッターに入れてくれた「学内限定」の文言でカバーはできます）。

### 6-3. Graylog 連携（任意）

R7 環境に Graylog が導入されるため、Nginx ログを syslog 経由で転送できます。

```nginx
# nginx.conf に追加
access_log syslog:server=graylog.akibi.ac.jp:5140,facility=local7,tag=nginx,severity=info main;
error_log syslog:server=graylog.akibi.ac.jp:5140,facility=local7,tag=nginx,severity=error;
```

---

## 7. デプロイフロー案

### 7-1. 全体フロー図

```
 [コンテンツ更新者]
       │
       │ git push
       ▼
 ┌─────────────┐
 │  Gitea      │  ← オンプレ Git サーバー
 │  (Git Repo) │
 └─────┬───────┘
       │ Webhook (Push Event)
       ▼
 ┌─────────────┐
 │ デプロイ    │  ← web-portal 上のスクリプト or CI ランナー
 │ スクリプト  │
 │             │
 │ 1. git pull │
 │ 2. hugo     │
 │ 3. rsync    │──→ /var/www/portal/public/
 │ (4. test)   │
 └─────────────┘
```

### 7-2. デプロイスクリプト

零くん、これを Ansible かシェルスクリプトに落とし込んでくれるかな？シンプルにしておくので拡張しやすいはずです。

```bash
#!/bin/bash
# /usr/local/bin/deploy-portal.sh
# 情報センターポータル デプロイスクリプト
set -euo pipefail

REPO_DIR="/var/www/portal/source"
PUBLIC_DIR="/var/www/portal/public"
DEPLOY_LOCK="/tmp/portal_deploy.lock"
LOG_FILE="/var/log/portal/deploy.log"
SLACK_WEBHOOK="${SLACK_WEBHOOK_URL:-}"

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG_FILE"
}

# ── 二重実行防止 ──
exec 200>"$DEPLOY_LOCK"
if ! flock -n 200; then
    log "ERROR: 別のデプロイが実行中です"
    exit 1
fi

log "========== デプロイ開始 =========="

# ── 1. ソース取得 ──
cd "$REPO_DIR"
git fetch origin
CURRENT=$(git rev-parse HEAD)
TARGET=$(git rev-parse origin/main)

if [ "$CURRENT" = "$TARGET" ]; then
    log "変更なし。デプロイをスキップします (${CURRENT:0:8})"
    exit 0
fi

log "変更検出: ${CURRENT:0:8} → ${TARGET:0:8}"
git pull origin main

# ── 2. サブモジュール更新（Blowfish テーマ） ──
git submodule update --init --recursive

# ── 3. Hugo ビルド ──
log "Hugo ビルド実行中..."
if hugo --cleanDestinationDir --minify; then
    log "Hugo ビルド成功"
else
    log "ERROR: Hugo ビルド失敗"
    # Slack 通知（任意）
    [ -n "$SLACK_WEBHOOK" ] && curl -s -X POST "$SLACK_WEBHOOK" \
        -H 'Content-Type: application/json' \
        -d '{"text":"[Portal] Hugo ビルドに失敗しました"}'
    exit 1
fi

# ── 4. rsync で本番反映 ──
log "本番環境へ反映中..."
rsync -av --delete \
    --exclude '.git' \
    --exclude '.well-known' \
    "$REPO_DIR/public/" "$PUBLIC_DIR/"

# ── 5. スモークテスト ──
HTTP_CODE=$(curl -s -o /dev/null -w '%{http_code}' http://localhost:80/)
if [ "$HTTP_CODE" != "200" ]; then
    log "ERROR: スモークテスト失敗 (HTTP $HTTP_CODE)"
    exit 1
fi
log "スモークテスト成功 (HTTP $HTTP_CODE)"

# ── 6. Nginx 設定リロード（必要時のみ） ──
# nginx -t && systemctl reload nginx

log "========== デプロイ完了 =========="
```

### 7-3. Webhook レシーバー

Gitea の Webhook を受け取る簡易 HTTP サーバー。零くん、Python でサクッと書いてくれると助かるな。

```python
#!/usr/bin/env python3
"""Gitea Webhook Receiver for Portal Deploy"""
import subprocess
import hmac
import hashlib
from http.server import HTTPServer, BaseHTTPRequestHandler
import os

SECRET = os.environ.get('WEBHOOK_SECRET', '').encode()
PORT = int(os.environ.get('WEBHOOK_PORT', 9000))

class WebhookHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get('Content-Length', 0)))

        # HMAC 検証
        signature = self.headers.get('X-Gitea-Signature', '')
        mac = hmac.new(SECRET, body, hashlib.sha256)
        if not hmac.compare_digest(signature, mac.hexdigest()):
            self.send_response(403)
            self.end_headers()
            return

        # デプロイスクリプトを非同期実行
        subprocess.Popen(['/usr/local/bin/deploy-portal.sh'])

        self.send_response(202)
        self.end_headers()
        self.wfile.write(b'Accepted\n')

    def log_message(self, format, *args):
        pass  # systemd journal に任せる

HTTPServer(('127.0.0.1', PORT), WebhookHandler).serve_forever()
```

```ini
# /etc/systemd/system/webhook-portal.service
[Unit]
Description=Portal Deploy Webhook Receiver
After=network.target

[Service]
Type=simple
User=nginx
WorkingDirectory=/var/www/portal
Environment=WEBHOOK_SECRET=xxxxxxxx
Environment=WEBHOOK_PORT=9000
ExecStart=/usr/bin/python3 /usr/local/bin/webhook-portal.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

### 7-4. デプロイフローの代替案

- **Ansible Pull 方式**：サーバー側から定期 `ansible-pull` で Git リポジトリを取得し、Nginx の配信内容を更新する方式。Webhook が不要でシンプル。
- **GitHub Actions / Gitea Actions**：CI/CD サービスが使えるなら、Runner 上で `hugo build` → `rsync` の方がスマート。ただし学内限定のため、Runner と本番サーバーの疎通が必要（巌さんに確認を）。

---

## 8. R7 ネットワークとの整合性

ここから先は巌さんの領域ですね。私からは「サーバー側として何が必要か」を整理して、巌さんにパスを出せる状態にしておきます。

### 8-1. サーバー側の要求事項（無線系配置）

| 項目 | 要求内容 | 優先度 |
|------|---------|--------|
| **VLAN 所属** | 無線系 VLAN 810 への配置（Proxmox LXC） | 必須 |
| **IP アドレス** | 静的 IP：`172.31.10.40/24`、DGW：`172.31.10.254` | 必須 |
| **DNS** | `172.31.4.10`, `172.31.4.11` | 必須 |
| **経路** | 無線系クライアントVLAN → VLAN 810 へのルーティング設定 | 必須 |
| **DNS 登録** | PowerDNS に `portal.akibi.ac.jp` の A レコード登録（→ 172.31.10.40） | 必須 |
| **FW ポリシー** | クライアント VLAN → VLAN 810 への HTTP(80) 許可 | 必須 |
| **FW ポリシー** | VLAN 810 → Git サーバー への SSH(22) 許可（デプロイ用） | 必須 |
| **FW ポリシー** | VLAN 810 → インターネット への HTTPS(443) 許可（dnf 更新用） | 推奨 |

### 8-2. 想定するネットワークトポロジ（無線系配置）

```
┌──────────────────────────────────────────────────────────────────────┐
│                        インターネット                                   │
└─────────────────────────────┬────────────────────────────────────────┘
                              │
                    ┌─────────┴─────────┐
                    │   コアルーター     │
                    └─────────┬─────────┘
                              │
    ┌─────────────┬───────────┼───────────┬──────────────┐
    │             │           │           │              │
┌───┴────┐  ┌─────┴─────┐ ┌──┴───┐ ┌─────┴──────┐ ┌────┴──────┐
│WLAN_NET│  │CProom_Mac │ │INV   │ │  VLAN 810  │ │ Guest     │
│VLAN 100│  │_NET       │ │Chrome│ │(ポータル)  │ │(対象外)   │
│10.10.  │  │VLAN 163   │ │book  │ │172.31.10.  │ │          │
│0.0/21  │  │10.16.2.0/ │ │VLAN  │ │   0/24     │ │          │
│        │  │    23     │ │300   │ │            │ │          │
│(学生・ │  │(教室Mac)  │ │10.30.│ │ ┌────────┐ │ │          │
│教職員  │  │           │ │10.0/ │ │ │web-    │ │ │          │
│Wi-Fi)  │  │           │ │ 24   │ │ │portal  │ │ │          │
└───┬────┘  └─────┬─────┘ └──┬───┘ │ │(Proxmox│ │ │          │
    │             │           │     │ │  LXC)  │ │ │          │
    └─────────────┴───────────┘     │ └────────┘ │ │          │
         アクセス許可（HTTP:80）→   └─────┬──────┘ └──────────┘
                                          │
                                    VLAN 間ルーティング構成済み
```

### 8-3. 巌さんへの確認依頼事項

1. **VLAN 810 → Git サーバー（有線系）の経路**：Proxmox LXC（VLAN 810）から有線系の Git サーバーへの疎通を許可ください。
2. **VLAN 間ルーティング**：VLAN 100（WLAN_NET）、VLAN 163（CProom_Mac_NET）、VLAN 300（INV_Chromebook）→ VLAN 810 への HTTP(80) 許可設定をお願いします。
3. **学内 DNS の登録**：`portal.akibi.ac.jp` → `172.31.10.40` の A レコード追加をお願いします。

---

## 9. 構築手順（サマリ）

零くんが Ansible Playbook を書くときのチェックリストとして使ってください。

### Phase 1：LXC コンテナ準備
- [ ] Proxmox VE ホストで LXC テンプレートをダウンロード（`rockylinux-9-default`）
- [ ] `pct create` でコンテナ作成（2 vCPU, 1 GB RAM, 20 GB ディスク, unprivileged）
- [ ] ホスト名設定：`web-portal`
- [ ] ネットワーク設定：`vmbr0`, IP=`172.31.10.40/24`, GW=`172.31.10.254`, VLAN 810
- [ ] タイムゾーン：`Asia/Tokyo`
- [ ] `chronyd` 有効化（NTP 同期）
- [ ] SELinux：`enforcing` 維持
- [ ] `firewalld`：HTTP(80) のみ許可（＋ SSH(22) は管理セグメントからのみ許可推奨）

### Phase 2：ミドルウェア
- [ ] `dnf install -y nginx nginx-mod-http-headers-more git hugo curl`
- [ ] Nginx 設定ファイル配置
- [ ] `nginx -t` で構文チェック
- [ ] `systemctl enable --now nginx`
- [ ] 動作確認（`curl http://localhost/`）

### Phase 3：コンテンツ配置
- [ ] `/var/www/portal/source/` に Hugo プロジェクトを `git clone`
- [ ] 初回ビルド：`hugo --minify`
- [ ] `/var/www/portal/public/` に Nginx のドキュメントルートを向ける
- [ ] 表示確認

### Phase 4：自動デプロイ
- [ ] デプロイスクリプト配置（`/usr/local/bin/deploy-portal.sh`）
- [ ] Webhook レシーバー配置（`/usr/local/bin/webhook-portal.py`）
- [ ] systemd サービス登録・有効化
- [ ] Gitea Webhook 設定
- [ ] 動作確認（Git push → 自動デプロイ → サイト反映）

### Phase 5：監視・バックアップ
- [ ] 監視テンプレートに `web-portal` を追加
- [ ] logrotate 設定確認
- [ ] Proxmox vzdump バックアップスケジュール設定
- [ ] Git リポジトリの定期バックアップ確認（Gitea 側）

---

## 10. セキュリティ補足

月音さんの領域ですが、サーバー側として考慮しておくべきポイントを挙げておきます。

| 項目 | 対策 | 優先度 |
|------|------|--------|
| **OS パッケージ更新** | `dnf-automatic` でセキュリティアップデート自動適用（毎日 04:00） | 必須 |
| **SSH 公開鍵認証** | パスワード認証無効化、root ログイン禁止 | 必須 |
| **SELinux コンテキスト** | `/var/www/portal/public/` に `httpd_sys_content_t` を適切に設定 | 必須 |
| **ファイル改ざん検知** | AIDE（`dnf install aide`）で週次整合性チェック | 推奨 |
| **お問い合わせフォーム** | CSRF トークン、入力サニタイズ（静的サイトでも Formspree 等の外部サービスの検討） | 推奨 |
| **侵入検知** | UDM ProMax 側の IPS/IDS シグネチャで対応（Nginx 単体では限界あり） | 推奨 |

```bash
# SELinux コンテキスト設定
semanage fcontext -a -t httpd_sys_content_t "/var/www/portal/public(/.*)?"
restorecon -Rv /var/www/portal/public

# dnf-automatic 設定
dnf install -y dnf-automatic
# /etc/dnf/automatic.conf で apply_updates = yes に変更
systemctl enable --now dnf-automatic.timer
```

---

## 11. 参考情報

### 11-1. 関連ドキュメント

| ドキュメント | パス |
|-------------|------|
| ワイヤーフレーム設計書 | `docs/03_reports/20260701000000_情報センターポータル_ワイヤーフレーム設計.md` |
| R7 仕様書レビュー総括 | `docs/03_reports/20260630182000_R7仕様書レビュー総括.md` |
| R7 ネットワーク構成 | `docs/05_R7_system_const/` 配下 |
| 仮想マシンリソース一覧 | `docs/05_R7_system_const/仮想マシン使用IPアドレス、ホスト名、リソース設定案一覧.xlsx` |
| 監視対象定義 | `docs/05_R7_system_const/監視対象項目・プロセス定義一覧シート.xlsx` |

### 11-2. 外部リファレンス

- [Rocky Linux 9 ドキュメント](https://docs.rockylinux.org/)
- [Nginx 公式ドキュメント](https://nginx.org/en/docs/)
- [Hugo 公式ドキュメント](https://gohugo.io/documentation/)
- [Blowfish テーマ](https://github.com/nunocoracao/blowfish)
- [Blowfish ドキュメント](https://blowfish.page/)

---

## 12. 有線系・無線系 2 系統同時デプロイ構成

後輩くんから「有線系と無線系の両方に同じサイトをデプロイしたい」という相談をもらったので、このセクションで技術レビューと設計補足をまとめるわね。

### 12-1. 全体アーキテクチャレビュー

提案された構成をあらためて図に起こすと、こうなるわ。

```
                          GitHub（private リポジトリ）
                          （ソース・オブ・トゥルース）
                               ↑    ↑
                     mirror sync  mirror sync（outbound HTTPS）
                          ┌──┴──────┴──┐
              push webhook│ Gitea1    Gitea2 │push webhook
              ┌──────────┴──┐    ┌──┴──────────┐
              │   Nginx     │    │   Nginx     │
              │  (有線系)    │    │  (無線系)    │
              │ LXC@VLAN 802│    │ LXC@VLAN 889 │
              └─────────────┘    └─────────────┘
                  ↑ アクセス          ↑ アクセス
              有線系クライアント    無線系クライアント
```

#### 技術的な成立性：**問題なし**

この構成、結論から言うとちゃんと成立するわ。理由はこう：

| 観点 | 評価 | 理由 |
|------|------|------|
| **GitHub → Gitea ミラー** | ◎ | 両系とも outbound HTTPS 可能。Gitea のミラー機能は外部リポジトリを定期ポーリングする pull 型なので、GitHub 側からオンプレへの inbound 接続が不要 |
| **Gitea → サーバー Webhook** | ◎ | 各 Gitea から「自分のネットワーク内」の Nginx サーバーに Webhook を飛ばすだけ。系をまたぐルーティングは不要 |
| **コンテンツの一貫性** | ○ | GitHub が唯一のソースなので、両系の Gitea が同じものをミラーしている限り、ビルド結果も同一。ただしミラー同期のラグ（デフォルト 8 時間）に注意 |
| **障害時の独立性** | ◎ | 各有線系／無線系で独立してデプロイするので、片系の障害がもう一方に波及しない |
| **メンテナンス性** | ○ | デプロイスクリプトは同一のものを両系で使い回せる。Nginx 設定は IP 制限部分のみ差分あり |

#### 気をつけるべきポイント

この設定、ちょっと引っかかりやすいところが 2 つあるの。

**① ミラー同期の遅延**

Gitea のミラーはデフォルトで **8 時間おき** に同期する設定になっているの。つまり、GitHub に push してから最大 8 時間、学内サイトに反映されない可能性がある。緊急のお知らせを即時反映したい場合、以下のいずれかの対策が必要よ：

- **Gitea 側でミラー間隔を短縮**（例：5 分おき）。`/etc/gitea/app.ini` の `[cron]` セクションで調整可能。
- **GitHub Actions で Gitea へ mirror push**。GitHub 側から `secrets.GITEA_TOKEN` を使って Gitea に push する方式。outbound HTTPS が使えるならこの方式が最も即時性が高い。
- **手動同期ボタン**。Gitea のリポジトリ画面に「Sync Now」ボタンがあるので、緊急時は手動で同期。

私のおすすめは **GitHub Actions による push 型ミラー** ね。即時性が一番高いし、GitHub 側で完結するから Gitea の cron 設定をいじる必要もないの。

**② Webhook の二重発火リスク**

Gitea のミラー同期時、新しいコミットが取り込まれると push イベントの Webhook が発火する。これは問題ないのだけど、**手動で Sync Now を押しても Webhook が発火する**から、意図しない再デプロイが走る可能性はあるわ。でも零くんが実装してくれた `deploy-portal.sh` には「変更がなければスキップ」の仕組みが入っているから、実害はないはず。ナイス設計ね、零くん。

---

### 12-2. Gitea ミラー設定の具体的な手順

後輩くん、ここは画面を見ながら一緒に設定していくイメージで説明するわね。Gitea1（有線系）と Gitea2（無線系）の両方で同じ作業をするから、**1 台目で手順を確認して、2 台目は同じように**、ね。

#### Step 1：GitHub 側で Personal Access Token を発行

1. GitHub にログイン → Settings → Developer settings → Personal access tokens → Tokens (classic)
2. 「Generate new token (classic)」をクリック
3. スコープは **`repo`**（プライベートリポジトリの読み取りに必要）だけチェック
4. トークンをコピーして安全な場所に保管（Gitea 設定時に使う）

> **千景のメモ**：Fine-grained token でも構わないけれど、Gitea のミラー機能との相性を考えると Classic の方が無難よ。有効期限は切らさないように気をつけてね。

#### Step 2：Gitea でミラーリポジトリを作成

1. Gitea にログイン → 右上の「＋」→ 「New Migration」
2. 「Git」タブを選択
3. **Clone Address**：`https://github.com/<owner>/<repo>.git`
4. **Authorization**：`Username` に GitHub のユーザー名、`Password` に Step 1 で発行したトークンを入力
5. **Repository Name**：任意（例：`portal-hugo`）
6. **This repository will be a mirror**：**必ずチェック**！
7. 「Migrate Repository」をクリック

```bash
# 補足：CLI で確認したい場合（Gitea API）
curl -X GET "https://gitea.akibi.ac.jp/api/v1/repos/infra/portal-hugo" \
  -H "Authorization: token <gitea_token>" | jq '.mirror'
# → true が返ればミラー設定完了
```

#### Step 3：ミラー同期間隔の調整（推奨）

デフォルトの 8 時間間隔では遅すぎるから、短くしておきましょう。

```ini
# Gitea サーバーの /etc/gitea/app.ini
[cron]
# ミラー同期間隔（デフォルト: @every 8h → 5 分に短縮）
SCHEDULE = @every 5m

# 変更後は Gitea を再起動
systemctl restart gitea
```

> **注意**：GitHub API のレート制限（認証済みで 5,000 req/hour）に引っかからないよう、5 分間隔で十分よ。もし複数のミラーリポジトリがあるなら 10 分でもいいかもしれないわ。

#### Step 4：Webhook の設定

Gitea のミラー同期で取り込まれたコミットも push イベントとして Webhook が発火するから、通常の Webhook 設定と同じで大丈夫。

1. ミラーリポジトリの Settings → Webhooks → Add Webhook → Gitea
2. **Target URL**：
   - 有線系 Gitea1 → `http://<有線系サーバーIP>:9000/`
   - 無線系 Gitea2 → `http://10.100.10.22:9000/`
3. **HTTP Method**：POST
4. **Secret**：Ansible 実行時に指定した `webhook_secret` の値（両系で共通にして OK）
5. **Trigger On**：Push events
6. **Active**：チェック

#### Step 5：動作確認

```bash
# 1. Gitea のミラー同期が動作しているか確認
#    リポジトリ画面の「Sync Now」ボタンを押して、最新コミットが取り込まれるか確認

# 2. Webhook の疎通確認
#    Gitea の Webhook 設定画面で「Test Delivery」→ 200 または 202 が返れば OK

# 3. GitHub にテストコミットを push して、5 分以内にサイトが更新されるか確認
#    ※ ミラー同期間隔に依存。即時確認したい場合は Sync Now を手動クリック
```

---

### 12-3. deploy-portal.sh の有線系適用可否

結論から言うわ：**そのまま使える**。零くんの実装した `deploy-portal.sh` は非常によくできていて、ネットワーク環境に依存する箇所がほとんどないの。

#### 差分の有無

| 項目 | 無線系用 | 有線系用 | 差分 |
|------|---------|---------|------|
| リポジトリパス (`/var/www/portal/source`) | 同じ | 同じ | **なし** |
| 公開ディレクトリ (`/var/www/portal/public`) | 同じ | 同じ | **なし** |
| Hugo ビルドコマンド | 同じ | 同じ | **なし** |
| スモークテスト (`curl localhost:80`) | 同じ | 同じ | **なし** |
| git remote URL（clone 時に決まる） | Gitea2（無線系） | Gitea1（有線系） | clone 時に吸収 |
| Webhook レシーバーの LISTEN 先 | `0.0.0.0:9000` | `0.0.0.0:9000` | **なし** |
| Slack Webhook URL（任意） | 同じ | 同じ | **なし** |

唯一気にするべきは、**初回 clone 時に正しい Gitea の remote URL を指定すること**だけ。これは `deploy-portal.sh` の責務ではなく、Ansible や手動セットアップの段階で済ませておく作業だから、スクリプトの修正は不要よ。

```bash
# 有線系サーバーでの初回 clone 例
cd /var/www/portal/source
git clone git@gitea1.akibi.ac.jp:infra/portal-hugo.git .
```

#### Webhook レシーバーについて

`webhook-portal.py` も共通で使えるわ。`0.0.0.0:9000` で LISTEN しているから、Gitea からの Webhook をどちらの環境でも受けられる。ファイアウォールで `9000/tcp` を適切に制限するのを忘れないでね。

---

### 12-4. 両系運用時の注意点

ここが一番大事なところだから、項目ごとにしっかり説明するわね。

#### ① コンテンツの競合・不整合

「両系でサイトの内容がズレたらどうしよう」という心配があると思うけど、大丈夫。**GitHub が唯一のソース・オブ・トゥルース**だから：

- 各系の Gitea は GitHub をミラーするだけ（直接 push を受け付けない）
- Hugo ビルドは完全に再現性がある（同じソース → 同じ成果物）
- 万一ミラー同期が失敗した場合は、その系だけが古い内容になる。もう一方には影響しない

**ただし**：ミラー同期に失敗したことに気づける仕組みが必要よ。Gitea の管理画面で同期ステータスを確認するか、監視に組み込んでね。

#### ② DNS 戦略：ラウンドロビンは**非推奨**

後輩くん、ここは特に気をつけて。DNS ラウンドロビン（同じホスト名に 2 つの A レコードを登録）は、今回の構成だと **うまく動かない**。理由は：

1. 有線系クライアントと無線系クライアントは**ネットワークが分離**されている
2. ラウンドロビンで有線系クライアントが無線系サーバーの IP を引いてしまうと、FortiGate ⇔ UDM ProMax 間の経路がなければ**接続できない**
3. 逆もしかり。無線系クライアントが有線系 IP を引くと詰む
4. 仮に経路があったとしても、片系のサーバーがダウンしていると **50% の確率でエラー**になる

**推奨案：PowerDNS の Split-Horizon（View）機能を使う**

```
# PowerDNS に 2 つの View を定義

View "yukan"（有線系クライアント向け）:
  portal.akibi.ac.jp.  IN  A  <有線系サーバーのIP>

View "musen"（無線系クライアント向け）:
  portal.akibi.ac.jp.  IN  A  10.100.10.22
```

これなら同じホスト名 `portal.akibi.ac.jp` でアクセスしても、クライアントが属するネットワークに応じて適切な IP が返るわ。実装は巌さんの領域だから、私からバトンタッチするわね。

**代替案（Split-Horizon が使えない場合）**：

| 案 | 内容 | メリット | デメリット |
|----|------|---------|-----------|
| **別ホスト名** | `portal.akibi.ac.jp`（無線系）, `portal2.akibi.ac.jp`（有線系） | シンプル | 利用者が使い分けを意識する必要あり |
| **片系のみ運用** | 有線系サーバー1台だけにして、経路集約 | 運用負荷が最低限 | 現行の有線/無線分離と矛盾、SPOF |
| **常に DHCP で払い出す URL を系別に設定** | 系ごとにブラウザの既定ページを変える | ユーザーは意識不要 | 運用管理の手間 |

Split-Horizon が一番スマートだから、巌さんに「PowerDNS の View 機能って使えますか？」って聞いてみて。R7 の PowerDNS ならたぶん対応しているはずよ。

#### ③ デプロイの同期タイミング

GitHub に push してから両系に反映されるまでのタイムラインは以下のとおり：

```
T+0      : GitHub に push
T+0〜5m  : Gitea1 ミラー同期 → Webhook → deploy-portal.sh（有線系反映）
T+0〜5m  : Gitea2 ミラー同期 → Webhook → deploy-portal.sh（無線系反映）
```

両系の Gitea がバラバラのタイミングで GitHub をポーリングするから、**最大 5 分程度の反映ズレ**が発生しうるわ。緊急性の高い更新では、両系の Gitea で手動「Sync Now」を押してから数分待てば揃うはず。

#### ④ 監視の追加項目

2 系統運用になると監視も倍になるから、以下の項目を追加してね。

| # | 監視項目 | 対象 | 備考 |
|---|---------|------|------|
| 1 | Gitea ミラー同期ステータス | Gitea1, Gitea2 | 「最終同期時刻が 10 分以上前」で Warning |
| 2 | 両系のページ内容一致チェック | 両 Nginx | 定期的にトップページの checksum を比較 |
| 3 | Webhook レシーバー死活 | 両サーバー | 既存監視に追加 |
| 4 | 有線系サーバーの追加監視 | 有線系サーバー | 無線系と同じ監視項目を適用 |

```bash
# 両系の内容一致チェック（cron で定期実行）
#!/bin/bash
WIRED_HASH=$(curl -s http://<有線系IP>/ | sha256sum | cut -d' ' -f1)
WIRELESS_HASH=$(curl -s http://10.100.10.22/ | sha256sum | cut -d' ' -f1)
if [ "$WIRED_HASH" != "$WIRELESS_HASH" ]; then
    echo "[WARN] 両系のコンテンツが一致しません"
fi
```

#### ⑤ 切り戻し・障害時対応

**片系がダウンした場合**：
- もう一方の系は引き続きサービス可能（ネットワークが分離されているため）
- ただし、ダウンした系の利用者は当然アクセスできない
- 復旧手順は通常の `pct restore` または Ansible 再実行で OK

**両系ともダウンした場合**：
- 物理インフラレベルの障害が疑われる（Proxmox ホスト障害、ネットワーク断など）
- バックアップからの復旧＋巌さん・月音さんへの緊急連絡

---

### 12-5. 有線系側のサーバー構成案

無線系で設計した内容をベースに、有線系の差分だけまとめるわ。

#### LXC コンテナ設計（有線系）

| 項目 | 無線系 | 有線系 | 備考 |
|------|--------|--------|------|
| **仮想化基盤** | Proxmox VE（無線系ノード） | Proxmox VE（有線系ノード） または Nutanix | R7 の有線系仮想化基盤に合わせる |
| **OS** | Rocky Linux 9 | Rocky Linux 9 | 統一 |
| **vCPU** | 2 cores | 2 cores | 同一 |
| **メモリ** | 1 GB | 1 GB | 同一 |
| **スワップ** | 512 MB | 512 MB | 同一 |
| **ディスク** | 20 GB | 20 GB | 同一 |
| **VLAN** | 889 (WLAN_VM) | 802 (有線系 VM セグメント) ※要確認 | 巌さんに VLAN ID とセグメントを確認 |
| **IP** | 10.100.10.22/24 | ※巌さんに割当依頼 | 有線系 VM 用のアドレスブロックから |
| **ホスト名** | `web-portal` | `web-portal-yukan` or `portal-yukan` | 区別できる名前に |
| **Nutanix の場合** | — | VM として構築（軽量なので 2vCPU/2GB 推奨） | Nutanix は LXC 非対応のため |

> **補足**：有線系の仮想化基盤が Nutanix AHV の場合は、LXC ではなく **VM** になります。その分メモリは 2GB に上げたほうが安全だけど、OS＋Nginx＋Hugo なら 2GB あれば余裕よ。ディスクも 40GB にしておいて。

#### Nginx 設定の差分（portal.conf）

無線系用の `portal.conf.j2` と比べて **変更が必要なのはアクセス制限（allow/deny）の部分だけ**。

```nginx
# 有線系用 portal.conf の allow/deny 部分（差分のみ抜粋）
# 有線系ネットワークのセグメントを許可（04_IPプレフィックス、VLAN設定案.xlsx 実値）

allow 172.16.0.0/12;     # 有線系全クライアント帯域
allow 10.100.10.0/24;    # 無線系 WLAN_VM（相互運用）
deny all;
```

> **確定済み**：`04_IPプレフィックス、VLAN設定案.xlsx` より、有線系全サブネットは `172.16.0.0/12` でカバー。詳細は `20260702090000_情報センターポータル_有線系追補設計書.md` 参照。

#### Ansible インベントリの追加

```ini
# inventory.ini に有線系ホストを追加
[web-portal-wireless]
web-portal.akibi.ac.jp ansible_host=10.100.10.22

[web-portal-wired]
portal-yukan.akibi.ac.jp ansible_host=<有線系IP>

[web-portal:children]
web-portal-wireless
web-portal-wired

[web-portal:vars]
ansible_user=root
ansible_python_interpreter=/usr/bin/python3
```

#### Ansible の修正が必要な箇所

`roles/portal/tasks/main.yml` の大部分はそのまま使えるけど、以下の 2 点は **変数化** して両系で出し分けられるようにするのがベストね。

| 修正箇所 | 現状 | 修正案 |
|---------|------|--------|
| Nginx `portal.conf` の `allow` 行 | 無線系の IP がハードコード | テンプレート変数 `{{ allowed_networks }}` にしてインベントリ変数で切り替え |
| `deploy-portal.sh` の git remote URL | 初回 clone 時に決まる | clone 時に正しい Gitea を指定するだけなので修正不要 |

```yaml
# group_vars/web-portal-wireless.yml
allowed_networks:
  - 10.10.0.0/21
  - 10.16.2.0/23
  - 10.30.10.0/24
  - 10.100.10.0/24
  - 10.100.10.1/32

# group_vars/web-portal-wired.yml
allowed_networks:
  - 10.0.0.0/16     # ※要確認：有線系クライアントの実際のセグメント
  # ... 巌さん確認後に追加
```

```nginx
{# portal.conf.j2 に変数展開を追加 #}
{% for network in allowed_networks %}
    allow {{ network }};
{% endfor %}
    deny all;
```

これは後で零くんに「ポータルの Ansible、有線系と無線系で Nginx の allow 設定を変数化してほしい」ってお願いするわ。

---

### 12-6. 有線系・無線系 比較早見表

| 項目 | 無線系 | 有線系 |
|------|--------|--------|
| **仮想化基盤** | Proxmox VE（LXC） | Proxmox VE（LXC）or Nutanix（VM） |
| **VLAN** | 889 (WLAN_VM) | 802（有線系 VM）※要確認 |
| **IP アドレス** | 10.100.10.22/24 | ※巌さんに割当依頼 |
| **Git サーバー** | Gitea2（無線系内） | Gitea1（有線系内） |
| **ミラー元** | GitHub | GitHub（同一リポジトリ） |
| **Webhook URL** | `http://10.100.10.22:9000/` | `http://<有線系IP>:9000/` |
| **アクセス元** | 無線系クライアント VLAN | 有線系クライアント VLAN |
| **DNS** | Split-Horizon View "musen" | Split-Horizon View "yukan" |
| **デプロイスクリプト** | `deploy-portal.sh`（共通） | `deploy-portal.sh`（共通） |
| **Nginx allow 設定** | 無線系セグメント | 有線系セグメント |

---

### 12-7. 構築手順（有線系追加分）

基本的な流れは無線系の構築手順書（`20260701170000_`）と同じ。差分だけ抜き出すわね。

#### Phase 1：インフラ準備（巌さん＋千景）

- [ ] 有線系 VM セグメントの VLAN ID と IP アドレスを確定
- [ ] PowerDNS に Split-Horizon View 設定（または代替 DNS 戦略の確定）
- [ ] LXC/VM 作成（有線系仮想化基盤上）

#### Phase 2：ミドルウェア（零くん）

- [ ] Ansible の変数・テンプレート修正（`allowed_networks` 変数化）
- [ ] `group_vars/web-portal-wired.yml` 作成
- [ ] `inventory.ini` に有線系ホスト追加
- [ ] 有線系サーバーに Ansible 実行

#### Phase 3：Git/Gitea（千景）

- [ ] Gitea1 に GitHub ミラーリポジトリ作成
- [ ] Gitea1 の Webhook 設定（→ 有線系 Nginx サーバー）
- [ ] ミラー同期間隔の短縮設定

#### Phase 4：結合テスト（全員）

- [ ] 有線系クライアント → 有線系 Nginx → 200 OK
- [ ] GitHub push → Gitea1 同期 → 有線系デプロイ → サイト反映
- [ ] GitHub push → Gitea2 同期 → 無線系デプロイ → サイト反映
- [ ] 両系のコンテンツ一致確認
- [ ] DNS Split-Horizon の動作確認

---

## おわりに

後輩くん、以上が情報センターポータルのサーバー構成設計案です。静的サイトということで、全体的に「シンプルに、堅牢に」をモットーにまとめてみました。

特にお伝えしたいのは：

1. **リソースは最小限で**。Proxmox LXC は極めて軽量なので、「念のため多めに」は運用負荷の無駄遣いです。足りなければいつでもホットプラグで増やせます。
2. **バックアップの主役は Git**。vzdump スナップショットは補助です。「Git さえあれば復旧できる」状態を常に維持してください。
3. **デプロイフローは零くんが美しく仕上げてくれるはず**。私のスクリプトはたたき台なので、好きにリファクタリングしてね、零くん。

まずは焦らず順を追って、LXC コンテナ作成から始めていきましょう。何か引っかかったら、いつでも声をかけてくださいね。

---

### 次ステップと担当

| # | タスク | 担当 |
|---|--------|------|
| 1 | Proxmox LXC コンテナ作成（Rocky Linux 9, VLAN 810） | 千景 |
| 2 | Nginx 設定の Ansible Playbook 化 | 零 |
| 3 | VLAN 810 経路・DNS 登録 | 巌 |
| 4 | VLAN 間 FW ポリシー設定 | 月音 |
| 5 | DNS レコード登録（portal.akibi.ac.jp → 172.31.10.40） | 巌 |
| 6 | Hugo プロジェクト雛形作成 | 凪＋零 |
| 7 | デプロイスクリプト IaC 化 | 零 |
| 8 | 監視設定追加 | 千景＋零 |
| 9 | バックアップ設定 | 千景 |
| 10 | 結合テスト | 全員 |

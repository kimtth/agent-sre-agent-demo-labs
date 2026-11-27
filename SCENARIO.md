## デモ シナリオ

すべて SRE Agent ポータル（https://sre.azure.com → `sre-agt-run`）の画面から操作します。環境固有の値（サブスクリプション、リソース名、URL など）はリポジトリ直下の `.env` で管理します（`.env.example` をコピーして作成）。
所要時間の目安は各 5〜10 分です。デモ前に Ticketing App の `/healthz` と Grubify の `/api/restaurants` が 200 を返すことを確認してください。

### 前提（デモ前に確認）

| 項目 | 内容 |
|---|---|
| エージェント | `sre-agt-run`（Review モード） |
| Onboarding Lab | `obd-*` リソース（Ticketing App / App Service） |
| Starter Lab | `stl-*` リソース（Grubify API / Container Apps） |
| Foundry 連携 | **Agent to Agent → Outgoing Connections** に `sre-a2a-foundry-agent` があること |

---

### シナリオ 1: Grubify の障害を調査する（Starter Lab・Azure Monitor アラート）

> **Grubify は API のみ**: フロントエンドはデプロイしていないため、ルート `/` は画面がなく 404 になります（正常）。
> - `/api/restaurants` → 200
> - `/` → 404（画面なし）。`/health` も 404。Grubify のソース（`dm-chelupati/grubify`）に `/health` ルートが無いためで、`break-app.sh` の最初のヘルスチェックは警告になるが動作に影響はない。ヘルス確認には `/api/restaurants` を使う。
> - 主な API: `/api/restaurants`、`/api/fooditems`、`/api/cart/{userId}`、`/api/orders`（Swagger/OpenAPI 画面は無し）。
> - 障害発生中は `/api/restaurants` も 404 や 5xx になることがあります。

**見せたいこと**: アラート → レスポンスプラン → カスタムエージェント `incident-handler` が自動調査し、Runbook に沿って原因を特定する。

1. 障害を起こす（PowerShell 7 / Git Bash）。
   ```bash
   cd labs/starter-lab
   ./scripts/break-app.sh
   ```
2. SRE Agent 画面の **Incidents** を開く。`stl-alert-http-5xx-starter-lab` が発火すると（`break-app.sh` 実行後、約5〜8 分。アラートは1分間隔・5分ウィンドウで評価され、これが最短）、`incident-handler` が自動で調査を開始する。
3. すぐに見せたい場合は **New chat** で入力欄に `/` だけを入力し、候補から `incident-handler` を選ぶ（`/agent` と打つ必要はない）。候補に出ない場合は、`/` を使わず通常のチャットで次の文の先頭に「incident-handler に調査させて：」を付けて入力する。
   > Grubify (`stl-ca-grubify-*`) で 5xx エラーが増えています。ナレッジベースの Runbook に沿って原因を調査してください。
4. 注目ポイント:
   - 過去の類似インシデントとナレッジ（Runbook）を検索している
   - Log Analytics / Azure CLI の読み取りコマンドで証拠（エラー率・メモリ）を集めている
   - Review モードのため、修復操作は承認を求められる（勝手に変更しない）

---

### シナリオ 2: チェックアウト障害を調査する（Onboarding Lab・App Insights）

**見せたいこと**: `/healthz` は正常でもチェックアウトが失敗する「見えにくい障害」を、App Insights の証拠と設定変更（`APP_FAULT_ENABLED`）から突き止める。

1. 障害を起こす。
   ```powershell
   . .\scripts\load-env.ps1   # ルートの .env を読み込む（TICKETING_APP_NAME など）
   az webapp config appsettings set -g $env:AZURE_RESOURCE_GROUP -n $env:TICKETING_APP_NAME --settings APP_FAULT_ENABLED=true
   ```
   Ticketing App の画面でチェックアウトを数回実行し、失敗を発生させる。`obd-*-checkout-failures` アラートが発火すると、ワークフロー `alert-investigation` が調査を開始する。
2. SRE Agent 画面の **Incidents** / **Chats** で調査の進行を見せる。手動の場合は **New chat** で次を入力する。
   > Ticketing App の `POST /checkout` が失敗しています。App Insights と App Service の設定から原因を調査してください。
3. 注目ポイント:
   - `/healthz` が 200 でも正常とは判断しない
   - `POST /checkout` の失敗数・ステータス・所要時間を App Insights で確認
   - App Service の最近の設定変更（`APP_FAULT_ENABLED`）を原因として指摘
4. 復旧: `APP_FAULT_ENABLED=false` に戻し、新しい `POST /checkout` が成功することを確認する。

---

### シナリオ 3: Foundry 上のエージェントと連携する（Agent to Agent）

**見せたいこと**: SRE Agent が、Microsoft Foundry 上の別チームのエージェントへ A2A プロトコルで問い合わせ、回答を受け取る。

1. SRE Agent 画面の左メニュー **Agent to Agent** を開く。
   - **Outgoing Connections** に `sre-a2a-foundry-agent`（Microsoft Foundry）が登録されていることを見せる。
   - **Save & check** で Foundry 側の Agent Card が読み取れることを見せる。
2. **New chat** で次を入力する。
   > Ask sre-a2a-foundry-agent who it is
3. チャット内の **Remote agent** アクティビティカードで、質問と返答を展開して見せる。期待する返答: `I am agent in ms foundry.`
4. **Agent to Agent → Conversations**（Outgoing）で、やり取りの履歴が残ることを見せる。
5. 補足: Foundry 側エージェントは最小構成（常に固定文を返す）。A2A で別プラットフォームのエージェントと接続できることの実証が目的。

> 注意: この連携は未検証の部分があります。リハーサルで `RemoteAgent` ツールが有効（Tools）であること、返答が返ることを事前に必ず確認してください。

---

### シナリオ 4: GitHub コードリポジトリ連携（ソースコードから根本原因を特定）

**見せたいこと**: SRE Agent が GitHub のリポジトリ（Grubify の fork）に接続し、ログ・メトリクスの証拠とソースコードを突き合わせて根本原因（`ファイル:行`）を特定し、GitHub Issue を自動起票する。

**事前準備（デモ前に 1 回だけ。ブラウザ操作あり）**

1. https://github.com/dm-chelupati/grubify を自分のアカウントに fork する（Settings → Features → Issues を有効化）。
2. ルートの `.env` に `GITHUB_USER=<自分の GitHub ユーザー名>` を設定する。
3. GitHub 連携を有効にする（Git Bash）。表示された OAuth の URL をブラウザで開き、GitHub を認可する。
   ```bash
   cd labs/starter-lab
   bash scripts/setup-github.sh "<GITHUB_USER>"
   ```
   これで OAuth 接続、コードリポジトリ `<GITHUB_USER>/grubify`、サブエージェント `code-analyzer` / `issue-triager`（GitHub ツール付き）が `sre-agt-run` に追加される。

**デモ手順**

1. SRE Agent 画面で GitHub 連携とリポジトリが登録されていることを見せる（**Settings → Connectors** などの GitHub 項目、**Builder → Custom agents** の `code-analyzer` / `issue-triager`）。
2. 障害を起こす（シナリオ 1 と同じ）。
   ```bash
   cd labs/starter-lab && ./scripts/break-app.sh
   ```
3. **New chat** で `/` を入力し `code-analyzer` を選び、次を入力する。
   > Grubify (`stl-ca-grubify-*`) で 5xx エラーが増えています。Runbook に沿ってログとメトリクスを調べ、ソースコードと突き合わせて根本原因を特定し、GitHub Issue を作成してください。
4. 注目ポイント:
   - ログ・メトリクスの証拠に加え、リポジトリのコード（カートのメモリ上保持、解放なし）を読んで `ファイル:行` で原因を指摘する
   - 提案する修正案と、インシデントレポート形式（Summary / Impact / Timeline / Evidence / Root Cause / Remediation）で Issue が作成される
5. 自分の fork の **Issues** タブで、作成された Issue を見せる。
6. 補足: `issue-triager` は 12 時間ごとのスケジュールタスク `triage-grubify-issues` で、`[Customer Issue]` を含む未対応の Issue を自動で分類・ラベル付けする。

> 注意: GitHub 連携は未セットアップ（`GITHUB_USER` 未設定）です。上の事前準備を行うまでは `code-analyzer` は存在しません。`setup-github.sh` は Starter Lab のエージェント設定を再適用するため、実行後に `incident-handler` が GitHub ツール付きの構成に置き換わります。

---

### リセット

- シナリオ 1: 数分待つと自動で収束します。続けて行う場合は Azure アラートが Resolved になってから再実行してください。
- シナリオ 2: `APP_FAULT_ENABLED=false` に戻す。

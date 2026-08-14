---
name: github-profile-stats-deploy
description: >
  tukuyomil032のGitHubプロフィールに埋め込んでいる統計カード（github-readme-stats、
  github-readme-streak-stats）のセットアップ・障害診断ガイド。両方ともVercelに
  デプロイしたフォークをデータソースとして使い、プロフィールREADME側は静的SVGを
  コミットして参照する構成になっている。README上のカードが「Failed to retrieve
  contributions」「.env was not found」「Missing token in config」を表示している時、
  Vercelのビルドが「No more than 12 Serverless Functions」で失敗する時、
  いずれかのフォークのGitHub Actionsデプロイが落ちた時、PATの期限切れや
  VERCEL_TOKEN/VERCEL_ORG_ID/VERCEL_PROJECT_IDの設定について聞かれた時、
  この構成をまっさらな状態からセットアップしたい時、カードが「死んでる」と
  言われた時に使う。当てずっぽうで直そうとせず、このスキルのチェック順に沿って
  切り分けること — ここで起きる障害はだいたい過去に一度診断済みの原因で、
  エラーメッセージだけを見ても原因が特定できないことが多い。
---

# GitHubプロフィール統計カード — セットアップと障害診断

`tukuyomil032/tukuyomil032`のREADMEに埋め込んでいる2枚のカードは、それぞれ別のフォーク・別のVercelプロジェクトで動いている。

| カード | フォーク元リポジトリ | Vercelプロジェクト | 参照するPHP環境変数 |
|---|---|---|---|
| GitHub Stats | `tukuyomil032/github-readme-stats` | `github-readme-stats` | `PAT_1` |
| Streak Stats | `tukuyomil032/github-readme-streak-stats` | `github-readme-streak-stats` | `TOKEN` |

**どちらのカードも、もうVercelを直接指す`<img>`タグでは表示していない。** 両方ともプロフィールリポジトリにコミットした静的SVGを参照する構成に変わっている。

- `assets/profile/stats-layout-v2.svg`（GitHub Stats、言語比率カードと合成済み）
- `assets/profile/streak-stats.svg`（Streak Stats）

どちらも`tukuyomil032/tukuyomil032`の`scripts/generate-stats-svg.py`が生成する。やっていることは単純で、各Vercelデプロイが返すSVGをそのままfetchしてファイルに書き込むだけ。`.github/workflows/update-stats.yml`がこれを12時間おきに実行し（`workflow_dispatch`で手動起動も可）、変化があればコミットする。つまり2つのVercelデプロイは今や純粋な「バックエンドのデータソース」でしかない — カードの表示が古く見える時に、`vercel.json`やPHP側のコード、Vercelのデプロイ設定を疑うのは筋違いになりつつある。まず疑うべきは、実際にコミットされているSVGの中身そのものだ:

```bash
gh api repos/tukuyomil032/tukuyomil032/contents/assets/profile/streak-stats.svg --jq '.content' | base64 -d | grep -o "Failed to retrieve\|Total Contributions"
```

コミット済みのSVG自体にエラー文言が入っているなら、原因は上流（Vercelデプロイ・PAT）側にある。逆にSVGの中身は正常なのにプロフィールページの表示だけおかしいなら、GitHub側のページキャッシュかブラウザキャッシュを疑った方が早い — 何かが壊れていると決めつける前に、少し待つかハードリロードを試すこと。

2つの環境変数名（`PAT_1`と`TOKEN`）は**互換性がない**。フォーク元のソースコードがそれぞれ独自に決めている名前なので、思い込みで揃えないこと。フォークの実装が変わった場合は都度確認する:

```bash
gh api repos/tukuyomil032/github-readme-streak-stats/contents/api/index.php --jq '.content' | base64 -d
```

## なぜ静的SVG方式にしたのか

以前のバージョンでは、READMEに `<img src="https://…vercel.app/…">` を直接埋め込んでいた。これは動くには動くが、原因の特定に丸一日かかるタイプの壊れ方をした。VercelのエンドポイントがCache-Control: public, max-age=86400を返していたのが根本原因で、一度でもエラー文言入りのレスポンスがどこかにキャッシュされると、実体を直した後もそのキャッシュが生存し続ける限りエラー表示が消えない。しかもこのキャッシュ層は1つではなく3つ独立して存在する — Vercel自身のエッジキャッシュ、GitHubの画像プロキシcamo（upstreamのCache-Controlを尊重する実装で、24時間よりさらに長く保持することもある）、そして閲覧者のブラウザのHTTPキャッシュ。camoのキャッシュだけを`curl -X PURGE`で能動的にクリアしても、残り2層はノータッチのまま残り、しばらくするとまた同じエラーが再発する。

対して、スケジュール実行のActionがサーバー側でSVGをfetchし（毎回キャッシュバスター用のダミークエリを付けて）、それを普通のリポジトリファイルとしてコミットする方式なら、この3層のキャッシュを全部まとめて回避できる。コミットされたファイルにはcamoも長寿命のCache-Controlも介在しない。**もし「Vercel側は直したはずなのに、プロフィールだけ何時間経ってもFailed to retrieve contributionsのまま」という現象に再び遭遇したら、それはトークンやデプロイの問題ではなく、この静的SVG化以前に存在した多層キャッシュの生き残りを疑うべきサインだ。**

## Secrets/トークン一覧

この構成が依存しているものを、生成方法・登録先とあわせて全部並べる。

### ① GitHub Personal Access Token（すべての大元）

- **生成場所**: GitHub → Settings → Developer settings → Personal access tokens → Tokens (classic) → Generate new token（`https://github.com/settings/tokens/new`）
- **スコープ**: `repo` + `read:user`
- **有効期限**: 無期限か長めを推奨。期限切れが今回の障害連鎖の発端だった
- **用途**: 両方のVercelデプロイのPHPコードが、contribution/streakデータをGitHub GraphQL APIから取得するために使う
- **同じ1個のPATを両方のVercelプロジェクトに使い回してよい** — 変数名が違うだけで値は同じでいい。PATのGitHub側「Note」欄はただのラベルで、どのVercel変数名に入れるべきかとは無関係。

### ② Vercelプロジェクトの環境変数（PATの登録先）

| プロジェクト | 変数名 | 登録場所 |
|---|---|---|
| `github-readme-stats` | `PAT_1` | Vercel → 該当プロジェクト → Settings → Environment Variables |
| `github-readme-streak-stats` | `TOKEN` | 同上 |

Environment欄はデフォルト（All Environments）のままでよい。PATをローテーションしたら、両方の変数を更新した上で再デプロイしないと反映されない — 環境変数の変更は既に動いているデプロイに遡って効くことはない。

### ③ GitHub Actions Secrets（`github-readme-streak-stats`のみ必要）

`github-readme-streak-stats`だけ、VercelのGit連携ではなくGitHub Actions経由でデプロイしている（理由は下の「Vercelデプロイが失敗する場合」参照）。登録場所は `github-readme-streak-stats` → Settings → Secrets and variables → Actions。

| Secret名 | 中身 | 取得方法 |
|---|---|---|
| `VERCEL_TOKEN` | Vercel APIトークン | Vercel → Account Settings → Tokens → Create Token（`https://vercel.com/account/tokens`）。**必ずFull Account/Teamスコープで作る**。プロジェクト限定スコープだと、素のREST APIは叩けるのに`vercel pull`が「Could not retrieve Project Settings」で失敗する |
| `VERCEL_ORG_ID` | `team_...`で始まるID | Vercel → Team Settings → General → Team ID。個人のHobbyアカウントでも表示される。Account SettingsのUser ID（`team_`プレフィックスなし）とは別物なので注意 |
| `VERCEL_PROJECT_ID` | `prj_...`で始まるID | 対象プロジェクト → Settings → General → Project ID |

3つの中で`VERCEL_TOKEN`だけが正真正銘の機微情報なので、シェル履歴を経由させずGitHub UIから直接貼るのが安全。`VERCEL_ORG_ID`と`VERCEL_PROJECT_ID`は単なる識別子（認証情報ではない）なので、`gh secret set NAME --repo owner/repo --body "value"`でUIの手打ちミスを避けてもいい。手元のトークンから逆算したい場合:

```bash
curl -s -H "Authorization: Bearer $VERCEL_TOKEN" \
  "https://api.vercel.com/v9/projects/<project-name>" \
  | python3 -c "import json,sys; d=json.load(sys.stdin); print('accountId:', d['accountId']); print('id:', d['id'])"
```
`accountId`が`VERCEL_ORG_ID`、`id`が`VERCEL_PROJECT_ID`（JSONの中には`latestDeployments`配下などに別の`id`フィールドが紛れているので、最初にマッチした`"id"`をそのまま拾わず、トップレベルのキーをちゃんとパースすること）。これは自分のターミナルで実行すること。レスポンスに含まれる`accountId`/`id`自体はただの識別子で共有しても問題ないが、`VERCEL_TOKEN`はAIアシスタントとのチャットに絶対貼らないこと。

### ④ `tukuyomil032/tukuyomil032`（プロフィールリポジトリ自体）

追加のSecretsは不要。`update-stats.yml`はpush権限だけ要るが、それはワークフローの`permissions: contents: write`で自動発行される`GITHUB_TOKEN`で足りる。統計データの取得先は認証不要の公開Vercel URLなので、ここにPATは絡まない。

## ゼロからセットアップする場合

新しいアカウントで一から作る、あるいはまだフォークもVercelプロジェクトも存在しない場合、上の診断手順はまだ何ひとつ当てはまらない — 存在しないものを診断することはできない。以下を上から順にやっていくこと。スクリプトで自動判定できる段階ではないので、各ステップに「これで合ってるかはこう確認する」を添えてある。

1. **両方のリポジトリを自分のアカウントにフォークする**: `anuraghazra/github-readme-stats`と`DenverCoder1/github-readme-streak-stats`。確認: 自分のアカウントのリポジトリ一覧にフォークが出ていること。

2. **GitHub PATを作る**（上の①を参照）。確認: `gh api graphql -f query='query($l:String!){user(login:$l){createdAt}}' -f l="<自分のユーザー名>"`がそのトークンで自分のアカウント情報を返すこと。

3. **両方のフォークをVercelに別プロジェクトとしてインポートする**（Vercelダッシュボード → Add New → Project → 対象リポジトリを選択）。確認: それぞれ独自の`*.vercel.app`ドメインが割り当たり、初回デプロイが走ること（この時点ではおそらく壊れた状態で表示されるが、それでいい）。

4. **各プロジェクトの環境変数にPATを登録する**（上の②を参照）。フォーク元のソースコードが実際にチェックしている変数名に必ず合わせること — 名前が同じとは限らない。保存後は再デプロイすること。確認: デプロイURLを直接curlして、エラー文言ではなく本物のコンテンツが返るか見る:
   ```bash
   curl -s "https://<自分のstatsプロジェクト>.vercel.app/api?username=<自分のユーザー名>" | grep -o "Total Contributions\|Failed to retrieve"
   ```

5. **`github-readme-streak-stats`のデプロイが「No more than 12 Serverless Functions」で丸ごと失敗する場合**、PATを疑う前に下の「Vercelデプロイが失敗する場合」を読むこと。トークンとは無関係のプラットフォーム側のバグ。

6. **プロフィールリポジトリ側に静的SVG生成の仕組みを用意する**。このリポジトリで既に使っているパターンをそのまま踏襲すればいい: 標準ライブラリのみのPython製`scripts/generate-stats-svg.py`（各Vercel URLをキャッシュバスター付きでfetchして`assets/profile/`に書き込む）と、それを定期実行してコミットする`.github/workflows/update-stats.yml`。VercelのURLをそのまま`<img src>`でREADMEに埋め込むのはやらないこと — なぜそれがまずいかは上の「なぜ静的SVG方式にしたのか」を参照。確認: `workflow_dispatch`で一度手動実行し、この文書の一番上にある診断コマンドと同じ要領でコミットされたSVGの中身を確認する。

7. **`README.md`に静的SVGのパスを埋め込む**（VercelのURLではなく`assets/profile/streak-stats.svg`のような相対パスにする）。確認: github.com上でプロフィールページの表示を見る。

## 診断の順序（すでに全部揃っている前提）

いきなり「PATを再生成する」に飛びつかないこと。ここで起きる不具合はだいたい別のところに原因がある。

### 1. エラーメッセージが実際に何と言っているか

READMEが実際に表示しているのはVercelの生URLではなく**コミット済みのSVG**なので、そちらを確認する:

```bash
gh api repos/tukuyomil032/tukuyomil032/contents/assets/profile/streak-stats.svg --jq '.content' | base64 -d | grep -oE "<text[^>]*>[^<]*</text>"
```

- **「.env was not found. Check Contributing.md for details.」** → 環境変数（`TOKEN`/`PAT_1`）がVercelプロジェクトのEnvironment Variablesにそもそも存在しない。
- **「Missing token in config.」** → 環境変数は存在するが値が空。
- **「Failed to retrieve contributions. This is likely a GitHub API issue.」** → 環境変数に何らかの値は入っているが、GitHub GraphQL API呼び出し自体が失敗している。ほぼ必ず**トークンの値そのものが不正**（期限切れ、あるいはドラッグ選択によるトレーリングスペース混入などのコピペ事故）。まず正常なトークンで同じクエリを試して切り分ける:
  ```bash
  gh api graphql -f query='query($login:String!){ user(login:$login){ createdAt } }' -f login="tukuyomil032"
  ```
  これが成功するなら、アカウント側・API側は問題なく、原因はVercelの環境変数に入っている値そのものと確定できる。直し方: PATを再生成（スコープ/Noteは維持したまま新しい値になる）→ トリプルクリックでコピー → Vercelに貼り付けて古い値を完全に上書き → 再デプロイ → プロフィールリポジトリの`update-stats.yml`を`workflow_dispatch`で即時実行し、次のスケジュール実行を待たずに反映させる。
- Vercelの`Build Failed`で**「No more than 12 Serverless Functions can be added to a Deployment on the Hobby plan」**が出ている場合 → 下の③を見ること。PATとは無関係。

### 2. PAT自体の確認

- 必要なスコープ: `repo` + `read:user`。
- 有効期限が切れていないか。
- Vercelの環境変数「Environment」設定はデフォルト（All Environments）のままでよく、手動で選び直す必要はない。

### 3. Vercelデプロイが失敗する場合（Build Failed / function数 / ENOENT）

`github-readme-streak-stats`は**未解決のVercelプラットフォーム側バグ**を踏んでいた: `.vercelignore`（`excludeFiles`）による除外指定が、GitHub連携経由の自動ビルドでのFunction自動検出には反映されない。一方で手動の`vercel --prod` CLIデプロイでは正しく反映される。本家の作者自身が別プロジェクトで同じ症状を報告している: https://github.com/vercel-community/php/issues/331（本稿執筆時点で未修正）。症状: `Error: No more than 12 Serverless Functions can be added to a Deployment on the Hobby plan`、しかもカウントが`.vercelignore`で除外したはずの数と合わない。

**現在の動作している構成**（`github-readme-streak-stats`に既に適用済み — 一から診断し直す前にまずこれが崩れていないか確認すること）:

`vercel.json`は新しい`functions`プロパティではなく**旧形式の`builds`配列**を使う。`functions`はVercelのゼロコンフィグ自動検出と共存してしまい、これがリポジトリ全体の`.php`ファイル（`tests/*.php`、`scripts/*.php`含む）を残らずルート/Functionとして拾ってしまっていた。`builds`はゼロコンフィグ検出そのものを完全に置き換え、ビルド対象を明示的に絞り込む:

```json
{
    "builds": [
        { "src": "api/**/*.php", "use": "vercel-php@0.9.0" }
    ],
    "routes": [
        { "handle": "filesystem" },
        { "src": "/demo/?", "dest": "/api/demo/index.php" },
        { "src": "/demo/(.+)", "dest": "/api/demo/vercel-static.php" },
        { "src": "/", "dest": "/api/index.php" }
    ]
}
```

`.github/workflows/vercel-deploy.yml`は、バグを踏むVercelのGit連携に頼らずGitHub Actions経由でデプロイする — 本家の作者自身が使っている回避策と同じ。**ここでの落とし穴**: `vercel pull` → `vercel build --prod` → `vercel deploy --prebuilt`の3段階フローは使わないこと。`--prebuilt`は新しいBuild Output API向けで、旧形式の`builds`設定とは噛み合わず、ローカルのビルド出力を無視してリモート側で`ENOENT: vendor/autoload.php`を引き起こす。代わりに1ステップのリモートデプロイを使う:

```yaml
name: Deploy to Vercel

on:
  push:
    branches:
      - main

jobs:
  deploy:
    runs-on: ubuntu-latest
    env:
      VERCEL_ORG_ID: ${{ secrets.VERCEL_ORG_ID }}
      VERCEL_PROJECT_ID: ${{ secrets.VERCEL_PROJECT_ID }}
    steps:
      - uses: actions/checkout@v4
      - name: Install Vercel CLI
        run: npm install --global vercel@latest
      - name: Deploy to Vercel
        run: vercel deploy --prod --yes --token=${{ secrets.VERCEL_TOKEN }}
```

Git連携側にバグがある以上、Vercel → Project → Settings → Gitで実際に**連携を解除**しておくこと。そうしないとpushのたびに、壊れた自動デプロイと正常なAction経由デプロイの2つが同時に走って混乱する。

### 4. Vercel環境変数やGitHub Secretsを変更した後

環境変数の変更は既に動いているデプロイには効かない — 新しいデプロイを走らせて初めて反映される。走らせて確認する:

```bash
gh workflow run vercel-deploy.yml --repo tukuyomil032/github-readme-streak-stats
# 進捗確認:
gh run list --repo tukuyomil032/github-readme-streak-stats --workflow=vercel-deploy.yml --limit 1 --json status,conclusion
# Vercel側の実体が本当に直っているか確認（まだコミット済みSVGではなくソース側の確認）:
curl -sS "https://github-readme-streak-stats-seven-orpin.vercel.app?user=tukuyomil032" | grep -o "Failed to retrieve\|Missing token\|env was not found\|Total Contributions"
# 最後に、プロフィールリポジトリの静的SVGを即座に更新して反映させる:
gh workflow run update-stats.yml --repo tukuyomil032/tukuyomil032
```

Actionが緑になったことは、ビルドが成功した証拠でしかなく、カードが正しく表示される証拠にはならない。しかもVercel側を直しただけでは`update-stats.yml`が走るまでプロフィールREADMEには反映されない。各段階で、ジョブのステータスだけでなく実際に配信されている中身を都度確認すること。

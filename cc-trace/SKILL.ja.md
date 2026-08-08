---
name: cc-trace
description: >
  compact 実行前に Context Snapshot（Why・根拠 + ファイル変更）を生成し、
  セッションをまたいで重要な意思決定の経緯を保存します。
  Claude Code と OpenAI Codex CLI の両方で動作します。
  compact 実行時や、セッションコンテキストを保存したいときに使用します。
  hooks が手動・自動 compact の両方を自動でインターセプトします。
aliases:
  - cct
license: MIT
---

# cctrace — Context Causality Trace（Context Snapshot スキル）

compact が会話履歴を消去する前に、技術的な意思決定の「Why（理由）」を保存します。

## コマンド一覧

| コマンド | 説明 |
|---------|------|
| `cctrace:init` | 現在のプロジェクトに cctrace をセットアップする（hooks + `.cctrace/` ディレクトリ） |
| `cctrace:run` | Context Snapshot を今すぐ手動生成する |
| `cctrace:config` | cctrace の設定を表示・変更する |
| `cctrace:status` | スナップショットの鮮度と履歴を表示する |
| `cctrace:list` | 保存済みスナップショットを一覧表示する |
| `cctrace:load` | 保存済みスナップショットを現在のセッションに注入する |
| `cctrace:reset` | 次の compact 前に再生成を強制する |

---

## ホストの判定

このスキルは **Claude Code** と **OpenAI Codex CLI** の両方で動作します。以下のコマンドを
実行する前に、まず自分がどちらで動いているか判定すること。

- `/cctrace:<command>` として呼び出された → **Claude Code**
- `$cctrace`（または `/skills` ピッカー）から呼び出され、プロンプト中にコマンド名がある
  → **Codex**
- 判別できない場合は環境を見る。`CODEX_HOME` が設定されている、あるいは `~/.codex/` が
  存在して `~/.claude/` が存在しない → Codex。それ以外は Claude Code。

以下の手順で **Claude Code:** / **Codex:** と書かれた項目は、該当するホストでのみ実行する。
ラベルのない手順は両方に適用される。

ほぼ全コマンドに影響するホスト差が2つある。

- **確認ダイアログ**: Codex には `AskUserQuestion` ツールが**ない**。AskUserQuestion を
  使うと書かれている箇所では、Codex では平文で質問し、**ユーザーの次の発言を待つ**こと。
  勝手に答えを仮定しない。
- **`.cctrace/` の共有**: 両ホストは同じプロジェクトの同じ `.cctrace/` を読み書きする。
  片方が書いたスナップショットをもう片方がセッション開始時に読む。異なるのはアーカイブの
  ファイル名末尾に付く `-claude` / `-codex` サフィックスだけ。

---

## cctrace:init

**目的**: 現在のプロジェクトに cctrace をセットアップする。

### 手順

1. スキルがインストールされているか確認する。
   - **Claude Code:** `~/.claude/skills/cctrace/`
   - **Codex:** `~/.codex/skills/cctrace/`（または `<project>/.codex/skills/cctrace/`）

   存在しない場合はユーザーに先にインストールするよう伝える:
   ```bash
   cp -r <dev-path>/cc-trace ~/.claude/skills/cctrace   # Codex なら ~/.codex/skills/cctrace
   chmod +x ~/.claude/skills/cctrace/hooks/*.sh
   # Codex の場合は以下も実行:
   # chmod +x ~/.codex/skills/cctrace/hooks/*.sh
   ```
   hook 設定との互換性のため入口は `.sh` のままだが、実装本体は隣の `.nu` ファイルへ
   移行している。hook を有効化する前に Nushell をインストールして、`nu` を `PATH` へ
   追加しておくこと。

2. **Codex のみ — hooks 機能が有効か確認する。** 設定ファイルを読むのではなく Codex 自身に
   尋ねること。この機能には設定ファイルのどこにも書かれていない組み込みの既定値があるため。
   ```bash
   codex features list | rg '^hooks'
   ```
   - `true` と出た（codex-cli 0.145.0 以降の既定。`hooks` は stable 扱い）→ 何もしなくてよい。
     **`config.toml` を編集しないこと。**
   - `false` と出た、あるいは古いビルドで `hooks` キー自体が無い → ユーザーが明示的に
     有効化する必要がある。`~/.codex/config.toml.cctrace-bak` にバックアップを取ってから、
     マージ後の内容を組み立てる:
     - `[features]` があり `hooks = ...` 行もある → その行の値を `true` に置換する。
       対象は `^\s*hooks\s*=\s*(true|false)\s*$` のみに限定し、`[features.hooks]`
       サブテーブルには絶対に触れない。
     - `[features]` はあるが `hooks` キーが無い → ヘッダ直後に `hooks = true` を挿入する。
     - `[features]` テーブルが無い → ファイル末尾に `[features]\nhooks = true` を追記する。

     旧内容と新内容の unified diff をユーザーに提示し、適用してよいか平文で尋ね、
     **明示的な yes を待ってから**書き込む。上記3パターンのどれにも当てはまらん形の
     ファイルだった場合は、自動編集を諦めて追記すべき2行を表示し、ユーザーに手動で
     やってもらう。`config.toml` が壊れると Codex 自体が起動しなくなる。

3. 現在の作業ディレクトリに `.cctrace/` ディレクトリを作成する。

4. `.cctrace/config.json` をデフォルト設定で作成する:
   ```json
   {
     "model": "sonnet-4.6",
     "codex_preset": null,
     "detail_level": "full",
     "proactive_threshold": null
   }
   ```
   このファイルは両ホストで共有するが、モデル名だけは共有できない。Claude のモデル名を
   `codex exec -m` に渡すと失敗し、要約が**無言で生成されなくなる**。そのため `model` は
   Claude Code だけが、`codex_preset` は Codex だけが読む。

   - `model` は生のモデルIDではなく Claude 用のエイリアス: `"sonnet-4.6"`（デフォルト）
     または `"sonnet-5"`。`null` は `"sonnet-4.6"` にフォールバックする。
   - `codex_preset` は Codex 用のモデル + reasoning effort の組み合わせをプリセット名で
     選ぶ: `"pattern1"` または `"pattern2"`。`null`（デフォルト）は「Codex 自身の既定に
     従う」ことを意味し、`-m` も `-c model_reasoning_effort` も一切渡さない。

   | preset | モデルエイリアス | 実モデルID | reasoning effort |
   |---|---|---|---|
   | `pattern1` | Luna | `gpt-5.6-luna` | high |
   | `pattern2` | Terra | `gpt-5.6-terra` | low |

   これらの対応関係は `hooks/hook-utils.nu`（`claude-model-alias`、`codex-preset-table`）に
   固定で定義されている。エイリアスやプリセットの中身を変えたい場合はそのファイルを編集する。

5. `.gitignore` への追記を確認する（Claude Code は AskUserQuestion、Codex は平文）:
   - 選択肢: [追記する, スキップする]
   - 確認された場合: `.cctrace/` を `.gitignore` に追記する（存在しなければ作成する）

6. hooks の登録先を選択する（Claude Code は AskUserQuestion、Codex は平文）:
   - **Claude Code:** `~/.claude/settings.json`（全プロジェクト共通・推奨）または
     `.claude/settings.json`（このプロジェクトのみ）
   - **Codex:** `~/.codex/hooks.json`（全プロジェクト共通・推奨）または
     `<project>/.codex/hooks.json`（このプロジェクトのみ。プロジェクトの `.codex/` レイヤが
     trusted になっていないと読み込まれない）

7. 選択したファイルに hook エントリをマージする。**既存の hooks を置き換えてはならない** —
   上書きを避けるため `python3` または `jq` を使って安全にマージする。追加する前に、
   `command` に `cctrace/hooks/` を含む既存エントリを除去しておくこと。`cctrace:init` を
   再実行したときに cctrace 自身の登録が重複せず置き換わる。他ツールのエントリには触らない。

   **Claude Code** — `settings.json` の `"hooks"` キー配下にマージする:
   ```json
   {
     "PreCompact": [
       {
         "matcher": "manual",
         "hooks": [{ "type": "command", "command": "~/.claude/skills/cctrace/hooks/precompact-manual.sh --host claude", "timeout": 10 }]
       },
       {
         "matcher": "auto",
         "hooks": [{ "type": "command", "command": "~/.claude/skills/cctrace/hooks/precompact-auto.sh --host claude", "timeout": 120 }]
       }
     ],
     "PostCompact": [
       { "hooks": [{ "type": "command", "command": "~/.claude/skills/cctrace/hooks/postcompact.sh --host claude", "timeout": 10 }] }
     ],
     "SessionStart": [
       { "hooks": [{ "type": "command", "command": "~/.claude/skills/cctrace/hooks/session-start.sh --host claude", "timeout": 15 }] }
     ],
     "UserPromptSubmit": [
       { "hooks": [{ "type": "command", "command": "~/.claude/skills/cctrace/hooks/user-prompt-submit.sh --host claude", "timeout": 5 }] }
     ]
   }
   ```

   **Codex** — ファイル全体が `{"hooks": { ... }}` という形になる:
   ```json
   {
     "hooks": {
       "PreCompact": [
         {
           "matcher": "manual",
           "hooks": [{ "type": "command", "command": "~/.codex/skills/cctrace/hooks/precompact-manual.sh --host codex", "timeout": 10 }]
         },
         {
           "matcher": "auto",
           "hooks": [{ "type": "command", "command": "~/.codex/skills/cctrace/hooks/precompact-auto.sh --host codex", "timeout": 120 }]
         }
       ],
       "PostCompact": [
         { "hooks": [{ "type": "command", "command": "~/.codex/skills/cctrace/hooks/postcompact.sh --host codex", "timeout": 10 }] }
       ],
       "SessionStart": [
         { "hooks": [{ "type": "command", "command": "~/.codex/skills/cctrace/hooks/session-start.sh --host codex", "timeout": 15, "additionalContextLimit": 6000 }] }
       ],
       "UserPromptSubmit": [
         { "hooks": [{ "type": "command", "command": "~/.codex/skills/cctrace/hooks/user-prompt-submit.sh --host codex", "timeout": 5 }] }
       ]
     }
   }
   ```
   `SessionStart` と `PostCompact` には `matcher` を付けない。全トリガで発火し、
   Claude Code 側の登録と等価になる。分岐が要るのは `PreCompact` だけ。
   `additionalContextLimit` を上げているのは、スナップショットが Codex の既定
   （約 2500 トークン）を超えると一時ファイルへ退避され、モデルにはプレビューしか
   届かなくなるため。

8. **Codex のみ:** Codex で `/hooks` を実行して cctrace のエントリを承認するよう
   ユーザーに伝える。Codex は非管理フックに明示的な trust を要求し、その承認はここからは
   与えられない。**承認されるまでフックは無言でスキップされる** — 警告もエラーもログも
   出ず、cctrace がただ動かないだけになる。承認後の確認方法:
   ```bash
   printf 'Reply with exactly: PING' | codex exec - --skip-git-repo-check -s read-only 2>&1 \
     | rg 'hook:'
   ```
   `hook:` の行が出なければ、まだ trust されていない。

9. 完了サマリーを表示する: 作成されたもの、hooks が登録された場所、残っている手動作業。

---

## cctrace:run

**目的**: 現在のセッションの会話から Context Snapshot を生成する。

**transcript のパスは UserPromptSubmit hook によってコンテキストに注入されています:**
```
[cctrace] transcript_path: /path/to/transcript.jsonl
```

### 手順

1. `.cctrace/latest-summary.md` がすでに存在するか確認し、確認を取る
   （Claude Code は AskUserQuestion、Codex は平文）:
   - 存在する場合: [上書き生成する, キャンセル]
   - 存在しない場合: [生成する, キャンセル]
   - キャンセルされた場合: 停止する。

2. 注入されたコンテキストから transcript のパスを取得する（`[cctrace] transcript_path: ...`）。
   見つからない場合は手動で探す:
   - **Claude Code:** 現在の CWD に対応する `~/.claude/projects/` 内の最新 `.jsonl`。
   - **Codex:** `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl` のうち、1行目
     （`session_meta`）の `payload.cwd` が現在の CWD と一致する最新のもの。
     作業ディレクトリはそれ以外のどこにも記録されていない — ファイル名にも無いし、
     `~/.codex/session_index.jsonl` も `id` / `thread_name` / `updated_at` しか持たない。
     新しい rollout ファイルを順に開いて1行目を読むのが唯一の方法。

3. `.cctrace/config.json` から `model`（Codex では `codex_preset`）と `detail_level` を
   取得する。値が null または未設定なら「ホストの既定に従う」という意味。

4. トランスクリプト処理スクリプトを実行してプロンプトを構築する。`--host` を渡すこと:
   ```bash
   python3 <skill-dir>/scripts/process_transcript.py \
     --host claude \
     "<transcript_path>" "<cwd>" "<detail_level>"
   ```
   Codex では `--host codex` を使う。スクリプトはプロンプト文字列を stdout に出力する。

5. そのプロンプトを、ホスト自身の CLI でスナップショットの markdown に変換する。

   **Claude Code** — サマリーは stdout に返る。`<model>` はエイリアスを解決した実モデルID
   （例: `sonnet-4.6` → `claude-sonnet-4-6`）:
   ```bash
   python3 <skill-dir>/scripts/process_transcript.py --host claude "<transcript>" "<cwd>" "<detail>" \
     | claude -p --model <model>
   ```

   **Codex** — `--output-last-message` はサマリーを**ファイル**に書くので、後から読み直すこと。
   `codex_preset` が未設定なら `-m` と `-c model_reasoning_effort` の両方を省略する:
   ```bash
   tmp=$(mktemp -t cctrace-summary)
   python3 <skill-dir>/scripts/process_transcript.py --host codex "<transcript>" "<cwd>" "<detail>" \
     | codex exec --skip-git-repo-check -C "<cwd>" -s read-only -m <model> \
         -c model_reasoning_effort="<effort>" -o "$tmp" -
   cat "$tmp"
   ```

6. サマリーを両方に書き込む:
   - アーカイブ: `.cctrace/YYYY-MM-DD-HHmmss-claude.md`（Codex なら `-codex.md`）
   - 最新: `.cctrace/latest-summary.md`

7. 完了メッセージ: "✓ cctrace スナップショットを保存しました: `.cctrace/latest-summary.md`"

---

## cctrace:config

**目的**: cctrace の設定を表示・編集する。設定ファイルは両ホストで共有される。

### 手順

1. `.cctrace/config.json` を読み込む。見つからない場合は `cctrace:init` を実行するよう提案する。

2. 現在の設定をフォーマットされたブロックで表示する。

3. どの設定を変更するか尋ねる（Claude Code は AskUserQuestion の複数選択、Codex は平文の一覧）:
   - model（Claude 用エイリアス。`sonnet-4.6` / `sonnet-5`、null で `sonnet-4.6`）
   - codex_preset（Codex 用モデル+effort プリセット。`pattern1` / `pattern2`、null で Codex の既定）
   - detail_level（minimal / full）
   - proactive_threshold（コンテキスト使用率 %、null で無効）
   - 変更しない

4. 選択された項目ごとに、同じ方法で新しい値を尋ねる。

5. 更新した設定を `.cctrace/config.json` に書き込む。

---

## cctrace:status

**目的**: このプロジェクトにおける cctrace の現在の状態を表示する。

### 手順

1. `.cctrace/` が存在するか確認する。存在しない場合は `cctrace:init` を提案する。

2. 以下を収集して表示する:
   ```
   ── cctrace status ──────────────────────────
   📄 latest-summary.md: 2026-07-13 10:30 (3.2 KB)
   🕐 最終 compact:      2026-07-13 09:55
   ✅ 鮮度:              FRESH（サマリーが最終 compact より新しい）

   📦 アーカイブ: .cctrace/ 内に 5 件（claude 3 / codex 2）
   ⚙️  モデル: claude-sonnet-4-6 | 詳細度: full
   ────────────────────────────────────────────
   ```
   両ホストのアーカイブが混在している場合は、ファイル名末尾の `-claude` / `-codex` で
   内訳を分けて表示する。

3. 鮮度判定ロジック:
   - FRESH ✅: `latest-summary.md` の mtime が `.last-compact-at` の mtime より新しい場合（または `.last-compact-at` が存在しない場合）
   - STALE ⚠️: それ以外の場合
   - MISSING ❌: `latest-summary.md` が存在しない場合

---

## cctrace:list

**目的**: 保存済みの Context Snapshot を一覧表示する。

### 手順

1. `.cctrace/` 内の `latest-summary.md` を除く全 `.md` ファイルを一覧表示する。
   ファイル名（最新順）でソートする。ホストのサフィックスはソート可能なタイムスタンプの
   後ろに付くので、単純なファイル名順でも正しく並ぶ。

2. 各ファイルについて以下を表示する:
   - ファイル名（タイムスタンプ）とどちらのホストが書いたか
   - ファイルサイズ
   - フロントマター以外の最初の行（タイトルまたは最初の見出し）

3. アーカイブがない場合: "アーカイブがありません。`cctrace:run` で最初のスナップショットを作成してください。"

---

## cctrace:load

**目的**: 保存済みスナップショットを現在のセッションコンテキストに注入する。

### 手順

1. 読み込むファイルを決める:
   - 引数なし → `latest-summary.md`
   - 番号または日付文字列 → `-claude` / `-codex` サフィックスを**無視して**アーカイブ名と照合する
   - 引数が `claude` または `codex` のみ → そのホストが書いた最新のアーカイブ

2. スナップショットファイルを読み込む。

3. ヘッダー付きで全内容を表示する:
   ```
   ── cctrace: Loaded Context Snapshot ─────────
   [スナップショット内容]
   ─────────────────────────────────────────────
   ```

4. 完了メッセージ: "✓ スナップショットを現セッションに読み込みました。"

---

## cctrace:reset

**目的**: 次の compact 前にスナップショットの再生成を強制する。

### 手順

1. 確認を取る（Claude Code は AskUserQuestion、Codex は平文）:
   "`.last-compact-at` を削除して次の compact で cctrace:run を強制しますか？"
   選択肢: [リセットする, キャンセル]

2. 確認された場合: `.cctrace/.last-compact-at` を削除する。

3. 完了メッセージ: "✓ リセット完了。次の compact 時に cctrace:run が必要になります。"

---

## ホスト差の早見表

| 項目 | Claude Code | Codex |
|---|---|---|
| 起動方法 | `/cctrace:run` | `$cctrace` のあと "run" |
| スキル設置先 | `~/.claude/skills/cctrace/` | `~/.codex/skills/cctrace/` |
| hook 登録先 | `settings.json` の `"hooks"` | `~/.codex/hooks.json` |
| hooks が既定で有効か | 有効 | 0.145.0 以降は有効（`hooks` は stable）。ただし各フックに `/hooks` での trust は要る |
| 要約 CLI | `claude -p --model M`（stdout） | `codex exec -s read-only -o <file> -`（ファイル） |
| transcript | `~/.claude/projects/**/*.jsonl` | `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl` |
| アーカイブ名 | `-claude.md` | `-codex.md` |
| 確認方法 | AskUserQuestion | 平文で質問し返事を待つ |
| compact の阻止 | フックが exit 2、メッセージは stderr | フックが `{"continue": false}` を出力（Codex は exit 2 を無視する） |
| compact の発火 | 主に手動の `/compact` | 主にトークン上限による自動。直後に `SessionStart` が `source: compact` で再発火する |

---

## 全コマンド共通の注意事項

- **CWD**: 常にプロジェクトの作業ディレクトリ（`.cctrace/` が存在する場所）を使用する。
- **config のフォールバック**: `.cctrace/config.json` が存在しない場合はデフォルト値を無音で使用する。
- **エラーハンドリング**: Bash コマンドが失敗した場合は何が起きたかを説明し、`cctrace:init` を提案する。
- **transcript パス**: UserPromptSubmit hook によって `[cctrace] transcript_path: <path>` としてコンテキストに注入される。
- **`<skill-dir>`**: 上記の `<skill-dir>` は、存在するインストール先のこと。優先順は
  `CCTRACE_SKILL_DIR` → `.codex/skills/cctrace`（Codex のみ）→ `~/.codex/skills/cctrace`
  （Codex のみ）→ `.claude/skills/cctrace` → `~/.claude/skills/cctrace`。

---

## 注意事項

- このスキルは `cctrace:init` を実行してからでないと動作しません
- hooks はホストのグローバル設定（`~/.claude/settings.json` または `~/.codex/hooks.json`）に
  登録され、全プロジェクトで機能します
- `.cctrace/` ディレクトリが存在するプロジェクトのみ capture されます
- Codex では追加で `/hooks` での承認が必要です（hooks 機能自体は 0.145.0 以降は既定で有効）

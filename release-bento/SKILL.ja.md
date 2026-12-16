---
name: release-bento
description: 新しいバージョンの変更点を1枚で伝えるリリース画像（Bento）を BentoKit で作る。3840x2160 の格子に、実際のアプリの UI 写真、アイコン、Liquid Glass の hero を並べる。「0.3.0 のカードを作って」「またBento作って」のように、リリース画像、変更点のまとめ画像、What's new の画像、Bento、BentoKit、SNS 用の4枚組について頼まれたら、言葉が違っても使う。ブランド、hero、撮影方法は .release-bento.json に覚えておくので、毎回聞くのはそのリリースで決めることだけになる。
---

# release-bento

リリース1回分の変更を、BentoKit で Apple 風の Bento 画像1枚にする。色、hero、アプリのアイコン、ラベルの言語、UI の撮り方のように毎回同じものは、リポジトリ直下の `.release-bento.json` に書いておく。実行のたびに決めるのは、載せる変更、使う写真、アイコン、ラベル、配置だけ。

スクリプトはこのファイルと同じフォルダの `scripts/` にある。
`uv run --project <スキルのフォルダ> python <スキルのフォルダ>/scripts/<名前>.py ...` で動かす。

## ユーザーとのやり取り

- 決めることは1つずつ聞く。順番は「変更 → 写真 → アイコン → ラベル → 配置 → 出力」。前の答えで次の候補が変わるので、まとめて聞くと選び直しが起きる。
- 候補は番号付きの画像で見せる。写真と SF Symbols は番号付きの一覧画像、配置は縮小した下絵。画像を見せてから質問する。ファイル名を読ませるより早く選べて、「上の列の右端」のような言い方の取り違えも起きない。
- 質問には AskUserQuestion を使い、おすすめを先頭に置く。ユーザーがすでに書いている要望（使う写真やアイコンなど）は、聞き直さずにそのまま使う。質問の前に、直前のユーザーの発言を読み直す。
- UI を作り話にしない。写真はすべて本物のアプリ（本物のデータ、本物のアイコン）。仮の絵が写っていたら、撮影のほうを直す。

## 手順

### 0. BentoKit の準備
`scripts/bentokit_env.py locate --profile .release-bento.json` を実行する。見つからなければ `setup` を実行する（`~/.cache/release-bento/bentokit` に clone し、venv を作り、`symbol` と `backdrop` をビルドする）。コマンド、タイルの種類、lint の決まりは [references/bentokit.md](references/bentokit.md) にある。

### 1. プロジェクト設定
`scripts/profile.py check .release-bento.json` を実行する。
- 設定がない: 初回。[references/profile.md](references/profile.md) の手順で作る。リポジトリにある brand.json、アイコン、色を先に探し、見つからなかったものだけ聞く。作ったらコミットするようユーザーに伝える。
- 設定がある: ブランド、hero、アイコン、撮影方法については、ユーザーが言い出さない限り聞かない。

### 2. 変更を読む
前のリリースのタグ（`git describe --tags --abbrev=0`）からの `git log`、マージ済み PR のタイトル（`gh pr list --state merged`）、CHANGELOG があればそれを読む。ユーザーに見える機能ごとにまとめ、リファクタや CI、依存の更新は外す。どの機能を載せるかを複数選択で聞く。目安は6〜12個（格子にはアイコンや版のタイルを含めて12〜20枚入る）。

### 3. 写真
選んだ機能ごとに、それを示す UI の部品1つの写真を用意する（切り替えの行、ポップオーバー、設定の1区画など。ウィンドウ丸ごとは使わない）。
- 設定に `capture.command` がある: それで撮る（`capture.notes` も読む）。
- 撮影の仕組みがない: このプロジェクト用に作るかを聞く。作るなら [references/capture.md](references/capture.md) に沿ってアプリの仕組みを調べ、専用の撮影スクリプトを組んでから撮る。作らないなら、ユーザーにスクショを貼ってもらう。
- 設定画面や長いパネル: `scripts/crop_sections.py find` で切れ目に番号を振り、`cut --from A --to B` で切れ目でだけ切る。行の途中では切らない。
- 候補を `scripts/contact_sheet.py images ... --out <作業場所>/sheets/photos.png` で一覧にして見せ、機能ごとにどの番号を使うか聞く。

### 4. アイコン
良い写真がない機能（新しい連携、「34個のツール」など）はアイコンのタイルにする。アプリ自身が持つマーク（アプリ内のシンボルの1スタイルを画像に書き出したものなど）があればそれを優先し、なければ SF Symbols を使う。`scripts/contact_sheet.py symbols <名前...> --palette <設定の icons.palette>` で6〜10個の候補を描いて見せ、番号で選んでもらう。アイコンだけのタイルは全体の5枚に1枚くらいまで。

### 5. ラベル
`labels.language` の言語で、タイルごとにラベルを1つ出す。1〜5語、先頭だけ大文字（英語の場合）、写真に写っているものを言う。「&」ではなく「and」、ダッシュは使わない。固有名詞は `brand.proper_nouns` に従う。「タイル、写真、ラベル」の表で見せて、直すところを聞く。

### 6. 配置
列の使い方が違う配置案を2〜3個書き、それぞれ `scripts/fit_template.py spec.json --out template.json --report --preview preview.png` を実行する。スクリプトは写真からタイルの大きさを決める。枠は写真より少し大きいだけ（余白6〜8%）で、写真を引き伸ばすことはない。報告で「余白が多い」「大きく縮む」と出た案は直すか外す。下絵を並べて見せ、どれにするか聞く。前のリリースと同じ並べ方にならないよう、`scripts/profile.py avoid` の結果も見る。下絵そのものをBentoの写真に使うときは `--no-labels` を付けると、タイルのIDとヒーローの文字を描かない下絵になる。書き方と考え方は [references/craft-rules.md](references/craft-rules.md) にある。

### 7. 出力
今回作るものを聞く。3840x2160 の Bento、Web 用の 1600px 版（`--export-1600`）、16:10 版（`--also-16x10`）、SNS 用の4枚組（`--carousel carousel-b`）。前回の `outputs` をおすすめにする。

### 8. 描いて確かめる
`<work_dir>/<バージョン>/` で次を行う。
1. `scripts/profile.py brand ... --out brand.json` と `scripts/profile.py assets ... --release-dir .`
2. `tiles.json` を書く。写真にはすべて `render_scale`、`native`、`min_text_pt` を付ける（bentokit.md 参照）。
3. `python <bentokit>/apple-bento/tools/render_bento.py --tiles tiles.json --brand brand.json --template "$PWD/template.json" --out bento.png --work-dir work --review-dir review` に、選んだ出力のオプションを足して実行する。
4. lint はエラー0件、警告0件にする。警告を消すために設定をいじるのではなく、切り出し、タイルの大きさ、ラベルのほうを直す。
5. `review/tiles/*-100.png` と hero の拡大確認画像を自分で見てから、全体をユーザーに見せる。

### 9. 記録
ユーザーが画像を受け入れたら、`scripts/profile.py record ...` で使ったテンプレート、タイル、画像、出力を書き足す。次のリリースはこの履歴から始まる。スクリプトは Python の `json.dumps` の書式で書き出す。プロジェクトが JSON を整形ツール（oxfmt、prettier、biome など）で揃えている場合は、書き足したあとに `.release-bento.json` にもかけて、lint が落ちないようにする。

## 参考資料
- [references/profile.md](references/profile.md): `.release-bento.json` の項目と、初回に聞くこと
- [references/craft-rules.md](references/craft-rules.md): 過去のカードで良かった点と悪かった点、配置案の書き方
- [references/bentokit.md](references/bentokit.md): BentoKit のコマンド、タイルの種類、lint の基準
- [references/capture.md](references/capture.md): 撮影の仕組みがないプロジェクトで撮影スクリプトを作る方法

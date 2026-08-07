"""Decision-relevance filtering.

Host-agnostic: operates on the intermediate ``messages`` shape produced by any
parser in :mod:`cctrace_core.parsers`.
"""

import re

# Keywords indicating decision-making in Japanese and English
# Based on real transcript analysis across 5+ projects (tukuyomil032-skills, perch, docky, etc.)
DECISION_PATTERNS = [
    # === 意思決定・採用 ===
    r"を採用(?:した|しました|する)|採用しました",
    r"方針(?:転換|を(?:立て|変更|変え)|が(?:決まり|固まり))",
    r"方式(?:確定|推奨|を採用|で行く|にした)",
    r"設計(?:方針|として(?:は)?|にします)",
    r"アプローチ(?:を取|を採用|として)",
    r"案[A-Ca-c①②③](?:を採用|推奨|確定|で行く)?|推奨案",
    r"使うことにした|に決めた|にすることにした|で行くことにした",
    r"選択しました|決定しました|確定しました|確定した",
    # === 却下・比較 ===
    r"却下(?:した|しました|の候補)?|見送り|見送った",
    r"不採用(?:の|だ|にした)|後押し材料",
    r"やめました|やめた|辞めてください",
    r"ダサい|ダサくて",  # ユーザー固有の審美的却下
    r"合わない|向いていない|合いません|向いてない",
    r"使わない|使いません|使用しない",
    r"〜より.*方が|より.*方式.*が堅牢|より.*の方が",
    # === 理由・根拠 ===
    r"なぜこれを言うかというと|→なぜ",  # ユーザー特徴パターン（特異性高）
    r"なぜなら[、。\s]|なぜかというと",
    r"根拠(?:が|を|として|は|になる)",
    r"懸念(?:が|を|した|点|として)",
    r"(?:が|は)ポイント|重要なポイント|ポイントとして",
    r"これを防ぐため|を防ぐために|防ぐため",
    r"というのも[、。\s]",
    r"のため[、。\s]|ためです[。\s]|ためになっています",
    r"理由(?:は|として|が)|という理由",
    r"の観点から|観点として",
    r"おかげで|ことで(?:実現|解決|対応)",
    # === 制約・要件発見 ===
    r"非対応|使用不可",
    r"権限がない|権限がないため",
    r"制限されて|制限があ(?:り|る)|の制限(?:が|として)",
    r"着手できない|着手できないため",
    r"hook.*使えない|から使用不可|hook.*使用不可",
    r"entitlement.*必要|entitlement.*が必要",
    r"が必要です|が必要(?:な|になっ|とな)",
    r"しなければ(?:なら|いけ)|できません|不可能",
    r"という制約|制約として|制約上",
    # === 技術検討 ===
    r"アーキテクチャ(?:案|判断|を)?|アーキ(?:判断|決定)",
    r"を検討|と比較(?:して|した)|比較検討",
    r"悩んだ|迷った|検討した|調べた結果",
    r"選択肢(?:として|が|は)|候補(?:として|が|は)",
    r"トレードオフ|trade.?off",
    # === English (high-specificity only) ===
    r"went with|opted for|decided to use|chose to use",
    r"instead of|rather than",
    r"rejected|avoid(?:ing)?|not using|skip(?:ped|ping)?",
    r"because of|due to|in order to|so that",
    r"trade.?offs?|alternative|candidate",
    r"constraint|requirement|limitation|cannot|impossible",
    r"the reason(?:\s+is|\s+was|:)|reason for",
    # === ユーザー固有の口語パターン (tukuyomil032) ===
    r"感じで(?:行き|いき|進め)",  # 「感じで行きたい」
    r"一旦(?:次|これ|ここ|先に)",  # 作業区切り指示
    r"そもそも[、。\s]",  # 前提への立ち返り
    r"なんで.*んです(?:か|よ)?|なんで.*のか",  # 不満・確認
    r"ちゃんと.*(?:読め|調べ|確認)",  # 要求の強調
    r"普通に.*(?:したい|して|できる)",
]

COMPILED_PATTERNS = [re.compile(p, re.IGNORECASE) for p in DECISION_PATTERNS]

TODO_PATTERNS = [
    re.compile(r"TODO|FIXME|HACK|XXX", re.IGNORECASE),
    re.compile(
        r"次(?:のフェーズ|回|のステップ|の実装|のタスク|で)|後で|後回し|将来", re.IGNORECASE
    ),
    re.compile(r"未解決|未実装|要対応|要確認|要検討|要修正", re.IGNORECASE),
    re.compile(r"next step|later|follow.?up|pending|to.?do", re.IGNORECASE),
    re.compile(r"Phase \d+|フェーズ\d+|第\d+フェーズ", re.IGNORECASE),
    re.compile(r"一旦(?:次|ここまで|保留)|一旦.*後で", re.IGNORECASE),
    re.compile(r"既知の(?:制限|問題|課題)|known issue", re.IGNORECASE),
]


def is_decision_related(text: str) -> bool:
    return any(p.search(text) for p in COMPILED_PATTERNS)


def has_todo(text: str) -> bool:
    return any(p.search(text) for p in TODO_PATTERNS)


def extract_key_segments(messages: list[dict], max_chars: int = 6000) -> str:
    """Extract the most decision-relevant segments from messages."""
    segments = []
    total = 0

    for msg in messages:
        role = msg.get("role", "")
        content = msg.get("content", "")
        if not content or role == "tool_use":
            continue

        # Prioritize decision-related content
        if is_decision_related(content) or has_todo(content):
            # Trim individual messages to avoid overflow
            trimmed = content[:800] if len(content) > 800 else content
            prefix = "User" if role in ("user", "human") else "Assistant"
            segment = f"[{prefix}]: {trimmed}"

            # Compute remaining budget and truncate if needed
            remaining = max_chars - total
            if remaining <= 0:
                break

            if len(segment) > remaining:
                segment = segment[:remaining]

            segments.append(segment)
            total += len(segment)

        if total >= max_chars:
            break

    return "\n\n".join(segments)

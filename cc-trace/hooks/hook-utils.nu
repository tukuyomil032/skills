export def read-input [] {
  try {
    open /dev/stdin --raw | from json
  } catch { {} }
}

export def value [input: record, name: string] {
  $input | get -o $name | default ''
}

# Where the installed skill lives. Codex looks in its own config dir first but
# falls back to the Claude paths, so a single checkout can serve both hosts.
export def skill-dir [project: string, host: string] {
  let override = $env.CCTRACE_SKILL_DIR? | default ''

  if not ($override | is-empty) { return $override }

  let candidates = if $host == 'codex' {
    [
      $'($project)/.codex/skills/cctrace'
      $'($env.HOME)/.codex/skills/cctrace'
      $'($project)/.claude/skills/cctrace'
      $'($env.HOME)/.claude/skills/cctrace'
    ]
  } else {
    [
      $'($project)/.claude/skills/cctrace'
      $'($env.HOME)/.claude/skills/cctrace'
    ]
  }

  $candidates | where {|path| $path | path exists} | first | default ''
}

# Claude model aliases -> real model IDs. Aliases keep config.json readable
# without callers having to know Anthropic's model-ID naming scheme.
def claude-model-alias [alias: string] {
  match $alias {
    'sonnet-5' => 'claude-sonnet-5'
    _ => 'claude-sonnet-4-6'
  }
}

# Codex model+effort presets. Each preset pairs a GPT-5.6 variant with a
# reasoning effort level. Edit this table to change what a preset resolves
# to; config.json only ever stores the preset name, not the raw model ID.
def codex-preset-table [] {
  {
    pattern1: {model: 'gpt-5.6-luna', effort: 'high'}
    pattern2: {model: 'gpt-5.6-terra', effort: 'low'}
  }
}

# .cctrace/config.json is shared between the two hosts, but a model name is
# not: passing Claude's model to `codex exec -m` fails, and the summary
# silently never gets written. So each host reads its own key — `model`
# (a Claude alias) for Claude Code, `codex_preset` (a preset name) for Codex.
#
# An empty result means "let the host CLI pick" — Codex has no stable default
# model name worth hardcoding.
export def config-model [config: record, host: string] {
  if $host == 'codex' {
    (config-codex-preset $config).model
  } else {
    let alias = $config | get -o model | default 'sonnet-4.6'

    claude-model-alias $alias
  }
}

# Resolves `codex_preset` to its {model, effort} pair. An unset or unknown
# preset resolves to empty strings, meaning "let Codex pick its own".
export def config-codex-preset [config: record] {
  let preset = $config | get -o codex_preset | default ''

  codex-preset-table | get -o $preset | default {model: '' effort: ''}
}

# Archives carry the host that wrote them, because .cctrace/ is shared between
# Claude Code and Codex working in the same project.
export def archive-suffix [host: string] {
  if $host == 'codex' { '-codex' } else { '-claude' }
}

# Refuse to let a compaction proceed.
#
# The two hosts disagree here. Claude Code blocks when the hook exits 2 with a
# message on stderr. Codex ignores that — verified against codex-cli 0.145.0,
# where an exit-2 PreCompact hook is merely logged as "Failed", the stderr text
# never surfaces, and compaction happens anyway. Codex honours a
# {"continue": false} document on stdout instead, which it reports as "Stopped".
export def block [message: string, host: string] {
  if $host == 'codex' {
    # printed, not returned: `exit` would discard a pipeline value
    {continue: false, stopReason: $message, systemMessage: $message} | to json --raw | print

    exit 0
  } else {
    exit 2
  }
}

export def run-hint [host: string] {
  if $host == 'codex' { '$cctrace と入力し、続けて run を指示' } else { '/cctrace:run' }
}

export def reset-hint [host: string] {
  if $host == 'codex' { '$cctrace の reset' } else { '/cctrace:reset' }
}

# Turn a snapshot prompt into snapshot markdown using the host's own CLI.
# Returns { exit_code, stdout } for both hosts; callers treat any failure as
# "skip silently" so compaction is never blocked by a summarizer problem.
#
# `effort` is Codex-only (a `model_reasoning_effort` value from a preset) and
# ignored on Claude Code, which has no equivalent CLI flag.
export def summarize [
  prompt: string
  model: string
  effort: string
  host: string
  project: string
] {
  if $host == 'codex' {
    # Nushell's builtin mktemp is uutils-backed and behaves the same everywhere.
    # The external one does not: BSD accepts a bare `-t <prefix>`, GNU rejects a
    # template with no X's, which would leave the summary silently empty.
    let tmp = (mktemp --tmpdir 'cctrace-summary.XXXXXX')

    let model_args = if ($model | is-empty) { [] } else { ['-m' $model] }

    let effort_args = if ($effort | is-empty) { [] } else { ['-c' $'model_reasoning_effort=($effort)'] }

    let result = (
      $prompt
      | ^codex exec --skip-git-repo-check -C $project -s read-only ...$model_args ...$effort_args -o $tmp -
      | complete
    )

    let text = if ($tmp | path exists) { open $tmp --raw } else { '' }

    rm --force $tmp

    {exit_code: $result.exit_code, stdout: $text}
  } else {
    let result = $prompt | ^claude -p --model $model --max-tokens 2048 | complete

    {exit_code: $result.exit_code, stdout: $result.stdout}
  }
}

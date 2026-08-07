use hook-utils.nu [read-input value]

# --host is accepted for a uniform registration string across hosts; both
# Claude Code and Codex read .cctrace/latest-summary.md and accept the same
# hookSpecificOutput shape, so nothing here diverges.
def main [--host: string = 'claude'] {
  let input = (read-input)

  let cwd = (value $input cwd)

  if ($cwd | is-empty) { exit 0 }

  let summary_file = $cwd | path join '.cctrace/latest-summary.md'

  if not ($summary_file | path exists) { exit 0 }

  let summary = open $summary_file --raw | str substring 0..7999

  if ($summary | is-empty) { exit 0 }

  let snapshot_date = (
    $summary
    | lines
    | first 5
    | where {|line| $line | str starts-with 'generated:' }
    | first
    | default 'generated: unknown'
    | str replace 'generated: ' ''
    | str replace --all '"' ''
  )

  # Built by joining on real newlines: a `\n` inside a single-quoted
  # interpolated string is literal in Nushell, and would reach the model as
  # the two characters `\` `n` instead of a line break.
  let dated = '(' + $snapshot_date + ')'

  let context = (
    [
      $'[cctrace] 前回セッションの Context Snapshot が見つかりました ($dated)'
      ''
      $summary
      ''
      '---'
      'このスナップショットは compact 前に cctrace が保存しました。'
      '前回の意思決定の経緯や未解決の課題を参照できます。'
    ] | str join "\n"
  )

  {
    hookSpecificOutput: {hookEventName: 'SessionStart', additionalContext: $context}
  } | to json --raw
}

use hook-utils.nu [read-input value]

def main [] {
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

  {
    hookSpecificOutput: {
      hookEventName: 'SessionStart'
      additionalContext: $'[cctrace] 前回セッションの Context Snapshot が見つかりました (($snapshot_date))\n\n($summary)\n\n---\nこのスナップショットは compact 前に cctrace が保存しました。\n前回の意思決定の経緯や未解決の課題を参照できます。'
    }
  } | to json --raw
}

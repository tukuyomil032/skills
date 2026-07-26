use hook-utils.nu [read-input value]

def main [] {
  let input = (read-input)

  let cwd = (value $input cwd)

  let project = if ($cwd | is-empty) { pwd } else { $cwd }

  let dir = $project | path join '.cctrace'

  let summary = $dir | path join 'latest-summary.md'

  let last = $dir | path join '.last-compact-at'

  if not ($dir | path exists) { exit 0 }

  if not ($summary | path exists) {
    print -e '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

    print -e '  cctrace: Context Snapshot が未生成です'

    print -e ''

    print -e '  /compact の前に以下を実行してください:'

    print -e '    /cctrace:run'

    print -e '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

    exit 2
  }

  if not ($last | path exists) { exit 0 }

  let summary_mtime = (
    try {
      ^stat -f '%m' $summary | str trim | into int
    } catch {
      ^stat -c '%Y' $summary | str trim | into int
    }
  )

  let compact_mtime = (
    try {
      ^stat -f '%m' $last | str trim | into int
    } catch {
      ^stat -c '%Y' $last | str trim | into int
    }
  )

  if $summary_mtime > $compact_mtime { exit 0 }

  print -e '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

  print -e '  cctrace: Snapshot が古い状態 (stale) です'

  print -e ''

  print -e '  前回の compact 以降の変更が記録されていません。'

  print -e '  /compact の前に以下を実行してください:'

  print -e '    /cctrace:run'

  print -e ''

  print -e '  (/cctrace:reset で強制スキップも可能)'

  print -e '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

  exit 2
}

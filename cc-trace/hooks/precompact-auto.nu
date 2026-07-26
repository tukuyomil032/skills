use hook-utils.nu [read-input value]

def main [] {
  let input = (read-input)

  let cwd_value = (value $input cwd)

  let transcript = (value $input transcript_path)

  let project = if ($cwd_value | is-empty) { pwd } else { $cwd_value }

  let dir = $project | path join '.cctrace'

  if not ($dir | path exists) { exit 0 }

  let config_file = $dir | path join 'config.json'

  let config = if ($config_file | path exists) {
    try { open $config_file } catch { {} }
  } else { {} }

  let model = $config | get -o model | default 'claude-sonnet-4-6'

  let detail = $config | get -o detail_level | default 'full'

  let skill_dir = (
    $env.CCTRACE_SKILL_DIR?
    | default (
      [$'($project)/.claude/skills/cctrace', $'($env.HOME)/.claude/skills/cctrace']
      | where {|path| $path | path exists}
      | first
      | default ''
    )
  )

  let process_script = $skill_dir | path join 'scripts/process_transcript.py'

  if not ($process_script | path exists) { exit 0 }

  let prompt = do { ^python3 $process_script $transcript $project $detail } | complete

  if $prompt.exit_code != 0 or ($prompt.stdout | str trim | is-empty) { exit 0 }

  let timestamp = (^date '+%Y-%m-%d-%H%M%S' | str trim)

  let archive = $dir | path join $'($timestamp).md'

  let latest = $dir | path join 'latest-summary.md'

  let generated = $prompt.stdout | ^claude -p --model $model --max-tokens 2048 | complete

  if $generated.exit_code == 0 and not ($generated.stdout | str trim | is-empty) {
    $generated.stdout | save -f $archive

    cp $archive $latest
  }
}

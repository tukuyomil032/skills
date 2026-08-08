use hook-utils.nu [
  read-input
  value
  skill-dir
  config-model
  config-codex-preset
  archive-suffix
  summarize
]

def main [--host: string = 'claude'] {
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

  let model = (config-model $config $host)

  let effort = if $host == 'codex' { (config-codex-preset $config).effort } else { '' }

  let detail = $config | get -o detail_level | default 'full'

  let skill_dir = (skill-dir $project $host)

  if ($skill_dir | is-empty) { exit 0 }

  let process_script = $skill_dir | path join 'scripts/process_transcript.py'

  if not ($process_script | path exists) { exit 0 }

  let prompt = do { ^python3 $process_script --host $host $transcript $project $detail } | complete

  if $prompt.exit_code != 0 or ($prompt.stdout | str trim | is-empty) { exit 0 }

  let timestamp = (^date '+%Y-%m-%d-%H%M%S' | str trim)

  let archive = $dir | path join $'($timestamp)(archive-suffix $host).md'

  let latest = $dir | path join 'latest-summary.md'

  let generated = (summarize $prompt.stdout $model $effort $host $project)

  if $generated.exit_code == 0 and not ($generated.stdout | str trim | is-empty) {
    $generated.stdout | save -f $archive

    cp $archive $latest
  }
}

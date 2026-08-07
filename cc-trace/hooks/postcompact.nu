use hook-utils.nu [read-input value]

# --host is accepted for a uniform registration string across hosts; the
# timestamp this hook writes is shared, so nothing here diverges.
def main [--host: string = 'claude'] {
  let input = (read-input)

  let cwd = (value $input cwd)

  let project = if ($cwd | is-empty) { pwd } else { $cwd }

  let dir = $project | path join '.cctrace'

  if ($dir | path exists) {
    ^date -u '+%Y-%m-%dT%H:%M:%SZ' | str trim | save -f ($dir | path join '.last-compact-at')
  }
}

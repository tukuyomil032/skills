use hook-utils.nu [read-input value]

def main [] {
  let input = (read-input)

  let transcript = (value $input transcript_path)

  if ($transcript | is-empty) { exit 0 }

  {
    hookSpecificOutput: {
      hookEventName: 'UserPromptSubmit'
      additionalContext: $'[cctrace] transcript_path: ($transcript)'
    }
  } | to json --raw
}

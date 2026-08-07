use hook-utils.nu [read-input value]

# --host is accepted for a uniform registration string across hosts; both
# Claude Code and Codex supply transcript_path on this event.
def main [--host: string = 'claude'] {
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

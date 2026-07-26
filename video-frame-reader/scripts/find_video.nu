def main [search_dir: path = '.'] {
  let files = (
    ['mp4', 'gif', 'mov']
    | each {|extension| glob ($search_dir | path join $'**/*.($extension)') }
    | flatten
    | uniq
    | sort
  )

  {
    files: $files
    count: ($files | length)
  } | to json --raw
}

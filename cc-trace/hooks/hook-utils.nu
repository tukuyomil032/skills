export def read-input [] {
  try {
    open /dev/stdin --raw | from json
  } catch { {} }
}

export def value [input: record, name: string] {
  $input | get -o $name | default ''
}

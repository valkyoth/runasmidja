# runasmidja-cli

EUPL-1.2. Unpublished native adapter. Run from the workspace root.

```sh
printf %s 48656c6c6f | cargo run --locked --quiet -p runasmidja-cli
```

Write strict hex to stdin and close the pipe within two seconds. Use
`printf` to avoid a trailing newline. Raw bytes go to stdout. Only display
trusted text in a terminal. Errors go to stderr with zero-based byte
offsets and no source content. Arguments are rejected. The deadline covers
input and decoding. The receiving pipe or file controls output backpressure.

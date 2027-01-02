# runasmidja-cli

EUPL-1.2. Unpublished native adapter. Run from the workspace root.

```sh
printf %s 48656c6c6f | cargo run --locked --quiet -p runasmidja-cli
```

Write strict hex to stdin and close the pipe within two seconds. Use
`printf` to avoid a trailing newline. Raw bytes go to stdout. Only display
trusted text in a terminal. Errors go to stderr with zero-based byte
offsets and no source content. For several operations use
[`--recipe` with public steps](../../docs/api/linear.md). The deadline
covers input and processing. The receiving pipe or file controls output
backpressure.

```sh
printf %s base16 | cargo run --locked --offline --quiet -p runasmidja-cli -- --find
```

Search the installed [operation catalogue](../../docs/SEARCH_DESIGN.md)
without decoding or connecting to a service. Supply 1–128 UTF-8 bytes on
stdin. A hit prints the operation ID, a tab, the revision and a newline.
No match is a successful empty response. Invalid input fails with a fixed
diagnostic and no stdout.

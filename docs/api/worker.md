# Local worker messages

This private browser interface supports local [linear recipes](linear.md).
Publishers and third-party clients should use the public application
contract. The v1 lookup and decoder retain their own closed envelopes.

## One linear run

The client holds a single active request and an absolute two-second
deadline. The worker accepts only a higher run ID and a nondecreasing
generation. Both are positive u32 values. Each transfer message carries
`v=2`, `run`, `generation` and `type`. A response adds `seq` starting at 1.
Reject missing, extra, repeated, out-of-order and cross-run fields.

| Direction | Type | Payload and credit |
| --- | --- | --- |
| Client to worker | `linear` | `steps`, `length`, `bytes`. Transfer exactly one fixed buffer of 0–32,768 bytes and 1–16 installed operations. |
| Worker to client | `read` | `position` after up to 4,096 input bytes. One event at zero for empty input. |
| Worker to client | `computed` | After the synchronous Rust call, `kind` and `length` must match the predicted final type and size. |
| Worker to client | `page` | `start` and exactly the next 4,096 bytes or shorter final suffix in a fixed transferred `bytes` buffer. No empty page. |
| Client to worker | `ack` | Same `seq` and `stage` equal to the exact previous type. Required once per read, computed or page event. |
| Worker to client | `complete` | Accepted only after the final credit. Publish the exact staged bytes once. |
| Worker to client | `error` | After input admission, a checked `code`, `step` and `offset`. Never carries output or host diagnostics. |

At most 25 credits cover eight input windows, one computation and
16 output pages. Neither terminal response needs a credit. The client's
optional `progress` callback receives `run`, `generation`, `v`, `seq`,
`type`, `stage`, `position` and `total`. Acknowledgements never renew
the deadline. Protocol errors discard the instance and private staging.
Only the validated terminal `output` reaches the application.

## Measured boundaries

[Message delivery](https://developer.mozilla.org/en-US/docs/Web/API/Worker/postMessage)
returns control to the receiving event loop. There is no synchronous wait
for another credit. Input ownership moves once by
[buffer transfer](https://developer.mozilla.org/en-US/docs/Web/API/Web_Workers_API/Transferable_objects).
The sender releases the input reference after admission. The worker
still copies source bytes to its own fixed 2 MiB Wasm memory. It reads
the result back into 4 KiB pages. The page owner assembles at most 64 KiB
privately. Releasing references cannot guarantee erasure.

Run `python3 scripts/check_browser.py`. The [instrumented browser test](../../tests/web/transfer-browser.mjs)
counts actual scalar ABI calls, memory length, detached buffers,
outstanding credits and message tasks on a real maximum-size run.
It also withholds a page acknowledgement and checks there are no
further reads until credit returns. These counts exclude engine-internal
copies, JavaScript runtime allocations and browser implementation costs.

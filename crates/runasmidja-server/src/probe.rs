//! Deliberately small HTTP/1.1 subset for a single development health check.
pub(super) const MAX_REQUEST: usize = 4096;
const OK: &[u8] = b"HTTP/1.1 200 OK\r\nContent-Length: 3\r\nContent-Type: text/plain\r\nX-Content-Type-Options: nosniff\r\nCache-Control: no-store\r\nConnection: close\r\n\r\nok\n";
const BAD: &[u8] = b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\nConnection: close\r\n\r\n";

pub(super) fn response(request: &[u8]) -> &'static [u8] {
    if request.len() <= MAX_REQUEST && std::str::from_utf8(request).is_ok_and(valid_health_check) {
        OK
    } else {
        BAD
    }
}

fn valid_health_check(request: &str) -> bool {
    let Some(headers) = request
        .strip_prefix("GET /healthz HTTP/1.1\r\n")
        .and_then(|text| text.strip_suffix("\r\n\r\n"))
    else {
        return false;
    };

    let mut has_host = false;
    for line in headers.split("\r\n") {
        let Some((name, value)) = line.split_once(':') else {
            return false;
        };
        // No folded fields, controls, bodies, upgrades, or pipelined input in
        // this buffer. The connection is always closed after one response.
        if name.is_empty()
            || !name.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')
            || !value.bytes().all(|b| b.is_ascii_graphic() || b == b' ')
            || [
                "Content-Length",
                "Transfer-Encoding",
                "Expect",
                "Upgrade",
                "Trailer",
            ]
            .iter()
            .any(|field| name.eq_ignore_ascii_case(field))
        {
            return false;
        }
        if name.eq_ignore_ascii_case("Host") {
            if has_host || !valid_host(value.trim_matches(' ')) {
                return false;
            }
            has_host = true;
        }
    }
    has_host
}

// This IPv4 development listener accepts a hostname or dotted address with an
// optional port. It never uses the field for routing, resolution, or authority.
fn valid_host(value: &str) -> bool {
    let host = if let Some((name, port)) = value.split_once(':') {
        if port.len() > 5
            || !port.bytes().all(|b| b.is_ascii_digit())
            || !port.parse::<u16>().is_ok_and(|number| number != 0)
        {
            return false;
        }
        name
    } else {
        value
    };
    host.len() <= 253
        && host.split('.').all(|label| {
            (1..=63).contains(&label.len())
                && !label.starts_with('-')
                && !label.ends_with('-')
                && label
                    .bytes()
                    .all(|b| b.is_ascii_alphanumeric() || b == b'-')
        })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn health_is_fixed_and_has_no_cache() {
        for request in [
            "GET /healthz HTTP/1.1\r\nHost: localhost\r\n\r\n",
            "GET /healthz HTTP/1.1\r\nhoST:127.0.0.1:18080\r\nAccept: */*\r\n\r\n",
            "GET /healthz HTTP/1.1\r\nUser-Agent: test\r\nHost: probe-a.test \r\n\r\n",
        ] {
            assert_eq!(response(request.as_bytes()), OK);
        }
    }

    #[test]
    fn rejects_incomplete_other_routes_and_methods() {
        for input in [
            b"GET /healthz HTTP/1.1\r\nHost: a\r\n".as_slice(),
            b"POST /healthz HTTP/1.1\r\nHost: a\r\n\r\n",
            b"GET / HTTP/1.1\r\nHost: a\r\n\r\n",
            b"GET /healthz HTTP/1.0\r\nHost: a\r\n\r\n",
            b"GET /healthz HTTP/1.1\r\n\r\n",
            b"GET /healthz HTTP/1.1\r\nHost: a\r\n\r\nbody",
            b"\xff\x00\r\n\r\n",
            b"",
        ] {
            assert_eq!(response(input), BAD);
        }
    }

    #[test]
    fn rejects_ambiguous_frames_and_invalid_hosts() {
        for extra in [
            "hOST: b",
            "Transfer-Encoding: chunked",
            "content-length: 0",
            "Content-Length : 2",
            "Expect: 100-continue",
            "Trailer: x",
            "Upgrade: test",
            " folded",
            ": empty",
            "X: a\nb",
            "X: a\rb",
            "X: a\0b",
            "X: non-ASCII é",
            "X: \u{7f}",
            "\r\nGET /healthz HTTP/1.1\r\nHost: b",
        ] {
            let buffer = format!("GET /healthz HTTP/1.1\r\nHost: a\r\n{extra}\r\n\r\n");
            assert_eq!(response(buffer.as_bytes()), BAD, "{extra:?}");
        }
        for host in [
            "", " ", "a b", "a,b", "a:", "a:0", "a:65536", "a:+1", "a@b", "-a", "a..b",
        ] {
            let buffer = format!("GET /healthz HTTP/1.1\r\nHost: {host}\r\n\r\n");
            assert_eq!(response(buffer.as_bytes()), BAD, "{host:?}");
        }
    }

    #[test]
    fn exact_bound_and_all_nonprintable_octets() {
        let mut buffer = b"GET /healthz HTTP/1.1\r\nHost: a\r\nX: ".to_vec();
        let start = buffer.len();
        buffer.resize(MAX_REQUEST - 4, b'a');
        buffer.extend_from_slice(b"\r\n\r\n");
        assert_eq!(response(&buffer), OK);
        for byte in 0..=u8::MAX {
            buffer[start] = byte;
            let valid = byte.is_ascii_graphic() || byte == b' ';
            assert_eq!(response(&buffer), if valid { OK } else { BAD });
        }
        buffer[start] = b'a';
        buffer.insert(start, b'a');
        assert_eq!(response(&buffer), BAD);
    }
}

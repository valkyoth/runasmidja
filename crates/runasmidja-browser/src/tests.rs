use super::*;

#[test]
fn no_data_before_finish_and_no_second_finish() {
    assert_eq!(seed_read(0), REJECTED);
    assert_eq!(seed_push(0, b'F'.into()), 0);
    assert_eq!(seed_push(1, b'f'.into()), 0);
    assert_eq!(seed_read(0), REJECTED);
    assert_eq!(seed_finish(2, 1, 1), 1);
    assert_eq!(seed_read(0), 255);
    assert_eq!(seed_read(1), REJECTED);
    assert_eq!(seed_read(u32::MAX), REJECTED);
    assert_eq!(seed_push(2, 0), REJECTED);
    assert_eq!(seed_finish(2, 1, 1), REJECTED);
}

#[test]
fn malformed_messages_close_without_output() {
    for (index, byte) in [(1, 0), (0, 256), (u32::MAX, u32::MAX)] {
        let mut job = Message::new();
        assert_eq!(job.push(index, byte), None);
        assert_eq!(job.push(0, 0), None);
        assert_eq!(job.finish(0, 1, 1), None);
        assert_eq!(job.read(0), None);
    }
    let mut job = Message::new();
    assert_eq!(job.push(0, 48), Some(0));
    assert_eq!(job.push(0, 48), None);
    assert_eq!(job.finish(1, 1, 1), None);
    let mut job = Message::new();
    assert_eq!(job.finish(1, 1, 1), None);
    assert_eq!(job.finish(0, 1, 1), None);
}

#[test]
fn exact_bounds_and_mapped_errors() {
    for (input, expected) in [
        ("", 0),
        ("001", MISSING + 2),
        ("00g", INVALID + 2),
        ("00#f", INVALID + 2),
    ] {
        let mut job = Message::new();
        for (index, b) in input.bytes().enumerate() {
            assert_eq!(job.push(index as u32, b.into()), Some(0));
        }
        assert_eq!(job.finish(input.len() as u32, 1, 1), Some(expected));
        assert_eq!(job.read(0), None);
    }
    let mut job = Message::new();
    for index in 0..seed::INPUT as u32 {
        assert_eq!(job.push(index, 48), Some(0));
    }
    assert_eq!(job.push(seed::INPUT as u32, 48), None);
    assert_eq!(job.finish(seed::INPUT as u32, 1, 1), None);
}

#[test]
fn lookup_is_single_use_and_never_opens_the_decode_path() {
    for (input, expected) in [
        (b"HEX".as_slice(), Some(1)),
        (b"base16", Some(1)),
        (b"4142", Some(0)),
        (b"", Some(INVALID_QUERY)),
        (b"\xff", Some(INVALID_QUERY)),
        (b"\x00", Some(INVALID_QUERY)),
        (&[b'a'; 128], Some(0)),
        (&[b'a'; 129], None),
    ] {
        let mut job = Message::new();
        for (index, b) in input.iter().enumerate() {
            assert_eq!(job.push(index as u32, (*b).into()), Some(0));
        }
        let length = input.len() as u32;
        assert_eq!(job.find(length, 1, 1), expected);
        assert_eq!(job.find(length, 1, 1), None);
        assert_eq!(job.finish(length, 1, 1), None);
        assert_eq!(job.push(length, 0), None);
        assert_eq!(job.read(0), None);
    }
    for (len, run, generation) in [(0, 1, 1), (1, 0, 1), (1, 1, 0), (u32::MAX, 1, 1)] {
        let mut job = Message::new();
        assert_eq!(job.push(0, 72), Some(0));
        assert_eq!(job.find(len, run, generation), None);
        assert_eq!(job.find(1, 1, 1), None);
    }
}

#[test]
fn rejects_zero_request_identifiers_before_executing() {
    for (run, generation) in [(0, 1), (1, 0), (0, 0)] {
        let mut job = Message::new();
        assert_eq!(job.finish(0, run, generation), None);
        assert_eq!(job.finish(0, 1, 1), None);
        assert_eq!(job.read(0), None);
    }
}

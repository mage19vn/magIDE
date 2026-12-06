//! MGJ v2: two lines of deltas between run-start bit positions (MSB first).
//! This is a reversible representation, not encryption. No intermediate bit string.
use crate::digest::sha256;
use std::io;

pub const MAGIC: &[u8] = b"MGJ2|";
const LEGACY_MAGIC: &[u8] = b"MGJ1\n";
pub const MAX_JSON: usize = 16 * 1024 * 1024;
pub const MAX_ENCODED: usize = MAX_JSON * 32 + 128;
fn invalid(message: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, message)
}
fn number(output: &mut Vec<u8>, count: usize) {
    // A run is usually one digit; keep conversion on the stack even for long runs.
    let mut digits = [0u8; 20];
    let mut index = digits.len();
    let mut remaining = count;
    loop {
        index -= 1;
        digits[index] = b'0' + (remaining % 10) as u8;
        remaining /= 10;
        if remaining == 0 {
            break;
        }
    }
    output.extend_from_slice(&digits[index..]);
}
fn record(output: &mut Vec<u8>, count: usize, bit: u8) {
    number(output, count);
    output.extend_from_slice(&[b'x', if bit == 0 { b' ' } else { b'\t' }, b'\n']);
}
pub fn encode_v1(input: &[u8]) -> io::Result<Vec<u8>> {
    if input.len() > MAX_JSON {
        return Err(invalid("MGJ JSON exceeds 16 MiB"));
    }
    let mut output = format!("MGJ1\n{}\n{}\n", input.len(), sha256(input)).into_bytes();
    let mut previous = 0;
    let mut count = 0;
    for byte in input {
        for shift in (0..8).rev() {
            let bit = (byte >> shift) & 1;
            if count != 0 && previous != bit {
                record(&mut output, count, previous);
                count = 0;
            }
            previous = bit;
            count += 1;
        }
    }
    if count != 0 {
        record(&mut output, count, previous);
    }
    Ok(output)
}
/// The first value on each line is absolute; later values are positive deltas.
pub fn encode(input: &[u8]) -> io::Result<Vec<u8>> {
    if input.len() > MAX_JSON {
        return Err(invalid("MGJ JSON exceeds 16 MiB"));
    }
    let mut lines = [Vec::new(), Vec::new()];
    let mut last = [0usize; 2];
    let mut previous = None;
    let mut position = 0usize;
    for byte in input {
        for shift in (0..8).rev() {
            let bit = ((byte >> shift) & 1) as usize;
            if previous != Some(bit) {
                if !lines[bit].is_empty() {
                    lines[bit].push(b',');
                }
                number(&mut lines[bit], position - last[bit]);
                last[bit] = position;
                previous = Some(bit);
            }
            position += 1;
        }
    }
    let mut output = format!("MGJ2|{}|{}|", input.len(), sha256(input)).into_bytes();
    output.append(&mut lines[0]);
    output.extend_from_slice(b" \n");
    output.append(&mut lines[1]);
    output.extend_from_slice(b"\t\n");
    Ok(output)
}
/// Parse positions lazily so a large file does not allocate an array of integers.
struct Positions<'a> {
    tokens: std::slice::Split<'a, u8, fn(&u8) -> bool>,
    previous: Option<usize>,
    bits: usize,
    empty: bool,
}
impl<'a> Positions<'a> {
    fn new(data: &'a [u8], bits: usize) -> Self {
        Self {
            tokens: data.split((|b: &u8| *b == b',') as fn(&u8) -> bool),
            previous: None,
            bits,
            empty: data.is_empty(),
        }
    }
    fn next(&mut self) -> io::Result<Option<usize>> {
        if self.empty {
            return Ok(None);
        }
        let Some(token) = self.tokens.next() else {
            return Ok(None);
        };
        let delta = decimal(token)?;
        if self.previous.is_some() && delta == 0 {
            return Err(invalid("MGJ position deltas must be positive"));
        }
        let position = self
            .previous
            .unwrap_or(0)
            .checked_add(delta)
            .ok_or_else(|| invalid("MGJ position overflow"))?;
        if position >= self.bits {
            return Err(invalid("MGJ position outside declared length"));
        }
        self.previous = Some(position);
        Ok(Some(position))
    }
}
fn set_ones(output: &mut [u8], mut start: usize, end: usize) {
    while start < end && start % 8 != 0 {
        output[start / 8] |= 1 << (7 - start % 8);
        start += 1;
    }
    let full_end = end / 8;
    if start / 8 < full_end {
        output[start / 8..full_end].fill(255);
        start = full_end * 8;
    }
    while start < end {
        output[start / 8] |= 1 << (7 - start % 8);
        start += 1;
    }
}
fn decode_v2(input: &[u8]) -> io::Result<Vec<u8>> {
    let mut lines = input.split(|b| *b == b'\n');
    let first = lines
        .next()
        .ok_or_else(|| invalid("Missing MGJ zero line"))?;
    let second = lines
        .next()
        .ok_or_else(|| invalid("Missing MGJ one line"))?;
    if lines.next() != Some(&b""[..]) || lines.next().is_some() {
        return Err(invalid("MGJ2 must contain exactly two LF-terminated lines"));
    }
    let first = first
        .strip_suffix(b" ")
        .ok_or_else(|| invalid("MGJ zero line must end with space"))?;
    let second = second
        .strip_suffix(b"\t")
        .ok_or_else(|| invalid("MGJ one line must end with tab"))?;
    let mut header = first.splitn(4, |b| *b == b'|');
    if header.next() != Some(&b"MGJ2"[..]) {
        return Err(invalid("Invalid MGJ2 header"));
    }
    let length = decimal(header.next().ok_or_else(|| invalid("Missing MGJ length"))?)?;
    if length > MAX_JSON {
        return Err(invalid("Decoded MGJ exceeds 16 MiB"));
    }
    let digest = header
        .next()
        .ok_or_else(|| invalid("Missing MGJ checksum"))?;
    if digest.len() != 64
        || !digest
            .iter()
            .all(|b| b.is_ascii_hexdigit() && !b.is_ascii_uppercase())
    {
        return Err(invalid("Invalid MGJ checksum"));
    }
    let zero = header
        .next()
        .ok_or_else(|| invalid("Missing MGJ positions"))?;
    let bits = length * 8;
    let mut streams = [Positions::new(zero, bits), Positions::new(second, bits)];
    let mut next = [streams[0].next()?, streams[1].next()?];
    let mut output = vec![0u8; length];
    let mut previous = None;
    while next.iter().any(Option::is_some) {
        let bit = if next[0].unwrap_or(usize::MAX) < next[1].unwrap_or(usize::MAX) {
            0
        } else {
            1
        };
        let start = next[bit].unwrap();
        if previous == Some(bit)
            || (previous.is_none() && start != 0)
            || next[1 - bit] == Some(start)
        {
            return Err(invalid(
                "MGJ run starts must alternate uniquely and begin at zero",
            ));
        }
        next[bit] = streams[bit].next()?;
        let end = next[1 - bit].unwrap_or(bits);
        if next[bit].is_some_and(|position| position <= end) {
            return Err(invalid("MGJ run starts do not alternate"));
        }
        if bit == 1 {
            set_ones(&mut output, start, end);
        }
        previous = Some(bit);
    }
    if length != 0 && previous.is_none() {
        return Err(invalid("Missing MGJ positions"));
    }
    if sha256(&output).as_bytes() != digest {
        return Err(invalid("MGJ checksum mismatch"));
    }
    Ok(output)
}
pub fn decode(input: &[u8]) -> io::Result<Vec<u8>> {
    if input.len() > MAX_ENCODED {
        return Err(invalid("MGJ file exceeds size limit"));
    }
    if input.starts_with(MAGIC) {
        decode_v2(input)
    } else {
        decode_v1(input)
    }
}
fn decimal(bytes: &[u8]) -> io::Result<usize> {
    if bytes.is_empty() || bytes.len() > 10 || (bytes.len() > 1 && bytes[0] == b'0') {
        return Err(invalid("Invalid MGJ count/length"));
    }
    bytes.iter().try_fold(0usize, |value, byte| {
        if !byte.is_ascii_digit() {
            return Err(invalid("Invalid MGJ decimal"));
        }
        value
            .checked_mul(10)
            .and_then(|v| v.checked_add((byte - b'0') as usize))
            .ok_or_else(|| invalid("MGJ count overflow"))
    })
}
fn decode_v1(input: &[u8]) -> io::Result<Vec<u8>> {
    if input.len() <= LEGACY_MAGIC.len()
        || input.len() > MAX_ENCODED
        || !input.starts_with(LEGACY_MAGIC)
        || !input.ends_with(b"\n")
    {
        return Err(invalid("Invalid MGJ header, size or truncated file"));
    }
    let mut lines = input[LEGACY_MAGIC.len()..input.len() - 1].split(|b| *b == b'\n');
    let length = decimal(lines.next().ok_or_else(|| invalid("Missing MGJ length"))?)?;
    if length > MAX_JSON {
        return Err(invalid("Decoded MGJ exceeds 16 MiB"));
    }
    let digest = lines
        .next()
        .ok_or_else(|| invalid("Missing MGJ checksum"))?;
    if digest.len() != 64
        || !digest
            .iter()
            .all(|b| b.is_ascii_hexdigit() && !b.is_ascii_uppercase())
    {
        return Err(invalid("Invalid MGJ checksum"));
    }
    let mut output = Vec::with_capacity(length);
    let mut total = 0usize;
    let mut partial = 0u8;
    let mut filled = 0usize;
    let mut previous = None;
    for line in lines {
        if line.len() < 3 || line[line.len() - 2] != b'x' {
            return Err(invalid("Invalid MGJ run; expected count x space/tab LF"));
        }
        let bit = match line[line.len() - 1] {
            b' ' => 0u8,
            b'\t' => 1u8,
            _ => return Err(invalid("Invalid MGJ bit")),
        };
        if previous == Some(bit) {
            return Err(invalid("MGJ runs must alternate"));
        }
        previous = Some(bit);
        let mut count = decimal(&line[..line.len() - 2])?;
        if count == 0 || count > length * 8 - total {
            return Err(invalid("MGJ run exceeds declared length or is zero"));
        }
        total += count;
        // Fill a partial byte, bulk-copy full bytes, then retain a short tail.
        if filled != 0 {
            let take = count.min(8 - filled);
            partial = ((partial as u16) << take) as u8
                | if bit == 1 {
                    ((1u16 << take) - 1) as u8
                } else {
                    0
                };
            filled += take;
            count -= take;
            if filled == 8 {
                output.push(partial);
                partial = 0;
                filled = 0;
            }
        }
        if count >= 8 {
            output.resize(output.len() + count / 8, if bit == 1 { 255 } else { 0 });
            count %= 8;
        }
        if count != 0 {
            partial = if bit == 1 {
                ((1u16 << count) - 1) as u8
            } else {
                0
            };
            filled = count;
        }
    }
    if total != length * 8 || filled != 0 || output.len() != length {
        return Err(invalid("Truncated MGJ bit stream"));
    }
    if sha256(&output).as_bytes() != digest {
        return Err(invalid("MGJ checksum mismatch"));
    }
    Ok(output)
}
pub fn unpack(input: &[u8], required: bool) -> io::Result<Vec<u8>> {
    if required || input.starts_with(MAGIC) || input.starts_with(LEGACY_MAGIC) {
        decode(input)
    } else if input.len() <= MAX_JSON {
        Ok(input.to_vec())
    } else {
        Err(invalid("Problem JSON exceeds 16 MiB"))
    }
}
pub fn is_mgj(path: &std::path::Path) -> bool {
    path.extension()
        .is_some_and(|s| s.eq_ignore_ascii_case("mgj"))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn roundtrip_all_bytes_and_unicode() {
        for data in [
            vec![],
            vec![0],
            vec![255],
            (0..=255).collect(),
            "Ti\u{1ebf}ng Vi\u{1ec7}t \u{1f600}\n\t".as_bytes().to_vec(),
            vec![0; 10000],
        ] {
            assert_eq!(decode(&encode(&data).unwrap()).unwrap(), data);
            assert_eq!(decode(&encode_v1(&data).unwrap()).unwrap(), data);
        }
    }
    #[test]
    fn varied_run_boundaries_roundtrip() {
        let mut state = 2027u64;
        for size in [1, 2, 7, 8, 9, 31, 255, 1024, 4096] {
            let data: Vec<u8> = (0..size)
                .map(|_| {
                    state = state.wrapping_mul(6364136223846793005).wrapping_add(1);
                    (state >> 32) as u8
                })
                .collect();
            assert_eq!(decode(&encode(&data).unwrap()).unwrap(), data);
            assert_eq!(decode(&encode_v1(&data).unwrap()).unwrap(), data);
        }
    }
    #[test]
    fn known_runs_preserve_leading_and_trailing_bits() {
        let encoded = encode(b"A").unwrap(); // 01000001
        assert!(encoded.ends_with(b"|0,2 \n1,6\t\n"));
        assert_eq!(encoded.iter().filter(|b| **b == b'\n').count(), 2);
    }
    #[test]
    fn two_line_positions_reject_corruption_and_reduce_size() {
        let prefix = format!("MGJ2|1|{}|", sha256(b"A"));
        for payload in [
            "0,0 \n1,6\t\n",
            "2 \n1,6\t\n",
            "0,2 \n0,7\t\n",
            "0,1 \n7\t\n",
            "0,8 \n1,6\t\n",
            "0,2, \n1,6\t\n",
            "0,2 \n1,6\t\n\n",
            "0,2\t\n1,6 \n",
            "0,2 \n1,5\t\n",
        ] {
            assert!(
                decode(format!("{prefix}{payload}").as_bytes()).is_err(),
                "{payload:?}"
            );
        }
        let data = br#"{"title":"Example","tests":[{"input":"10","answer":"2"}]}"#.repeat(100);
        assert!(encode(&data).unwrap().len() < encode_v1(&data).unwrap().len());
    }
    #[test]
    fn corrupt_files_are_rejected() {
        let valid = encode(b"A").unwrap();
        for size in 0..valid.len() {
            assert!(decode(&valid[..size]).is_err());
        }
        let prefix = format!("MGJ1\n1\n{}\n", sha256(b"A"));
        for body in [
            "0x \n",
            "9x \n",
            "9999999999999999999x \n",
            "8x0\n",
            "1x \n7x \n",
            "7x \n",
            "8x\t\n",
            "8x \r\n",
        ] {
            assert!(decode(format!("{prefix}{body}").as_bytes()).is_err());
        }
        assert!(decode(format!("MGJ1\n{}\n{}\n", MAX_JSON + 1, sha256(b"")).as_bytes()).is_err());
    }
}

# Greptile review rules for Tachyon

Focus reviews on correctness, security, memory safety, and hot-path performance:

1. **Unsafe code and bounds checking:**
   - Every `unsafe` block (`mmap` in `src/format.rs`, AVX2/POPCNT intrinsics in `src/scan.rs`) must keep strict slice bounds and alignment invariants.
   - Reject unvalidated offsets or lengths read from shard files that could panic or read out of bounds on malformed input.

2. **HTTP parsing and DoS resistance (`src/serve.rs`):**
   - Keep request line, header count, header byte size, and body limits bounded (returning `414`, `431`, `400`, or `501`).
   - Do not introduce unbounded allocations or blocking I/O on connection threads before admission control.

3. **Privacy (zero query logging):**
   - Never log search queries (`q`), coordinates (`lat`/`lon`), client IPs, or raw request URLs in `eprintln!`, `println!`, metrics labels, or error responses.

4. **Hot-path performance (`src/search.rs`, `src/world.rs`, `src/scan.rs`):**
   - Avoid heap allocations inside per-word or per-candidate scoring loops; reuse thread-local scratch buffers or stack buffers.
   - Guard expensive fallback passes so Latin/short queries do not regress p50/p99 latency.

5. **API and shard compatibility:**
   - Keep `/api`, `/reverse`, `/structured`, and `/status` strictly compatible with Photon GeoJSON.
   - Any breaking change to the `TACHYON\x03` binary layout must bump the format magic and update `docs/format.md` and `tests/roundtrip.rs`.

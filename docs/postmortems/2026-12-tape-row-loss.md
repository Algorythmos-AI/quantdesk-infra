# Post-mortem: tape rows lost at busy moments, 2026-12-09 to 2026-12-18

Blameless. This asks what the code, the checks and the evidence made easy or hard, never who was at fault. Every
earlier fix was a reasonable reading of what could be seen at the time; what was missing is in *Contributing causes*.

No trading was affected: the tape is market-data's recording of the feeds, read by the archive, the prune,
`p2-report` and research. Live quotes come first, by design: the recorder drops and counts rows rather than slow the
event loop. This record names no symbol, price, order, position or amount, and no host address.

Status: **root cause reproduced and fixed in the lab; not deployed.** The second-by-second reconstruction of 12-18
waits for the owner's host read (*Pending* below). The fix and the checks are pull requests into `integration` in
quantdesk-market-data.

## Summary

| Session (New York) | Rows dropped (`backlog`) | Share | Sign at the time |
|---|---|---|---|
| 2026-12-09 | about 86 M | 12.0% | `/health` all green; seen next day |
| 2026-12-10 | | 6.9% | |
| 2026-12-11 | | 4.7% | |
| 2026-12-15 | 0 | | |
| 2026-12-16 | 345,819 | 0.064% | between 09:33 and 09:35, the OPRA feed at 117,097 rows/s |
| 2026-12-17 | 0 | | |
| 2026-12-18 | 71,445 | | around 09:45 |

**Root cause.** The tape's writer thread shares CPython's interpreter lock (GIL) with the event loop. In the busiest
seconds of an OPRA burst the loop holds the GIL most of the time. The writer's drain is then set by the work it does
per row while holding the GIL and, when the loop never lets go by itself, by the wait for each hand-off (up to
CPython's 5 ms switch interval). The work was large:

- a pipe write and a poll for each of a frame's two pieces;
- about fifteen file-system calls per part;
- 3.8 µs of GIL-held work per row at one row a frame, 1.2 µs at four.

So the drain fell exactly when the input rose. Measured on a developer Mac (one encoder, one row a frame), it went
from about 90,000 rows/s with the loop idle to about 27,000 with the loop 90% busy, and to about 1,000 with the loop
saturated. Once input outran the drain, the 256 MiB buffer filled and rows were dropped. A shorter switch interval
alone did not help the old writer (0.01 of its idle drain at 5 ms, 0.04 at 0.2 ms, loop saturated); with the per-row
work fixed it does (0.08 at 5 ms, 0.77 at 0.2 ms). These are drain rates and thread CPU time, not GIL-held time
measured directly.

It was **not** a lack of CPU. The service used about one core of its 3.5, and the encoder processes sat between a
third and half busy.

## Timeline (UTC; New York is UTC-5)

| When | What |
|---|---|
| 12-09 to 12-11 | 12.0%, 6.9% and 4.7% of rows dropped. `/health` stayed 200 and ok throughout: nothing paged on drops. |
| | Fixes followed: a larger host (e2-standard-4), JSON and gzip moved to encoder processes, three encoders. qd-md-live gained a page on any growth in the dropped counts. |
| 12-15 14:43:30-14:45:00 | OPRA at 52,502 rows/s for 90 s. Buffer peaked at 1.95 M rows, under the bound because the bound counts bytes. **No drop.** |
| 12-16 14:33:50-14:34:00 | OPRA at 117,097 rows/s for 10 s, in a 50 s burst of 4.6 M rows. Writer drained about 65,000-85,000 rows/s. Encoder failures 0; iowait under 1.1%. |
| 12-16 14:33-14:35 | **345,819 rows dropped.** Four more episodes that day passed without drops. |
| 12-17 14:46 | An episode (217 k rows buffered). **No drop.** |
| 12-17 22:00:15 to 22:17:14 | The evening seal held the writer's lock while it hashed the session (about 10 GB in 150,000-250,000 parts). The writer was stopped for 17 minutes; the evening rate fitted in the buffer. |
| 12-18 14:44:30-14:46:30 | Parts written per 10 s went from about 150 to 57, 39, 42, 0, 0, 97, then 243-298 while catching up. At 14:45:52 the heartbeat showed 714,315 rows pending and 378,992 held, with 721 ms of loop lag. **71,445 rows dropped.** |
| 12-18 | A same-day diagnosis concluded "a 40-60 s writer stall, not the open, not the input". Two of its readings were wrong; see *What got in the way*. |
| 12-19 | This investigation: benchmark, fix, checks, this record. |

### Pending: 12-18 second by second

The owner runs a read-only script (`reviews/tape-rootcause-2026-12-19/host-read.sh`, outside this repository). Its
output decides three things:

- whether 12-18 14:44-14:46 was an OPRA message burst (per-second rows and frames from the tape's own receive
  times, section C);
- the real rows per frame, which sets how much the per-frame cost weighed (sections C and J);
- what else ran on the host in those seconds (sections F to H).

This record will be updated with it. Until then the 12-18 trigger is **assumed**, not shown, to be an OPRA burst.
The loop-lag spikes of 500-720 ms in the same seconds fit a busy loop.

## Root cause and contributing causes

**Root cause (shown in the lab).** The writer's GIL-held work per row is described above. The benchmark
(`tests/bench/run_capacity.sh` in quantdesk-market-data) feeds measured bursts through the real stream path and the
real recorder. It runs in a container with the service's limits (3.5 CPUs, 2 GiB) and one other core busy. It
reproduces the drops: none at 12-16's rate, 28% at 1.5× and 42% at 2×.

**Contributing causes.**

1. **The memory bound was reached at half the memory.** At the start of a flush, every frame in flight was charged
   twice (`INFLIGHT_FACTOR`). The accounted bytes passed 256 MiB while the real buffer was about half that, so
   drops began early.
2. **A flush encoded everything before writing anything.** A large flush held every part it made, charged to the
   bound, until its last part was encoded. On the outside this looked like zero parts written: the "stall" of 12-18.
3. **The seal held the writer's lock for the whole seal** (17 minutes on 12-17). It cost no row then, but it would
   have at any busy moment.
4. **No headroom signal.** Only the drop itself was counted. `/health` stayed green through 86 M dropped rows on
   12-09, and nothing paged before a row was lost.
5. **No capacity target and no benchmark.** Each fix was judged by the next session. 12-15 and 12-17 had no drops
   because their bursts were smaller, and that was read as fixed.
6. **Tests assumed 50 rows a frame.** The unit-test frames carried 50 rows. The per-frame cost, which dominates at a
   few rows a frame, was invisible to every test and benchmark.
7. **Host pressure at the open, not yet weighed.** The image's HEALTHCHECK starts a Python process about every 32 s
   (about one CPU-second each). The container hit its memory limit 61,868 times (`memory.max` events; page cache
   about 1 GiB). qd-anchor runs every 15 min in session, and qd-md-live every 5 min. None of these is the cause; each
   takes CPU or memory at the moments it is scarce. The host read (section H) gives their size.

## Why each earlier fix fell short

| Fix | What it did | Why it did not hold |
|---|---|---|
| e2-standard-4 (more vCPUs) | More cores | The limit was one thread's share of the GIL, not cores. The service used about one core of 3.5. |
| Encoder processes | JSON and gzip left the GIL | Right direction: the costly work left the lock. But handing a part to a process still cost the writer 3.8 µs of GIL-held work per row, so the drain under a busy loop stayed GIL-bound. |
| Three encoders | More parallel encoding | It added capacity where there was already spare (the encoders were a third to half busy). It did not lower the writer's per-row cost. |
| qd-md-live drop page | Pages when rows are already lost | It made drops visible, but only after the fact, every 5 minutes, with no figure for how close the next session came. |

## The previous review's claims, checked

| Claim | Verdict | Evidence |
|---|---|---|
| Zero drops at 120 k rows/s, 8.8% at 250 k, 40.6% at 400 k (24 MiB buffer) | **Shape confirmed, figures do not carry.** | With the real 256 MiB bound: 0 at 117 k peak, 28% at 1.5×, 42% at 2×. A cliff, not a slope. |
| About 150 k rows/s per encoder | **Not the limit.** | The encoders were a third to half busy while rows were dropped. One encoder drained 135 k rows/s with the loop idle (Mac, fixed writer). |
| JSON encoding dominates; gzip 6 costs 3-4× gzip 1 | **Not measured here, and beside the point.** | That is the encoders' cost, and the encoders were not the bottleneck. gzip 6 stays: the sealed format is unchanged. |
| The INFLIGHT_FACTOR double charge (dropping it cut drops from 8.8% to 3.3%) | **Confirmed, as a contributing cause.** | Accounted buffer peaks of 460-507 MiB against a 256 MiB bound. |
| Encode and write alternate | **Confirmed.** | The old flush wrote nothing until it had encoded everything. |
| "The host runs out of CPU at the open" | **Refuted.** | Service parent about 1.1 cores, encoders 0.34-0.55 cores, of 3.5. CPU throttling 7.25 s in 3 days; CPU pressure low. |

## What changes

quantdesk-market-data, pull requests into `integration`, in order:

1. **`test/tape-capacity-bench`.** The capacity benchmark: measured bursts through the stream path and the real
   recorder, in a container with the service's limits.
2. **`fix/tape-writer-handoffs`.** Six changes, each pinned by a named test that fails on the old recorder:
   - the writer runs with a 1 ms switch interval (`SWITCH_INTERVAL_S`; at 1 ms it drained over 90,000 rows/s under a
     saturated loop against about 30,000 at 5 ms, and the loop kept 93-97% of its own rate);
   - a part goes to its encoder process as one buffer;
   - parts are written as they are encoded;
   - the file-system checks are made once per session and stream;
   - frames in flight are charged once;
   - a seal holds only its session's flock, and waits for rows this recorder holds or has in flight.
   The writer's GIL-held work falls from 3.8 to 0.58 µs per row.
3. **`feat/tape-headroom`** (also the capacity gate):
   - a page at half the bound (`TAPE_HEADROOM_LOW`) and the `/health` check `tape_headroom`;
   - the buffer level in a header;
   - the peak and rates in every heartbeat, and a `tape_headroom` line in `p2-report`;
   - `TAPE_SESSION_INCOMPLETE <date> <cause>`, paged by the service's own seal for each session it seals with holes;
   - the capacity gate in CI;
   - `docs/tape-capacity.md`, which sets the target and its margin.

Unchanged:

- The sealed format (parts, manifest, dropped counts) is unchanged, byte for byte: archive, prune, `p2-report` and
  research read it as before.
- Crash safety is as `tape.py`'s docstring promises:
  - a part is written whole (fsync, then rename) under its session's flock;
  - held parts are marked, and the dropped counts persisted, before a stop writes;
  - a seal now also waits for rows this recorder holds or has in flight.
- The event loop still never waits on the recorder. Drops at the true bound are still counted by session and cause
  and reach the manifest.

### Benchmark (12-16's burst, scaled)

Linux VM, 3.5 CPUs, 2 GiB, one core busy, three encoders, four OPRA rows a frame.

| Profile | Rows | Old recorder: dropped | Fixed: dropped | Fixed: buffer peak |
|---|---|---|---|---|
| 12-16 ×1 | 5.9 M | 0 | | |
| 12-16 ×1.5 | 8.9 M | 2,445,765 (28%) | | |
| 12-16 ×2 | 11.8 M | 4,951,961 (42%) | 0 | 5.2 MiB |
| 12-16 ×3 | 17.7 M | 6,652,752 (45%, of 14.8 M fed) | 0 | 6.9 MiB |
| 12-16 ×4 | 21.0 M | | 0 | 8.5 MiB |
| `target` (241 k rows/s for 120 s) | 29.9 M | 17,227,732 (58%) | 0 | 13.4 MiB |

Two more runs:

- **One OPRA row a frame (12-16 ×1).** The old recorder dropped 4,392,470 of 5.9 M rows (74%), so the per-frame
  cost dominates when frames are small. 12-16 lost 0.064% on the host, so the real frames carry several rows. The
  fixed recorder at 2× dropped none, but the loop's own parse of one-row frames tops out near 100 k rows/s on this
  VM, so only 8.0 M of the 11.8 M rows were fed. If the host's frames are ever that small, the event loop is the
  next limit. Section C of the host read gives the real figure.
- **Two encoders (12-16 ×3).** The fixed recorder dropped 835,762 rows (4.7%), against none with three. With the GIL
  limit gone, the encoder processes are the limit, and that one scales with cores.

## How we will know

| Check | Catches |
|---|---|
| CI: `test_tape_capacity_gate` (the drain with the loop saturated must stay at least 0.2 of the idle drain: 0.01 before the fix, 0.47 after on a Mac, 0.80-0.95 in a 2-CPU Linux container) and `test_tape_handoffs` | Any change that brings per-frame or per-part GIL work back, or the 5 ms switch interval |
| Before each release that touches the tape or the stream path: the `target` benchmark with `--require-no-drops` (it also fails a run whose loop fed under 99% of the burst). A release checklist step: nothing enforces it yet | A capacity loss the ratio misses |
| `TAPE_HEADROOM_LOW` page and `/health` `tape_headroom` | Half the bound reached, while no row is lost yet |
| `p2-report` `tape_headroom` line | A session that used more than a quarter of the bound, or ran above 120 k rows/s: rerun the benchmark at that rate |
| `TAPE_SESSION_INCOMPLETE <date> <cause>` at the service's seal (17:00:15 New York) | A session sealed with holes, and the cause that dropped the most |
| qd-md-live drop page (unchanged) | Drops while they happen |

## Decisions for the owner (recommendations only)

1. **Host size: keep e2-standard-4, provisionally.** At twice 12-16's burst, the fixed recorder used about 0.9 cores
   in the service and 0.65 in the encoders, on an Apple-silicon VM. An e2-standard-4 core is likely slower; the host
   read (section J) gives the host's cost per row. Until then this rests on the VM alone.
2. **Container CPUs: keep 3.5, provisionally,** for the same reason.
3. **Container memory: decide after the host read (section H).** The 61,868 `memory.max` events mean the kernel
   reclaimed at the limit. With the fix, the service's RSS at 2× peaked at 115 MiB (380 MiB before). If page cache
   accounts for the events, 2 GiB is enough. If not, 3 GiB.
4. **Encoders: keep 3** (`QD_MD_TAPE_ENCODERS=3`). With 2, the fixed recorder dropped 4.7% at three times
   12-16's burst; with 3, none. The code's default is 2, so a lost setting would quietly lower capacity. Raising the
   default to 3 is a one-line market-data change, on your word.
5. **Contracts recorded: no change.** Capacity does not require recording fewer.
6. **The image HEALTHCHECK.** Its interval (about 32 s) and cost (a Python start of about one CPU-second) take
   CPU at the busiest moments. A 60 s interval halves that at no loss: qd-md-live checks `/health` every 5 minutes
   on its own.
7. **Where this record lives.** `docs/runbooks/incident-writeup.md` sends filled write-ups to quantdesk-research
   because they name times, amounts, orders and positions. This one names none of those, so it is here as the
   brief asked. Move it if you prefer.

## Still open

- **Rows received against rows written.** The dropped counts cover every cause the recorder knows of. A process killed
  with rows in memory (the container's memory limit, say) loses them uncounted, and the session can still seal as
  complete. A per-session reconciliation of rows received against rows sealed is not built.
- **The daily digest.** The brief asks for headroom in the daily digest. It is in `p2-report`'s `tape_headroom` line
  and in every heartbeat; whether the api's health digest should carry it too is not settled.
- **The console's host page** lists market-data's checks by name and does not show `tape_headroom` yet. It should be
  added after the market-data release is deployed, or it reads as not reported.
- **The 12-18 reconstruction** waits for the host read (*Pending* above).

## What helped, what got in the way

- **Helped.** The dropped counts by session and cause, the hb ledger's tape fields, the per-second receive times in
  the tape itself, and the 12-18 sampler (per-thread CPU) were all enough to rule out CPU and point at the writer.
- **Got in the way.**
  - The 12-18 diagnosis judged the input by SPY's share volume, not the OPRA message rate: an ordinary share volume
    says nothing about option quotes.
  - It read zero parts written per 10 s as a stall, when a large flush writes nothing until it has encoded
    everything.
  - Without a benchmark, every theory was tested in production, one session at a time.

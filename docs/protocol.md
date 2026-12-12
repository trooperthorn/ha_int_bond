# Bond Local API and BPUP protocol facts

Verified against a live Bond Bridge BD-1000 (fw v4.32.7) unless marked
unverified.

## BPUP keep-alive interval

The bridge expires a BPUP session 60 seconds after the last keep-alive. The
integration sends a keep-alive every 30 seconds (`BPUP_KEEP_ALIVE_INTERVAL`
in `bond_async_pro/bpup.py`) so a single lost datagram does not silently drop
push updates until the next interval. The upstream `bond-async` library sends
every 60 seconds, equal to the timeout, so one lost packet there causes a
silent gap until the following keep-alive.

## Request concurrency

Each `Bond` client holds one semaphore (`MAX_CONCURRENT_REQUESTS = 6` in
`bond_async_pro/bond.py`) that every HTTP request acquires: setup, the
fallback sweep, telemetry, service calls and entity actions. Platforms keep
`PARALLEL_UPDATES = 0` so Home Assistant does not serialize actions per
platform; the client-side limit is what protects the bridge when a scene or
group fans out to many entities at once. The value 6 is carried over from
the upstream integration's `MAX_REQUESTS`; the exact point at which a bridge
starts refusing connections is unverified.

## Action step size on tracked-state and dimmer actions

The `/v2/devices/{id}/actions/{action}` endpoint for `StartIncreasingBrightness`
/ `StartDecreasingBrightness` and similar step actions requires a step-size
argument, but it does not appear to affect the underlying device: it is
assumed to just gate an increase/decrease signal. `STEP_SIZE` in
`button.py` is set to `10` as an arbitrary non-zero value. Unverified beyond
observed behavior on the BD-1000; if a future device model is found to honor
the value, revisit.

## JSON decoding

Every document from the bridge, BPUP datagrams and HTTP response bodies
alike, is decoded by `bond_async_pro/strict_json.py` on the standard library
`json` module. It accepts UTF-8 only, with no byte order mark, and rejects
`NaN`, `Infinity`, numbers too large for a float, and lone surrogates; the
standard module would otherwise accept all of those. A BPUP datagram that
fails is logged and dropped, and an HTTP body that fails raises `ValueError`.
BPUP datagrams end in a newline, which the decoder treats as whitespace.

The vendored library used orjson until 2026-12. orjson 3.10.6 through 3.13.0
have unpatched vulnerabilities (Trail of Bits, 2026-12-10; CVE-2026-111182,
-111186, -111189, -120505, -120506), and BPUP datagrams arrive over UDP from
the LAN, so the library no longer depends on it.

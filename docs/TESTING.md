# Testing and acceptance

English | [简体中文](TESTING.zh-CN.md) · [Home](../README.md)

Run `python -m pytest -q` and `ruff check .` on the intended revision. CI on Python 3.10/3.12 covers simulated failures, rollback, subscription fencing, deduplication, window forwarding, route independence and configuration. It does not prove physical delivery.

- Verify HTTP/WS, service heartbeat, optional objects and login-free startup.
- Verify real authorized Direct and Agent notifications separately; check source ID, window samples, database and receipt.
- Test network loss/restart safely, and confirm no duplicate IDs; record gaps due to retention.
- Confirm off suppresses disallowed pending routes, both retries independently, and no printer commands are issued.
- Monitor disk growth and latency; back up config and database. Do not create a real overload for a notification test.

Record versions, redacted endpoints, IDs and actual observations. See [reliability](EVENT_RELIABILITY.md).

# History

## 2026-10-17 — The beacon learns telemetry

The Pi took a full round of updates and the beacon grew up: every cycle now sends a telemetry packet alongside the position — CPU temperature, load, free memory, disk use, uptime, and a web-server health bit, with the standard PARM, UNIT, EQNS, and BITS definitions to describe it. The station became its own little public dashboard on aprs.fi.

## 2026-11-07 — ShellBeacon gets a proper page

The ShellBeacon repo was renamed to just shellbeacon, given a real project page under my main domain, and tidied up: what it sends, the reference station, the companion status page, requirements, and a quick start. The fork is a project now, not a pile of scripts on a Pi.

## 2026-11-07 — A live station page

The KJ5GBY station page went live here on the Pi: the telemetry the beacon transmits, decoded into a table; patio weather from a 433 MHz sensor with a 24-hour sparkline; and locator charts for the subsquare, the grid square, and a range chart with true 5, 10, and 20-mile rings. A login-protected control panel followed — voice and RF switches, a say-it-now announcement, and an action log.

# Desk feed: the console's new reads (owner steps)

quantdesk-api serves four reads for the console's options desk (quantdesk-api README, "Routes"):
`GET /readiness`, `GET /calendar`, `GET /deliveries`, `GET /decisions`. Each has its own read scope, and the api
reads one new owner file. Nothing here holds a secret.

## Order

Deploy in this order, so no reader ever sees a document it would refuse:

1. quantdesk-api (core 0.2.0 contracts: it accepts snapshots with and without the new fields).
2. quantdesk-console.
3. quantdesk-execution (it starts sending marks, codes, gross, broker position count and deliveries in its
   snapshot; an api still on the 0.1.0 bundle would refuse them).

## 1. Give the console key the four read scopes

```bash
sudoedit /srv/quantdesk/api/config/scopes.json
```
Only once the api release that serves these reads runs (step 1 of "Order"): an older api does not know the words and refuses
the whole file, so every machine call answers 503. In `keys.console.read`, add `"readiness", "calendar", "deliveries", "decisions"` (quantdesk-api
`config/scopes.example.json` shows the full entry). The api re-reads the file per call; a file that does not parse
refuses every machine call with 503 until it is fixed, so check it:
```bash
sudo python3 -m json.tool /srv/quantdesk/api/config/scopes.json >/dev/null && echo ok
```
Without these scopes the console shows each of the four as "this key may not read it", never as empty.

## 2. The readiness file (optional, owner-maintained)

`/srv/quantdesk/api/config/readiness.json` (= `/data/config/readiness.json` in the api, `QD_API_READINESS`), shape
`quantdesk/readiness@1` (quantdesk-core `contracts/readiness.schema.json`; the console's committed
`src/data/readiness.json` is a valid starting copy). Absent: `GET /readiness` answers 404 `NO_READINESS` and the
console draws its committed copy, labelled as such. Present but not fitting the contract (or over 256 KB): 503
`READINESS_INVALID`, and the console says the api's copy could not be read.
```bash
sudo install -o 10010 -g 10010 -m 0600 readiness.json /srv/quantdesk/api/config/readiness.json
```
Plain text only: short printable ASCII, no `<` or `>`, no line breaks inside a field, nothing from the research
records (RESTRICTED).

## 3. Calendar relay

Nothing to set: compose passes `QD_API_CALENDAR_URL=http://market-data:8081/calendar`, and the api and market-data
already share qd-internal (each at its fixed address there). Until market-data has a validated calendar
(P2) the api answers 503 `CALENDAR_UNAVAILABLE` with market-data's own detail (`CALENDAR_NO_SOURCE`), and the console
says so. Check from the host:
```bash
curl -s 'http://<market-data address>:8081/calendar'; echo
```

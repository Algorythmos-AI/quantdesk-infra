/**
 * Mails the newest host report, for a reader who has a mailbox and no gcloud. Google Apps Script, owned by the reader
 * account: it can read the report bucket and nothing else of the project, and it cannot read any mailbox.
 * docs/runbooks/host-report.md, "A reader in the cloud". BUCKET, TO and WORD are script properties, never in here.
 * Any doubt: no mail. The last one then passes its own STALE time.
 */
const HEAD =
  /^QuantDesk host status report\nmade: (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) \([A-Z][a-z]{2} \d{1,2} [A-Z][a-z]{2} \d{4} \d\d:\d\d Sydney\)\nSTALE from: (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) \([A-Z][a-z]{2} \d{1,2} [A-Z][a-z]{2} \d{4} \d\d:\d\d Sydney\)\n/;
const NAME = /^reports\/\d{4}-\d\d-\d\dT\d{6}Z\.txt$/;
const LONGEST = 64000;
const HOURS_16 = 16 * 3600 * 1000; // no two reports are further apart: the same rule as in tools/host-status

function mailNewestReport() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) return;
  try {
    const props = PropertiesService.getScriptProperties();
    const bucket = property_(props, "BUCKET", /^[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]$/);
    const to = property_(props, "TO", /^[^\s@,;<>]+@[^\s@,;<>]+$/);
    const word = property_(props, "WORD", /^[A-Za-z0-9-]{12,40}$/);
    const base = "https://storage.googleapis.com/storage/v1/b/" + bucket + "/o";

    const list = JSON.parse(get_(base + "?prefix=reports%2F&fields=items(name),nextPageToken"));
    if (list.nextPageToken) throw new Error("too many reports in the bucket");
    const names = (list.items || []).map((x) => x.name).filter((n) => NAME.test(n)).sort();
    if (!names.length) throw new Error("no report in the bucket");
    const name = names[names.length - 1];
    if (name === props.getProperty("LAST")) return;

    const text = get_(base + "/" + encodeURIComponent(name) + "?alt=media");
    const head = HEAD.exec(text);
    if (!head || text.length > LONGEST || !/^[\n -~]*$/.test(text)) throw new Error("not a report");
    if (name !== "reports/" + head[1].replace(/:/g, "") + ".txt") throw new Error("the name and the time do not fit");
    const now = Date.now();
    const made = Date.parse(head[1]);
    const stale = Date.parse(head[2]);
    // written so that a time that does not exist (NaN) fails too
    if (!(made <= now + 120000 && made < stale && stale <= made + HOURS_16)) throw new Error("times that cannot be");
    if (now >= stale) return; // STALE: the reader sees that by the mail it has

    MailApp.sendEmail({ to: to, subject: "QuantDesk host status " + head[1] + " " + word, body: text });
    props.setProperty("LAST", name);
  } finally {
    lock.releaseLock();
  }
}

function property_(props, key, form) {
  const value = props.getProperty(key);
  if (!value || !form.test(value)) throw new Error("the script property " + key + " is missing or wrong");
  return value;
}

function get_(url) {
  const answer = UrlFetchApp.fetch(url, {
    method: "get",
    headers: { Authorization: "Bearer " + ScriptApp.getOAuthToken() },
    followRedirects: false,
    muteHttpExceptions: true,
  });
  if (answer.getResponseCode() !== 200) throw new Error("the bucket answered " + answer.getResponseCode());
  return answer.getContentText();
}

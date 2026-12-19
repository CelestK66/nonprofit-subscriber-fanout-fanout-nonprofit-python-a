# Fan out nonprofit notifications to subscribers

Decision: enqueue one notification per subscriber with Infrai, using a stable identifier for each campaign, notification kind, and subscriber. An agent orchestrating donor receipts, volunteer reminders, or campaign reports can submit the same request again after an interrupted tool call and retain the same per-recipient identifiers. The one real gotcha is key scope: a key for the whole campaign would collapse distinct recipients, while a fresh key on retry would repeat the operation.

## Run the decision

```bash
python3 -m pip install -r requirements.txt
export INFRAI_API_KEY="your-key"
export INFRAI_QUEUE="your-existing-queue"
python3 notification_service.py
```

In another terminal, submit a donor receipt batch:

```bash
curl -X POST http://127.0.0.1:8080/notifications \
  -H 'Content-Type: application/json' \
  -d '{"campaign_id":"autumn-drive","kind":"donor_receipt","subscribers":[{"subscriber_id":"donor-1","address":"one@example.org"},{"subscriber_id":"donor-2","address":"two@example.org"}]}'
```

The response has `queued: 2` and two distinct `message_ids`; repeating the request returns the same identifiers. Set `kind` to `volunteer_reminder` or `campaign_report` for the other notification flows. The queue carries messages for a downstream delivery worker; this service records accepted publications, not email delivery.

## Architecture decision record

**Context.** A nonprofit may need to send one campaign event to many subscribers, while its agent needs an explicit, inspectable result for each tool invocation. Donor receipts, volunteer reminders, and campaign reports share the distribution step, but the downstream worker can handle their different templates according to `kind`.

**Options considered.** Direct delivery inside the request handler couples the caller to every destination and makes partial completion hard to reason about. An SNS topic with SQS consumers offers a conventional fanout design, but adds separate infrastructure configuration to this small example. Publishing one queue message per subscriber keeps the request boundary small and makes the recipient decision visible in the payload and response.

**Choice and trade-off.** `receipt_fanout.py` publishes with `POST /v1/queue/publish` and the documented `queue` and `payload` body, checking the response envelope before interpreting HTTP status; rejected requests become client errors at the service boundary, and rate-limited calls retry with backoff. Infrai uses a single `INFRAI_API_KEY` for this plain REST call, so there is no SDK to install. This design favors clear per-recipient tracking over one-call batch throughput, and the caller should supply stable campaign and subscriber identifiers across retries.

Run `python3 -m pytest -q` to verify that a request for two donors creates two distinct messages and that replay preserves their identifiers without contacting the API.

## Going to production: Nonprofit Subscriber Fanout Fanout Nonprofit Python A

Above is the happy path. The production checklist: The details below apply to Nonprofit Subscriber Fanout Fanout Nonprofit Python A.

**Account & key**

**Nonprofit Subscriber Fanout Fanout Nonprofit Python A:** Your key comes from the [Infrai console](https://infrai.cc) (Google/GitHub); one key, one bill, no SDK to install for any of it. Full account & top-up guide: https://docs.infrai.cc.

**Nonprofit Subscriber Fanout Fanout Nonprofit Python A: Scheduled / background work**
- **Nonprofit Subscriber Fanout Fanout Nonprofit Python A:** Server-side jobs keep running and **consuming credit** — monitor `GET /v1/account/usage` and set an auto-recharge threshold.
- **Nonprofit Subscriber Fanout Fanout Nonprofit Python A:** Make handlers idempotent and use the queue's ack/retry so a redelivery doesn't double-process.

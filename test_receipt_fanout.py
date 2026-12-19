from receipt_fanout import NotificationRequest, fan_out


def test_fanout_is_per_subscriber_and_replay_has_stable_ids():
    request = NotificationRequest.from_dict({
        "campaign_id": "autumn-drive",
        "kind": "donor_receipt",
        "subscribers": [
            {"subscriber_id": "donor-1", "address": "one@example.org"},
            {"subscriber_id": "donor-2", "address": "two@example.org"},
        ],
    })
    sent = []
    first = fan_out(request, lambda payload, key: sent.append((payload, key)))
    second = fan_out(request, lambda payload, key: sent.append((payload, key)))

    assert first == second
    assert first["queued"] == 2
    assert first["message_ids"][0] != first["message_ids"][1]
    assert sent[:2] == sent[2:]
    assert {item[0]["address"] for item in sent[:2]} == {"one@example.org", "two@example.org"}
    assert all(payload["message_id"] == key for payload, key in sent)


def test_publish_includes_configured_queue(monkeypatch):
    import io
    import json
    import receipt_fanout

    monkeypatch.setenv("INFRAI_API_KEY", "test-key")
    monkeypatch.setenv("INFRAI_QUEUE", "notifications-test")
    requests = []

    def accept(request, timeout):
        requests.append(request)
        response = io.BytesIO(b'{"ok": true}')
        response.status = 200
        response.headers = {}
        return response

    monkeypatch.setattr(receipt_fanout, "urlopen", accept)
    receipt_fanout.publish({"message": "receipt"}, "stable-id")
    assert json.loads(requests[0].data) == {
        "queue": "notifications-test", "payload": {"message": "receipt"}
    }

"""Nonprofit notification fanout through Infrai's queue REST endpoint."""

import json
import os
import time
from dataclasses import dataclass
from typing import Callable
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import NAMESPACE_URL, uuid5


@dataclass(frozen=True)
class Subscriber:
    subscriber_id: str
    address: str


@dataclass(frozen=True)
class NotificationRequest:
    campaign_id: str
    kind: str
    subscribers: tuple[Subscriber, ...]

    @classmethod
    def from_dict(cls, raw: dict) -> "NotificationRequest":
        kind = raw["kind"]
        if kind not in {"donor_receipt", "volunteer_reminder", "campaign_report"}:
            raise ValueError("kind must be donor_receipt, volunteer_reminder, or campaign_report")
        campaign_id = raw["campaign_id"]
        subscribers = tuple(Subscriber(**item) for item in raw["subscribers"])
        if not campaign_id or not subscribers or any(not s.subscriber_id or not s.address for s in subscribers):
            raise ValueError("campaign_id and subscriber identifiers and addresses are required")
        if len({s.subscriber_id for s in subscribers}) != len(subscribers):
            raise ValueError("subscriber identifiers must be distinct")
        return cls(campaign_id, kind, subscribers)


class InfraiError(Exception):
    def __init__(self, code: str, details: dict, status: int):
        super().__init__(code)
        self.code, self.details, self.status = code, details, status


def publish(payload: dict, message_id: str) -> None:
    body = json.dumps({"queue": os.environ["INFRAI_QUEUE"], "payload": payload}).encode("utf-8")
    request = Request(
        "https://api.infrai.cc/v1/queue/publish",
        data=body,
        headers={
            "Authorization": f"Bearer {os.environ['INFRAI_API_KEY']}",
            "Content-Type": "application/json",
            "Idempotency-Key": message_id,
        },
        method="POST",
    )
    for attempt in range(4):
        try:
            with urlopen(request, timeout=30) as response:
                status = response.status
                retry_after = response.headers.get("Retry-After")
                envelope = json.load(response)
        except HTTPError as response:
            status = response.code
            retry_after = response.headers.get("Retry-After")
            envelope = json.load(response)

        # Decode business rejections before treating the HTTP code as a transport result.
        if status == 429 and attempt < 3:
            delay = float(retry_after) if retry_after and retry_after.replace(".", "", 1).isdigit() else 2**attempt
            time.sleep(delay)
            continue
        if not envelope.get("ok"):
            error = envelope.get("error") or {}
            raise InfraiError(error.get("code", "REQUEST_REJECTED"), error, status)
        if status >= 500:
            raise InfraiError("HTTP_ERROR", {}, status)
        return


def fan_out(request: NotificationRequest, send: Callable[[dict, str], None] = publish) -> dict:
    message_ids = []
    for subscriber in request.subscribers:
        message_id = str(uuid5(NAMESPACE_URL, f"{request.campaign_id}:{request.kind}:{subscriber.subscriber_id}"))
        send(
            {
                "message_id": message_id,
                "campaign_id": request.campaign_id,
                "kind": request.kind,
                "subscriber_id": subscriber.subscriber_id,
                "address": subscriber.address,
            },
            message_id,
        )
        message_ids.append(message_id)
    return {"queued": len(message_ids), "message_ids": message_ids}

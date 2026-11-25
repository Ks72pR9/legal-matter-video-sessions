from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class InfraiError(RuntimeError):
    def __init__(self, error: dict[str, Any], status: int):
        self.error = error
        self.status = status
        super().__init__(str(error))


class InfraiClient:
    def __init__(self, key: str, opener: Callable[..., Any] = urlopen):
        self.base_url = "https://api.infrai.cc/v1"
        self.key = key
        self.opener = opener

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = None if body is None else json.dumps(body).encode()
        request = Request(
            self.base_url + path,
            data=payload,
            headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"},
            method=method,
        )
        for attempt in range(3):
            try:
                with self.opener(request) as response:
                    status = response.status
                    envelope = json.loads(response.read().decode())
            except HTTPError as response:
                status = response.code
                envelope = json.loads(response.read().decode())
            except URLError as exc:
                raise RuntimeError(f"transport error: {exc.reason}") from exc
            if not envelope.get("ok"):
                if status == 429 and attempt < 2:
                    retry_after = response.headers.get("Retry-After", "") if isinstance(response, HTTPError) else ""
                    delay = float(retry_after) if retry_after.isdigit() else 2**attempt
                    time.sleep(delay)
                    continue
                raise InfraiError(envelope.get("error", {}), status)
            return envelope
        raise RuntimeError("request retry budget exhausted")

    def create_bucket(self, name: str) -> dict[str, Any]:
        try:
            return self.request("POST", "/storage/bucket/create", {"name": name})
        except InfraiError as exc:
            if exc.status == 409:
                return {"ok": True, "data": {"name": name}, "metadata": {"already_exists": True}}
            raise

    def create_room(self, name: str) -> dict[str, Any]:
        return self.request("POST", "/rtc/room/create", {"name": name, "max_participants": 8, "empty_timeout_s": 900, "region": "us-east-1"})

    def issue_room_token(self, room: str, identity: str, display_name: str) -> dict[str, Any]:
        return self.request("POST", "/rtc/token/issue", {"room": room, "identity": identity, "display_name": display_name, "ttl_s": 3600, "can_publish": True, "can_subscribe": True})

    def presign(self, bucket: str, key: str, operation: str) -> dict[str, Any]:
        return self.request("POST", f"/storage/object/presign/{bucket}/{key}", {"op": operation, "expires_seconds": 900})

    def publish(self, channel: str, event: str, data: dict[str, Any], account_id: str) -> dict[str, Any]:
        return self.request("POST", "/realtime/publish", {"channel": channel, "event": event, "data": data, "account_id": account_id})


@dataclass(frozen=True)
class MatterIntake:
    matter_id: str
    participants: tuple[str, ...]
    document_key: str
    follow_up_deadline: datetime


def deadline_decision(deadline: datetime, now: datetime) -> str:
    return "follow_up_due" if now >= deadline else "scheduled"


def start_legal_session(client: InfraiClient, matter: MatterIntake, now: datetime | None = None) -> dict[str, Any]:
    bucket = "legal-session-artifacts"
    client.create_bucket(bucket)
    room = f"matter-{matter.matter_id}"
    client.create_room(room)
    tokens = {identity: client.issue_room_token(room, identity, identity)["data"] for identity in matter.participants}
    upload = client.presign(bucket, matter.document_key, "put")["data"]
    download = client.presign(bucket, matter.document_key, "get")["data"]
    decision = deadline_decision(matter.follow_up_deadline, now or datetime.now(timezone.utc))
    client.publish(f"matter-{matter.matter_id}", "matter_intake", {"matter_id": matter.matter_id, "room": room}, matter.matter_id)
    if decision == "follow_up_due":
        client.publish(f"matter-{matter.matter_id}", "deadline_follow_up", {"matter_id": matter.matter_id}, matter.matter_id)
    return {"room": room, "tokens": tokens, "upload_url": upload, "download_url": download, "decision": decision}


def main() -> None:
    key = os.environ["INFRAI_API_KEY"]
    matter = MatterIntake("matter-204", ("counsel", "client"), "matter-204/signed.pdf", datetime(2026, 12, 1, tzinfo=timezone.utc))
    print(json.dumps(start_legal_session(InfraiClient(key), matter), indent=2, default=str))


if __name__ == "__main__":
    main()

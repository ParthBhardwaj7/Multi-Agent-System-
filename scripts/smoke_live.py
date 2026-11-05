"""Live smoke check against a running local API. Uses BOOTSTRAP_ADMIN_API_KEY."""

import json
import sys

import httpx

from app.config.settings import get_settings


def main() -> int:
    settings = get_settings()
    base = "http://127.0.0.1:8000"
    with httpx.Client(base_url=base, timeout=90) as client:
        token = client.post(
            "/v1/auth/token", json={"api_key": settings.bootstrap_admin_api_key}
        )
        token.raise_for_status()
        headers = {"Authorization": f"Bearer {token.json()['access_token']}"}
        print("auth", token.json()["role"])

        general = client.post(
            "/v1/chat",
            headers=headers,
            json={"message": "Hello. In one sentence, how does this assistant work?"},
        )
        general.raise_for_status()
        body = general.json()
        print("general", body["intent"], body["selected_agent"], body["confidence"])
        print(body["response"][:240])

        database = client.post(
            "/v1/chat",
            headers=headers,
            json={
                "message": "Look up the return policy in our documents.",
                "conversation_id": body["conversation_id"],
            },
        )
        database.raise_for_status()
        db = database.json()
        print("database", db["intent"], db["selected_agent"], db["confidence"])
        print(db["response"][:240])

        memory = client.post(
            "/v1/chat",
            headers=headers,
            json={
                "message": "Remember that my preferred shipping method is express.",
                "conversation_id": body["conversation_id"],
            },
        )
        memory.raise_for_status()
        print("remember", memory.json()["intent"], memory.json()["response"][:160])

        facts = client.get("/v1/console/memories", headers=headers)
        facts.raise_for_status()
        print("memories", len(facts.json()["items"]))

        search = client.post(
            "/v1/chat",
            headers=headers,
            json={"message": "What is the latest news about reusable rockets?"},
        )
        search.raise_for_status()
        found = search.json()
        print("search", found["intent"], found["selected_agent"], found["confidence"])
        print(found["response"][:240])

        probes = client.get("/v1/console/security/probes", headers=headers)
        probes.raise_for_status()
        print("probes", probes.json()["passed"], "/", probes.json()["total"])

        overview = client.get("/v1/console/overview", headers=headers)
        overview.raise_for_status()
        print("overview", json.dumps(overview.json()["counts"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

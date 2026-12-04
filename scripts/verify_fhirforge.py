import argparse
from pathlib import Path

from scripts.harness import instance


def main():
    parser = argparse.ArgumentParser(
        description="Submit a synthetic FHIRForge collection export over local HTTP"
    )
    parser.add_argument("bundle", type=Path)
    args = parser.parse_args()
    with instance() as (_, client, credentials, _, _):
        username = "api-dubai"
        response = client.post(
            "/api/login", json={"username": username, "password": credentials[username]}
        )
        response.raise_for_status()
        auth = {"Authorization": "Bearer " + response.json()["token"]}
        response = client.post(
            "/api/submissions", headers=auth, content=args.bundle.read_bytes()
        )
        print(response.text)
        response.raise_for_status()
        assert response.json()["status"] == "accepted"


if __name__ == "__main__":
    main()

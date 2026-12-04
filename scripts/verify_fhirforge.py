import argparse
from pathlib import Path

from scripts.harness import instance


def main():
    parser = argparse.ArgumentParser(
        description="Submit a synthetic FHIRForge collection export over local HTTP"
    )
    parser.add_argument("bundles", type=Path, nargs="+")
    parser.add_argument("--validator-output", type=Path)
    args = parser.parse_args()
    facilities = ["dubai", "abudhabi", "north"]
    if len(args.bundles) > len(facilities):
        parser.error(
            "Supply at most three exports per run to keep source identities independent."
        )
    with instance() as (_, client, credentials, _, _):
        for facility, source in zip(facilities, args.bundles):
            username = f"api-{facility}"
            response = client.post(
                "/api/login",
                json={"username": username, "password": credentials[username]},
            )
            response.raise_for_status()
            headers = {"Authorization": "Bearer " + response.json()["token"]}
            payload = source.read_bytes()
            response = client.post("/api/submissions", headers=headers, content=payload)
            print(source.name, facility, response.text, flush=True)
            response.raise_for_status()
            assert response.json()["status"] == "accepted"
            duplicate = client.post(
                "/api/submissions", headers=headers, content=payload
            )
            duplicate.raise_for_status()
            assert duplicate.json()["status"] == "duplicate"
            assert duplicate.json()["id"] == response.json()["id"]
            if args.validator_output:
                args.validator_output.mkdir(parents=True, exist_ok=True)
                (args.validator_output / source.name).write_bytes(payload)

        if args.validator_output:
            response = client.post(
                "/api/login",
                json={
                    "username": "engineer-dubai",
                    "password": credentials["engineer-dubai"],
                },
            )
            response.raise_for_status()
            headers = {"Authorization": "Bearer " + response.json()["token"]}
            generated = client.get("/api/demo-bundle", headers=headers)
            generated.raise_for_status()
            receipt = client.post(
                "/api/submissions", headers=headers, content=generated.content
            )
            receipt.raise_for_status()
            assert receipt.json()["status"] == "accepted"
            (args.validator_output / "gateway-generated.json").write_bytes(
                generated.content
            )


if __name__ == "__main__":
    main()

import os
import time

import boto3


def create_table(resource, name: str, key_name: str) -> None:
    table = resource.Table(name)
    try:
        table.load()
        return
    except Exception:
        pass
    resource.create_table(
        TableName=name,
        KeySchema=[{"AttributeName": key_name, "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": key_name, "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    ).wait_until_exists()


def main() -> None:
    resource = boto3.resource(
        "dynamodb",
        region_name=os.getenv("AWS_REGION", "us-west-2"),
        endpoint_url=os.getenv("AWS_ENDPOINT_URL", "https://aws-emulator:9297"),
    )
    last_error = None
    for _ in range(30):
        try:
            create_table(resource, os.getenv("TRANSACTIONS_TABLE", "finops-transactions"), "transaction_id")
            create_table(resource, os.getenv("IDEMPOTENCY_TABLE", "finops-idempotency"), "idempotency_key")
            print("DynamoDB project tables are ready")
            return
        except Exception as exc:  # emulator startup and credential file are eventually ready
            last_error = exc
            time.sleep(1)
    raise RuntimeError("AWS Emulator was not ready after 30 seconds") from last_error


if __name__ == "__main__":
    main()

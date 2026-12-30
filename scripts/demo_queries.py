#!/usr/bin/env python3
import json

from app.db.mongo import MongoStore
from app.db.postgres import PostgresStore

if __name__ == "__main__":
    print("=== Tomorrow schedule by technician (PostgreSQL) ===")
    print(json.dumps(PostgresStore().tomorrow_schedule(), indent=2, default=str))
    print("\n=== Cases sent to a human (MongoDB) ===")
    print(json.dumps(MongoStore().human_cases(), indent=2, default=str))
    print("\n=== One saved MongoDB document ===")
    print(json.dumps(MongoStore().sample_document(), indent=2, default=str))

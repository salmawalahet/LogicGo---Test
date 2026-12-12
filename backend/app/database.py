"""
MongoDB connection and database initialization.
"""

import os
from pymongo import MongoClient, ASCENDING, DESCENDING

MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
DATABASE_NAME = os.getenv("DATABASE_NAME", "helmetguard")


def connect_to_mongodb():
    """Connect to MongoDB and create required indexes."""

    client = MongoClient(
        MONGODB_URI,
        serverSelectionTimeoutMS=5000
    )

    client.admin.command("ping")
    db = client[DATABASE_NAME]

    db["zones"].create_index(
        [("site_code", ASCENDING)],
        unique=True,
        name="unique_site_code"
    )

    db["inspections"].create_index(
        [
            ("zone_id", ASCENDING),
            ("created_at", DESCENDING)
        ],
        name="zone_created_at_index"
    )

    print("MongoDB connected successfully!")
    print(f"Database: {DATABASE_NAME}")

    return client, db


def close_mongodb_connection(client):
    """Close MongoDB connection."""

    if client:
        client.close()
        print("MongoDB connection closed.")

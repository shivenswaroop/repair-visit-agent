#!/usr/bin/env python3
from app.runner import reset_system

if __name__ == "__main__":
    reset_system()
    print("Seeded PostgreSQL mock data and cleared MongoDB collections.")

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Debug script to check actual project IDs in submissions
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.api import load_submissions

def check_project_ids():
    submissions = load_submissions()
    print(f"Loaded {len(submissions)} submissions")

    project_ids = set()
    for record in submissions:
        pid = record.get('project_id')
        if pid:
            project_ids.add(pid)

    print(f"Unique project IDs: {sorted(project_ids)}")

    # Show first few records
    for i, record in enumerate(submissions[:3]):
        print(f"Record {i}: project_id = {record.get('project_id')}, keys = {list(record.keys())}")

if __name__ == "__main__":
    check_project_ids()
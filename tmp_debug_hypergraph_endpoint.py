#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Debug script to test hypergraph image endpoint
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.api import load_submissions, get_target_record, get_hypergraph_image
from app.shared import get_project_records

def debug_hypergraph_image(project_id):
    print(f"Debugging hypergraph image for project_id: {project_id}")

    # Load submissions
    submissions = load_submissions()
    print(f"Loaded {len(submissions)} submissions")

    # Find project records
    records = get_project_records(submissions, project_id)
    print(f"Found {len(records)} records for project_id: {project_id}")

    for i, record in enumerate(records):
        print(f"Record {i}: project_id = {record.get('project_id')}, version = {record.get('artifact_info', {}).get('version')}")

    # Get target record
    target_record = get_target_record(submissions, project_id, None)
    if target_record:
        print(f"Target record found: project_id = {target_record.get('project_id')}, version = {target_record.get('artifact_info', {}).get('version')}")
    else:
        print("No target record found")

    # Test the endpoint
    try:
        response = get_hypergraph_image(project_id)
        print(f"Endpoint response: {response}")
    except Exception as e:
        print(f"Endpoint error: {e}")

if __name__ == "__main__":
    if len(sys.argv) > 1:
        project_id = sys.argv[1]
    else:
        # Use a known project ID from previous tests
        project_id = "20241220001"

    debug_hypergraph_image(project_id)
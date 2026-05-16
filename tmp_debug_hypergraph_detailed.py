#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Debug script to test hypergraph image endpoint with detailed logging
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.api import load_submissions, get_target_record, get_hypergraph_image
from app.shared import get_project_records

def debug_hypergraph_image_detailed(project_id, version=None):
    print(f"Debugging hypergraph image for project_id: {project_id}, version: {version}")

    # Load submissions
    submissions = load_submissions()
    print(f"Loaded {len(submissions)} submissions")

    # Find project records
    records = get_project_records(submissions, project_id)
    print(f"Found {len(records)} records for project_id: {project_id}")

    for i, record in enumerate(records):
        print(f"Record {i}: project_id = {record.get('project_id')}, version = {record.get('artifact_info', {}).get('version')}")

    # Get target record with specific version
    target_record = get_target_record(submissions, project_id, version)
    if target_record:
        print(f"Target record found: project_id = {target_record.get('project_id')}, version = {target_record.get('artifact_info', {}).get('version')}")
        print(f"Record has artifact_info: {'artifact_info' in target_record}")
        print(f"Record has system_output: {'system_output' in target_record}")
        if 'artifact_info' in target_record:
            print(f"artifact_info keys: {list(target_record['artifact_info'].keys())}")
        if 'system_output' in target_record:
            print(f"system_output keys: {list(target_record['system_output'].keys())}")
    else:
        print("No target record found")
        return

    # Check if record has required fields for hypergraph rendering
    artifact_info = target_record.get('artifact_info', {})
    system_output = target_record.get('system_output', {})

    has_file_content = 'file_content' in artifact_info
    has_consistency_issues = 'consistency_issues' in system_output

    print(f"Has file_content: {has_file_content}")
    print(f"Has consistency_issues: {has_consistency_issues}")

    if not has_file_content:
        print("ERROR: Missing file_content in artifact_info")
    if not has_consistency_issues:
        print("ERROR: Missing consistency_issues in system_output")

    # Test the endpoint
    try:
        response = get_hypergraph_image(project_id, version)
        print(f"Endpoint response type: {type(response)}")
        if hasattr(response, 'status_code'):
            print(f"Response status: {response.status_code}")
        if hasattr(response, 'body'):
            print(f"Response body: {response.body}")
        else:
            print(f"Endpoint response: {response}")
    except Exception as e:
        print(f"Endpoint error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    if len(sys.argv) > 1:
        project_id = sys.argv[1]
        version = int(sys.argv[2]) if len(sys.argv) > 2 else None
    else:
        # Use a known project ID
        project_id = "bb9e28cc-2459-11f1-8fd5-005056c00008"
        version = None

    debug_hypergraph_image_detailed(project_id, version)
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Simple test to check if admin project IDs work with hypergraph endpoint
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.api import load_submissions, _build_admin_dashboard, project_history, get_target_record

def test_admin_project_ids():
    print("=== Testing Admin Project IDs ===")

    # Get project IDs from admin dashboard
    submissions = load_submissions()
    dashboard = _build_admin_dashboard(submissions)
    project_index = dashboard.get("project_index", [])

    print(f"Found {len(project_index)} projects in admin dashboard")

    for i, project in enumerate(project_index[:3]):  # Test first 3 projects
        project_id = project["project_id"]
        print(f"\n--- Testing project {i+1}: {project_id} ---")

        # Test if we can find the record
        record = get_target_record(submissions, project_id, None)
        if record:
            print(f"✓ Record found for project_id: {project_id}")
            print(f"  Record project_id: {record.get('project_id')}")
            print(f"  Version: {record.get('artifact_info', {}).get('version')}")
        else:
            print(f"✗ No record found for project_id: {project_id}")

if __name__ == "__main__":
    test_admin_project_ids()
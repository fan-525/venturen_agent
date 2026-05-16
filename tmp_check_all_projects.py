#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Check all projects for hypergraph generation capability
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.api import load_submissions, _build_admin_dashboard

def check_all_projects_hypergraph():
    print("=== Checking All Projects for Hypergraph Generation ===\n")

    submissions = load_submissions()
    dashboard = _build_admin_dashboard(submissions)
    project_index = dashboard.get("project_index", [])

    print(f"Total projects in dashboard: {len(project_index)}\n")

    working_count = 0
    failed_count = 0

    for i, project in enumerate(project_index):
        project_id = project["project_id"]
        print(f"--- Project {i+1}: {project_id} ---")

        # Find the record
        record = None
        for sub in submissions:
            if sub.get("project_id") == project_id:
                record = sub
                break

        if not record:
            print(f"❌ No record found for project_id: {project_id}")
            failed_count += 1
            continue

        # Check required fields
        artifact_info = record.get("artifact_info", {})
        system_output = record.get("system_output", {})

        has_file_content = "file_content" in artifact_info
        has_consistency_issues = "consistency_issues" in system_output

        print(f"Has file_content: {has_file_content}")
        print(f"Has consistency_issues: {has_consistency_issues}")

        if has_file_content and has_consistency_issues:
            print("✅ Should work")
            working_count += 1
        else:
            print("❌ Missing required data")
            failed_count += 1

        print()

    print(f"Summary: {working_count} working, {failed_count} failed")

if __name__ == "__main__":
    check_all_projects_hypergraph()
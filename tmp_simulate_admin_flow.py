#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Debug script to simulate admin dashboard hypergraph loading
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.api import load_submissions, _build_admin_dashboard, project_history, _get_hypergraph_image_impl

def simulate_admin_hypergraph_loading():
    print("=== Simulating Admin Dashboard Hypergraph Loading ===")

    # Step 1: Load dashboard data
    submissions = load_submissions()
    dashboard = _build_admin_dashboard(submissions)
    project_index = dashboard.get("project_index", [])

    print(f"Dashboard has {len(project_index)} projects")

    if not project_index:
        print("No projects in dashboard!")
        return

    # Step 2: Select first project (like admin dashboard does)
    first_project = project_index[0]
    project_id = first_project["project_id"]
    print(f"Selected project_id: {project_id}")

    # Step 3: Load project history (like loadProject does)
    print(f"Loading project history for: {project_id}")
    # For admin, we don't need student_id parameter
    history_response = project_history(project_id, "")  # Empty string for student_id

    if history_response.get("code") != 200:
        print(f"Failed to load project history: {history_response}")
        return

    history_rows = history_response.get("data", [])
    print(f"Project history has {len(history_rows)} versions")

    if not history_rows:
        print("No history rows!")
        return

    # Step 4: Select latest record (like latestRecord does)
    latest_row = max(history_rows, key=lambda item: item["artifact_info"]["version"])
    selected_project_id = latest_row.get("project_id")
    print(f"Latest record project_id: {selected_project_id}")

    # Step 5: Try to load hypergraph image (like loadHypergraphData does)
    print(f"Loading hypergraph image for: {selected_project_id}")
    try:
        image_response = _get_hypergraph_image_impl(selected_project_id)
        if hasattr(image_response, 'status_code'):
            print(f"Image response status: {image_response.status_code}")
            if image_response.status_code == 200:
                print("SUCCESS: Hypergraph image loaded successfully!")
            else:
                print(f"FAILED: Image response status {image_response.status_code}")
        else:
            print(f"Image response: {image_response}")
    except Exception as e:
        print(f"Exception loading image: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    simulate_admin_hypergraph_loading()
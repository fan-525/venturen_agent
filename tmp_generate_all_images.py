#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Generate hypergraph images for all projects
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.api import load_submissions, _build_admin_dashboard, _get_hypergraph_image_impl

def generate_all_hypergraph_images():
    print("=== Generating Hypergraph Images for All Projects ===\n")

    submissions = load_submissions()
    dashboard = _build_admin_dashboard(submissions)
    project_index = dashboard.get("project_index", [])

    print(f"Total projects: {len(project_index)}\n")

    success_count = 0
    failed_count = 0

    for i, project in enumerate(project_index):
        project_id = project["project_id"]
        print(f"--- Generating for Project {i+1}: {project_id} ---")

        try:
            response = _get_hypergraph_image_impl(project_id)
            if hasattr(response, 'status_code') and response.status_code == 200:
                print("✅ Image generated successfully")
                success_count += 1
            else:
                print(f"❌ Image generation failed: {response}")
                failed_count += 1
        except Exception as e:
            print(f"❌ Exception during generation: {e}")
            failed_count += 1

        print()

    print(f"Summary: {success_count} successful, {failed_count} failed")

    # Check generated files
    report_dir = "data/report"
    if os.path.exists(report_dir):
        png_files = [f for f in os.listdir(report_dir) if f.startswith("hypergraph_") and f.endswith(".png")]
        print(f"\nGenerated PNG files: {len(png_files)}")
        for png in png_files:
            print(f"  - {png}")

if __name__ == "__main__":
    generate_all_hypergraph_images()
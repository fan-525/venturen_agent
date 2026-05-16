#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Test hypergraph image generation for all projects
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.api import load_submissions, _build_admin_dashboard, _get_hypergraph_image_impl

def test_all_hypergraph_images():
    print("=== Testing Hypergraph Image Generation for All Projects ===\n")

    submissions = load_submissions()
    dashboard = _build_admin_dashboard(submissions)
    project_index = dashboard.get("project_index", [])

    print(f"Total projects: {len(project_index)}\n")

    working_count = 0
    failed_count = 0

    for i, project in enumerate(project_index):
        project_id = project["project_id"]
        print(f"--- Testing Project {i+1}: {project_id} ---")

        try:
            response = _get_hypergraph_image_impl(project_id)
            if hasattr(response, 'status_code') and response.status_code == 200:
                print("✅ Image generated successfully")
                working_count += 1
            else:
                print(f"❌ Image generation failed: {response}")
                failed_count += 1
        except Exception as e:
            print(f"❌ Exception during generation: {e}")
            failed_count += 1

        print()

    print(f"Summary: {working_count} working, {failed_count} failed")

if __name__ == "__main__":
    test_all_hypergraph_images()
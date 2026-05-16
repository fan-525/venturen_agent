#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Test hypergraph generation for a single project with detailed logging
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.api import load_submissions, get_target_record
from hypergraph.hypergraph_visual import render_hypergraph_png

def test_single_hypergraph(project_id):
    print(f"Testing hypergraph generation for: {project_id}")

    # Load record
    submissions = load_submissions()
    record = get_target_record(submissions, project_id, None)

    if not record:
        print("❌ No record found")
        return

    print("✓ Record found")

    # Check required fields
    artifact_info = record.get("artifact_info", {})
    system_output = record.get("system_output", {})

    file_content = artifact_info.get("file_content", "")
    issues = system_output.get("consistency_issues", [])

    print(f"File content length: {len(file_content)}")
    print(f"Issues count: {len(issues)}")

    if not file_content:
        print("❌ No file content")
        return

    if not issues:
        print("❌ No issues")
        return

    print("✓ Required data present")

    # Try to generate hypergraph
    target_path = f"./data/report/hypergraph_{project_id}_v{artifact_info.get('version', 1)}.png"
    print(f"Target path: {target_path}")

    try:
        result = render_hypergraph_png(
            project_id=f"{project_id}_v{artifact_info.get('version', 1)}",
            text=file_content,
            issues=issues,
            target_path=target_path
        )

        print(f"Result: {result}")

        if result.get("success"):
            print("✅ Hypergraph generated successfully")
            if os.path.exists(target_path):
                print(f"✓ File exists: {target_path}")
            else:
                print(f"❌ File not found: {target_path}")
        else:
            print(f"❌ Generation failed: {result.get('msg')}")

    except Exception as e:
        print(f"❌ Exception: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    # Test with the project that should work
    test_single_hypergraph("bb9e28cc-2459-11f1-8fd5-005056c00008")
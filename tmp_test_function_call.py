#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Debug script to test hypergraph image endpoint parameter handling
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.api import _get_hypergraph_image_impl

def test_function_call():
    project_id = "bb9e28cc-2459-11f1-8fd5-005056c00008"

    # Test calling with explicit None
    print("Test 1: _get_hypergraph_image_impl(project_id, None)")
    try:
        response1 = _get_hypergraph_image_impl(project_id, None)
        print(f"Response type: {type(response1)}")
        if hasattr(response1, 'status_code'):
            print(f"Status: {response1.status_code}")
    except Exception as e:
        print(f"Error: {e}")

    # Test calling without version parameter
    print("\nTest 2: _get_hypergraph_image_impl(project_id)")
    try:
        response2 = _get_hypergraph_image_impl(project_id)
        print(f"Response type: {type(response2)}")
        if hasattr(response2, 'status_code'):
            print(f"Status: {response2.status_code}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    test_function_call()
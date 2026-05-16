from pathlib import Path

html_file = Path(r'd:\venture_agent_0324_v1\app\web\student_workbench.html')
content = html_file.read_text(encoding='utf-8')

# Find the function start and end
start_marker = '    function renderReasoningGraph(containerId, view) {'
end_marker = '    function renderReasoningBoard(record) {'

start_idx = content.find(start_marker)
if start_idx == -1:
    print("ERROR: Could not find start marker")
    exit(1)

end_idx = content.find(end_marker, start_idx)
if end_idx == -1:
    print("ERROR: Could not find end marker")
    exit(1)

function_body = content[start_idx:end_idx]

# Check if closureRows, legendMap, explainRows exist
has_closureRows = 'const closureRows' in function_body
has_legendMap = 'const legendMap' in function_body
has_explainRows = 'const explainRows' in function_body

print(f"Before modification:")
print(f"  has closureRows: {has_closureRows}")
print(f"  has legendMap: {has_legendMap}")
print(f"  has explainRows: {has_explainRows}")

# Add missing variables if they don't exist
if not has_closureRows:
    # Find where to insert (after edges line)
    edges_line = '      const edges = Array.isArray(graph.edges) ? graph.edges : [];'
    if edges_line in function_body:
        insert_pos = function_body.find(edges_line) + len(edges_line)
        new_lines = '''      const closureRows = Array.isArray(graph.closure) ? graph.closure : [];
      const legendMap = (graph.legend && typeof graph.legend === "object") ? graph.legend : {};
      const explainRows = Array.isArray(graph.explain) ? graph.explain : [];'''
        function_body = function_body[:insert_pos] + '\n' + new_lines + function_body[insert_pos:]
        print("✓ Added closureRows, legendMap, explainRows")
    else:
        print("ERROR: Could not find insertion point")
        exit(1)

# Replace closureMap initialization
old_closure_map = '''      const closureMap = new Map(
        (Array.isArray(graph.closure) ? graph.closure : [])
          .filter(item => item && typeof item === "object")
          .map(item => [text(item.hyperedge_type || "").trim(), item])
      );'''
new_closure_map = '''      const closureMap = new Map(closureRows.filter(item => item && typeof item === "object").map(item => [text(item.hyperedge_type || "").trim(), item]));'''

if old_closure_map in function_body:
    function_body = function_body.replace(old_closure_map, new_closure_map)
    print("✓ Fixed closureMap initialization")

# Reconstruct full content
new_content = content[:start_idx] + function_body + content[end_idx:]

# Write back
html_file.write_text(new_content, encoding='utf-8')
print("✓ File updated successfully")

# Verify changes
print("\nAfter modification:")
print(f"  has closureRows: {'const closureRows' in function_body}")
print(f"  has legendMap: {'const legendMap' in function_body}")
print(f"  has explainRows: {'const explainRows' in function_body}")
print(f"  closureMap uses closureRows: {'closureRows.filter' in function_body}")
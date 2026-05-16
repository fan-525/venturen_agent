from typing import Dict, List

from kg.neo4j_config import neo4j_config


NODE_SCHEMAS: Dict[str, Dict[str, List[str]]] = {
    "Concept": {"unique_keys": ["name"], "props": ["name", "definition", "difficulty", "track"]},
    "Method": {"unique_keys": ["name"], "props": ["name", "steps", "scenario", "track"]},
    "Task": {"unique_keys": ["name"], "props": ["name", "goal", "acceptance", "track"]},
    "Artifact": {"unique_keys": ["name"], "props": ["name", "template", "modules", "track"]},
    "Metric": {"unique_keys": ["name"], "props": ["name", "formula", "threshold", "track"]},
    "Case": {"unique_keys": ["name"], "props": ["name", "track", "award_level", "detail"]},
    "Mistake": {"unique_keys": ["name"], "props": ["name", "reason", "severity", "track"]},
    "RubricItem": {"unique_keys": ["name"], "props": ["name", "weight", "criteria", "track"]},
    "Evidence": {"unique_keys": ["name"], "props": ["name", "type", "verify_standard", "track"]},
    "UserProfile": {"unique_keys": ["name"], "props": ["name", "grade", "major", "project_track"]},
    "Project": {"unique_keys": ["name"], "props": ["name", "track", "stage", "owner"]},
    "Rule": {"unique_keys": ["rule_id"], "props": ["rule_id", "name", "severity", "track"]}
}

RELATION_SCHEMAS: List[str] = [
    "PREREQ",
    "USES",
    "PRODUCES",
    "MEASURED_BY",
    "EVIDENCED_BY",
    "EVALUATED_BY",
    "COMMON_MISTAKE",
    "FIX_STRATEGY",
    "EXEMPLIFIED_BY",
    "RELATED_TO"
]


def init_schema() -> Dict[str, int]:
    if not neo4j_config.is_connected():
        return {"success": 0, "failed": 0}
    success = 0
    failed = 0

    for label, schema in NODE_SCHEMAS.items():
        for unique_key in schema["unique_keys"]:
            query = f"CREATE CONSTRAINT IF NOT EXISTS FOR (n:{label}) REQUIRE n.{unique_key} IS UNIQUE"
            result = neo4j_config.run_write(query)
            if result["success"]:
                success += 1
            else:
                failed += 1

        query = f"CREATE INDEX IF NOT EXISTS FOR (n:{label}) ON (n.track)"
        result = neo4j_config.run_write(query)
        if result["success"]:
            success += 1
        else:
            failed += 1

    return {"success": success, "failed": failed}


def schema_summary() -> Dict[str, any]:
    return {
        "node_types": list(NODE_SCHEMAS.keys()),
        "relation_types": RELATION_SCHEMAS
    }

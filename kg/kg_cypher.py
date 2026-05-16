from typing import Any, Dict, List, Optional


def create_node_query(label: str, unique_key: str) -> str:
    return f"MERGE (n:{label} {{{unique_key}: ${unique_key}}}) SET n += $props RETURN n"


def create_relation_query(source_label: str, target_label: str, relation_type: str, source_key: str = "name", target_key: str = "name") -> str:
    return (
        f"MATCH (a:{source_label} {{{source_key}: $source}}) "
        f"MATCH (b:{target_label} {{{target_key}: $target}}) "
        f"MERGE (a)-[r:{relation_type}]->(b) "
        f"SET r += $props "
        f"RETURN a, b, r"
    )


def query_node_detail(label: str, key_name: str = "name") -> str:
    return f"MATCH (n:{label} {{{key_name}: $value}}) RETURN n LIMIT 1"


def query_relations_by_node() -> str:
    return (
        "MATCH (n {name: $name})-[r]->(m) "
        "WHERE $relation_type IS NULL OR type(r) = $relation_type "
        "RETURN n, r, m LIMIT 100"
    )


def query_multi_relations() -> str:
    return (
        "MATCH (n {name: $name})-[r1]->(m) "
        "OPTIONAL MATCH (m)-[r2]->(x) "
        "RETURN n, r1, m, r2, x LIMIT 200"
    )


def query_rubric_item() -> str:
    return "MATCH (r:RubricItem {name: $name}) OPTIONAL MATCH (r)-[rel:EVIDENCED_BY]->(e:Evidence) RETURN r, rel, e"


def query_case_by_concept() -> str:
    return (
        "MATCH (c)-[r:EXEMPLIFIED_BY]->(k:Case) "
        "WHERE c.name = $name "
        "AND ($track IS NULL OR k.track = $track OR c.track = $track) "
        "RETURN c, r, k LIMIT 50"
    )


def query_evidence_for_concept() -> str:
    return (
        "MATCH (c {name: $name})-[r:EVIDENCED_BY]->(e:Evidence) "
        "RETURN c, r, e LIMIT 50"
    )


def query_tasks_for_mistake() -> str:
    return (
        "MATCH (m:Mistake {name: $name})-[r:FIX_STRATEGY]->(t) "
        "RETURN m, r, t LIMIT 50"
    )


def query_common_mistake_by_rule() -> str:
    return (
        "MATCH (rule:Rule {rule_id: $rule_id})-[r:COMMON_MISTAKE]->(m:Mistake) "
        "OPTIONAL MATCH (m)-[fx:FIX_STRATEGY]->(t) "
        "RETURN rule, m, fx, t LIMIT 20"
    )

"""The bundled Claude skill must describe the FTC graph and the MCP tools that actually exist."""
import re
from pathlib import Path

import relate

from dropnet.store import rows

ROOT = Path(__file__).resolve().parent.parent
SKILL = (ROOT / ".claude" / "skills" / "dropnet-investigator" / "SKILL.md").read_text(encoding="utf-8")


def registered_tools() -> set[str]:
    source = (ROOT / "dropnet" / "mcp_server.py").read_text(encoding="utf-8")
    return set(re.findall(r"@mcp\.tool\(\)\s+def (\w+)\(", source))


def test_skill_names_only_registered_tools_and_all_of_them():
    named = set(re.findall(r"`(\w+)\(", SKILL))
    assert named == registered_tools()
    assert {"assess_number", "carriers", "carrier_detail", "read_cypher"} <= named


def test_skill_is_about_the_ftc_graph_not_the_archived_synthetic_one():
    for stale in ("synthetic", "dropnet.rl", "Complaint)", "mule", "find_campaign"):
        assert stale not in SKILL
    for needed in ("prefix_holder", "thousands_block_assignee", "caution", "scammer"):
        assert needed in SKILL


def test_skill_recipes_run_on_a_small_graph():
    recipes = SKILL.split("```cypher")[1].split("```")[0]
    queries = [q.strip() for q in re.split(r"\n// \d+\.[^\n]*\n", "\n" + recipes) if q.strip()]
    assert len(queries) == 3
    with relate.connect(":memory:") as conn:
        rows(conn, """
            CREATE (c:Carrier {ocn: '965H', name: 'Holder'})-[:PART_OF]->(:CarrierGroup {name: 'Holder Group'})
            CREATE (b:Block {npa_nxx: '771999'})-[:HELD_BY]->(c), (o:Block {npa_nxx: '689999'})-[:HELD_BY]->(c)
            CREATE (:FtcCampaign {id: 'POOL-771999', kind: 'pool', reports: 77})-[:USES_BLOCK]->(b)
            CREATE (:FtcCampaign {id: 'POOL-689999', kind: 'pool', reports: 53})-[:USES_BLOCK]->(o)
            CREATE (n:Number {number: '7719990716', reports: 3})-[:IN_BLOCK]->(b)
            CREATE (n)-[:IN_SUBBLOCK]->(:SubBlock {id: '7719990'})-[:ASSIGNED_TO]->(:Carrier {ocn: '850D'})
                   -[:PART_OF]->(:CarrierGroup {name: 'Assignee Group'})
        """)
        params = {"number": "7719990716", "campaign": "POOL-771999"}
        neighbours, numbers, roles = (rows(conn, q, params) for q in queries)
    assert neighbours == [{"range": "771999", "ocn": "965H", "other_range": "689999", "reports": 53}]
    assert numbers == [{"number": "7719990716", "reports": 3}]
    assert roles == [{"prefix_holder": "Holder Group", "block": "7719990", "block_assignee": "Assignee Group"}]

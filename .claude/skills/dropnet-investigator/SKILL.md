---
name: dropnet-investigator
description: Investigate a US phone number or number range in Dropnet's graph of real FTC Do Not Call complaints joined to NANPA numbering records - how often it was reported, whether its six-digit range is flagged, who holds the range and the 1,000-number block, and which other flagged ranges share that holder. Use when the user asks about a phone number, an NPA-NXX range, a carrier or OCN, or a what-if range rule in this repo.
---

# Dropnet investigator

The graph is `data/ftc.rl`: real FTC Do Not Call complaints (US public data) joined to NANPA numbering records,
in one Relate file. Query it through the `dropnet` MCP server. Complaints are unverified, and caller ID can be faked.

## Tools (MCP server `dropnet`)

| tool | use it for |
|---|---|
| `assess_number(number)` | a number's reports, verdict, its range, and both NANPA roles: `holder.prefix_holder` and `holder.thousands_block_assignee` |
| `carriers(limit)` | holders ranked by flagged ranges, with flagged ranges per 100 ranges held |
| `carrier_detail(carrier, limit)` | one holder's flagged ranges, rate centers, states and complaint categories |
| `ftc_campaigns(limit, kind)` | flagged ranges (`kind: pool`) and repeat numbers, by report volume |
| `search_ranges(text, state, limit)` | ranges whose complaints match a description, optionally in one state |
| `whatif_block(blocks, numbers, since_day)` | how many reports hypothetical range or number rules would match; rolled back |
| `ftc_summary()` | totals, and per scam type the share of reports with matching caller and consumer area codes |
| `get_schema()` | labels and relationship types with counts |
| `read_cypher(statement, params)` | anything else, one read-only statement |

## Two holder roles

- **Prefix holder** (`holder.prefix_holder`): the carrier NANPA lists for the six-digit NPA-NXX range. The counts
  `ranges_held` and `flagged_ranges_held` belong to this company only.
- **1,000-block assignee** (`holder.thousands_block_assignee`): the carrier a 1,000-number block inside that range
  was assigned to. It can differ from the prefix holder.

Name them separately whenever both are present. A holder issued numbers; it is not the caller.

## Graph model

```
(:Report)-[:FROM_NUMBER]->(:Number {number})-[:IN_BLOCK]->(:Block {npa_nxx})-[:IN_AREA]->(:AreaCode)
(:Report)-[:ABOUT]->(:Subject), (:Report)-[:VICTIM_IN]->(:State), (:Report)-[:VICTIM_AREA]->(:AreaCode)
(:FtcCampaign {id, kind: pool|repeat, reports, numbers})-[:USES_BLOCK|USES_NUMBER]->(:Block|:Number)
(:Block)-[:HELD_BY]->(:Carrier {ocn, name})-[:PART_OF]->(:CarrierGroup {name, codes_held})
(:Block)-[:IN_RATE_CENTER]->(:RateCenter {name, state})
(:Number)-[:IN_SUBBLOCK]->(:SubBlock {id})-[:ASSIGNED_TO]->(:Carrier)
```

## Recipes

```cypher
// 1. From a number to its range's holder, then that holder's other flagged ranges
MATCH (:Number {number: $number})-[:IN_BLOCK]->(b:Block)-[:HELD_BY]->(c:Carrier)
MATCH (p:FtcCampaign {kind: 'pool'})-[:USES_BLOCK]->(o:Block)-[:HELD_BY]->(c)
WHERE o.npa_nxx <> b.npa_nxx
RETURN b.npa_nxx AS range, c.ocn AS ocn, o.npa_nxx AS other_range, p.reports AS reports
ORDER BY reports DESC LIMIT 10

// 2. A flagged range: its numbers and report counts
MATCH (:FtcCampaign {id: $campaign})-[:USES_BLOCK]->(b:Block)<-[:IN_BLOCK]-(n:Number)
RETURN n.number AS number, n.reports AS reports ORDER BY reports DESC LIMIT 20

// 3. Prefix holder and 1,000-block assignee of one number
MATCH (n:Number {number: $number})-[:IN_BLOCK]->(:Block)-[:HELD_BY]->(:Carrier)-[:PART_OF]->(g:CarrierGroup)
OPTIONAL MATCH (n)-[:IN_SUBBLOCK]->(s:SubBlock)-[:ASSIGNED_TO]->(:Carrier)-[:PART_OF]->(a:CarrierGroup)
RETURN g.name AS prefix_holder, s.id AS block, a.name AS block_assignee
```

`$number` is ten digits (`7719990716`); `$campaign` is `POOL-` plus the six-digit range (`POOL-771999`).

## Rules for answers

1. Always relay the `caution` field, and `holder.caution` when present. Caller ID can be faked; an area-code match
   is a possible sign of spoofing, not proof.
2. Never call a number's owner, a holder or an assignee a scammer. Describe the reports and the numbering records.
3. Follow `advice.block`. When it is `nothing`, do not recommend blocking based on these records.
4. Say what a count is: reports are unverified complaints; a what-if counts matching reports, not calls prevented,
   and legitimate-call impact is unknown.
5. Cite the evidence: the number or range, the tool or Cypher that returned it, and the counts.

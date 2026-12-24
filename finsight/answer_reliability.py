"""Answer-first facts and explicitly labelled local action plans."""
import re
import math
from html import escape

def requested_count(question):
    q = question.lower()
    m = re.search(
        r'\b(\d+|one|two|three|four|five)\s+(?:(?:most important|most impactful|strategic|key|specific|concrete)\s+)*'
        r'(?:recommendations?|changes?|actions?|priorit(?:y|ies)|steps?|areas?\s+(?:for|of)\s+improvement)\b', q)
    if not m:
        if re.search(r'\b(?:pick|choose|target|focus on)\s+(?:just\s+)?(?:one|1)(?:\s+of\s+(?:these|those))?[?!.\s]*$', q):
            return 1
        return None
    return {'one':1,'two':2,'three':3,'four':4,'five':5}.get(m[1],int(m[1]) if m[1].isdigit() else 0)


def recommendation_count(question):
    count = requested_count(question)
    if count is not None:
        return count
    if re.search(r'\b(?:areas? (?:for|of) improvement|improvement priorities)\b', question, re.I):
        return 3
    return None

def direct_answer(records, route, question=""):
    comparison = revenue_comparison_answer(records)
    if comparison:
        return comparison
    if not route or route.get('mode') != 'ranking':
        return summary_answer(records, question) if not route or route.get('mode') == 'summary' else ''
    metric=route['metric']; dim=route['dimension']
    rows=[r for r in records if r['category']==dim.title()+' Performance' and isinstance(r['values'].get(metric),(int,float)) and math.isfinite(r['values'][metric])]
    rows.sort(key=lambda r:r['values'][metric],reverse=not route.get('ascending',False))
    def name(r):return r['title'].split(':',1)[-1].strip()
    def fmt(k,v):return f'{v:.2%}' if k in ('gross_margin','revenue_share') else f'{v:,.2f}'
    def row(r):
        v=r['values']; return f"- **{name(r)}:** "+'; '.join(f"{k.replace('_',' ')} {fmt(k,v[k])}" for k in dict.fromkeys([metric,'gross_profit','gross_margin','revenue_share']) if isinstance(v.get(k),(int,float)) and math.isfinite(v[k]))+f" [{r['evidence_id']}]"
    if not rows:return 'No valid values for the requested metric.'
    if route.get('objective')=='diversification':
        shares=sorted([r for r in rows if isinstance(r['values'].get('revenue_share'),(int,float))],key=lambda r:r['values']['revenue_share'],reverse=True)
        dominant=shares[:2]; candidates=[r for r in shares[2:] if (r['values'].get('gross_profit') or 0)>0 and (r['values'].get('gross_margin') or 0)>0]
        candidates.sort(key=lambda r:r['values']['gross_margin'],reverse=True)
        lines=[]
        if dominant:lines.append('Leading groups account for '+f"{sum(r['values']['revenue_share'] for r in dominant):.2%}"+' of revenue: '+', '.join(name(r)+f" [{r['evidence_id']}]" for r in dominant)+'.')
        lines.append('Retain profitable dominant business without increasing relative dependence; test expansion of smaller profitable groups.')
        lines+= [row(r) for r in candidates] or ['No smaller profitable group identified in available evidence.']
        lines+=['Review losses before scaling: '+row(r)[2:] for r in rows if (r['values'].get('gross_profit') or 0)<0]
        return '\n\n'.join(lines)
    label=metric.replace('_',' '); direction='ascending' if route.get('ascending') else 'descending'
    distinction = ''
    if metric == 'gross_margin' and route.get('ambiguous_profitability'):
        profits = [r for r in rows if isinstance(r['values'].get('gross_profit'), (int,float)) and math.isfinite(r['values']['gross_profit'])]
        if profits:
            leader = max(profits,key=lambda r:r['values']['gross_profit'])
            distinction = f"\n\nGross profit leader: {name(leader)} ({leader['values']['gross_profit']:,.2f}) [{leader['evidence_id']}]. Gross margin and absolute gross profit measure different aspects of profitability."
    correction = ''
    if re.search(r'\b(?:prove|confirm|show)\s+that\b', question, re.I) and re.search(r'\b(?:most profitable|highest|lowest)\b', question, re.I):
        named = [r for r in rows if re.search(r'(?<!\w)' + re.escape(name(r)) + r'(?!\w)', question, re.I)]
        if len(named) == 1 and named[0]['values'][metric] != rows[0]['values'][metric]:
            r = named[0]
            correction = f'\n\nThe calculated {label} ranking does not support the premise about {name(r)}: {fmt(metric,r["values"][metric])} [{r["evidence_id"]}].'
    return f'**{dim.title()} ranking by {label} ({direction})**\n\n'+'\n'.join(row(r) for r in rows)+ ('\n\nHistorical gross profit is not a forecast of incremental returns; test demand, capacity and marginal costs before scaling.' if metric=='gross_profit' else '') + distinction + correction


def revenue_comparison_answer(records):
    total = next((r for r in records if r['title'] in ('Total Revenue Change', 'Total financial change')), None)
    if total is None:
        return ''
    values = total['values']
    previous, current = values['previous_month'], values['current_month']
    growth = values['growth']
    change = f"{values['revenue_change']:+,.2f}"
    if growth is not None:
        change += f" ({growth:+.2%})"
    sections = [
        f"**Revenue change from {previous} to {current}: {change}** [{total['evidence_id']}]",
        f"Revenue moved from **{values['previous_revenue']:,.2f}** to **{values['current_revenue']:,.2f}** "
        "in source currency units.",
    ]
    groups = {}
    for record in records:
        if record['category'] == 'Revenue Contributor' or record['category'] in (
            'Product contributors', 'Country contributors', 'Segment contributors'
        ):
            dimension, _, label = record['title'].partition(': ')
            groups.setdefault(dimension, []).append((label, record))
    for dimension, rows in groups.items():
        rows.sort(key=lambda row: abs(row[1]['values']['revenue_change']), reverse=True)
        table = [f'| {dimension} | {previous} | {current} | Change | Evidence |',
                 '| --- | ---: | ---: | ---: | --- |']
        for label, record in rows[:10]:
            label = escape(' '.join(label.splitlines())).replace('|', '&#124;').replace('[', '&#91;').replace(']', '&#93;')
            row = record['values']
            table.append(f"| {label} | {row['previous_revenue']:,.2f} | {row['current_revenue']:,.2f} | "
                         f"{row['revenue_change']:+,.2f} | [{record['evidence_id']}] |")
        sections.append('\n'.join(table))
        if len(rows) > 10:
            sections.append(f'Showing the 10 largest absolute changes across {len(rows)} {dimension.lower()} groups.')
    if len(groups) > 1:
        sections.append('Each breakdown explains the same total change independently.')
    return '\n\n'.join(sections)


def summary_answer(records, question):
    from finsight.request_policy import strategic
    if strategic(question) or not re.search(r"\b(?:what|how much|show|give|total|calculate)\b", question, re.I):
        return ""
    definitions = (
        (r"\bbudget\b", "Revenue Budget Variance", "variance", "Revenue variance vs. budget"),
        (r"\b(?:revenue|sales)\b", "Total Revenue", "revenue", "Revenue"),
        (r"\b(?:cogs|cost of (?:goods sold|sales))\b", "Total Cost of Goods Sold", "cogs", "Cost of goods sold"),
        (r"\bgross profit\b", "Gross Profit", "gross_profit", "Gross profit"),
        (r"\bgross margin\b", "Gross Margin", "gross_margin", "Gross margin"),
    )
    available = {record["title"]: record for record in records}
    lines = []
    for pattern, title, field, label in definitions:
        if not re.search(pattern, question, re.I):
            continue
        record = available.get(title)
        if record is None:
            if field == "variance":
                lines.append("This dataset has no mapped revenue budget to compare with actuals.")
            continue
        value = record["values"].get(field)
        if isinstance(value, (int, float)) and math.isfinite(value):
            shown = f"{value:.2%}" if field == "gross_margin" else f"{value:,.2f}"
            lines.append(f"**{label}: {shown}** [{record['evidence_id']}]")
    return "\n\n".join(lines)

def complete_plan(synthesis, findings, count):
    if count is None:return synthesis, None
    if not 1<=count<=5:return synthesis,'Requested count outside supported range (one to five).'
    # Use a coherent local plan rather than silently mixing duplicate AI and local actions.
    if len(synthesis.split('\n\n'))==count and synthesis:return synthesis,None
    lines=[]
    for t in findings[:count]:
        lines.append(f"- **{t['title']} (local):** {t['facts'][0]} **Proposed action:** {t['actions'][0]}")
    return '\n\n'.join(lines), 'AI count incomplete; local plan used.' if len(lines)==count else 'Insufficient distinct findings for requested count; local plan used.'

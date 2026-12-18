"""Build a private Markdown reference from the selected working decisions."""
from collections import Counter
from html import escape

from roster import snapshot


def display(value):
    if value is None:
        return 'Undecided'
    if isinstance(value, bool):
        return 'Yes' if value else 'No'
    if isinstance(value, list):
        return ', '.join(map(display, value))
    if isinstance(value, dict):
        return ', '.join(f"{k.replace('_', ' ')} {display(v)}" for k, v in value.items())
    return str(value)


def table(headers, rows):
    def line(cells):
        clean = (escape(cell, quote=False).replace('|', r'\|').replace('\n', ' ') for cell in cells)
        return '| ' + ' | '.join(clean) + ' |'
    return '\n'.join([line(headers), line(['---'] * len(headers)), *map(line, rows)])


def render(con, at=None):
    facts = snapshot(con, at)
    people = con.execute("""
        SELECT m.couple_id, c.id, c.role FROM members m JOIN characters c ON c.id=m.character_id
        ORDER BY m.couple_id, c.role
    """).fetchall()
    pairs = {}
    for couple, person, role in people:
        pairs.setdefault(couple, {})[role] = person

    def value(subject, attr):
        return facts.get((subject, attr), {}).get('value')

    def fact(subject, attr, format_value=display, missing='Undecided'):
        record = facts.get((subject, attr))
        if not record:
            return missing
        tag = record['status'][0].upper()
        content = record['value']
        text = format_value(content) if content is not None else 'Undecided'
        return f"{text} `{tag}·{record['id']}`"

    def name(person):
        return f"{person} {fact(person, 'name')}"

    def partners(couple):
        return ' and '.join(fact(p, 'name') for p in pairs[couple].values())

    def civilian(person):
        if value(person, 'service') == 'career_officer':
            return fact(person, 'service', lambda _: 'Career military')
        return fact(person, 'profession')

    def assignment(posting):
        category = posting['category'].replace('_', ' ')
        return f"{posting['unit']} ({category}, {posting['tenure']})"

    def arrangement(pair):
        husband = value(pair['husband'], 'service')
        wife = value(pair['wife'], 'service')
        if not husband or not wife:
            return 'Undecided'
        serving = {'active_reserve', 'career_officer'}
        return {(True, True): 'Both serve', (False, False): 'Neither serves',
                (True, False): 'Only the husband serves', (False, True): 'Only the wife serves'}[
                    husband in serving, wife in serving]

    parts = [
        '# Hard Negotiations · Editorial reports',
        (f'Fictional date filter **{at}**. ' if at else 'Undated working roster. ')
        + 'Undated proposals leave their timing in the story open.',
        'Decision keys show **C** committed, **P** proposed or **U** undecided. '
        'A dash means no entry. Household participation is derived from the service decisions.',
        '## 1. Character roster',
        table(['Couple', 'Character', 'Role', 'Protagonist', 'Profession'],
              ((c, name(p), role.title(), fact(p, 'protagonist'), fact(p, 'profession'))
               for c, p, role in people)),
        '## 2. Couple matrix',
        table(['Couple', 'Husband', 'Wife', 'Marriage'],
              ((c, name(pair['husband']), name(pair['wife']), fact(c, 'marital_status'))
               for c, pair in pairs.items())),
        '## 3. Civilian professions',
        table(['Couple', 'Partners', 'His profession', 'Her profession'],
              ((c, partners(c), civilian(pair['husband']), civilian(pair['wife']))
               for c, pair in pairs.items())),
        '## 4. Military assignments',
        table(['Character', 'Service', 'Assignment', 'Post', 'Rank', 'Reason reserves ended'],
              ((name(p), fact(p, 'service', lambda s: s.replace('_', ' ').capitalize()),
                fact(p, 'military_assignment', assignment, '—'), fact(p, 'military_post', missing='—'),
                fact(p, 'rank', missing='—'), fact(p, 'reserve_cessation_reason', missing='—'))
               for _, p, _ in people)),
        '## 5. Household military participation',
        table(['Couple', 'Partners', 'Husband in active reserves', 'Wife in career service', 'Participation'],
              ((c, partners(c), fact(pair['husband'], 'service', lambda s: display(s == 'active_reserve')),
                fact(pair['wife'], 'service', lambda s: display(s == 'career_officer')), arrangement(pair))
               for c, pair in pairs.items())),
        '## 6. Financial and household negotiations',
        table(['Couple', 'Partners', 'Decision under discussion'],
              ((c, partners(c), fact(c, 'financial_negotiation')) for c in pairs)),
        '## 7. Marriage and sexual relationships',
        table(['Couple', 'Partners', 'Marriage', 'Sexual relationship'],
              ((c, partners(c), fact(c, 'marital_status'), fact(c, 'sexual_relationship')) for c in pairs)),
        '## 8. Unresolved editorial decisions',
    ]
    ordered = sorted(facts.values(), key=lambda d: d['id'])
    groups = {'book', 'husbands', 'wives', 'retreat'}
    proposals = Counter(d['attribute'] for d in ordered
                        if d['status'] == 'proposed' and d['subject'] not in groups)
    if proposals:
        parts.append('### Roster and relationship proposals awaiting approval')
        parts.append(table(['Attribute', 'Proposals'], ((a.replace('_', ' '), str(n))
                                                       for a, n in sorted(proposals.items()))))
    for d in ordered:
        if d['status'] == 'proposed' and d['subject'] in groups:
            parts.append(f"Proposed {d['subject']} {d['attribute'].replace('_', ' ')} · "
                         + fact(d['subject'], d['attribute']))
    parts.extend([
        '### Open questions and historical checks',
        table(['Decision', 'Scope', 'Question'],
              ((d['id'], d['subject'], d['provenance']['source'].split('§8 — ', 1)[-1])
               for d in ordered if d['status'] == 'undecided')),
        '## 9. Authorial constraints and Correction Ledger',
        table(['Scope', 'Attribute', 'Committed decision'],
              ((d['subject'], d['attribute'].replace('_', ' '), fact(d['subject'], d['attribute']))
               for d in ordered if d['status'] == 'committed' and d['subject'] in groups)),
        '### Correction Ledger',
        table(['ID', 'Recorded status', 'Applies on selected date' if at else 'Applies to roster', 'Author statement'],
              con.execute("""
                  SELECT c.id, c.status, CASE WHEN a.id IS NULL THEN 'No' ELSE 'Yes' END, c.statement
                  FROM corrections c LEFT JOIN active_corrections a ON c.id=a.id
                  AND (a.effective_from IS NULL OR a.effective_from<=:at)
                  AND (a.effective_to IS NULL OR a.effective_to>=:at)
                  ORDER BY c.id
              """, {'at': at})),
    ])
    return '\n\n'.join(parts) + '\n'

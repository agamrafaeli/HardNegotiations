"""Render private character matrices from report data, without a second canon source."""
from html import escape


TITLES = {
    'roster': 'Sixteen-character roster',
    'couples': 'Eight-couple matrix',
    'civilian': 'Civilian professions',
    'military': 'Military assignments',
    'households': 'Household military participation',
    'negotiations': 'Financial and household negotiations',
    'relationships': 'Marriage and sexual relationships',
    'unresolved': 'Unresolved decisions and historical verification',
    'constraints': 'Authorial constraints and Correction Ledger',
}


def display(value):
    if value is None:
        return 'UNDECIDED'
    if isinstance(value, bool):
        return 'Yes' if value else 'No'
    if isinstance(value, list):
        return '; '.join(map(display, value)) or '—'
    if isinstance(value, dict):
        if {'id', 'status', 'value'} <= value.keys():
            text = display(value['value'])
            if value['id'] is not None:
                text += f' [{value["status"]}, {value["id"]}]'
            if value.get('alternatives'):
                text += '; alternatives: ' + display(value['alternatives'])
            return text
        return '; '.join(f'{key.replace("_", " ")}: {display(item)}' for key, item in value.items()) or '—'
    return str(value)


def table(rows):
    if not rows:
        return 'No entries.'
    headers = list(dict.fromkeys(key for row in rows for key in row))

    def line(cells):
        return '| ' + ' | '.join(escape(display(cell), quote=False).replace('|', r'\|').replace('\n', ' ')
                                for cell in cells) + ' |'

    return '\n'.join([line([h.replace('_', ' ').title() for h in headers]),
                      line(['---'] * len(headers)),
                      *(line([row.get(h, '—') for h in headers]) for row in rows)])


def render(reports):
    parts = ['# Hard Negotiations — Character matrices',
             'Generated from authoritative editorial JSON. Committed = confirmed author choice; '
             'proposed = provisional; undecided = open. Undated working proposals do not establish '
             'when a fact holds in the story. Rejected and superseded records remain in the history.']
    for number, report in enumerate(reports, 1):
        parts += [f'## {number}. {TITLES[report["report"]]}',
                  f'Fictional date: {report["fictional_date"] or "unplaced working roster"}. '
                  + display(report['scope']), table(report['rows'])]
    # JSON exports retain full provenance, intervals, alternatives and historical status.
    parts.append('The accompanying JSON reports retain the full decision provenance and fictional intervals. '
                 'No dates, negotiation outcomes or missing biographical details are inferred by these matrices.')
    return '\n\n'.join(parts) + '\n'

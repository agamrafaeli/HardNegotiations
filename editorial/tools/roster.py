"""Traceable working-roster views, distinct from the committed canon views.

An undated proposal is a development choice whose fictional timing is open.
Selecting it in a dated report does not establish that it held on that date.
"""
from collections import defaultdict
from datetime import date
import json


REPORTS = ('roster', 'couples', 'civilian', 'military', 'households',
           'negotiations', 'relationships', 'unresolved', 'constraints')
SERVICES = {'active_reserve', 'inactive_reserve', 'career_officer', 'civilian'}
CATEGORIES = {'field_intelligence', 'mahbam', 'senior_office',
              'unit_8200', 'american_liaison'}
GROUPS = {'book', 'retreat', 'husbands', 'wives'}


def _decode(row):
    result = dict(row)
    for field in ('value', 'provenance', 'rule'):
        if field in result:
            result[field] = json.loads(result[field])
    return result


def _eligible(record, at):
    if at is None:
        return record['effective_from'] is None and record['effective_to'] is None
    return ((record['effective_from'] or '0001-01-01') <= at <=
            (record['effective_to'] or '9999-12-31'))


def _records(con):
    records = [_decode(r) for r in con.execute('SELECT * FROM decisions ORDER BY id')]
    dependencies = defaultdict(list)
    for row in con.execute('SELECT * FROM dependencies ORDER BY decision_id, depends_on'):
        dependencies[row['decision_id']].append(row['depends_on'])
    for record in records:
        record['depends_on'] = dependencies[record['id']]
        record['temporal_scope'] = (
            'unplaced working proposal' if record['status'] == 'proposed' and
            record['effective_from'] is None and record['effective_to'] is None
            else 'open fictional scope' if record['effective_from'] is None and
            record['effective_to'] is None else 'bounded fictional interval')
    return records


def _ancestors(record, index):
    seen = {record['id']}
    parent = record['supersedes']
    while parent is not None and parent in index:
        if parent in seen:
            raise ValueError(f"{record['id']}: supersession cycle")
        seen.add(parent)
        yield parent
        parent = index[parent]['supersedes']


def snapshot(con, at=None):
    """Select canon first, then surviving proposals/unknowns, with traceability.

    Noncommitted successors may retire a proposal but never withdraw committed
    canon. Proposed alternatives to canon remain visible in ``alternatives``.
    Incomparable conflicting proposals are an error rather than a guessed choice.
    """
    if isinstance(at, date):
        at = at.isoformat()
    if at is not None and date.fromisoformat(at).isoformat() != at:
        raise ValueError('Expected an ISO fictional date')
    records = _records(con)
    index = {r['id']: r for r in records}
    canon_periods = {}
    if at is not None:
        canon_periods = {row['id']: dict(row) for row in con.execute('''
            SELECT id, effective_from, effective_to FROM active_decisions
            WHERE (effective_from IS NULL OR effective_from<=?)
            AND (effective_to IS NULL OR effective_to>=?)
        ''', (at, at))}
    eligible = [r for r in records if _eligible(r, at)]
    blocked_canon, blocked_working = set(), set()
    for record in eligible:
        for ancestor in _ancestors(record, index):
            if record['status'] == 'committed':
                blocked_canon.add(ancestor)
            # Explicit rejections/supersessions retire only noncanon choices.
            blocked_working.add(ancestor)
    buckets = defaultdict(list)
    for record in eligible:
        status = record['status']
        if status == 'committed' and record['id'] not in blocked_canon:
            buckets[(record['subject'], record['attribute'])].append(record)
        elif status in {'proposed', 'undecided'} and record['id'] not in blocked_working:
            buckets[(record['subject'], record['attribute'])].append(record)
    facts = {}
    for key, choices in buckets.items():
        canon = [r for r in choices if r['status'] == 'committed']
        preferred = canon or [r for r in choices if r['status'] == 'proposed'] or choices
        values = {json.dumps(r['value'], sort_keys=True, ensure_ascii=False) for r in preferred}
        if len(values) > 1:
            ids = ', '.join(r['id'] for r in preferred)
            raise ValueError(f'Ambiguous working roster {key[0]}.{key[1]}: {ids}')
        selected = dict(preferred[0])
        if selected['status'] == 'committed' and at is not None:
            period = canon_periods[selected['id']]
            selected['applicable_from'] = period['effective_from']
            selected['applicable_to'] = period['effective_to']
        selected['alternatives'] = [dict(r) for r in choices if r['id'] != selected['id']]
        facts[key] = selected
    return facts


def validate(con):
    """Validate the undated development matrix without inventing story dates."""
    errors = []
    records = _records(con)
    count_attrs = {'central_character_count', 'male_protagonist_count',
                   'female_protagonist_count', 'couple_count', 'field_intelligence_count',
                   'mahbam_count', 'senior_office_count', 'active_reserve_count',
                   'inactive_reserve_count', 'civilian_profession_count',
                   'career_officer_count', 'unit_8200_officer_count',
                   'american_liaison_officer_count'}
    for record in records:
        if record['status'] not in {'committed', 'proposed'}:
            continue
        value, attr, tag = record['value'], record['attribute'], record['id']
        if attr in count_attrs and (type(value) is not int or value < 0):
            errors.append(f'{tag}: {attr} must be a nonnegative integer')
        if attr == 'service' and (not isinstance(value, str) or value not in SERVICES):
            errors.append(f'{tag}: invalid service status')
        if attr == 'protagonist' and type(value) is not bool:
            errors.append(f'{tag}: protagonist must be boolean')
        if attr == 'military_assignment':
            valid = (isinstance(value, dict) and set(value) == {'unit', 'category', 'tenure'} and
                     isinstance(value['unit'], str) and bool(value['unit'].strip()) and
                     isinstance(value['category'], str) and value['category'] in CATEGORIES and
                     isinstance(value['tenure'], str) and
                     value['tenure'] in {'historical', 'current'})
            if not valid:
                errors.append(f'{tag}: invalid military assignment (unit, category, tenure)')
        if attr in {'name', 'profession', 'military_background', 'military_post', 'rank',
                    'reserve_cessation_reason', 'marital_status', 'financial_negotiation',
                    'sexual_relationship'} and (not isinstance(value, str) or not value.strip()):
            errors.append(f'{tag}: {attr} must be nonempty text')
    if errors:
        return errors
    try:
        facts = snapshot(con)
    except ValueError as error:
        return [str(error)]
    value = lambda subject, attr: facts.get((subject, attr), {}).get('value')
    people = [dict(r) for r in con.execute('SELECT * FROM characters ORDER BY id')]
    men = [r['id'] for r in people if r['role'] == 'husband']
    women = [r['id'] for r in people if r['role'] == 'wife']
    protagonists = [p['id'] for p in people if value(p['id'], 'protagonist') is True]
    couples = [r[0] for r in con.execute('SELECT id FROM couples ORDER BY id')]
    def constraint(subject, attr, actual):
        record = facts.get((subject, attr))
        if record and record['status'] == 'committed' and actual != record['value']:
            errors.append(f"Working roster {subject}.{attr}: expected {record['value']}, "
                          f"found {actual} ({record['id']})")
    constraint('book', 'central_character_count', len(protagonists))
    constraint('book', 'male_protagonist_count', len(set(protagonists) & set(men)))
    constraint('book', 'female_protagonist_count', len(set(protagonists) & set(women)))
    constraint('book', 'couple_count', len(couples))
    for person in protagonists:
        memberships = con.execute('SELECT COUNT(*) FROM members WHERE character_id=?',
                                  (person,)).fetchone()[0]
        if memberships != 1:
            errors.append(f'{person}: protagonist must belong to exactly one couple')
    background = facts.get(('husbands', 'military_background'))
    if background and background['status'] == 'committed':
        for person in men:
            if value(person, 'military_background') != background['value']:
                errors.append(f"{person}: military background contradicts {background['id']}")
    assignment = lambda person: value(person, 'military_assignment') or {}
    for attr, category in [('field_intelligence_count', 'field_intelligence'),
                           ('mahbam_count', 'mahbam'), ('senior_office_count', 'senior_office')]:
        constraint('husbands', attr, sum(assignment(p).get('category') == category for p in men))
    for attr, service in [('active_reserve_count', 'active_reserve'),
                          ('inactive_reserve_count', 'inactive_reserve')]:
        constraint('husbands', attr, sum(value(p, 'service') == service for p in men))
    constraint('husbands', 'civilian_profession_count', sum(bool(value(p, 'profession')) and
               value(p, 'service') != 'career_officer' for p in men))
    constraint('wives', 'civilian_profession_count', sum(bool(value(p, 'profession')) and
               value(p, 'service') == 'civilian' for p in women))
    constraint('wives', 'career_officer_count', sum(value(p, 'service') == 'career_officer' for p in women))
    for attr, category in [('unit_8200_officer_count', 'unit_8200'),
                           ('american_liaison_officer_count', 'american_liaison')]:
        constraint('wives', attr, sum(value(p, 'service') == 'career_officer' and
                   assignment(p).get('category') == category for p in women))
    for person in men + women:
        service, posting = value(person, 'service'), assignment(person)
        if posting.get('category') == 'unit_8200' and posting.get('unit') != 'Unit 8200':
            errors.append(f'{person}: Unit 8200 category requires the supplied Unit 8200 assignment')
        if service in {'active_reserve', 'career_officer'} and posting.get('tenure') != 'current':
            errors.append(f'{person}: serving character requires a current military assignment')
        if service == 'inactive_reserve' and posting.get('tenure') != 'historical':
            errors.append(f'{person}: inactive reserves require a historical military assignment')
    correction = con.execute("SELECT * FROM corrections WHERE id='HN-001'").fetchone()
    if correction is None or correction['status'] != 'committed':
        errors.append('Correction Ledger must preserve committed HN-001')
    elif not con.execute("SELECT 1 FROM active_corrections WHERE id='HN-001'").fetchone():
        # An author-approved successor may explicitly replace a correction.
        successor = con.execute("SELECT 1 FROM corrections WHERE supersedes='HN-001' AND status='committed'").fetchone()
        if not successor:
            errors.append('HN-001 must remain binding unless explicitly superseded by the author')
    return errors


def report(con, name, at=None):
    """Return one reproducible report with complete decision/source metadata."""
    if name not in REPORTS:
        raise ValueError(f'Unknown working-roster report: {name}')
    if isinstance(at, date):
        at = at.isoformat()
    facts = snapshot(con, at)
    people = [dict(r) for r in con.execute('''
        SELECT c.id, c.role, m.couple_id FROM characters c
        JOIN members m ON m.character_id=c.id ORDER BY m.couple_id,c.role
    ''')]
    pairs = defaultdict(dict)
    for person in people:
        pairs[person['couple_id']][person['role']] = person['id']
    def fact(subject, attr):
        return facts.get((subject, attr), {'subject': subject, 'attribute': attr,
                                        'value': None, 'status': 'undecided', 'id': None})
    def attributes(subject, names):
        return {attr: fact(subject, attr) for attr in names}
    def individual(person, attrs):
        return {**person, **attributes(person['id'], ['name'] + attrs)}
    def couple(couple_id, pair, attrs):
        return {'couple_id': couple_id, 'members': [
            {'id': person, 'name': fact(person, 'name')} for person in pair.values()],
            **attributes(couple_id, attrs)}
    if name == 'roster':
        rows = [individual(p, ['protagonist', 'profession', 'service']) for p in people]
    elif name == 'couples':
        rows = [couple(c, pair, ['marital_status']) for c, pair in pairs.items()]
    elif name == 'civilian':
        rows = [individual(p, ['profession', 'service', 'career_sector']) for p in people]
        for row in rows:
            service = row['service']['value']
            row['civilian_profession'] = row['profession'] if service != 'career_officer' else None
            row['civilian_profession_note'] = ('Career military; no civilian profession supplied'
                                             if service == 'career_officer' else None)
    elif name == 'military':
        rows = [individual(p, ['service', 'military_background', 'military_assignment',
                               'military_post', 'rank', 'reserve_cessation_reason']) for p in people]
    elif name == 'households':
        rows = []
        serving = {'active_reserve', 'career_officer'}
        for c, pair in pairs.items():
            row = couple(c, pair, [])
            husband, wife = fact(pair['husband'], 'service'), fact(pair['wife'], 'service')
            row.update(husband_service=husband, wife_service=wife)
            if husband['value'] is None or wife['value'] is None:
                arrangement = 'Undecided'
            else:
                arrangement = {(True, True): 'Both serve', (False, False): 'Neither serves',
                               (True, False): 'Only the husband serves',
                               (False, True): 'Only the wife serves'}[
                                   husband['value'] in serving, wife['value'] in serving]
            row['participation'] = arrangement
            row['derived_from'] = [husband['id'], wife['id']]
            row['status'] = 'committed' if husband['status'] == wife['status'] == 'committed' else 'proposed'
            rows.append(row)
    elif name in {'negotiations', 'relationships'}:
        attrs = ['financial_negotiation'] if name == 'negotiations' else ['marital_status', 'sexual_relationship']
        rows = [couple(c, pair, attrs) for c, pair in pairs.items()]
    elif name == 'unresolved':
        rows = []
        selected_ids = {r['id'] for r in facts.values()}
        for record in _records(con):
            if record['status'] != 'committed':
                row = dict(record)
                row['selected_in_working_snapshot'] = record['id'] in selected_ids
                row['applicable_to_filter'] = _eligible(record, at)
                rows.append(row)
    else:
        rows = [{'record_type': 'decision', **r} for r in facts.values()
                if r['status'] == 'committed' and r['subject'] in GROUPS]
        active_corrections = {r['id'] for r in con.execute('SELECT * FROM active_corrections')
                              if _eligible(dict(r), at)}
        for record in con.execute('SELECT * FROM corrections ORDER BY id'):
            row = _decode(record)
            row['subjects'] = [r[0] for r in con.execute(
                'SELECT subject FROM correction_subjects WHERE correction_id=? ORDER BY subject',
                (row['id'],))]
            rows.append({'record_type': 'correction', **row,
                         'binding_in_snapshot': row['id'] in active_corrections})
    return {'report': name, 'fictional_date': at,
            'scope': ('Undated working roster; proposal timing remains unresolved.' if at is None else
                      'Dated canon with eligible working proposals; undated proposals do not establish facts on this date.'),
            'rows': rows}

#!/usr/bin/env python3
"""Dependency-free editorial validation, generated SQLite, and query CLI."""
import argparse
from datetime import date
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

# Allow both CLI execution and importlib-based test loading.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import schema_check
import constraints
import roster

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'editorial/data'
STATUSES = {'undecided', 'proposed', 'committed', 'rejected', 'superseded'}

def load(folder=DATA):
    return {p.stem: json.loads(p.read_text()) for p in sorted(folder.glob('*.json'))}

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))

def validate(data):
    schema = json.loads((ROOT / 'editorial/schemas/editorial.schema.json').read_text())
    errors = schema_check.validate_schema_keywords(schema) or schema_check.check(data, schema)
    if errors: return errors
    def check(ok, message):
        if not ok: errors.append(message)
    def records(key):
        rows = data.get(key, [])
        check(isinstance(rows, list), f'{key}: expected array')
        if not isinstance(rows, list): return []
        check(all(isinstance(r, dict) for r in rows), f'{key}: expected objects')
        rows = [r for r in rows if isinstance(r, dict)]
        ids = [r.get('id') for r in rows]
        check(all(isinstance(i, str) and i for i in ids), f'{key}: missing ID')
        check(len(ids) == len(set(map(str,ids))), f'{key}: duplicate IDs')
        return rows
    chars, couples, decisions, corrections = [records(k) for k in ('characters','couples','decisions','corrections')]
    expected = {f'{s}{i:02}' for s in 'MF' for i in range(1,9)}
    check({r.get('id') for r in chars} == expected, 'Expected characters M01–M08 and F01–F08')
    for r in chars:
        check(set(r)=={'id','role'}, f'{r.get("id")}: identity records contain only ID and role; use decisions for details')
        check(r.get('role') == ('husband' if str(r.get('id')).startswith('M') else 'wife'), 'Invalid character role')
    check({r.get('id') for r in couples} == {f'C{i:02}' for i in range(1,9)}, 'Expected couples C01–C08')
    for r in couples:
        i = str(r.get('id',''))[1:]
        check(r.get('members') == [f'M{i}',f'F{i}'] and set(r)=={'id','members'}, f'{r.get("id")}: invalid couple membership')
    subjects = expected | {r.get('id') for r in couples} | {'book','retreat','husbands','wives'}
    for kind, rows in [('decisions',decisions),('corrections',corrections)]:
        index = {r.get('id'):r for r in rows}
        for r in rows:
            tag = str(r.get('id'))
            common = {'id','status','provenance','effective_from','effective_to','supersedes'}
            fields = common | ({'subject','attribute','value','depends_on'} if kind=='decisions' else {'statement','subjects','forbids'})
            check(set(r)==fields, f'{tag}: fields must match schema')
            check(r.get('status') in STATUSES, f'{tag}: invalid status')
            prov = r.get('provenance')
            check(isinstance(prov,dict) and prov.get('kind') in {'author','ai','research'} and bool(prov.get('source')), f'{tag}: provenance required')
            check(not (r.get('status')=='committed' and isinstance(prov,dict) and prov.get('kind')!='author'), f'{tag}: Committed decisions require explicit author provenance')
            for key in ('effective_from','effective_to'):
                val = r.get(key)
                if val is not None:
                    try:
                        check(isinstance(val,str) and date.fromisoformat(val).isoformat()==val, f'{tag}: invalid {key}')
                    except (ValueError,TypeError): check(False,f'{tag}: invalid {key}')
            a,b = r.get('effective_from'),r.get('effective_to')
            if isinstance(a,str) and isinstance(b,str): check(a<=b,f'{tag}: reversed period')
            old = r.get('supersedes')
            check(old is None or (old in index and old!=r.get('id')), f'{tag}: missing or self supersession')
            seen = {r.get('id')}
            while old in index:
                if old in seen:
                    check(False,f'{tag}: supersession cycle'); break
                seen.add(old); old=index[old].get('supersedes')
            if kind=='decisions':
                check(r.get('subject') in subjects, f'{tag}: unknown subject')
                check(isinstance(r.get('attribute'),str) and bool(r.get('attribute')), f'{tag}: attribute required')
                check(r.get('value') is not None or r.get('status')=='undecided', f'{tag}: null value requires undecided status')
                deps=r.get('depends_on',[])
                check(isinstance(deps,list) and all(isinstance(d,str) and d in index and d!=r.get('id') for d in deps), f'{tag}: invalid dependencies')
                if r.get('supersedes') in index:
                    prev=index[r['supersedes']]
                    check((prev.get('subject'),prev.get('attribute'))==(r.get('subject'),r.get('attribute')), f'{tag}: supersession must share subject and attribute')
            else:
                check(isinstance(r.get('statement'),str) and bool(r.get('statement')),f'{tag}: statement required')
                check(isinstance(r.get('subjects'),list) and bool(r.get('subjects')) and all(s in subjects for s in r.get('subjects',[])),f'{tag}: invalid correction subjects')
                rule=r.get('forbids')
                check(isinstance(rule,dict) and set(rule)=={'attribute','value'} and isinstance(rule.get('attribute'),str),f'{tag}: invalid correction rule')
    req=data.get('requirements')
    check(isinstance(req,dict) and set(req)=={'character','couple'} and all(isinstance(v,list) and all(isinstance(x,str) for x in v) for v in req.values()),'Invalid requirements schema')
    if errors: return errors
    con = database(data)
    for row in con.execute((ROOT/'editorial/queries/contradictions.sql').read_text()):
        errors.append('Contradictory canon: '+str(tuple(row)))
    errors.extend(constraints.validate(con))
    errors.extend(roster.validate(con))
    for correction in con.execute('SELECT * FROM active_corrections'):
        rule=json.loads(correction['rule'])
        subjects={r[0] for r in con.execute('SELECT subject FROM correction_subjects WHERE correction_id=?',(correction['id'],))}
        for d in con.execute('SELECT * FROM active_decisions'):
            if (d['subject'] in subjects and d['attribute']==rule['attribute'] and
                constraints.matches(json.loads(d['value']),rule['value']) and constraints.overlaps(d,correction)):
                errors.append(f'{d["id"]} violates {correction["id"]}')
    # Dependency cycles make impact analysis misleading even when SQL terminates.
    graph={d['id']:d['depends_on'] for d in decisions}
    def visit(node, stack):
        if node in stack: return True
        return any(visit(dep,stack|{node}) for dep in graph[node])
    if any(visit(n,set()) for n in graph): errors.append('Dependency cycle')
    con.close()
    return errors

def database(data, path=':memory:'):
    con=sqlite3.connect(path)
    con.row_factory=sqlite3.Row
    con.executescript((ROOT/'editorial/schema.sql').read_text())
    con.executemany('INSERT INTO characters VALUES(:id,:role)',data['characters'])
    for c in data['couples']:
        con.execute('INSERT INTO couples VALUES(?)',(c['id'],))
        con.executemany('INSERT INTO members VALUES(?,?)',[(c['id'],m) for m in c['members']])
    for d in data['decisions']:
        con.execute('INSERT INTO decisions VALUES(?,?,?,?,?,?,?,?,?)',(d['id'],d['subject'],d['attribute'],canonical(d['value']),d['status'],canonical(d['provenance']),d['effective_from'],d['effective_to'],None))
    for d in data['decisions']:
        con.execute('UPDATE decisions SET supersedes=? WHERE id=?',(d['supersedes'],d['id']))
        con.executemany('INSERT INTO dependencies VALUES(?,?)',[(d['id'],dep) for dep in d['depends_on']])
    for c in data['corrections']:
        con.execute('INSERT INTO corrections VALUES(?,?,?,?,?,?,?,?)',(c['id'],c['statement'],c['status'],canonical(c['provenance']),c['effective_from'],c['effective_to'],None,canonical(c['forbids'])))
        con.executemany('INSERT INTO correction_subjects VALUES(?,?)',[(c['id'],s) for s in c['subjects']])
    for c in data['corrections']: con.execute('UPDATE corrections SET supersedes=? WHERE id=?',(c['supersedes'],c['id']))
    for kind,attrs in data['requirements'].items(): con.executemany('INSERT INTO requirements VALUES(?,?)',[(kind,a) for a in attrs])
    con.commit()
    return con

def historical_errors(data, ref):
    errors=[]
    valid=subprocess.run(['git','rev-parse','--verify',f'{ref}^{{commit}}'],cwd=ROOT,text=True,capture_output=True)
    if valid.returncode: return [f'Unknown baseline: {ref}']
    for key in ('characters','couples','decisions','corrections'):
        result=subprocess.run(['git','show',f'{ref}:editorial/data/{key}.json'],cwd=ROOT,text=True,capture_output=True)
        if result.returncode:
            # This file may be newly added on a repository's first editorial change.
            exists=subprocess.run(['git','cat-file','-e',f'{ref}:editorial/data/{key}.json'],cwd=ROOT,capture_output=True)
            if exists.returncode: continue
            errors.append(f'Cannot read baseline {ref}: {key}'); continue
        current={r['id']:r for r in data[key]}
        for old in json.loads(result.stdout):
            if current.get(old['id'])!=old: errors.append(f'Historical record modified/deleted: {old["id"]}; append a successor instead')
    return errors

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['validate','build','query','reports'])
    parser.add_argument('query',nargs='?',choices=['professions','finances','missing','contradictions','impact',*roster.REPORTS])
    parser.add_argument('--at',type=date.fromisoformat,
                        help='Fictional snapshot date; working reports are undated by default, legacy SQL queries default to 2030-01-01')
    parser.add_argument('--decision',default='D003')
    parser.add_argument('--baseline',help='Git ref against which historical records must remain unchanged')
    args=parser.parse_args()
    try:
        data=load(); errors=validate(data)
        baseline=args.baseline
        if baseline is None and subprocess.run(['git','rev-parse','--verify','HEAD'],cwd=ROOT,capture_output=True).returncode==0: baseline='HEAD'
        if baseline: errors+=historical_errors(data,baseline)
        if errors:
            print('\n'.join(errors),file=sys.stderr); return 1
        if args.command=='validate': print('Editorial validation passed'); return 0
        if args.command=='build':
            dest=ROOT/'editorial/generated/editorial.sqlite'; dest.parent.mkdir(exist_ok=True)
            temp=dest.with_suffix('.tmp'); temp.unlink(missing_ok=True)
            con=database(data,temp); con.close(); temp.replace(dest); print(dest); return 0
        if args.command=='reports':
            import roster_markdown
            dest=ROOT/'editorial/generated'; dest.mkdir(exist_ok=True)
            con=database(data)
            try:
                reports=[roster.report(con,name,args.at.isoformat() if args.at else None) for name in roster.REPORTS]
            finally:
                con.close()
            for report in reports:
                (dest/f'{report["report"]}.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
            document=dest/'character-matrices.md'
            document.write_text(roster_markdown.render(reports))
            print(f'{document} (and {len(reports)} JSON reports)'); return 0
        if not args.query: parser.error('query requires a report name')
        con=database(data)
        try:
            if args.query in roster.REPORTS:
                result=roster.report(con,args.query,args.at.isoformat() if args.at else None)
            else:
                rows=con.execute((ROOT/f'editorial/queries/{args.query}.sql').read_text(),{'at':(args.at or date(2030,1,1)).isoformat(),'decision':args.decision})
                result=[dict(r) for r in rows]
        finally:
            con.close()
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0
    except (ValueError,TypeError,KeyError,sqlite3.Error) as e:
        print(f'Invalid editorial data: {e}',file=sys.stderr); return 1
if __name__=='__main__': sys.exit(main())

"""Admin-only command line tools. Run on the server computer, not in the browser."""
import argparse,csv,sys,secrets,getpass,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import app

def roster(path):
    """Provision student login accounts from the school's authorized CSV."""
    app.init_db(); count=0; updated=0
    with open(path,newline='',encoding='utf-8-sig') as f:
        reader=csv.DictReader(f)
        required={'school_id','full_name','branch','initial_password'}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            raise SystemExit('CSV needs these columns: school_id,full_name,branch,initial_password')
        c=app.connect()
        try:
            for row in reader:
                sid=(row.get('school_id') or '').strip().upper(); name=(row.get('full_name') or '').strip(); branch=(row.get('branch') or '').strip(); pw=(row.get('initial_password') or '').strip()
                if not all([sid,name,branch,pw]): raise SystemExit(f'Blank required field on CSV line {reader.line_num}')
                if branch not in app.BRANCHES: raise SystemExit(f'Unknown branch on line {reader.line_num}: {branch}')
                if len(pw)<10: raise SystemExit(f'Initial password must be at least 10 characters (line {reader.line_num})')
                existing=c.execute('SELECT id,role FROM users WHERE school_id=?',(sid,)).fetchone()
                if existing:
                    if existing['role']!='student': raise SystemExit(f'School ID {sid} already belongs to a staff account; refusing to overwrite it.')
                    # Keep an existing student's chosen password when a roster is re-imported.
                    c.execute('UPDATE users SET name=?,branch=? WHERE school_id=?',(name,branch,sid)); updated+=1
                else:
                    c.execute('INSERT INTO users(school_id,name,password_hash,role,branch) VALUES(?,?,?,?,?)',(sid,name,app.password_hash(pw),'student',branch)); count+=1
            c.commit()
        finally:c.close()
    print(f'Roster import complete: {count} new student accounts created, {updated} existing student records updated.')
    print('Give each student their School ID and initial password privately. They can change it after signing in.')

def staff(args):
    app.init_db(); sid=args.school_id.strip().upper(); name=args.name.strip(); branch=args.branch
    if args.role not in ('admin','operator','representative'): raise SystemExit('Staff role must be admin, operator, or representative.')
    if args.role=='representative' and not args.team: raise SystemExit('Representatives require --team.')
    pw=getpass.getpass('Set temporary password (minimum 12 characters): ')
    if len(pw)<12: raise SystemExit('Password too short.')
    c=app.connect()
    try:
        c.execute('INSERT INTO users(school_id,name,password_hash,role,branch,team) VALUES(?,?,?,?,?,?)',(sid,name,app.password_hash(pw),args.role,branch,args.team or '')); c.commit()
    except Exception as e: raise SystemExit(f'Could not create account: {e}')
    finally:c.close()
    print(f'Created {args.role} account {sid} for {branch}. Give credentials securely.')

p=argparse.ArgumentParser(description='STI CHAMP server administration')
sub=p.add_subparsers(dest='cmd',required=True)
a=sub.add_parser('import-roster',help='Create student accounts from the official school roster and initial passwords'); a.add_argument('csv_file'); a.set_defaults(fn=lambda x:roster(x.csv_file))
b=sub.add_parser('create-staff',help='Create an admin, operator, or representative account'); b.add_argument('--school-id',required=True); b.add_argument('--name',required=True); b.add_argument('--role',required=True,choices=['admin','operator','representative']); b.add_argument('--branch',required=True,choices=app.BRANCHES); b.add_argument('--team',default=''); b.set_defaults(fn=staff)
args=p.parse_args(); args.fn(args)

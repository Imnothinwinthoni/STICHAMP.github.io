from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote
import sqlite3, json, secrets, time, base64, threading, mimetypes, hashlib, hmac, os

ROOT=Path(__file__).resolve().parent
DB=Path(os.getenv('STI_DB', str(ROOT/'sti_champ.db')))
HOST=os.getenv('STI_HOST', '0.0.0.0' if os.getenv('RENDER') or os.getenv('PORT') else '127.0.0.1')
PORT=int(os.getenv('PORT','8000'))
SESSIONS={}; STREAMS={}; LOCK=threading.RLock()
BRANCHES=['STI College Davao','STI College Tagum','STI College Cagayan de Oro','STI College General Santos']

def connect():
    c=sqlite3.connect(DB,timeout=20); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c

def password_hash(password, salt=None):
    salt=salt or secrets.token_bytes(16)
    digest=hashlib.pbkdf2_hmac('sha256',password.encode(),salt,310000)
    return salt.hex()+':'+digest.hex()

def verify_password(password, stored):
    try:
        salt_hex,digest_hex=stored.split(':',1)
        candidate=hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt_hex),310000).hex()
        return hmac.compare_digest(candidate,digest_hex)
    except Exception: return False

def init_db():
    c=connect(); c.executescript('''
    CREATE TABLE IF NOT EXISTS roster(school_id TEXT PRIMARY KEY, full_name TEXT NOT NULL, branch TEXT NOT NULL, enrollment_code_hash TEXT NOT NULL, used INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, school_id TEXT UNIQUE NOT NULL, name TEXT NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('student','representative','admin','operator')), branch TEXT NOT NULL, team TEXT DEFAULT '', nickname TEXT DEFAULT '', avatar_url TEXT DEFAULT '', banner_url TEXT DEFAULT '', applied_category TEXT DEFAULT '', applied_game TEXT DEFAULT '', created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires INTEGER NOT NULL, FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE);
    CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, title TEXT NOT NULL, category TEXT NOT NULL, branch TEXT NOT NULL, event_date TEXT NOT NULL, venue TEXT DEFAULT '', details TEXT DEFAULT '', created_by INTEGER, status TEXT DEFAULT 'Scheduled', created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS clubs(id INTEGER PRIMARY KEY, name TEXT NOT NULL, branch TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS club_members(user_id INTEGER UNIQUE, club_id INTEGER, FOREIGN KEY(user_id) REFERENCES users(id), FOREIGN KEY(club_id) REFERENCES clubs(id));
    CREATE TABLE IF NOT EXISTS competition_entries(user_id INTEGER UNIQUE, category TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(user_id) REFERENCES users(id));
    CREATE TABLE IF NOT EXISTS scrimmages(id INTEGER PRIMARY KEY, requester INTEGER, opponent TEXT, category TEXT, mode TEXT, venue TEXT, event_date TEXT, branch TEXT, opponent_branch TEXT, rep_status TEXT DEFAULT 'Pending', requester_admin TEXT DEFAULT 'Pending', opponent_admin TEXT DEFAULT 'Pending', status TEXT DEFAULT 'Pending', created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS registrations(user_id INTEGER, event_id INTEGER, created TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(user_id,event_id));
    CREATE TABLE IF NOT EXISTS leaderboard(id INTEGER PRIMARY KEY, branch TEXT NOT NULL, team_name TEXT NOT NULL, points INTEGER NOT NULL DEFAULT 0, wins INTEGER NOT NULL DEFAULT 0, losses INTEGER NOT NULL DEFAULT 0, verified INTEGER NOT NULL DEFAULT 0, updated TEXT DEFAULT CURRENT_TIMESTAMP);
    ''')
    # Upgrade the previous prototype schema, which stored plaintext demo passwords.
    cols={r['name'] for r in c.execute('PRAGMA table_info(users)').fetchall()}
    if 'password_hash' not in cols:
        c.execute('DELETE FROM sessions')
        c.execute('DROP TABLE users')
        c.execute("CREATE TABLE users(id INTEGER PRIMARY KEY, school_id TEXT UNIQUE NOT NULL, name TEXT NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('student','representative','admin','operator')), branch TEXT NOT NULL, team TEXT DEFAULT '', nickname TEXT DEFAULT '', avatar_url TEXT DEFAULT '', banner_url TEXT DEFAULT '', applied_category TEXT DEFAULT '', applied_game TEXT DEFAULT '', created TEXT DEFAULT CURRENT_TIMESTAMP)")
    else:
        for col_name, col_def in (('nickname', "TEXT DEFAULT ''"), ('avatar_url', "TEXT DEFAULT ''"), ('banner_url', "TEXT DEFAULT ''"), ('applied_category', "TEXT DEFAULT ''"), ('applied_game', "TEXT DEFAULT ''")):
            if col_name not in cols:
                c.execute(f'ALTER TABLE users ADD COLUMN {col_name} {col_def}')
    branch_aliases={'STI Davao':'STI College Davao','STI Tagum':'STI College Tagum','STI General Santos':'STI College General Santos','STI Cagayan de Oro':'STI College Cagayan de Oro'}
    for old_name,new_name in branch_aliases.items():
        c.execute('UPDATE users SET branch=? WHERE branch=?',(new_name,old_name))
        c.execute('UPDATE events SET branch=? WHERE branch=?',(new_name,old_name))
        c.execute('UPDATE scrimmages SET branch=? WHERE branch=?',(new_name,old_name))
        c.execute('UPDATE scrimmages SET opponent_branch=? WHERE opponent_branch=?',(new_name,old_name))
        c.execute('UPDATE leaderboard SET branch=? WHERE branch=?',(new_name,old_name))
    c.execute("UPDATE events SET venue='STI College Davao Campus' WHERE branch='STI College Davao' AND venue LIKE '%Main Gym%'")
    default_branch_events = [
        ('STI Davao Intramurals 2027', 'Intramurals', 'STI College Davao', '2027-01-22T08:00', 'STI College Davao Campus', 'A school-wide sports celebration featuring friendly competitions, team activities, and campus spirit.'),
        ('STI Tagum Cyber & Sports Cup 2027', 'Sports & eSports', 'STI College Tagum', '2027-02-05T09:00', 'STI College Tagum - Covered Court', 'Branch-wide basketball, volleyball, and eSports qualifiers for Tagum student teams.'),
        ('STI CDO ThinkQuest & Arena 2027', 'Knowledge & Board Games', 'STI College Cagayan de Oro', '2027-02-14T10:00', 'STI College Cagayan de Oro - Auditorium', 'Quiz bee, chess, and digital strategy challenges hosted by the Cagayan de Oro campus.'),
        ('STI GenSan Champions Invitational 2027', 'Intramurals', 'STI College General Santos', '2027-02-20T08:30', 'STI College General Santos - Campus Grounds', 'Annual branch tournament bringing together athletes, clubs, and student representatives.')
    ]
    for title, category, branch, event_date, venue, details in default_branch_events:
        existing_count = c.execute('SELECT COUNT(*) FROM events WHERE branch=?', (branch,)).fetchone()[0]
        if existing_count == 0:
            c.execute('INSERT INTO events(title,category,branch,event_date,venue,details,status) VALUES(?,?,?,?,?,?,?)', (title, category, branch, event_date, venue, details, 'Scheduled'))
    c.commit(); c.close()

def send(h,code,payload,content='application/json; charset=utf-8',headers=None):
    raw=payload if isinstance(payload,bytes) else (json.dumps(payload).encode() if content.startswith('application/json') else str(payload).encode())
    h.send_response(code); h.send_header('Content-Type',content); h.send_header('Content-Length',str(len(raw))); h.send_header('Cache-Control','no-store'); h.send_header('X-Content-Type-Options','nosniff'); h.send_header('Referrer-Policy','same-origin')
    if headers:
        for k,v in headers.items(): h.send_header(k,v)
    h.end_headers()
    try: h.wfile.write(raw)
    except (BrokenPipeError,ConnectionResetError): pass

CATEGORY_GAMES = {
    'Sports': ('Basketball', 'Volleyball', 'Badminton', 'Table Tennis', 'Track & Field'),
    'eSports': ('Mobile Legends (MLBB)', 'Call of Duty: Mobile (CODM)', 'Valorant', 'League of Legends', 'Tekken'),
    'Knowledge Games': ('ThinkQuest', 'Quiz Bee', 'Codefest', 'Debate', 'General Trivia'),
    'Board Games': ('Chess', 'Checkers', 'Scrabble', 'Word Factory', 'Game of the Generals'),
}
ALLOWED_CATEGORIES = ('', *CATEGORY_GAMES.keys())
ALLOWED_BANNER_PRESETS = ('preset:cyber-blue', 'preset:royal-gold', 'preset:horizon-grid')

def is_safe_media_value(val, allow_presets=False, max_len=1_600_000):
    if not val:
        return True
    if not isinstance(val, str) or len(val) > max_len:
        return False
    if allow_presets and val in ALLOWED_BANNER_PRESETS:
        return True
    return val.startswith(('data:image/png;base64,', 'data:image/jpeg;base64,', 'data:image/jpg;base64,', 'data:image/webp;base64,', 'data:image/gif;base64,'))

def public_user(u):
    keys = ('id', 'school_id', 'name', 'role', 'branch', 'team', 'nickname', 'avatar_url', 'banner_url', 'applied_category', 'applied_game')
    row = dict(u)
    return {k: row.get(k, '') for k in keys}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def body(self):
        n=int(self.headers.get('Content-Length','0'))
        if n>4_500_000: raise ValueError('Request too large')
        return json.loads(self.rfile.read(n) or b'{}')
    def current_user(self):
        token=''
        for part in self.headers.get('Cookie','').split(';'):
            if part.strip().startswith('sti_session='): token=part.strip().split('=',1)[1]
        if not token:return None
        c=connect(); row=c.execute('SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires>?',(token,int(time.time()))).fetchone(); c.close(); return row
    def require(self,*roles):
        u=self.current_user()
        if not u: send(self,401,{'error':'Please sign in first.'}); return None
        if roles and u['role'] not in roles: send(self,403,{'error':'Your account cannot perform this action.'}); return None
        return u
    def do_GET(self):
        path=urlparse(self.path).path
        if path=='/healthz': return send(self,200,{'ok':True})
        if path=='/': return send(self,200,(ROOT/'index.html').read_bytes(),'text/html; charset=utf-8')
        if path.startswith('/static/'):
            f=(ROOT/path.lstrip('/')).resolve()
            if ROOT not in f.parents or not f.is_file(): return send(self,404,b'Not found','text/plain')
            return send(self,200,f.read_bytes(),mimetypes.guess_type(f)[0] or 'application/octet-stream')
        if path=='/api/me':
            u=self.current_user(); return send(self,200,{'user':public_user(u) if u else None})
        if path=='/api/dashboard':
            u=self.require()
            if not u:return
            c=connect(); b=u['branch']; events=c.execute("SELECT * FROM events WHERE branch=? AND event_date>=datetime('now') ORDER BY event_date LIMIT 10",(b,)).fetchall()
            all_events=c.execute("SELECT * FROM events WHERE event_date>=datetime('now') ORDER BY CASE WHEN branch=? THEN 0 ELSE 1 END, event_date LIMIT 40",(b,)).fetchall()
            scrims=c.execute('SELECT s.*,u.name requester_name FROM scrimmages s LEFT JOIN users u ON u.id=s.requester WHERE s.branch=? OR s.opponent_branch=? ORDER BY s.id DESC LIMIT 20',(b,b)).fetchall()
            leaderboard=c.execute('SELECT team_name,points,wins,losses FROM leaderboard WHERE branch=? AND verified=1 ORDER BY points DESC,wins DESC,team_name LIMIT 10',(b,)).fetchall()
            c.close()
            with LOCK: stream=bool(STREAMS.get(b))
            return send(self,200,{'events':[dict(x) for x in events],'all_events':[dict(x) for x in all_events],'branches':BRANCHES,'scrimmages':[dict(x) for x in scrims],'registrations':0,'stream':stream,'leaderboard':[dict(x) for x in leaderboard],'branch':b})
        if path=='/api/events':
            u=self.require()
            if not u:return
            q=parse_qs(urlparse(self.path).query)
            branch_filter=(q.get('branch',[''])[0] or '').strip()
            c=connect()
            if branch_filter and branch_filter in BRANCHES:
                rows=c.execute("SELECT * FROM events WHERE branch=? AND event_date>=datetime('now') ORDER BY event_date LIMIT 40",(branch_filter,)).fetchall()
            else:
                rows=c.execute("SELECT * FROM events WHERE event_date>=datetime('now') ORDER BY CASE WHEN branch=? THEN 0 ELSE 1 END, event_date LIMIT 60",(u['branch'],)).fetchall()
            c.close()
            return send(self,200,{'events':[dict(x) for x in rows],'branches':BRANCHES,'user_branch':u['branch']})
        if path=='/api/branches':
            u=self.require()
            if not u:return
            c=connect(); rows=c.execute("SELECT branch,COUNT(*) AS student_count FROM users WHERE role IN ('student','representative') GROUP BY branch ORDER BY branch").fetchall(); c.close()
            counts={r['branch']:r['student_count'] for r in rows}
            return send(self,200,{'branches':[{'name':b,'student_count':counts.get(b,0)} for b in BRANCHES]})
        if path.startswith('/api/branches/') and path.endswith('/students'):
            u=self.require()
            if not u:return
            branch=unquote(path[len('/api/branches/'):-len('/students')].strip('/'))
            if branch not in BRANCHES:return send(self,404,{'error':'Branch not found.'})
            c=connect(); rows=c.execute("SELECT name,team FROM users WHERE branch=? AND role IN ('student','representative') ORDER BY name",(branch,)).fetchall(); c.close()
            return send(self,200,{'branch':branch,'students':[dict(r) for r in rows]})
        if path=='/api/clubs':
            u=self.require()
            if not u:return
            c=connect(); rows=c.execute('SELECT * FROM clubs WHERE branch=?',(u['branch'],)).fetchall(); c.close(); return send(self,200,{'clubs':[dict(x) for x in rows]})
        if path=='/api/stream/frame':
            u=self.require()
            if not u:return
            branch=parse_qs(urlparse(self.path).query).get('branch',[u['branch']])[0]
            if u['branch']!=branch and u['role'] not in ('admin',): return send(self,403,{'error':'Not allowed'})
            with LOCK: frame=STREAMS.get(branch)
            if not frame:return send(self,404,b'No active stream','text/plain')
            return send(self,200,frame,'image/jpeg')
        return send(self,404,{'error':'Not found'})
    def do_POST(self):
        path=urlparse(self.path).path
        try: data=self.body()
        except Exception:return send(self,400,{'error':'Invalid or oversized request.'})
        if path=='/api/login':
            sid=str(data.get('school_id','')).strip().upper(); c=connect(); u=c.execute('SELECT * FROM users WHERE school_id=?',(sid,)).fetchone()
            if not u or not verify_password(str(data.get('password','')),u['password_hash']): c.close(); return send(self,401,{'error':'Incorrect School ID or password.'})
            token=secrets.token_urlsafe(40); c.execute('INSERT INTO sessions(token,user_id,expires) VALUES(?,?,?)',(token,u['id'],int(time.time())+60*60*12)); c.commit(); c.close()
            is_https = os.getenv('COOKIE_SECURE','0')=='1' or self.headers.get('X-Forwarded-Proto','').lower()=='https'
            return send(self,200,{'user':public_user(u)},headers={'Set-Cookie':f"sti_session={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age=43200" + ('; Secure' if is_https else '')})
        if path=='/api/logout':
            token=''
            for p in self.headers.get('Cookie','').split(';'):
                if p.strip().startswith('sti_session='):token=p.strip().split('=',1)[1]
            c=connect(); c.execute('DELETE FROM sessions WHERE token=?',(token,)); c.commit(); c.close()
            is_https = os.getenv('COOKIE_SECURE','0')=='1' or self.headers.get('X-Forwarded-Proto','').lower()=='https'
            return send(self,200,{'ok':True},headers={'Set-Cookie':'sti_session=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0' + ('; Secure' if is_https else '')})
        if path=='/api/account/profile':
            u=self.require()
            if not u:return
            nickname=str(data.get('nickname','')).strip()
            applied_category=str(data.get('applied_category','')).strip()
            applied_game=str(data.get('applied_game','')).strip()
            avatar_url=data.get('avatar_url','')
            banner_url=data.get('banner_url','')
            if len(nickname)>40:
                return send(self,400,{'error':'Nickname must be 40 characters or fewer.'})
            if applied_category not in ALLOWED_CATEGORIES:
                return send(self,400,{'error':'Please choose Sports, eSports, Knowledge Games, or Board Games.'})
            if applied_category:
                if applied_game and applied_game not in CATEGORY_GAMES[applied_category]:
                    return send(self,400,{'error':'Please choose a valid game or event for that category.'})
            else:
                applied_game=''
            if not is_safe_media_value(avatar_url,allow_presets=False,max_len=1_500_000):
                return send(self,400,{'error':'Invalid or oversized profile image.'})
            if not is_safe_media_value(banner_url,allow_presets=True,max_len=2_500_000):
                return send(self,400,{'error':'Invalid or oversized banner image.'})
            c=connect()
            c.execute('UPDATE users SET nickname=?, avatar_url=?, banner_url=?, applied_category=?, applied_game=? WHERE id=?',(nickname,avatar_url,banner_url,applied_category,applied_game,u['id']))
            if applied_category:
                entry_label=f'{applied_category} - {applied_game}' if applied_game else applied_category
                c.execute('INSERT INTO competition_entries(user_id,category) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET category=excluded.category',(u['id'],entry_label))
            else:
                c.execute('DELETE FROM competition_entries WHERE user_id=?',(u['id'],))
            c.commit()
            updated=c.execute('SELECT * FROM users WHERE id=?',(u['id'],)).fetchone()
            c.close()
            return send(self,200,{'ok':True,'user':public_user(updated),'message':'Account profile updated.'})
        if path=='/api/password/change':
            u=self.require()
            if not u:return
            current=str(data.get('current_password','')); new=str(data.get('new_password','')); confirm=str(data.get('confirm_password',''))
            if not verify_password(current,u['password_hash']):return send(self,403,{'error':'Current password is incorrect.'})
            if len(new)<10:return send(self,400,{'error':'New password must be at least 10 characters.'})
            if new!=confirm:return send(self,400,{'error':'New passwords do not match.'})
            c=connect(); c.execute('UPDATE users SET password_hash=? WHERE id=?',(password_hash(new),u['id'])); c.commit(); c.close()
            return send(self,200,{'ok':True,'message':'Password updated successfully.'})
        if path=='/api/events':
            u=self.require('admin')
            if not u:return
            c=connect(); c.execute('INSERT INTO events(title,category,branch,event_date,venue,details,created_by) VALUES(?,?,?,?,?,?,?)',(data['title'],data['category'],u['branch'],data['event_date'],data.get('venue',''),data.get('details',''),u['id'])); c.commit(); c.close(); return send(self,201,{'ok':True})
        if path=='/api/scrimmages':
            u=self.require('representative')
            if not u:return
            c=connect(); c.execute('INSERT INTO scrimmages(requester,opponent,category,mode,venue,event_date,branch,opponent_branch) VALUES(?,?,?,?,?,?,?,?)',(u['id'],data['opponent'],data['category'],data['mode'],data.get('venue',''),data['event_date'],u['branch'],data['opponent_branch'])); c.commit(); c.close(); return send(self,201,{'ok':True})
        if path=='/api/stream/start':
            u=self.require('operator')
            if not u:return
            with LOCK: STREAMS[u['branch']]=None
            return send(self,200,{'ok':True})
        if path=='/api/stream/frame':
            u=self.require('operator')
            if not u:return
            try: raw=base64.b64decode(data['frame'].split(',',1)[1],validate=True)
            except Exception:return send(self,400,{'error':'Invalid video frame.'})
            with LOCK: STREAMS[u['branch']]=raw
            return send(self,200,{'ok':True})
        if path=='/api/stream/stop':
            u=self.require('operator')
            if not u:return
            with LOCK: STREAMS.pop(u['branch'],None)
            return send(self,200,{'ok':True})
        if path=='/api/club/join':
            u=self.require('student')
            if not u:return
            c=connect(); club=c.execute('SELECT id FROM clubs WHERE id=? AND branch=?',(data.get('club_id'),u['branch'])).fetchone()
            if not club:c.close(); return send(self,404,{'error':'Club not found in your branch.'})
            try:c.execute('INSERT INTO club_members(user_id,club_id) VALUES(?,?)',(u['id'],club['id'])); c.commit()
            except sqlite3.IntegrityError:c.close(); return send(self,409,{'error':'Only one club registration is allowed.'})
            c.close(); return send(self,201,{'ok':True})
        if path=='/api/competition/join':
            u=self.require('student')
            if not u:return
            c=connect()
            try:c.execute('INSERT INTO competition_entries(user_id,category) VALUES(?,?)',(u['id'],data['category'])); c.commit()
            except sqlite3.IntegrityError:c.close(); return send(self,409,{'error':'Only one competition category registration is allowed.'})
            c.close(); return send(self,201,{'ok':True})
        if path.startswith('/api/scrimmages/') and path.endswith('/decision'):
            u=self.require('admin','representative')
            if not u:return
            try: sid=int(path.split('/')[3])
            except: return send(self,400,{'error':'Invalid scrimmage ID'})
            action=data.get('action'); c=connect(); s=c.execute('SELECT * FROM scrimmages WHERE id=?',(sid,)).fetchone()
            if not s:c.close(); return send(self,404,{'error':'Scrimmage not found'})
            if u['role']=='representative':
                if s['requester']==u['id'] or s['opponent']!=u['team'] or s['opponent_branch']!=u['branch']:c.close(); return send(self,403,{'error':'Only the named opponent representative can respond.'})
                c.execute('UPDATE scrimmages SET rep_status=? WHERE id=?',('Accepted' if action=='accept' else 'Rejected',sid))
            else:
                if u['branch']==s['branch']: field='requester_admin'
                elif u['branch']==s['opponent_branch']: field='opponent_admin'
                else:c.close(); return send(self,403,{'error':'This request is not for your branch.'})
                c.execute(f'UPDATE scrimmages SET {field}=? WHERE id=?',('Approved' if action=='approve' else 'Rejected',sid))
                s=c.execute('SELECT * FROM scrimmages WHERE id=?',(sid,)).fetchone(); statuses=[s['rep_status'],s['requester_admin'],s['opponent_admin']]
                status='Confirmed' if statuses==['Accepted','Approved','Approved'] else ('Rejected' if 'Rejected' in statuses else 'Pending')
                c.execute('UPDATE scrimmages SET status=? WHERE id=?',(status,sid))
            c.commit(); c.close(); return send(self,200,{'ok':True})
        return send(self,404,{'error':'Not found'})

def main():
    init_db(); server=ThreadingHTTPServer((HOST,PORT),Handler)
    print(f'STI CHAMP Python server running on {HOST}:{PORT}')
    print('Local test: http://127.0.0.1:'+str(PORT))
    print('For public access, deploy behind HTTPS reverse proxy (see DEPLOY_PUBLIC.txt).')
    try: server.serve_forever()
    except KeyboardInterrupt: print('\nStopping STI CHAMP server.')
    finally: server.server_close()
if __name__=='__main__': main()

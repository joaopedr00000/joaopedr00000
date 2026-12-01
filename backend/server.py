import os, re, time, sqlite3, hashlib, secrets, hmac, json
from pathlib import Path
from contextlib import contextmanager
from flask import Flask, request, jsonify, Response, abort
from cryptography.fernet import Fernet

app=Flask(__name__)
app.config['MAX_CONTENT_LENGTH']=600_000
ADMIN=os.environ['DIAG_ADMIN_TOKEN']
if len(ADMIN)<40: raise RuntimeError('Use a random admin token of at least 40 characters')
cipher=Fernet(os.environ['DIAG_ENCRYPTION_KEY'].encode())
DB=Path(os.environ['DIAG_DB_PATH'])
if not DB.is_absolute(): raise RuntimeError('DIAG_DB_PATH must be absolute and on persistent storage')
DB.parent.mkdir(parents=True,exist_ok=True)
ORIGIN=os.environ.get('PUBLIC_SITE_ORIGIN','https://joaopedr00000.github.io')
APPS={'plus-vita','VitaFlux','ThePurpleChat','TwitchonVita','YouTubeOnVita-NoAds','VitaSpot-nosponsor','Ps-vita-ps2-emu','VitaRed','green-vita-xconsole','libvitahevc','orbital-pulse-android'}
RETENTION=30*86400
MAX_TOTAL=100_000_000
def digest(s): return hashlib.sha256(s.encode()).hexdigest()
@contextmanager
def db(write=False):
    c=sqlite3.connect(DB,timeout=10)
    c.row_factory=sqlite3.Row
    try:
        if write: c.execute('BEGIN IMMEDIATE')
        yield c
        c.commit()
    except:
        c.rollback()
        raise
    finally: c.close()
with db() as c:
    c.executescript("""CREATE TABLE IF NOT EXISTS tokens(id TEXT PRIMARY KEY, hash TEXT UNIQUE, app TEXT, created INTEGER, revoked INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS logs(id TEXT PRIMARY KEY, token_id TEXT, app TEXT, version TEXT, received INTEGER, payload BLOB, fingerprint TEXT, UNIQUE(token_id,fingerprint));
    CREATE INDEX IF NOT EXISTS log_time ON logs(received);
    CREATE INDEX IF NOT EXISTS log_token ON logs(token_id,received);""")
def prune(c): c.execute('DELETE FROM logs WHERE received < ?', (int(time.time())-RETENTION,))
def bearer(): return request.headers.get('Authorization','').removeprefix('Bearer ') if request.headers.get('Authorization','').startswith('Bearer ') else ''
def admin():
    if not hmac.compare_digest(bearer().encode(),ADMIN.encode()): abort(401)
def token(c,allow_revoked=False):
    t=bearer()
    if len(t)>128 or not t: abort(401)
    row=c.execute('SELECT * FROM tokens WHERE hash=?',(digest(t),)).fetchone()
    if not row or (row['revoked'] and not allow_revoked): abort(401)
    return row
def redact(s):
    # Defense in depth only; clients MUST create allowlisted technical logs before uploading.
    s=re.sub(r'(?i)\b(?:authorization|cookie|set-cookie|password|passwd|access[_-]?token|refresh[_-]?token|api[_-]?key|session[_-]?id|secret)\s*[:=].*','[REDACTED]',s)
    s=re.sub(r'(?i)\bBearer\s+[^\s,;]+','Bearer [REDACTED]',s)
    s=re.sub(r'\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b','[REDACTED JWT]',s)
    s=re.sub(r'\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b','[REDACTED EMAIL]',s)
    s=re.sub(r'\b(?:\d{1,3}\.){3}\d{1,3}\b','[REDACTED IP/VERSION]',s)
    return s
@app.after_request
def headers(r):
    r.headers['Cache-Control']='no-store'
    r.headers['X-Content-Type-Options']='nosniff'
    r.headers['Referrer-Policy']='no-referrer'
    r.headers['X-Frame-Options']='DENY'
    if request.path=='/health' and request.headers.get('Origin')==ORIGIN:
        r.headers['Access-Control-Allow-Origin']=ORIGIN
        r.headers['Vary']='Origin'
    return r
@app.errorhandler(400)
@app.errorhandler(401)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(413)
@app.errorhandler(429)
@app.errorhandler(503)
def err(e): return jsonify(error=e.name),e.code
@app.get('/health')
def health(): return jsonify(ok=True)
@app.post('/v1/logs')
def ingest():
    data=request.get_json(silent=True)
    if not isinstance(data,dict) or data.get('consent') is not True: abort(400)
    raw=data.get('log'); version=data.get('version','')
    if not isinstance(raw,str) or not raw.strip() or len(raw.encode())>262144: abort(400)
    if not isinstance(version,str) or not re.fullmatch(r'[A-Za-z0-9.+_-]{1,64}',version): abort(400)
    clean=redact(raw); fp=digest(version+'\n'+clean); now=int(time.time())
    with db(True) as c:
        t=token(c); prune(c)
        if data.get('app')!=t['app']: abort(403)
        old=c.execute('SELECT id FROM logs WHERE token_id=? AND fingerprint=?',(t['id'],fp)).fetchone()
        if old: return jsonify(id=old['id'],duplicate=True)
        n=c.execute('SELECT count(*) FROM logs WHERE token_id=? AND received>?',(t['id'],now-86400)).fetchone()[0]
        if n>=24: abort(429)
        payload=cipher.encrypt(clean.encode())
        total=c.execute('SELECT coalesce(sum(length(payload)),0) FROM logs').fetchone()[0]
        if total+len(payload)>MAX_TOTAL: abort(503)
        ident=secrets.token_hex(16)
        c.execute('INSERT INTO logs VALUES(?,?,?,?,?,?,?)',(ident,t['id'],t['app'],version,now,payload,fp))
    return jsonify(id=ident,duplicate=False),201
@app.delete('/v1/me')
def erase():
    with db(True) as c:
        t=token(c,True); c.execute('DELETE FROM logs WHERE token_id=?',(t['id'],)); c.execute('UPDATE tokens SET revoked=1 WHERE id=?',(t['id'],))
    return jsonify(ok=True)
@app.post('/v1/admin/tokens')
def enroll():
    admin(); d=request.get_json(silent=True)
    if not isinstance(d,dict) or not isinstance(d.get('app'),str) or d['app'] not in APPS: abort(400)
    secret=secrets.token_urlsafe(32); ident=secrets.token_hex(16)
    with db(True) as c:
        c.execute('INSERT INTO tokens VALUES(?,?,?,?,0)',(ident,digest(secret),d['app'],int(time.time())))
    return jsonify(id=ident,token=secret,app=d['app']),201
@app.delete('/v1/admin/tokens/<ident>')
def revoke(ident):
    admin()
    with db(True) as c:
        c.execute('UPDATE tokens SET revoked=1 WHERE id=?',(ident,))
        c.execute('DELETE FROM logs WHERE token_id=?',(ident,))
    return jsonify(ok=True)
@app.get('/v1/admin/logs')
def listing():
    admin()
    with db(True) as c:
        prune(c)
        rows=c.execute('SELECT id,token_id,app,version,received FROM logs ORDER BY received DESC LIMIT 500').fetchall()
    return jsonify([dict(r) for r in rows])
@app.get('/v1/admin/logs/<ident>')
def download(ident):
    admin()
    with db(True) as c:
        prune(c); r=c.execute('SELECT payload FROM logs WHERE id=?',(ident,)).fetchone()
    if not r: abort(404)
    return Response(cipher.decrypt(r['payload']),mimetype='text/plain',headers={'Content-Disposition':'attachment; filename="diagnostic.txt"'})
@app.delete('/v1/admin/logs/<ident>')
def delete(ident):
    admin()
    with db(True) as c: c.execute('DELETE FROM logs WHERE id=?',(ident,))
    return jsonify(ok=True)
@app.cli.command('purge-expired')
def purge_expired():
    with db(True) as c: prune(c)
@app.get('/admin')
def panel():
    return Response(Path(__file__).with_name('admin.html').read_text(),mimetype='text/html')

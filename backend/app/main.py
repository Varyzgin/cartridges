import os
import hmac
import hashlib
import re
from contextlib import asynccontextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.sessions import SessionMiddleware

ROOT = Path(__file__).parent
FRONTEND = ROOT.parent / 'frontend'
if not FRONTEND.exists():
    FRONTEND = ROOT.parent.parent / 'frontend'

def db():
    return psycopg.connect(os.environ['DATABASE_URL'], row_factory=dict_row)

@asynccontextmanager
async def lifespan(app):
    with db() as c:
        c.execute((ROOT / 'schema.sql').read_text())
        if not c.execute("SELECT 1 FROM information_schema.columns WHERE table_name='balances' AND column_name='stock_type_id'").fetchone():
            raise RuntimeError('Старая схема базы. Пересоздайте базу по инструкции в README.')
        c.execute((ROOT / 'migrations' / '001_schema_upgrade.sql').read_text())
        # Upgrade legacy refill shelves without discarding empty-cartridge counts.
        for shelf in c.execute("SELECT id FROM locations WHERE kind='shelf' AND is_refill").fetchall():
            cell=c.execute("SELECT id FROM locations WHERE parent_id=%s AND kind='cell' AND active ORDER BY sort_order,id LIMIT 1",(shelf['id'],)).fetchone()
            if cell is None:
                cell=c.execute("INSERT INTO locations(name,kind,parent_id) VALUES ('На заправку','cell',%s) RETURNING id",(shelf['id'],)).fetchone()
            c.execute("INSERT INTO refill_balances(model_id,location_id,quantity) SELECT model_id,%s,quantity FROM refill_balances WHERE location_id=%s ON CONFLICT(model_id,location_id) DO UPDATE SET quantity=refill_balances.quantity+excluded.quantity",(cell['id'],shelf['id']))
            c.execute('DELETE FROM refill_balances WHERE location_id=%s',(shelf['id'],))
            c.execute('UPDATE locations SET is_refill=false WHERE id=%s',(shelf['id'],))
            c.execute('UPDATE locations SET is_refill=true WHERE id=%s',(cell['id'],))
        c.execute('INSERT INTO stock_types(name,group_id) SELECT name,id FROM groups ON CONFLICT(group_id) DO NOTHING')
        c.execute('INSERT INTO stock_types(name,model_id) SELECT name,id FROM models WHERE group_id IS NULL ON CONFLICT(model_id) DO NOTHING')
    yield

app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)
app.add_middleware(SessionMiddleware, secret_key=os.environ['SESSION_SECRET'], same_site='strict', https_only=os.getenv('HTTPS_ONLY') == 'true')
app.mount('/static', StaticFiles(directory=FRONTEND / 'src'), name='static')

@app.middleware('http')
async def prevent_stale_pages(request: Request, call_next):
    response = await call_next(request)
    if request.url.path in ('/', '/admin') or request.url.path.startswith(('/static/', '/api/')):
        response.headers['Cache-Control'] = 'no-store, max-age=0'
    return response

def render_page(filename: str):
    html = (FRONTEND / filename).read_text(encoding='utf-8')
    # Asset versions derive from their contents, so old caches cannot mix releases.
    def version_asset(match):
        asset = (FRONTEND / 'src' / match.group(1)).resolve()
        if not asset.is_relative_to((FRONTEND / 'src').resolve()) or not asset.is_file():
            return match.group(0)
        version = hashlib.sha256(asset.read_bytes()).hexdigest()[:16]
        return '/static/' + match.group(1) + '?v=' + version
    html = re.sub(r'/static/([^"?]+)(?:\?v=[^"\s]+)?', version_asset, html)
    return HTMLResponse(html)

def admin(request: Request):
    if not request.session.get('admin'):
        raise HTTPException(401, 'Требуется вход администратора')
    # Same-origin browser requests only; protects the shared admin session from cross-site writes.
    origin = request.headers.get('origin')
    if request.method not in ('GET', 'HEAD') and origin and origin != str(request.base_url).rstrip('/'):
        raise HTTPException(403, 'Недопустимый источник запроса')

from app.catalog.routes import catalog_router
app.include_router(catalog_router(db, admin))

@app.get('/')
def index(request: Request): return render_page('index.html' if 'room' in request.query_params else 'overview.html')

@app.get('/admin')
def admin_page(): return render_page('admin.html')

class Login(BaseModel):
    password: str

@app.post('/api/login')
def login(data: Login, request: Request):
    if not hmac.compare_digest(data.password, os.environ['ADMIN_PASSWORD']):
        raise HTTPException(401, 'Неверный пароль')
    request.session.clear()
    request.session['admin'] = True
    return {'ok': True}

@app.post('/api/logout')
def logout(request: Request):
    admin(request)
    request.session.clear()
    return {'ok': True}

@app.get('/api/models')
def models():
    with db() as c: return c.execute('SELECT m.*, g.name AS group_name, st.id AS stock_type_id, st.name AS stock_name FROM models m LEFT JOIN groups g ON g.id=m.group_id JOIN stock_types st ON st.active AND (st.group_id=m.group_id OR st.model_id=m.id) WHERE m.active ORDER BY m.name').fetchall()

@app.get('/api/locations')
def locations():
    with db() as c: return c.execute('SELECT * FROM locations WHERE active ORDER BY sort_order,id').fetchall()

@app.get('/api/room')
def room_by_name(name: str):
    with db() as c:
        room = c.execute("SELECT id, name FROM locations WHERE kind='auditorium' AND active AND lower(btrim(name))=lower(btrim(%s))", (name,)).fetchone()
        if not room: raise HTTPException(404, 'Аудитория не найдена. Проверьте название в адресе.')
        return room

def record_stock_baseline(c, stock_type_id=None):
    # Snapshots share the operations table; no schema migration is required.
    c.execute("""INSERT INTO operations(kind,stock_type_id,quantity,note)
        SELECT 'stock_baseline', st.id, coalesce(sum(b.quantity) FILTER (WHERE a.id IS NOT NULL),0), 'Остаток в день отгрузки'
        FROM stock_types st LEFT JOIN balances b ON b.stock_type_id=st.id
        LEFT JOIN locations l ON l.id=b.location_id AND l.active AND NOT l.is_refill
        LEFT JOIN locations s ON s.id=l.parent_id AND s.active AND NOT s.is_refill
        LEFT JOIN locations ca ON ca.id=s.parent_id AND ca.active
        LEFT JOIN locations a ON a.id=ca.parent_id AND a.active
        WHERE st.active AND (%s::integer IS NULL OR st.id=%s)
        GROUP BY st.id""", (stock_type_id,stock_type_id))

@app.get('/api/overview')
def overview():
    with db() as c:
        rows=c.execute('''SELECT st.id,st.name,st.group_id,st.model_id,coalesce(sum(b.quantity) FILTER (WHERE a.id IS NOT NULL),0) AS quantity,
            (SELECT max(o.quantity) FROM operations o WHERE o.kind='stock_baseline' AND o.stock_type_id=st.id
             AND (o.created_at AT TIME ZONE 'Europe/Moscow')::date=(SELECT (shipped_at AT TIME ZONE 'Europe/Moscow')::date FROM refill_shipments ORDER BY shipped_at DESC,id DESC LIMIT 1)) AS baseline
            FROM stock_types st LEFT JOIN balances b ON b.stock_type_id=st.id
            LEFT JOIN locations l ON l.id=b.location_id AND l.active
            LEFT JOIN locations s ON s.id=l.parent_id AND s.active AND NOT s.is_refill AND NOT l.is_refill
            LEFT JOIN locations ca ON ca.id=s.parent_id AND ca.active
            LEFT JOIN locations a ON a.id=ca.parent_id AND a.active
            GROUP BY st.id HAVING st.active AND (st.model_id IS NOT NULL OR EXISTS (SELECT 1 FROM models member WHERE member.group_id=st.group_id AND member.active)) ORDER BY st.name''').fetchall()
        shipment=c.execute("SELECT (shipped_at AT TIME ZONE 'Europe/Moscow')::date AS day FROM refill_shipments ORDER BY shipped_at DESC,id DESC LIMIT 1").fetchone()
        if not shipment:
            return rows
        events=c.execute("""SELECT kind,stock_type_id,quantity,note,
            (created_at AT TIME ZONE 'Europe/Moscow')::date AS day
            FROM operations WHERE (created_at AT TIME ZONE 'Europe/Moscow')::date >= %s
            AND kind IN ('adjustment','issue','replace','catalog_change')
            ORDER BY created_at DESC,id DESC""", (shipment['day'],)).fetchall()
        # Older installations lack snapshots. Reconstruct only from recorded changes;
        # catalog edits can change membership, so they invalidate reconstruction.
        catalog_changed=any(event['kind']=='catalog_change' for event in events)
        if not catalog_changed:
            for row in rows:
                current=int(row['quantity']); peak=None; valid=True
                relevant=[e for e in events if e['stock_type_id']==row['id']]
                for event in relevant:
                    if event['day']==shipment['day']:
                        peak=current if peak is None else max(peak,current)
                    if event['kind']=='adjustment':
                        match=re.match(r'^(\d+)\s*→\s*(\d+)(?:\s*:|$)',event['note'] or '')
                        if not match:
                            valid=False;break
                        current-=int(match.group(2))-int(match.group(1))
                    else:
                        current+=int(event['quantity'])
                    if current<0:
                        valid=False;break
                    if event['day']==shipment['day']:
                        peak=max(peak,current)
                if valid:
                    if peak is None: peak=current
                    row['baseline']=max(int(row['baseline'] or 0),peak)
        return rows

def room_name(value: str) -> str:
    name = ' '.join(value.split())
    if not name or not all(ch.isalnum() or ch in ' _-' for ch in name):
        raise HTTPException(400, 'Название аудитории может содержать только буквы, цифры, пробелы, дефис и подчёркивание')
    return name

@app.get('/api/available')
def available(model_id: int, compatible: bool = False):
    with db() as c:
        return c.execute('''SELECT selected.id AS model_id, st.id AS stock_type_id, st.name AS model,
          l.id AS location_id,l.name AS cell,s.name AS shelf,cab.name AS cabinet,a.name AS auditorium,b.quantity
          FROM models selected JOIN stock_types st ON st.active AND (st.group_id=selected.group_id OR st.model_id=selected.id)
          JOIN balances b ON b.stock_type_id=st.id JOIN locations l ON l.id=b.location_id
          JOIN locations s ON s.id=l.parent_id JOIN locations cab ON cab.id=s.parent_id JOIN locations a ON a.id=cab.parent_id
          WHERE selected.id=%s AND selected.active AND b.quantity>0 AND l.active AND s.active AND cab.active AND a.active AND NOT s.is_refill AND NOT l.is_refill
          ORDER BY a.name, cab.name, s.name, l.name''', (model_id,)).fetchall()

class Operation(BaseModel):
    kind: str
    person: str = Field(min_length=1, max_length=150)
    department: str = Field(min_length=1, max_length=150)
    room: str = Field(min_length=1, max_length=150)
    returned_model_id: int | None = None
    issued_model_id: int | None = None
    location_id: int | None = None
    auditorium_id: int | None = None
    refill_location_id: int | None = None

@app.post('/api/operations')
def operate(data: Operation):
    if data.kind not in ('return', 'issue', 'replace') or not all(x.strip() for x in (data.person,data.department,data.room)):
        raise HTTPException(400, 'Проверьте поля и тип операции')
    if data.kind in ('return','replace') and not data.returned_model_id:
        raise HTTPException(400, 'Выберите сдаваемый картридж')
    if data.kind in ('issue','replace') and (not data.issued_model_id or not data.location_id):
        raise HTTPException(400, 'Выберите картридж и место выдачи')
    with db() as c:
        c.execute('SELECT pg_advisory_xact_lock(48321, 1)')
        if data.auditorium_id is not None:
            if not c.execute("SELECT 1 FROM locations WHERE id=%s AND kind='auditorium' AND active",(data.auditorium_id,)).fetchone():
                raise HTTPException(400,'Аудитория в адресе не найдена')
            if data.kind in ('issue','replace') and not c.execute("SELECT 1 FROM locations l JOIN locations s ON s.id=l.parent_id JOIN locations ca ON ca.id=s.parent_id WHERE l.id=%s AND ca.parent_id=%s",(data.location_id,data.auditorium_id)).fetchone():
                raise HTTPException(400,'Выберите ячейку в аудитории этой формы')
        requested_model = data.returned_model_id if data.kind in ('return', 'replace') else data.issued_model_id
        stock_type = c.execute('''SELECT st.id FROM stock_types st JOIN models m ON st.active AND (st.group_id=m.group_id OR st.model_id=m.id) WHERE m.id=%s AND m.active''', (requested_model,)).fetchone()
        if not stock_type: raise HTTPException(400, 'Модель не найдена')
        if not c.execute("""SELECT 1 FROM balances b JOIN locations l ON l.id=b.location_id JOIN locations s ON s.id=l.parent_id JOIN locations ca ON ca.id=s.parent_id JOIN locations a ON a.id=ca.parent_id WHERE b.stock_type_id=%s AND l.active AND s.active AND ca.active AND a.active AND NOT s.is_refill AND NOT l.is_refill LIMIT 1""", (stock_type['id'],)).fetchone():
            raise HTTPException(409, 'Для этой группы не назначена ячейка. Обратитесь в IT.')
        if data.kind in ('return', 'replace'):
            refill = c.execute("""SELECT l.id,ca.parent_id AS auditorium_id FROM locations l JOIN locations s ON s.id=l.parent_id JOIN locations ca ON ca.id=s.parent_id JOIN locations a ON a.id=ca.parent_id WHERE l.id=%s AND l.kind='cell' AND l.is_refill AND l.active AND s.active AND ca.active AND a.active FOR UPDATE OF l""",(data.refill_location_id,)).fetchone()
            if not refill: raise HTTPException(409, 'Выберите ячейку сдачи. Обратитесь в IT, если она не назначена.')
            if data.auditorium_id is not None and refill['auditorium_id'] != data.auditorium_id: raise HTTPException(409, 'Ячейка сдачи находится в другой аудитории.')
        if data.kind == 'replace':
            ok = c.execute('SELECT 1 FROM models a JOIN models b ON a.id=b.id OR (a.group_id IS NOT NULL AND a.group_id=b.group_id) WHERE a.id=%s AND b.id=%s', (data.returned_model_id,data.issued_model_id)).fetchone()
            if not ok: raise HTTPException(400, 'Модели не входят в одну группу замены')
        if data.kind in ('issue','replace'):
            record_stock_baseline(c, stock_type['id'])
            result = c.execute('''UPDATE balances SET quantity=quantity-1 WHERE stock_type_id=(SELECT st.id FROM stock_types st JOIN models m ON st.active AND (st.group_id=m.group_id OR st.model_id=m.id) WHERE m.id=%s AND m.active) AND location_id=%s AND quantity>0
              AND EXISTS (SELECT 1 FROM locations l JOIN locations s ON s.id=l.parent_id JOIN locations ca ON ca.id=s.parent_id JOIN locations a ON a.id=ca.parent_id WHERE l.id=balances.location_id AND l.active AND s.active AND ca.active AND a.active AND NOT s.is_refill AND NOT l.is_refill) RETURNING quantity''', (data.issued_model_id,data.location_id)).fetchone()
            if not result: raise HTTPException(409, 'Картридж уже недоступен. Обновите варианты.')
        if data.kind in ('return','replace'):
            c.execute('''INSERT INTO refill_balances(model_id,location_id,quantity) VALUES (%s,%s,1)
                ON CONFLICT(model_id,location_id) DO UPDATE SET quantity=refill_balances.quantity+1''', (data.returned_model_id,refill['id']))
        c.execute('INSERT INTO operations(kind,person,department,room,returned_model_id,stock_type_id,location_id) VALUES (%s,%s,%s,%s,%s,%s,%s)', (data.kind,data.person.strip(),data.department.strip(),data.room.strip(),data.returned_model_id if data.kind != 'issue' else None,stock_type['id'] if data.kind != 'return' else None,data.location_id if data.kind != 'return' else None))
        if data.kind != 'return': record_stock_baseline(c, stock_type['id'])
    return {'ok': True}

class Location(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    kind: str
    parent_id: int | None = None
    after_id: int | None = None
    before_id: int | None = None

@app.post('/api/admin/locations')
def add_location(data: Location, request: Request):
    admin(request)
    parents = {'auditorium':None,'cabinet':'auditorium','shelf':'cabinet','cell':'shelf'}
    if data.kind not in parents or not data.name.strip(): raise HTTPException(400, 'Проверьте название и тип')
    name = room_name(data.name) if data.kind == 'auditorium' else data.name.strip()
    with db() as c:
        c.execute('SELECT pg_advisory_xact_lock(48321, 1)')
        if data.kind == 'auditorium':
            c.execute('SELECT pg_advisory_xact_lock(48321, 2)')
            if c.execute("SELECT 1 FROM locations WHERE kind='auditorium' AND active AND lower(btrim(name))=lower(%s)", (name,)).fetchone():
                raise HTTPException(409, 'Аудитория с таким названием уже существует')
        if parents[data.kind] is None and data.parent_id is not None: raise HTTPException(400, 'У аудитории нет родителя')
        if parents[data.kind] and not c.execute('SELECT 1 FROM locations WHERE id=%s AND kind=%s AND active', (data.parent_id,parents[data.kind])).fetchone(): raise HTTPException(400, 'Выберите подходящее место')
        siblings = c.execute('SELECT id FROM locations WHERE kind=%s AND parent_id IS NOT DISTINCT FROM %s AND active ORDER BY sort_order,id FOR UPDATE', (data.kind,data.parent_id)).fetchall()
        ids = [row['id'] for row in siblings]
        if data.before_id is not None and data.after_id is not None: raise HTTPException(400, 'Укажите только одну позицию')
        if data.before_id is not None and data.before_id not in ids: raise HTTPException(400, 'Соседнее место не найдено')
        if data.after_id is not None and data.after_id not in ids: raise HTTPException(400, 'Соседнее место не найдено')
        new = c.execute('INSERT INTO locations(name,kind,parent_id) VALUES (%s,%s,%s) RETURNING id', (name,data.kind,data.parent_id)).fetchone()
        position = ids.index(data.before_id) if data.before_id is not None else (ids.index(data.after_id)+1 if data.after_id is not None else len(ids))
        ids.insert(position, new['id'])
        for i, location_id in enumerate(ids): c.execute('UPDATE locations SET sort_order=%s WHERE id=%s', (i,location_id))
        return new

@app.delete('/api/admin/locations/{location_id}')
def delete_location(location_id: int, request: Request):
    admin(request)
    with db() as c:
        c.execute('SELECT pg_advisory_xact_lock(48321, 1)')
        rows=c.execute("""WITH RECURSIVE tree AS (SELECT id FROM locations WHERE id=%s AND active UNION SELECT l.id FROM locations l JOIN tree t ON l.parent_id=t.id WHERE l.active) SELECT l.id FROM locations l JOIN tree t ON t.id=l.id ORDER BY l.id FOR UPDATE OF l""",(location_id,)).fetchall()
        if not rows: raise HTTPException(404,'Место не найдено')
        ids=[row['id'] for row in rows]
        if c.execute('SELECT 1 FROM balances WHERE location_id=ANY(%s) LIMIT 1',(ids,)).fetchone():
            raise HTTPException(409,'Удаление невозможно: в одной из ячеек назначены группы или модели. Сначала снимите назначения.')
        if c.execute('SELECT 1 FROM refill_balances WHERE location_id=ANY(%s) AND quantity>0 LIMIT 1',(ids,)).fetchone():
            raise HTTPException(409,'Удаление невозможно: в ячейке числятся картриджи на заправку.')
        c.execute('UPDATE locations SET active=false WHERE id=ANY(%s)',(ids,))
    return {'ok':True}

class Reorder(BaseModel):
    ids: list[int]

@app.post('/api/admin/locations/reorder')
def reorder_locations(data: Reorder, request: Request):
    admin(request)
    if not data.ids or len(data.ids) != len(set(data.ids)): raise HTTPException(400, 'Некорректный порядок')
    with db() as c:
        rows = c.execute("SELECT id FROM locations WHERE kind='auditorium' AND parent_id IS NULL AND active ORDER BY id FOR UPDATE").fetchall()
        if set(data.ids) != {row['id'] for row in rows}: raise HTTPException(409, 'Список аудиторий изменился, обновите страницу')
        for i, location_id in enumerate(data.ids): c.execute('UPDATE locations SET sort_order=%s WHERE id=%s', (i,location_id))
    return {'ok': True}

class SplitCell(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    fraction: float = Field(ge=0.15, le=0.85)
    side: str = 'right'

class ResizeCells(BaseModel):
    right_id: int
    fraction: float = Field(ge=0.1, le=0.9)

class ResizeOuterCell(BaseModel):
    width_weight: float = Field(ge=0.9, le=20)
    side: str

@app.post('/api/admin/locations/{location_id}/resize-outer')
def resize_outer_cell(location_id: int, data: ResizeOuterCell, request: Request):
    admin(request)
    if data.side not in ('left','right'): raise HTTPException(400, 'Некорректная сторона')
    with db() as c:
        cell=c.execute("SELECT parent_id FROM locations WHERE id=%s AND kind='cell' AND active",(location_id,)).fetchone()
        if not cell: raise HTTPException(404, 'Ячейка не найдена')
        c.execute('SELECT id FROM locations WHERE id=%s FOR UPDATE',(cell['parent_id'],))
        siblings=c.execute("SELECT id FROM locations WHERE parent_id=%s AND kind='cell' AND active ORDER BY sort_order,id FOR UPDATE",(cell['parent_id'],)).fetchall()
        expected=siblings[0 if data.side=='left' else -1]['id']
        if expected!=location_id: raise HTTPException(409, 'Положение ячейки изменилось. Обновите страницу.')
        c.execute('UPDATE locations SET width_weight=%s WHERE id=%s',(data.width_weight,location_id))
    return {'ok':True}

@app.post('/api/admin/locations/{location_id}/resize')
def resize_cells(location_id: int, data: ResizeCells, request: Request):
    admin(request)
    with db() as c:
        left = c.execute("SELECT id,parent_id FROM locations WHERE id=%s AND kind='cell' AND active",(location_id,)).fetchone()
        if not left: raise HTTPException(404,'Ячейка не найдена')
        # Serialize layout changes on the parent and lock siblings in a stable order.
        c.execute('SELECT id FROM locations WHERE id=%s FOR UPDATE',(left['parent_id'],))
        siblings = c.execute("SELECT id,width_weight FROM locations WHERE parent_id=%s AND kind='cell' AND active ORDER BY sort_order,id FOR UPDATE",(left['parent_id'],)).fetchall()
        ids=[item['id'] for item in siblings]
        if location_id not in ids or ids.index(location_id)+1>=len(ids) or ids[ids.index(location_id)+1]!=data.right_id:
            raise HTTPException(409,'Ячейки изменились. Обновите страницу.')
        first=siblings[ids.index(location_id)]; second=siblings[ids.index(location_id)+1]
        total=max(first['width_weight'],0.01)+max(second['width_weight'],0.01)
        c.execute('UPDATE locations SET width_weight=%s WHERE id=%s',(total*data.fraction,location_id))
        c.execute('UPDATE locations SET width_weight=%s WHERE id=%s',(total*(1-data.fraction),data.right_id))
    return {'ok':True}

@app.post('/api/admin/locations/{location_id}/split')
def split_cell(location_id: int, data: SplitCell, request: Request):
    admin(request)
    if not data.name.strip(): raise HTTPException(400, 'Укажите название ячейки')
    if data.side not in ('left','right'): raise HTTPException(400, 'Некорректная сторона')
    with db() as c:
        cell = c.execute("SELECT * FROM locations WHERE id=%s AND kind='cell' AND active FOR UPDATE", (location_id,)).fetchone()
        if not cell: raise HTTPException(404, 'Ячейка не найдена')
        siblings = c.execute("SELECT id FROM locations WHERE kind='cell' AND parent_id=%s AND active ORDER BY sort_order,id FOR UPDATE", (cell['parent_id'],)).fetchall()
        ids = [row['id'] for row in siblings]
        weight = cell['width_weight'] if cell['width_weight'] > 0 else 1
        old_fraction = 1-data.fraction if data.side == 'left' else data.fraction
        c.execute('UPDATE locations SET width_weight=%s WHERE id=%s', (weight * old_fraction, location_id))
        new = c.execute("INSERT INTO locations(name,kind,parent_id,width_weight) VALUES (%s,'cell',%s,%s) RETURNING id", (data.name.strip(), cell['parent_id'], weight * (1-old_fraction))).fetchone()
        ids.insert(ids.index(location_id)+(data.side=='right'),new['id'])
        for i, item_id in enumerate(ids): c.execute('UPDATE locations SET sort_order=%s WHERE id=%s', (i,item_id))
    return new

class Rename(BaseModel):
    name: str = Field(min_length=1, max_length=150)

class RefillCellChange(BaseModel):
    enabled: bool

@app.post('/api/admin/refill-cell/{location_id}')
def set_refill_cell(location_id: int, data: RefillCellChange, request: Request):
    admin(request)
    with db() as c:
        c.execute('SELECT pg_advisory_xact_lock(48321, 1)')
        cell=c.execute("SELECT id FROM locations WHERE id=%s AND kind='cell' AND active FOR UPDATE",(location_id,)).fetchone()
        if not cell: raise HTTPException(404,'Ячейка не найдена')
        if data.enabled and c.execute('SELECT 1 FROM balances WHERE location_id=%s LIMIT 1',(location_id,)).fetchone():
            raise HTTPException(409,'Сначала снимите назначения групп и моделей в этой ячейке')
        if not data.enabled and c.execute('SELECT 1 FROM refill_balances WHERE location_id=%s AND quantity>0 LIMIT 1',(location_id,)).fetchone():
            raise HTTPException(409,'В ячейке числятся пустые картриджи, сначала перенесите их')
        c.execute('UPDATE locations SET is_refill=%s WHERE id=%s',(data.enabled,location_id))
    return {'ok':True}

def group_in_room(c, stock_type_id, location_id, exclude_ids=()):
    return c.execute("""SELECT 1 FROM balances b
        JOIN locations other ON other.id=b.location_id
        JOIN locations os ON os.id=other.parent_id
        JOIN locations oc ON oc.id=os.parent_id
        JOIN locations target ON target.id=%s
        JOIN locations ts ON ts.id=target.parent_id
        JOIN locations tc ON tc.id=ts.parent_id
        WHERE b.stock_type_id=%s AND other.active AND os.active AND oc.active
          AND oc.parent_id=tc.parent_id AND other.id<>ALL(%s) LIMIT 1""",
        (location_id,stock_type_id,list(exclude_ids))).fetchone()

def incompatible_cell_type(c, stock_type_id, location_id):
    return c.execute("""SELECT 1 FROM balances b JOIN stock_types existing ON existing.id=b.stock_type_id JOIN stock_types selected ON selected.id=%s WHERE b.location_id=%s AND (((existing.group_id IS NULL) <> (selected.group_id IS NULL)) OR (existing.group_id IS NOT NULL AND selected.group_id IS NOT NULL AND existing.id<>selected.id)) LIMIT 1""",(stock_type_id,location_id)).fetchone()

class Assignment(BaseModel):
    model_id: int
    location_id: int

@app.post('/api/admin/assign-cell')
def assign_cell(data: Assignment, request: Request):
    admin(request)
    with db() as c:
        c.execute('SELECT pg_advisory_xact_lock(48321, 1)')
        if not c.execute("SELECT 1 FROM locations l JOIN locations s ON s.id=l.parent_id JOIN locations ca ON ca.id=s.parent_id JOIN locations a ON a.id=ca.parent_id WHERE l.id=%s AND l.kind='cell' AND l.active AND NOT l.is_refill AND s.active AND NOT s.is_refill AND ca.active AND a.active",(data.location_id,)).fetchone(): raise HTTPException(400,'Выберите обычную ячейку')
        item=c.execute('SELECT st.id FROM stock_types st JOIN models m ON st.active AND (st.group_id=m.group_id OR st.model_id=m.id) WHERE m.id=%s AND m.active',(data.model_id,)).fetchone()
        if not item: raise HTTPException(404,'Модель не найдена')
        if incompatible_cell_type(c,item['id'],data.location_id): raise HTTPException(409,'В одной ячейке можно назначить одну группу либо несколько отдельных моделей')
        if group_in_room(c,item['id'],data.location_id,[data.location_id]): raise HTTPException(409,'Эта группа или модель уже назначена другой ячейке в этой аудитории')
        c.execute('INSERT INTO balances(stock_type_id,location_id,quantity) VALUES (%s,%s,0) ON CONFLICT DO NOTHING',(item['id'],data.location_id))
    return {'ok':True}

@app.post('/api/admin/unassign-cell')
def unassign_cell(data: Assignment, request: Request):
    admin(request)
    with db() as c:
        c.execute('SELECT pg_advisory_xact_lock(48321, 1)')
        item=c.execute("SELECT st.id FROM stock_types st JOIN models m ON st.active AND (st.group_id=m.group_id OR st.model_id=m.id) WHERE m.id=%s AND m.active",(data.model_id,)).fetchone()
        if not item: raise HTTPException(404,'Модель не найдена')
        balance=c.execute('SELECT quantity FROM balances WHERE stock_type_id=%s AND location_id=%s FOR UPDATE',(item['id'],data.location_id)).fetchone()
        if not balance: raise HTTPException(404,'Назначение не найдено')
        if balance['quantity']>0: raise HTTPException(409,'Сначала перенесите или скорректируйте остаток до нуля')
        c.execute('DELETE FROM balances WHERE stock_type_id=%s AND location_id=%s',(item['id'],data.location_id))
        c.execute("INSERT INTO operations(kind,stock_type_id,location_id,quantity,note) VALUES ('catalog_change',%s,%s,0,%s)",(item['id'],data.location_id,'Отменено назначение ячейки'))
    return {'ok':True}

@app.patch('/api/admin/locations/{location_id}')
def rename_location(location_id: int, data: Rename, request: Request):
    admin(request)
    if not data.name.strip(): raise HTTPException(400, 'Укажите название')
    with db() as c:
        c.execute('SELECT pg_advisory_xact_lock(48321, 2)')
        item = c.execute('SELECT kind FROM locations WHERE id=%s AND active FOR UPDATE', (location_id,)).fetchone()
        if not item: raise HTTPException(404, 'Место не найдено')
        name = room_name(data.name) if item['kind'] == 'auditorium' else data.name.strip()
        if item['kind'] == 'auditorium' and c.execute("SELECT 1 FROM locations WHERE kind='auditorium' AND active AND id<>%s AND lower(btrim(name))=lower(%s)", (location_id,name)).fetchone():
            raise HTTPException(409, 'Аудитория с таким названием уже существует')
        c.execute('UPDATE locations SET name=%s WHERE id=%s', (name,location_id))
    return {'ok':True}

@app.get('/api/admin/stock-types')
def stock_types(request: Request):
    admin(request)
    with db() as c:
        return c.execute("""SELECT st.id,st.name,st.group_id FROM stock_types st WHERE st.active AND (st.model_id IS NOT NULL OR EXISTS (SELECT 1 FROM models m WHERE m.group_id=st.group_id AND m.active)) ORDER BY st.name""").fetchall()

class Stock(BaseModel):
    stock_type_id: int
    location_id: int
    quantity: int = Field(ge=0, le=100000)
    expected_quantity: int | None = Field(default=None, ge=0)
    note: str = Field(default="", max_length=300)

@app.post('/api/admin/stock')
def stock(data: Stock, request: Request):
    admin(request)
    with db() as c:
        c.execute('SELECT pg_advisory_xact_lock(48321, 1)')
        if not c.execute("SELECT 1 FROM locations l JOIN locations s ON s.id=l.parent_id WHERE l.id=%s AND l.kind='cell' AND l.active AND s.active AND NOT s.is_refill AND NOT l.is_refill",(data.location_id,)).fetchone(): raise HTTPException(400,'Выберите обычную ячейку для готовых картриджей')
        if not c.execute('SELECT 1 FROM stock_types WHERE id=%s AND active',(data.stock_type_id,)).fetchone(): raise HTTPException(400,'Группа или модель не найдена')
        c.execute('SELECT pg_advisory_xact_lock(%s,%s)', (data.stock_type_id,data.location_id))
        old=c.execute('SELECT quantity FROM balances WHERE stock_type_id=%s AND location_id=%s FOR UPDATE',(data.stock_type_id,data.location_id)).fetchone()
        if old is None: raise HTTPException(409,'Сначала назначьте эту ячейку для группы в базовой настройке')
        before=old['quantity']
        if data.expected_quantity is not None and before != data.expected_quantity: raise HTTPException(409,'Текущий остаток изменился. Выберите ячейку ещё раз.')
        record_stock_baseline(c, data.stock_type_id)
        c.execute('UPDATE balances SET quantity=%s WHERE stock_type_id=%s AND location_id=%s',(data.quantity,data.stock_type_id,data.location_id))
        c.execute("INSERT INTO operations(kind,stock_type_id,location_id,quantity,note) VALUES ('adjustment',%s,%s,%s,%s)",(data.stock_type_id,data.location_id,abs(data.quantity-before),f'{before} → {data.quantity}: {data.note.strip()}'))
        record_stock_baseline(c, data.stock_type_id)
    return {'ok':True}

class StockLine(BaseModel):
    stock_type_id: int
    quantity: int = Field(ge=0, le=100000)
    expected_quantity: int = Field(ge=0)

class CellStockUpdate(BaseModel):
    location_id: int
    items: list[StockLine] = Field(min_length=1, max_length=500)
    note: str = Field(default='', max_length=300)

@app.post('/api/admin/stock/cell')
def update_cell_stock(data: CellStockUpdate, request: Request):
    admin(request)
    ids=[item.stock_type_id for item in data.items]
    if len(ids)!=len(set(ids)): raise HTTPException(400,'Позиция указана дважды')
    with db() as c:
        c.execute('SELECT pg_advisory_xact_lock(48321, 1)')
        if not c.execute("SELECT 1 FROM locations l JOIN locations s ON s.id=l.parent_id JOIN locations ca ON ca.id=s.parent_id JOIN locations a ON a.id=ca.parent_id WHERE l.id=%s AND l.kind='cell' AND l.active AND NOT l.is_refill AND s.active AND NOT s.is_refill AND ca.active AND a.active",(data.location_id,)).fetchone(): raise HTTPException(400,'Ячейка недоступна')
        rows=c.execute("SELECT b.stock_type_id,b.quantity FROM balances b JOIN stock_types st ON st.id=b.stock_type_id AND st.active WHERE b.location_id=%s ORDER BY b.stock_type_id FOR UPDATE OF b",(data.location_id,)).fetchall()
        current={row['stock_type_id']:row['quantity'] for row in rows}
        if set(current)!=set(ids) or any(current[item.stock_type_id]!=item.expected_quantity for item in data.items):
            raise HTTPException(409,'Остатки или состав ячейки изменились. Выберите ячейку заново.')
        for item in data.items:
            before=current[item.stock_type_id]
            if before==item.quantity: continue
            record_stock_baseline(c, item.stock_type_id)
            c.execute('UPDATE balances SET quantity=%s WHERE stock_type_id=%s AND location_id=%s',(item.quantity,item.stock_type_id,data.location_id))
            note=f'{before} → {item.quantity}'+(f': {data.note.strip()}' if data.note.strip() else '')
            c.execute("INSERT INTO operations(kind,stock_type_id,location_id,quantity,note) VALUES ('adjustment',%s,%s,%s,%s)",(item.stock_type_id,data.location_id,abs(item.quantity-before),note))
            record_stock_baseline(c, item.stock_type_id)
    return {'ok':True}

class MoveStock(BaseModel):
    stock_type_id: int
    source_id: int
    destination_id: int
    quantity: int = Field(ge=1, le=100000)

@app.post('/api/admin/stock/move')
def move_stock(data: MoveStock, request: Request):
    admin(request)
    if data.source_id == data.destination_id:
        raise HTTPException(400, 'Выберите другую ячейку назначения')
    with db() as c:
        c.execute('SELECT pg_advisory_xact_lock(48321, 1)')
        if not c.execute('SELECT 1 FROM stock_types WHERE id=%s AND active',(data.stock_type_id,)).fetchone(): raise HTTPException(400,'Группа или модель не найдена')
        stock_type=data.stock_type_id
        if incompatible_cell_type(c,stock_type,data.destination_id): raise HTTPException(409,'В ячейке назначения уже назначена другая группа или несовместимый тип позиций')
        for location_id in sorted((data.source_id,data.destination_id)):
            c.execute('SELECT pg_advisory_xact_lock(%s,%s)',(stock_type,location_id))
        places = c.execute('''SELECT l.id, concat_ws(' → ', a.name, ca.name, s.name, l.name) AS path
            FROM locations l JOIN locations s ON s.id=l.parent_id
            JOIN locations ca ON ca.id=s.parent_id JOIN locations a ON a.id=ca.parent_id
            WHERE l.id IN (%s,%s) AND l.kind='cell' AND l.active AND s.active AND ca.active AND a.active AND NOT s.is_refill AND NOT l.is_refill''',
            (data.source_id, data.destination_id)).fetchall()
        paths = {p['id']: p['path'] for p in places}
        if len(paths) != 2: raise HTTPException(400, 'Выберите две доступные ячейки')
        changed = c.execute('''UPDATE balances SET quantity=quantity-%s
            WHERE stock_type_id=%s AND location_id=%s AND quantity >= %s RETURNING quantity''',
            (data.quantity,stock_type,data.source_id,data.quantity)).fetchone()
        if not changed: raise HTTPException(409, 'Недостаточно картриджей в исходной ячейке. Обновите данные.')
        if group_in_room(c,stock_type,data.destination_id,[data.destination_id]):
            same_room=c.execute("SELECT 1 FROM locations l JOIN locations s ON s.id=l.parent_id JOIN locations c ON c.id=s.parent_id JOIN locations d ON d.id=%s JOIN locations ds ON ds.id=d.parent_id JOIN locations dc ON dc.id=ds.parent_id WHERE l.id=%s AND c.parent_id=dc.parent_id",(data.destination_id,data.source_id)).fetchone()
            if not same_room or changed['quantity']!=0 or group_in_room(c,stock_type,data.destination_id,[data.source_id,data.destination_id]):
                raise HTTPException(409,'Группа или модель уже закреплена в целевой аудитории; внутри аудитории можно перенести только весь остаток в другую ячейку')
            c.execute('DELETE FROM balances WHERE stock_type_id=%s AND location_id=%s AND quantity=0',(stock_type,data.source_id))
        c.execute("INSERT INTO balances(stock_type_id,location_id,quantity) VALUES (%s,%s,%s) ON CONFLICT(stock_type_id,location_id) DO UPDATE SET quantity=balances.quantity+excluded.quantity",(stock_type,data.destination_id,data.quantity))
        c.execute("INSERT INTO operations(kind,stock_type_id,location_id,quantity,note) VALUES ('move',%s,%s,%s,%s)",
            (stock_type,data.destination_id,data.quantity,f"Из: {paths[data.source_id]} → в: {paths[data.destination_id]}"))
    return {'ok': True}

@app.patch('/api/admin/models/{model_id}')
def rename_model(model_id: int, data: Rename, request: Request):
    admin(request)
    name = data.name.strip()
    if not name: raise HTTPException(400, 'Укажите название модели')
    try:
        with db() as c:
            old = c.execute('SELECT name FROM models WHERE id=%s FOR UPDATE', (model_id,)).fetchone()
            if not old: raise HTTPException(404, 'Модель не найдена')
            if old['name'] != name:
                c.execute('UPDATE models SET name=%s WHERE id=%s', (name,model_id))
                c.execute('UPDATE stock_types SET name=%s WHERE model_id=%s', (name,model_id))
                c.execute("INSERT INTO operations(kind,issued_model_id,quantity,note) VALUES ('rename_model',%s,0,%s)",
                    (model_id, f"Переименование модели: {old['name']} → {name}"))
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, 'Модель с таким названием уже существует')
    return {'ok': True}

@app.get('/api/admin/history')
def history(request: Request, page: int = 1, limit: int = 20):
    admin(request)
    if page < 1 or limit not in (10, 20, 50): raise HTTPException(400, 'Неверные параметры страницы')
    with db() as c:
        total = c.execute("SELECT count(*) AS n FROM operations WHERE kind <> 'stock_baseline'").fetchone()['n']
        rows = c.execute('''SELECT o.*,r.name AS returned_model,coalesce(recorded.name,st.name,i.name) AS issued_model,l.name AS location FROM operations o LEFT JOIN models r ON r.id=o.returned_model_id LEFT JOIN models i ON i.id=o.issued_model_id LEFT JOIN stock_types recorded ON recorded.id=o.stock_type_id LEFT JOIN stock_types st ON st.group_id=i.group_id OR st.model_id=i.id LEFT JOIN locations l ON l.id=o.location_id WHERE o.kind <> 'stock_baseline' ORDER BY o.id DESC LIMIT %s OFFSET %s''', (limit,(page-1)*limit)).fetchall()
        return {'items': rows, 'total': total, 'page': page, 'limit': limit}

@app.get('/api/admin/balances')
def balances(request: Request):
    admin(request)
    with db() as c: return c.execute('''SELECT st.id AS stock_type_id,l.id AS location_id,st.name AS model,st.name AS group_name,a.name AS auditorium,ca.name AS cabinet,s.name AS shelf,l.name AS cell,b.quantity FROM balances b JOIN stock_types st ON st.id=b.stock_type_id JOIN locations l ON l.id=b.location_id JOIN locations s ON s.id=l.parent_id JOIN locations ca ON ca.id=s.parent_id JOIN locations a ON a.id=ca.parent_id WHERE l.active AND s.active AND ca.active AND a.active AND NOT s.is_refill AND NOT l.is_refill AND st.active ORDER BY a.sort_order,a.id,ca.sort_order,ca.id,s.sort_order,s.id,l.sort_order,l.id,st.name''').fetchall()

@app.get('/api/admin/summary')
def summary(request: Request):
    admin(request)
    with db() as c: return c.execute('''SELECT st.id,st.name,coalesce(sum(b.quantity) FILTER (WHERE a.id IS NOT NULL),0) AS quantity,count(a.id) AS cells FROM stock_types st LEFT JOIN balances b ON b.stock_type_id=st.id LEFT JOIN locations l ON l.id=b.location_id AND l.active LEFT JOIN locations s ON s.id=l.parent_id AND s.active AND NOT s.is_refill AND NOT l.is_refill LEFT JOIN locations ca ON ca.id=s.parent_id AND ca.active LEFT JOIN locations a ON a.id=ca.parent_id AND a.active GROUP BY st.id HAVING st.active AND (st.model_id IS NOT NULL OR EXISTS (SELECT 1 FROM models member WHERE member.group_id=st.group_id AND member.active)) ORDER BY st.name''').fetchall()

@app.get('/api/admin/refill-balances')
def refill_balances(request: Request):
    admin(request)
    with db() as c: return c.execute('''SELECT m.name,l.name AS shelf,r.quantity FROM refill_balances r JOIN models m ON m.id=r.model_id JOIN locations l ON l.id=r.location_id WHERE r.quantity>0 ORDER BY m.name''').fetchall()

@app.get('/api/admin/refill-shipments')
def refill_shipments(request: Request):
    admin(request)
    with db() as c:
        return c.execute('''SELECT s.id,s.shipped_at,i.name,i.quantity
            FROM refill_shipments s JOIN refill_shipment_items i ON i.shipment_id=s.id
            ORDER BY s.shipped_at DESC,s.id DESC,i.name''').fetchall()

@app.post('/api/admin/refill-shipments')
def ship_refills(request: Request):
    admin(request)
    with db() as c:
        c.execute('SELECT pg_advisory_xact_lock(48321, 1)')
        # Serialize with returns, including inserts for models not yet in the table.
        c.execute('LOCK TABLE refill_balances IN SHARE ROW EXCLUSIVE MODE')
        items = c.execute('''SELECT coalesce(g.name,m.name) AS name,sum(r.quantity) AS quantity
            FROM refill_balances r JOIN models m ON m.id=r.model_id
            LEFT JOIN groups g ON g.id=m.group_id
            WHERE r.quantity>0
            GROUP BY m.group_id, CASE WHEN m.group_id IS NULL THEN m.id END, coalesce(g.name,m.name)
            ORDER BY name''').fetchall()
        if not items:
            raise HTTPException(409, 'Нет пустых картриджей для отгрузки')
        shipment = c.execute('INSERT INTO refill_shipments DEFAULT VALUES RETURNING id').fetchone()
        record_stock_baseline(c)
        for item in items:
            c.execute('INSERT INTO refill_shipment_items(shipment_id,name,quantity) VALUES (%s,%s,%s)',
                      (shipment['id'],item['name'],item['quantity']))
        c.execute('UPDATE refill_balances SET quantity=0 WHERE quantity>0')
        c.execute("INSERT INTO operations(kind,quantity,note) VALUES ('refill_shipment',%s,%s)",
                  (sum(item['quantity'] for item in items),f"Отгрузка №{shipment['id']} на заправку"))
    return {'ok': True, 'id': shipment['id']}

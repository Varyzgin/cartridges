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
        c.execute('ALTER TABLE models ADD COLUMN IF NOT EXISTS active BOOLEAN NOT NULL DEFAULT TRUE')
        c.execute('ALTER TABLE stock_types ADD COLUMN IF NOT EXISTS active BOOLEAN NOT NULL DEFAULT TRUE')
        c.execute('ALTER TABLE locations ADD COLUMN IF NOT EXISTS sort_order INTEGER NOT NULL DEFAULT 0')
        c.execute('ALTER TABLE locations ADD COLUMN IF NOT EXISTS width_weight DOUBLE PRECISION NOT NULL DEFAULT 1')
        c.execute('ALTER TABLE locations ADD COLUMN IF NOT EXISTS is_refill BOOLEAN NOT NULL DEFAULT FALSE')
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS unique_room_name ON locations (lower(btrim(name))) WHERE kind='auditorium' AND active")
        c.execute('CREATE UNIQUE INDEX IF NOT EXISTS one_refill_shelf ON locations (is_refill) WHERE is_refill')
        c.execute('CREATE TABLE IF NOT EXISTS refill_balances (model_id INTEGER NOT NULL REFERENCES models(id), shelf_id INTEGER NOT NULL REFERENCES locations(id), quantity INTEGER NOT NULL CHECK(quantity >= 0), PRIMARY KEY(model_id,shelf_id))')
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

@app.get('/api/overview')
def overview():
    with db() as c:
        return c.execute('''SELECT st.id,st.name,coalesce(sum(b.quantity) FILTER (WHERE a.id IS NOT NULL),0) AS quantity
            FROM stock_types st LEFT JOIN balances b ON b.stock_type_id=st.id
            LEFT JOIN locations l ON l.id=b.location_id AND l.active
            LEFT JOIN locations s ON s.id=l.parent_id AND s.active AND NOT s.is_refill
            LEFT JOIN locations ca ON ca.id=s.parent_id AND ca.active
            LEFT JOIN locations a ON a.id=ca.parent_id AND a.active
            GROUP BY st.id HAVING st.active AND (st.model_id IS NOT NULL OR EXISTS (SELECT 1 FROM models member WHERE member.group_id=st.group_id AND member.active)) ORDER BY st.name''').fetchall()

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
          WHERE selected.id=%s AND selected.active AND b.quantity>0 AND l.active AND s.active AND cab.active AND a.active AND NOT s.is_refill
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

@app.post('/api/operations')
def operate(data: Operation):
    if data.kind not in ('return', 'issue', 'replace') or not all(x.strip() for x in (data.person,data.department,data.room)):
        raise HTTPException(400, 'Проверьте поля и тип операции')
    if data.kind in ('return','replace') and not data.returned_model_id:
        raise HTTPException(400, 'Выберите сдаваемый картридж')
    if data.kind in ('issue','replace') and (not data.issued_model_id or not data.location_id):
        raise HTTPException(400, 'Выберите картридж и место выдачи')
    with db() as c:
        if data.auditorium_id is not None:
            if not c.execute("SELECT 1 FROM locations WHERE id=%s AND kind='auditorium' AND active",(data.auditorium_id,)).fetchone():
                raise HTTPException(400,'Аудитория в адресе не найдена')
            if data.kind in ('issue','replace') and not c.execute("SELECT 1 FROM locations l JOIN locations s ON s.id=l.parent_id JOIN locations ca ON ca.id=s.parent_id WHERE l.id=%s AND ca.parent_id=%s",(data.location_id,data.auditorium_id)).fetchone():
                raise HTTPException(400,'Выберите ячейку в аудитории этой формы')
        requested_model = data.returned_model_id if data.kind in ('return', 'replace') else data.issued_model_id
        stock_type = c.execute('''SELECT st.id FROM stock_types st JOIN models m ON st.active AND (st.group_id=m.group_id OR st.model_id=m.id) WHERE m.id=%s AND m.active''', (requested_model,)).fetchone()
        if not stock_type: raise HTTPException(400, 'Модель не найдена')
        if not c.execute("""SELECT 1 FROM balances b JOIN locations l ON l.id=b.location_id JOIN locations s ON s.id=l.parent_id JOIN locations ca ON ca.id=s.parent_id JOIN locations a ON a.id=ca.parent_id WHERE b.stock_type_id=%s AND l.active AND s.active AND ca.active AND a.active AND NOT s.is_refill LIMIT 1""", (stock_type['id'],)).fetchone():
            raise HTTPException(409, 'Для этой группы не назначена ячейка. Обратитесь в IT.')
        if data.kind in ('return', 'replace'):
            refill = c.execute("SELECT s.id, ca.parent_id AS auditorium_id FROM locations s JOIN locations ca ON ca.id=s.parent_id WHERE s.kind='shelf' AND s.active AND s.is_refill FOR UPDATE OF s").fetchone()
            if not refill: raise HTTPException(409, 'IT-отдел ещё не назначил полку для заправки. Обратитесь в IT.')
            if data.auditorium_id is not None and refill['auditorium_id'] != data.auditorium_id:
                raise HTTPException(409, 'Полка сдачи находится в другой аудитории. Обратитесь в IT.')
        if data.kind == 'replace':
            ok = c.execute('SELECT 1 FROM models a JOIN models b ON a.id=b.id OR (a.group_id IS NOT NULL AND a.group_id=b.group_id) WHERE a.id=%s AND b.id=%s', (data.returned_model_id,data.issued_model_id)).fetchone()
            if not ok: raise HTTPException(400, 'Модели не входят в одну группу замены')
        if data.kind in ('issue','replace'):
            result = c.execute('''UPDATE balances SET quantity=quantity-1 WHERE stock_type_id=(SELECT st.id FROM stock_types st JOIN models m ON st.active AND (st.group_id=m.group_id OR st.model_id=m.id) WHERE m.id=%s AND m.active) AND location_id=%s AND quantity>0
              AND EXISTS (SELECT 1 FROM locations l JOIN locations s ON s.id=l.parent_id JOIN locations ca ON ca.id=s.parent_id JOIN locations a ON a.id=ca.parent_id WHERE l.id=balances.location_id AND l.active AND s.active AND ca.active AND a.active AND NOT s.is_refill) RETURNING quantity''', (data.issued_model_id,data.location_id)).fetchone()
            if not result: raise HTTPException(409, 'Картридж уже недоступен. Обновите варианты.')
        if data.kind in ('return','replace'):
            c.execute('''INSERT INTO refill_balances(model_id,shelf_id,quantity) VALUES (%s,%s,1)
                ON CONFLICT(model_id,shelf_id) DO UPDATE SET quantity=refill_balances.quantity+1''', (data.returned_model_id,refill['id']))
        c.execute('INSERT INTO operations(kind,person,department,room,returned_model_id,stock_type_id,location_id) VALUES (%s,%s,%s,%s,%s,%s,%s)', (data.kind,data.person.strip(),data.department.strip(),data.room.strip(),data.returned_model_id if data.kind != 'issue' else None,stock_type['id'] if data.kind != 'return' else None,data.location_id if data.kind != 'return' else None))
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

@app.post('/api/admin/refill-shelf/{location_id}')
def designate_refill_shelf(location_id: int, request: Request):
    admin(request)
    with db() as c:
        c.execute("SELECT pg_advisory_xact_lock(48321, 1)")
        shelf = c.execute("SELECT id,is_refill FROM locations WHERE id=%s AND kind='shelf' AND active FOR UPDATE",(location_id,)).fetchone()
        if not shelf: raise HTTPException(404,'Полка не найдена')
        existing = c.execute('SELECT id FROM locations WHERE is_refill AND id<>%s', (location_id,)).fetchone()
        if existing: raise HTTPException(409,'Полка для заправки уже назначена')
        occupied = c.execute("SELECT 1 FROM balances b JOIN locations l ON l.id=b.location_id WHERE l.parent_id=%s LIMIT 1",(location_id,)).fetchone()
        if occupied: raise HTTPException(409,'Сначала перенесите остатки и назначения ячеек с этой полки')
        c.execute('UPDATE locations SET is_refill=true WHERE id=%s',(location_id,))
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

class Stock(BaseModel):
    model_id: int
    location_id: int
    quantity: int = Field(ge=0, le=100000)
    note: str = Field(min_length=1, max_length=300)

@app.post('/api/admin/stock')
def stock(data: Stock, request: Request):
    admin(request)
    if not data.note.strip(): raise HTTPException(400, 'Укажите причину')
    with db() as c:
        if not c.execute("SELECT 1 FROM locations l JOIN locations s ON s.id=l.parent_id WHERE l.id=%s AND l.kind='cell' AND l.active AND s.active AND NOT s.is_refill",(data.location_id,)).fetchone(): raise HTTPException(400,'Выберите обычную ячейку для готовых картриджей')
        if not c.execute('SELECT 1 FROM models WHERE id=%s AND active',(data.model_id,)).fetchone(): raise HTTPException(400,'Модель не найдена')
        c.execute('SELECT pg_advisory_xact_lock(%s,%s)', (c.execute('SELECT st.id FROM stock_types st JOIN models m ON st.active AND (st.group_id=m.group_id OR st.model_id=m.id) WHERE m.id=%s',(data.model_id,)).fetchone()['id'],data.location_id))
        old=c.execute('SELECT quantity FROM balances WHERE stock_type_id=(SELECT st.id FROM stock_types st JOIN models m ON st.active AND (st.group_id=m.group_id OR st.model_id=m.id) WHERE m.id=%s AND m.active) AND location_id=%s FOR UPDATE',(data.model_id,data.location_id)).fetchone()
        before=old['quantity'] if old else 0
        c.execute('INSERT INTO balances(stock_type_id,location_id,quantity) VALUES ((SELECT st.id FROM stock_types st JOIN models m ON st.active AND (st.group_id=m.group_id OR st.model_id=m.id) WHERE m.id=%s AND m.active),%s,%s) ON CONFLICT(stock_type_id,location_id) DO UPDATE SET quantity=excluded.quantity',(data.model_id,data.location_id,data.quantity))
        c.execute("INSERT INTO operations(kind,issued_model_id,location_id,quantity,note) VALUES ('adjustment',%s,%s,%s,%s)",(data.model_id,data.location_id,abs(data.quantity-before),f'{before} → {data.quantity}: {data.note.strip()}'))
    return {'ok':True}

class MoveStock(BaseModel):
    model_id: int
    source_id: int
    destination_id: int
    quantity: int = Field(ge=1, le=100000)

@app.post('/api/admin/stock/move')
def move_stock(data: MoveStock, request: Request):
    admin(request)
    if data.source_id == data.destination_id:
        raise HTTPException(400, 'Выберите другую ячейку назначения')
    with db() as c:
        if not c.execute('SELECT 1 FROM models WHERE id=%s AND active',(data.model_id,)).fetchone(): raise HTTPException(400,'Модель не найдена')
        # Match the locking used by stock corrections and order locks consistently.
        for location_id in sorted((data.source_id, data.destination_id)):
            c.execute('SELECT pg_advisory_xact_lock(%s,%s)', (c.execute('SELECT st.id FROM stock_types st JOIN models m ON st.active AND (st.group_id=m.group_id OR st.model_id=m.id) WHERE m.id=%s',(data.model_id,)).fetchone()['id'], location_id))
        places = c.execute('''SELECT l.id, concat_ws(' → ', a.name, ca.name, s.name, l.name) AS path
            FROM locations l JOIN locations s ON s.id=l.parent_id
            JOIN locations ca ON ca.id=s.parent_id JOIN locations a ON a.id=ca.parent_id
            WHERE l.id IN (%s,%s) AND l.kind='cell' AND l.active AND s.active AND ca.active AND a.active AND NOT s.is_refill''',
            (data.source_id, data.destination_id)).fetchall()
        paths = {p['id']: p['path'] for p in places}
        if len(paths) != 2: raise HTTPException(400, 'Выберите две доступные ячейки')
        changed = c.execute('''UPDATE balances SET quantity=quantity-%s
            WHERE stock_type_id=(SELECT st.id FROM stock_types st JOIN models m ON st.active AND (st.group_id=m.group_id OR st.model_id=m.id) WHERE m.id=%s AND m.active) AND location_id=%s AND quantity >= %s RETURNING quantity''',
            (data.quantity,data.model_id,data.source_id,data.quantity)).fetchone()
        if not changed: raise HTTPException(409, 'Недостаточно картриджей в исходной ячейке. Обновите данные.')
        c.execute('''INSERT INTO balances(stock_type_id,location_id,quantity) VALUES ((SELECT st.id FROM stock_types st JOIN models m ON st.active AND (st.group_id=m.group_id OR st.model_id=m.id) WHERE m.id=%s AND m.active),%s,%s)
            ON CONFLICT(stock_type_id,location_id) DO UPDATE SET quantity=balances.quantity+excluded.quantity''',
            (data.model_id,data.destination_id,data.quantity))
        c.execute("INSERT INTO operations(kind,issued_model_id,location_id,quantity,note) VALUES ('move',%s,%s,%s,%s)",
            (data.model_id,data.destination_id,data.quantity,f"Из: {paths[data.source_id]} → в: {paths[data.destination_id]}"))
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
        total = c.execute('SELECT count(*) AS n FROM operations').fetchone()['n']
        rows = c.execute('''SELECT o.*,r.name AS returned_model,coalesce(recorded.name,st.name,i.name) AS issued_model,l.name AS location FROM operations o LEFT JOIN models r ON r.id=o.returned_model_id LEFT JOIN models i ON i.id=o.issued_model_id LEFT JOIN stock_types recorded ON recorded.id=o.stock_type_id LEFT JOIN stock_types st ON st.group_id=i.group_id OR st.model_id=i.id LEFT JOIN locations l ON l.id=o.location_id ORDER BY o.id DESC LIMIT %s OFFSET %s''', (limit,(page-1)*limit)).fetchall()
        return {'items': rows, 'total': total, 'page': page, 'limit': limit}

@app.get('/api/admin/balances')
def balances(request: Request):
    admin(request)
    with db() as c: return c.execute('''SELECT st.id AS stock_type_id,l.id AS location_id,st.name AS model,st.name AS group_name,a.name AS auditorium,ca.name AS cabinet,s.name AS shelf,l.name AS cell,b.quantity FROM balances b JOIN stock_types st ON st.id=b.stock_type_id JOIN locations l ON l.id=b.location_id JOIN locations s ON s.id=l.parent_id JOIN locations ca ON ca.id=s.parent_id JOIN locations a ON a.id=ca.parent_id WHERE l.active AND s.active AND ca.active AND a.active AND NOT s.is_refill AND st.active ORDER BY a.sort_order,a.id,ca.sort_order,ca.id,s.sort_order,s.id,l.sort_order,l.id,st.name''').fetchall()

@app.get('/api/admin/summary')
def summary(request: Request):
    admin(request)
    with db() as c: return c.execute('''SELECT st.id,st.name,coalesce(sum(b.quantity) FILTER (WHERE a.id IS NOT NULL),0) AS quantity,count(a.id) AS cells FROM stock_types st LEFT JOIN balances b ON b.stock_type_id=st.id LEFT JOIN locations l ON l.id=b.location_id AND l.active LEFT JOIN locations s ON s.id=l.parent_id AND s.active AND NOT s.is_refill LEFT JOIN locations ca ON ca.id=s.parent_id AND ca.active LEFT JOIN locations a ON a.id=ca.parent_id AND a.active GROUP BY st.id HAVING st.active AND (st.model_id IS NOT NULL OR EXISTS (SELECT 1 FROM models member WHERE member.group_id=st.group_id AND member.active)) ORDER BY st.name''').fetchall()

@app.get('/api/admin/refill-balances')
def refill_balances(request: Request):
    admin(request)
    with db() as c: return c.execute('''SELECT m.name,l.name AS shelf,r.quantity FROM refill_balances r JOIN models m ON m.id=r.model_id JOIN locations l ON l.id=r.shelf_id WHERE r.quantity>0 ORDER BY m.name''').fetchall()

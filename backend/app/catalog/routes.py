from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
import psycopg


class NewCatalogItem(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    models: list[str] = Field(default_factory=list, max_length=100)


class GroupSelection(BaseModel):
    name: str | None = Field(default=None, max_length=150)
    model_ids: list[int] = Field(min_length=1, max_length=100)
    group_id: int | None = None


class ModelGroup(BaseModel):
    group_id: int | None = None


def change_model(c, model_id, target, remove):
    # Block stock writes until classification and its balance checks complete.
    c.execute('LOCK TABLE balances IN SHARE ROW EXCLUSIVE MODE')
    model = c.execute('SELECT id,name,group_id FROM models WHERE id=%s AND active FOR UPDATE', (model_id,)).fetchone()
    if not model: raise HTTPException(404, 'Модель не найдена')
    old = model['group_id']
    if not remove and target == old: return
    if target is not None and not c.execute('SELECT 1 FROM groups WHERE id=%s', (target,)).fetchone():
        raise HTTPException(404, 'Группа не найдена')
    if old is not None:
        count = c.execute('SELECT count(*) AS n FROM models WHERE group_id=%s AND active', (old,)).fetchone()['n']
        if count == 1 and c.execute('SELECT 1 FROM balances b JOIN stock_types st ON st.id=b.stock_type_id WHERE st.group_id=%s AND b.quantity>0', (old,)).fetchone():
            raise HTTPException(409, 'Это последняя модель группы с остатком. Сначала распределите остаток группы.')
    else:
        if c.execute('SELECT 1 FROM balances b JOIN stock_types st ON st.id=b.stock_type_id WHERE st.model_id=%s AND b.quantity>0', (model_id,)).fetchone():
            raise HTTPException(409, 'У отдельной модели есть остаток. Сначала перенесите или скорректируйте его.')
        c.execute('DELETE FROM balances WHERE stock_type_id IN (SELECT id FROM stock_types WHERE model_id=%s) AND quantity=0', (model_id,))
        c.execute('UPDATE stock_types SET active=false WHERE model_id=%s', (model_id,))
    if remove:
        c.execute('UPDATE models SET active=false WHERE id=%s', (model_id,))
    else:
        c.execute('UPDATE models SET group_id=%s WHERE id=%s', (target,model_id))
        if target is None:
            c.execute('INSERT INTO stock_types(name,model_id,active) VALUES (%s,%s,true) ON CONFLICT(model_id) DO UPDATE SET active=true,name=excluded.name', (model['name'],model_id))
    c.execute("INSERT INTO operations(kind,issued_model_id,quantity,note) VALUES (%s,%s,0,%s)",
              ('catalog_change',model_id,'Модель удалена из справочника' if remove else 'Изменена группа модели'))


def catalog_router(db, require_admin):
    router = APIRouter(prefix='/api/admin/catalog')

    @router.get('/groups')
    def groups(request: Request):
        require_admin(request)
        with db() as c:
            return c.execute('SELECT id,name FROM groups ORDER BY name').fetchall()

    @router.patch('/groups/{group_id}')
    def rename_group(group_id: int, data: NewCatalogItem, request: Request):
        require_admin(request)
        name=data.name.strip()
        if not name: raise HTTPException(400, 'Укажите название группы')
        try:
            with db() as c:
                if not c.execute('UPDATE groups SET name=%s WHERE id=%s RETURNING id',(name,group_id)).fetchone(): raise HTTPException(404, 'Группа не найдена')
                c.execute('UPDATE stock_types SET name=%s WHERE group_id=%s',(name,group_id))
        except psycopg.errors.UniqueViolation: raise HTTPException(409, 'Группа с таким названием уже существует')
        return {'ok':True}

    @router.post('/groups')
    def create_group(data: NewCatalogItem, request: Request):
        require_admin(request)
        name = data.name.strip()
        names = [item.strip() for item in data.models]
        if not name or len(names) < 1 or any(not item or len(item) > 150 for item in names):
            raise HTTPException(400, 'Укажите название группы и хотя бы одну модель')
        if len({item.casefold() for item in names}) != len(names):
            raise HTTPException(400, 'Названия моделей повторяются')
        try:
            with db() as c:
                group = c.execute('INSERT INTO groups(name) VALUES (%s) RETURNING id', (name,)).fetchone()
                for item in names:
                    c.execute('INSERT INTO models(name,group_id) VALUES (%s,%s)', (item, group['id']))
                c.execute('INSERT INTO stock_types(name,group_id) VALUES (%s,%s)', (name, group['id']))
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409, 'Группа или модель с таким названием уже существует')
        return {'ok': True}

    @router.post('/assign')
    def assign_selected(data: GroupSelection, request: Request):
        require_admin(request)
        ids = sorted(set(data.model_ids))
        if len(ids) != len(data.model_ids): raise HTTPException(400, 'Модель выбрана повторно')
        if data.group_id is None and (not data.name or not data.name.strip() or len(ids) < 1):
            raise HTTPException(400, 'Укажите название и выберите хотя бы одну модель')
        try:
            with db() as c:
                c.execute('LOCK TABLE balances IN SHARE ROW EXCLUSIVE MODE')
                rows = c.execute('SELECT id,group_id FROM models WHERE id=ANY(%s) AND active ORDER BY id FOR UPDATE', (ids,)).fetchall()
                if len(rows) != len(ids): raise HTTPException(409, 'Список моделей изменился. Обновите страницу.')
                if any(row['group_id'] is not None for row in rows):
                    raise HTTPException(409, 'Выберите только модели без группы. Сначала исключите модель из прежней группы.')
                if data.group_id is None:
                    group = c.execute('INSERT INTO groups(name) VALUES (%s) RETURNING id', (data.name.strip(),)).fetchone()
                    group_id = group['id']
                    c.execute('INSERT INTO stock_types(name,group_id) VALUES (%s,%s)', (data.name.strip(),group_id))
                else:
                    group_id = data.group_id
                    if not c.execute('SELECT 1 FROM groups WHERE id=%s', (group_id,)).fetchone(): raise HTTPException(404, 'Группа не найдена')
                for model_id in ids:
                    change_model(c, model_id, group_id, False)
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409, 'Группа с таким названием уже существует')
        return {'ok': True}

    @router.post('/models')
    def create_model(data: NewCatalogItem, request: Request, group_id: int | None = None):
        require_admin(request)
        name = data.name.strip()
        if not name: raise HTTPException(400, 'Укажите название модели')
        try:
            with db() as c:
                if group_id is not None and not c.execute('SELECT 1 FROM groups WHERE id=%s', (group_id,)).fetchone():
                    raise HTTPException(404, 'Группа не найдена')
                model = c.execute('INSERT INTO models(name,group_id) VALUES (%s,%s) RETURNING id', (name,group_id)).fetchone()
                if group_id is None:
                    c.execute('INSERT INTO stock_types(name,model_id) VALUES (%s,%s)', (name,model['id']))
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409, 'Модель с таким названием уже существует')
        return {'ok': True}

    @router.patch('/models/{model_id}/group')
    def move_model(model_id: int, data: ModelGroup, request: Request):
        require_admin(request)
        with db() as c:
            change_model(c, model_id, data.group_id, False)
        return {'ok': True}

    @router.delete('/models/{model_id}')
    def delete_model(model_id: int, request: Request):
        require_admin(request)
        with db() as c:
            change_model(c, model_id, None, True)
        return {'ok': True}

    return router

const $=id=>document.getElementById(id);let locations=[],models=[],stockTypes=[],balances=[],currentRoom=null,selectedCell=null,draggedRoom=null;
async function api(url,opts){let r=await fetch(url,opts);let d=await r.json();if(!r.ok)throw Error(d.detail||'Ошибка запроса');return d}
function send(url,data,method='POST'){return api(url,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})}
function msg(t,error=false){$('message').textContent=t;$('message').className=t?'notice'+(error?' error':''):''}
function path(id){let result=[],l=locations.find(x=>x.id===id);while(l){result.unshift(l.name);l=locations.find(x=>x.id===l.parent_id)}return result.join(' → ')}
function children(parent,kind){return locations.filter(x=>x.parent_id===parent&&x.kind===kind)}
function button(text,cls,fn,title){let b=document.createElement('button');b.type='button';b.textContent=text;b.className=cls;b.title=title||text;b.setAttribute('aria-label',title||text);b.onclick=fn;return b}
async function action(fn){try{await fn();await refresh();msg('Изменения сохранены')}catch(e){msg(e.message,true)}}
async function add(kind,parent,after=null,before=null){let names={auditorium:'аудитории',cabinet:'шкафа',shelf:'полки',cell:'ячейки'};let name=prompt('Название '+names[kind]);if(!name||!name.trim())return;await action(async()=>{let x=await send('/api/admin/locations',{kind,name:name.trim(),parent_id:parent,after_id:after,before_id:before});if(kind==='auditorium')currentRoom=x.id})}
function rename(item){let name=prompt('Новое название',item.name);if(!name||!name.trim()||name.trim()===item.name)return;action(()=>send('/api/admin/locations/'+item.id,{name:name.trim()},'PATCH'))}
function deleteLocation(item){
  const kind={auditorium:'аудиторию',cabinet:'шкаф',shelf:'полку',cell:'ячейку'}[item.kind];
  if(!confirm('Удалить '+kind+' «'+item.name+'» и вложенные места? Удаление возможно только без назначенных картриджей.'))return;
  action(()=>api('/api/admin/locations/'+item.id,{method:'DELETE'}));
}
function table(id,headers,rows){let t=$(id);t.replaceChildren();let head=t.createTHead().insertRow();headers.forEach(h=>{let th=document.createElement('th');th.textContent=h;head.append(th)});let body=t.createTBody();rows.forEach(row=>{let tr=body.insertRow();row.forEach(v=>{let td=tr.insertCell();td.textContent=v??'—'})})}
function renderRooms(){let root=$('auditoriums');root.replaceChildren();let rooms=children(null,'auditorium');rooms.forEach(room=>{let tab=document.createElement('div');tab.className='room-tab'+(room.id===currentRoom?' selected':'');tab.draggable=true;tab.title='Перетащите для изменения порядка';tab.addEventListener('dragstart',e=>{draggedRoom=room.id;e.dataTransfer.setData('text/plain',String(room.id));e.dataTransfer.effectAllowed='move'});tab.addEventListener('dragover',e=>e.preventDefault());tab.addEventListener('drop',e=>{e.preventDefault();let ids=rooms.map(x=>x.id), from=ids.indexOf(draggedRoom), to=ids.indexOf(room.id);if(from<0||to<0||from===to)return;ids.splice(to,0,ids.splice(from,1)[0]);action(()=>send('/api/admin/locations/reorder',{ids}))});tab.append(button(room.name,'room-select',()=>{currentRoom=room.id;selectedCell=null;renderRooms();renderShelves()},'Открыть '+room.name));tab.append(button('✎','room-rename',()=>rename(room),'Переименовать '+room.name));tab.append(button('×','location-delete',()=>deleteLocation(room),'Удалить аудиторию '+room.name));root.append(tab)});root.append(button('+','add-room',()=>add('auditorium',null),'Добавить аудиторию'))}
function selectCell(cell){rename(cell)}
let stockSnapshot=[],stockSearchType=null;
function showStockMap(){
  const names={};for(const entry of balances){(names[entry.location_id]??=[]).push(entry.model+': '+entry.quantity+' шт.')}
  for(const id of Object.keys(names))names[id]=names[id].join(' · ');
  stockMap.show({allowed:[...new Set(balances.map(x=>x.location_id))],matches:stockSearchType?balances.filter(x=>x.stock_type_id===stockSearchType).map(x=>x.location_id):null,names,selection:selectedCell});
}
function calculateQuantity(value,base){
  const text=value.replace(/\s+/g,'');
  if(!/^(?:\d+|[+-]\d+)(?:[+-]\d+)*$/.test(text))return null;
  const parts=text.match(/[+-]?\d+/g);let result=/^[+-]/.test(text)?base:0;
  for(const part of parts){const number=Number(part);if(!Number.isSafeInteger(number))return null;result+=number;if(!Number.isSafeInteger(result))return null}
  return result>=0&&result<=100000?result:null;
}
function selectStockCell(cell){
  const entries=balances.filter(x=>x.location_id===cell.id);if(!entries.length){selectedCell=null;stockSnapshot=[];$('stock-form').classList.add('hidden');$('chosen-cell').textContent='Выберите ячейку с назначенными позициями.';showStockMap();msg('В ячейке нет назначенных позиций.',true);return}
  selectedCell=cell.id;stockSnapshot=entries.map(x=>({...x}));$('chosen-cell').textContent='Ячейка: '+path(cell.id);$('note').value='';
  const root=$('stock-lines');root.replaceChildren();for(const entry of stockSnapshot){const row=document.createElement('div');row.className='stock-line';const name=document.createElement('span');name.textContent=entry.model;const input=document.createElement('input');input.type='text';input.inputMode='text';input.required=true;input.autocomplete='off';input.value=String(entry.quantity);input.dataset.stockId=String(entry.stock_type_id);input.setAttribute('aria-label','Количество: '+entry.model);const controls=document.createElement('span');controls.className='quantity-controls';for(const [label,delta] of [['−',-1],['+',1]]){const b=button(label,'quantity-step',()=>{const value=calculateQuantity(input.value,entry.quantity);if(value===null){msg('Введите корректное количество.',true);input.focus();return}input.value=String(Math.max(0,Math.min(100000,value+delta)))},(delta>0?'Увеличить':'Уменьшить')+' количество: '+entry.model);if(delta<0)controls.append(b,input);else controls.append(b)}row.append(name,controls);root.append(row)}
  $('stock-form').classList.remove('hidden');showStockMap();
}
// A single insertion control belongs to each gap in an ordered list.
function insertionGap(kind,parent,before,axis){
  const label={cabinet:'шкаф',shelf:'полка',cell:'ячейка'}[kind];
  const control=button('+ '+label,'insert-gap insert-'+axis,()=>add(kind,parent,null,before?.id??null),'Добавить: '+label);
  if(axis==='horizontal'){const slot=document.createElement('span');slot.className='insert-slot';slot.append(control);return slot}
  return control;
}
function appendOrdered(container,items,kind,parent,axis,renderItem){
  items.forEach(item=>{container.append(insertionGap(kind,parent,item,axis));container.append(renderItem(item))});
  container.append(insertionGap(kind,parent,null,axis));
}
const openCellPickers=new Set(), cellAssignmentQueries=new Map();
function renderShelves(){
  const root=$('shelves');root.replaceChildren();
  if(!currentRoom){root.textContent='Создайте или выберите аудиторию.';return}
  const layout=document.createElement('div');layout.className='cabinet-layout editor-layout';
  appendOrdered(layout,children(currentRoom,'cabinet'),'cabinet',currentRoom,'horizontal',cab=>{
    const box=document.createElement('div');box.className='cabinet';
    const title=document.createElement('div');title.className='cabinet-title';title.append(button(cab.name+' ✎','name-button',()=>rename(cab)),button('×','location-delete',()=>deleteLocation(cab),'Удалить шкаф '+cab.name));box.append(title);
    const shelves=document.createElement('div');shelves.className='editor-shelves';
    appendOrdered(shelves,children(cab.id,'shelf'),'shelf',cab.id,'vertical',shelf=>{
      const row=document.createElement('div');row.className='shelf editor-shelf';
      const head=document.createElement('div');head.className='shelf-head';head.append(button(shelf.name+' ✎','name-button',()=>rename(shelf),'Переименовать полку '+shelf.name),button('×','location-delete',()=>deleteLocation(shelf),'Удалить полку '+shelf.name));row.append(head);
      const content=document.createElement('div');content.className='shelf-content';

      const cells=document.createElement('div');cells.className='cells editor-cells';
      const cellItems=children(shelf.id,'cell');
      appendOrdered(cells,cellItems,'cell',shelf.id,'horizontal',cell=>{
        const tile=document.createElement('div');tile.className='cell'+(selectedCell===cell.id?' cell-selected':'');tile.style.flexBasis='0px';tile.style.flexGrow=cell.width_weight||1;
        const contents=balances.filter(x=>x.location_id===cell.id&&x.quantity>0);
        const assigned=balances.filter(x=>x.location_id===cell.id);const summary=document.createElement('div');summary.className='cell-summary';summary.textContent=cell.is_refill?'На заправку':assigned.length?assigned.map(x=>x.model+': '+x.quantity).join(' · '):'Не назначена';tile.append(summary);
        {
          const details=document.createElement('details');details.className='cell-assignment-picker';details.open=openCellPickers.has(cell.id);details.ontoggle=()=>{if(details.open)openCellPickers.add(cell.id);else openCellPickers.delete(cell.id);scheduleShelfHeights(layout)};const heading=document.createElement('summary');heading.textContent='Группы и модели';details.append(heading);const list=document.createElement('div');list.className='cell-assignment-list';
          const refillLabel=document.createElement('label');refillLabel.className='cell-assignment-option';const refillInput=document.createElement('input');refillInput.type='checkbox';refillInput.checked=cell.is_refill;refillInput.disabled=assigned.length>0;refillInput.onchange=async()=>{const enabled=refillInput.checked;refillInput.disabled=true;openCellPickers.add(cell.id);try{await send('/api/admin/refill-cell/'+cell.id,{enabled});await refresh();msg(enabled?'Ячейка назначена для заправки':'Назначение для заправки снято')}catch(e){msg(e.message,true);refillInput.checked=!enabled;refillInput.disabled=false}};refillLabel.append(refillInput,document.createTextNode('Для заправки'));list.append(refillLabel);
          const usedElsewhere=new Set(balances.filter(b=>{const loc=locations.find(x=>x.id===b.location_id),s=locations.find(x=>x.id===loc?.parent_id);const cabinet=locations.find(x=>x.id===s?.parent_id);return cabinet?.parent_id===currentRoom&&loc.id!==cell.id}).map(x=>x.stock_type_id));
          const assignedIds=new Set(assigned.map(x=>x.stock_type_id)),seen=new Set();const assignedKinds=new Set(models.filter(m=>assignedIds.has(m.stock_type_id)).map(m=>m.group_id!==null?'group':'model'));
          for(const model of models){if(seen.has(model.stock_type_id))continue;seen.add(model.stock_type_id);const kind=model.group_id!==null?'group':'model',checked=assignedIds.has(model.stock_type_id);if(usedElsewhere.has(model.stock_type_id)&&!checked)continue;
            const label=document.createElement('label');label.className='cell-assignment-option';const input=document.createElement('input');input.type='checkbox';input.checked=checked;input.disabled=cell.is_refill||(!checked&&assignedKinds.size>0&&(!assignedKinds.has(kind)||kind==='group')); input.onchange=async()=>{const enabled=input.checked;input.disabled=true;openCellPickers.add(cell.id);try{await send(enabled?'/api/admin/assign-cell':'/api/admin/unassign-cell',{model_id:model.id,location_id:cell.id});await refresh();msg(enabled?'Позиция назначена':'Назначение снято')}catch(e){msg(e.message,true);input.checked=!enabled;input.disabled=false}};const text=document.createElement('span');text.textContent=(kind==='group'?'Группа: ':'Модель: ')+model.stock_name;label.dataset.search=text.textContent.toLocaleLowerCase('ru');label.append(input,text);list.append(label)}
          const search=document.createElement('input');search.type='search';search.className='cell-assignment-search';search.placeholder='Поиск групп и моделей';search.setAttribute('aria-label','Поиск групп и моделей в ячейке '+cell.name);search.value=cellAssignmentQueries.get(cell.id)||'';const filter=()=>{const query=search.value.trim().toLocaleLowerCase('ru');for(const option of list.querySelectorAll('.cell-assignment-option[data-search]'))option.hidden=!option.querySelector('input').checked&&!option.dataset.search.includes(query);scheduleShelfHeights(layout)};search.addEventListener('input',()=>{cellAssignmentQueries.set(cell.id,search.value);filter()});details.append(search,list);filter();tile.append(details);
        }

        tile.append(button('×','location-delete cell-delete',()=>deleteLocation(cell),'Удалить ячейку '+cell.name));tile.append(button(cell.name,'cell-select',()=>selectCell(cell),'Переименовать ячейку '+cell.name));
        return tile;
      });
      const tiles=Array.from(cells.querySelectorAll('.cell'));
      function installEdge(tile,index,side){
        const edge=document.createElement('span');edge.className='cell-edge cell-edge-'+side;edge.title='Потяните границу ячейки';tile.append(edge);
        edge.addEventListener('pointerdown',e=>{
          if(e.button!==0)return;e.preventDefault();e.stopPropagation();
          const otherIndex=side==='left'?index-1:index+1,other=tiles[otherIndex],firstIndex=side==='left'?otherIndex:index;
          const start=e.clientX,initial=tile.getBoundingClientRect().width,otherInitial=other?.getBoundingClientRect().width||0;let moved=false,finalSize=initial;
          edge.setPointerCapture(e.pointerId);
          const move=ev=>{const delta=(ev.clientX-start)*(side==='left'?-1:1);moved ||= Math.abs(delta)>3;const total=initial+otherInitial;finalSize=other?Math.max(total*.1,Math.min(total*.9,initial+delta)):Math.max(1,initial+delta);if(other){const weights=(cellItems[index].width_weight||1)+(cellItems[otherIndex].width_weight||1);tile.style.flexGrow=weights*finalSize/total;other.style.flexGrow=weights*(total-finalSize)/total}else tile.style.flexGrow=Math.max(.9,Math.min(20,(cellItems[index].width_weight||1)*finalSize/initial));scheduleShelfHeights(layout)};
          const cleanup=()=>{edge.removeEventListener('pointermove',move);edge.removeEventListener('pointerup',up);edge.removeEventListener('pointercancel',cancel)};
          const up=ev=>{cleanup();if(!moved)return;const cell=cellItems[index];if(other){const left=cellItems[firstIndex],right=cellItems[firstIndex+1],leftSize=side==='right'?finalSize:initial+otherInitial-finalSize;action(()=>send('/api/admin/locations/'+left.id+'/resize',{right_id:right.id,fraction:leftSize/(initial+otherInitial)}))}else action(()=>send('/api/admin/locations/'+cell.id+'/resize-outer',{width_weight:Math.max(.9,Math.min(20,(cell.width_weight||1)*finalSize/initial)),side}))};
          const cancel=()=>{cleanup();renderShelves()};edge.addEventListener('pointermove',move);edge.addEventListener('pointerup',up);edge.addEventListener('pointercancel',cancel);
        });
      }
      tiles.forEach((tile,index)=>{installEdge(tile,index,'left');installEdge(tile,index,'right')});
      content.append(cells);row.append(content);return row;
    });box.append(shelves);return box;
  });root.append(layout);scheduleShelfHeights(layout);

}
async function refresh(){let [loc,mod,b,types]=await Promise.all([api('/api/locations'),api('/api/models'),api('/api/admin/balances'),api('/api/admin/stock-types')]);locations=loc;models=mod;balances=b;stockTypes=types;let rooms=children(null,'auditorium');if(!rooms.some(r=>r.id===currentRoom))currentRoom=rooms[0]?.id||null;if(selectedCell&&!locations.some(l=>l.id===selectedCell))selectedCell=null;$('chosen-cell').textContent=selectedCell?'Ячейка: '+path(selectedCell):'Выберите ячейку с назначенными позициями.';renderRooms();renderShelves();table('balances',['Группа / модель','Расположение','Количество'],b.map(x=>[x.model,[x.auditorium,x.cabinet,x.shelf,x.cell].join(' → '),x.quantity]));await loadHistory()}
window.addEventListener('resize',()=>{const layout=$('shelves').querySelector('.cabinet-layout');if(layout)scheduleShelfHeights(layout)});
$('shelves').closest('details')?.addEventListener('toggle',()=>{const layout=$('shelves').querySelector('.cabinet-layout');if(layout)scheduleShelfHeights(layout)});
function showAdminTab(tab){for(const [name,panel] of [['catalog','catalog-panel'],['stock','admin-stock'],['stats','stats-panel'],['history','history-panel']]){const active=name===tab;$(panel).classList.toggle('hidden',!active);$('tab-'+name).classList.toggle('active',active);if(active)$('tab-'+name).setAttribute('aria-current','page');else $('tab-'+name).removeAttribute('aria-current')}$(tab==='catalog'?'catalog-panel':tab==='stock'?'admin-stock':tab==='stats'?'stats-panel':'history-panel').querySelectorAll('.cabinet-layout').forEach(scheduleShelfHeights)}
for(const tab of ['catalog','stock','stats','history'])$('tab-'+tab).onclick=()=>showAdminTab(tab);
let historyPage=1,historyTotal=0;
async function loadHistory(){let limit=Number($('history-limit').value),h=await api(`/api/admin/history?page=${historyPage}&limit=${limit}`);historyTotal=h.total;table('history',['Дата','Действие','Сотрудник / отделение / кабинет','Сдано','Выдано','Ячейка','Примечание'],h.items.map(x=>[new Date(x.created_at).toLocaleString('ru-RU'),({issue:'Выдача',return:'Сдача',replace:'Замена',adjustment:'Корректировка',move:'Перемещение',rename_model:'Переименование модели',catalog_change:'Изменение справочника',refill_shipment:'Отгрузка на заправку'})[x.kind], [x.person,x.department,x.room].filter(Boolean).join(' / '),x.returned_model,x.issued_model,x.location,x.note]));$('history-page').textContent=`Страница ${historyPage} из ${Math.max(1,Math.ceil(historyTotal/limit))}`;$('history-prev').disabled=historyPage<=1;$('history-next').disabled=historyPage*limit>=historyTotal}
$('history-prev').onclick=()=>{historyPage--;loadHistory()};$('history-next').onclick=()=>{historyPage++;loadHistory()};$('history-limit').onchange=()=>{historyPage=1;loadHistory()};
let catalogGroups=[],selectedModels=new Set();
function renderCatalog(){
 const list=$('catalog-models');list.replaceChildren();
 for(const model of [...models].sort((a,b)=>Number(a.group_id!==null)-Number(b.group_id!==null)||a.name.localeCompare(b.name,'ru'))){const row=document.createElement('div');row.className='catalog-row';const label=document.createElement('label');label.className='catalog-model-label';const checkbox=document.createElement('input');checkbox.type='checkbox';checkbox.disabled=model.group_id!==null;checkbox.checked=selectedModels.has(model.id);checkbox.onchange=()=>{if(checkbox.checked)selectedModels.add(model.id);else selectedModels.delete(model.id)};const name=document.createElement('span');name.textContent=model.name;label.append(checkbox,name);row.append(label);const state=document.createElement('small');state.textContent=model.group_name?'Группа: '+model.group_name:'Без группы';row.append(state);const edit=button('✎','catalog-icon',async()=>{let value=prompt('Новое название модели',model.name);if(!value||!value.trim()||value.trim()===model.name)return;try{await send('/api/admin/models/'+model.id,{name:value.trim()},'PATCH');await refresh();await refreshCatalog();msg('Модель переименована')}catch(e){msg(e.message,true)}},'Переименовать '+model.name);const del=button('×','catalog-icon catalog-delete',async()=>{if(!confirm('Удалить модель «'+model.name+'» из справочника? История сохранится.'))return;try{await api('/api/admin/catalog/models/'+model.id,{method:'DELETE'});selectedModels.delete(model.id);await refresh();await refreshCatalog();msg('Модель удалена')}catch(e){msg(e.message,true)}},'Удалить '+model.name);row.append(edit,del);list.append(row)}
 if(!models.length)list.textContent='Моделей пока нет.';
 const groups=$('catalog-groups');groups.replaceChildren();for(const group of catalogGroups){const box=document.createElement('div');box.className='catalog-group';const title=document.createElement('strong');title.textContent=group.name;box.append(title,button('✎','catalog-icon',async()=>{let name=prompt('Новое название группы',group.name);if(!name||!name.trim()||name.trim()===group.name)return;try{await send('/api/admin/catalog/groups/'+group.id,{name:name.trim()},'PATCH');await refresh();await refreshCatalog();msg('Группа переименована')}catch(e){msg(e.message,true)}},'Переименовать группу '+group.name));const members=models.filter(m=>m.group_id===group.id);if(!members.length){const empty=document.createElement('p');empty.className='muted';empty.textContent='Нет моделей';box.append(empty)}for(const m of members){const row=document.createElement('div');row.className='group-member';const name=document.createElement('span');name.textContent=m.name;row.append(name,button('Исключить','catalog-remove',async()=>{if(!confirm('Исключить «'+m.name+'» из группы? Остаток останется в группе.'))return;try{await send('/api/admin/catalog/models/'+m.id+'/group',{group_id:null},'PATCH');await refresh();await refreshCatalog();msg('Модель исключена из группы')}catch(e){msg(e.message,true)}}));box.append(row)}groups.append(box)}if(!catalogGroups.length)groups.textContent='Групп пока нет.';
}
async function refreshCatalog(){catalogGroups=await api('/api/admin/catalog/groups');selectedModels=new Set([...selectedModels].filter(id=>models.some(m=>m.id===id&&m.group_id===null)));const select=$('assign-group'),previous=select.value;select.replaceChildren(new Option('Выберите группу',''));catalogGroups.forEach(g=>select.add(new Option(g.name,String(g.id))));select.value=catalogGroups.some(g=>String(g.id)===previous)?previous:'';renderCatalog()}
$('new-model-form').onsubmit=async e=>{e.preventDefault();try{await send('/api/admin/catalog/models',{name:$('new-model-name').value});e.target.reset();await refresh();await refreshCatalog();msg('Модель добавлена')}catch(err){msg(err.message,true)}};
$('group-form').onsubmit=async e=>{e.preventDefault();if(selectedModels.size<1){msg('Выберите хотя бы одну модель без группы.',true);return}try{await send('/api/admin/catalog/assign',{name:$('group-name').value,model_ids:[...selectedModels]});selectedModels.clear();e.target.reset();await refresh();await refreshCatalog();msg('Группа создана')}catch(err){msg(err.message,true)}};
$('assign-selected').onclick=async()=>{if(!selectedModels.size){msg('Отметьте модели без группы.',true);return}let id=$('assign-group').value;if(!id){msg('Выберите группу.',true);return}try{await send('/api/admin/catalog/assign',{group_id:Number(id),model_ids:[...selectedModels]});selectedModels.clear();await refresh();await refreshCatalog();msg('Модели добавлены в группу')}catch(e){msg(e.message,true)}};
async function start(){try{await refresh();await refreshCatalog();$('login').classList.add('hidden');$('dashboard').classList.remove('hidden');const layout=$('shelves').querySelector('.cabinet-layout');if(layout)scheduleShelfHeights(layout)}catch(e){if(!e.message.includes('вход'))msg(e.message,true)}}
$('login-form').onsubmit=async e=>{e.preventDefault();try{await send('/api/login',{password:$('password').value});$('password').value='';await start();msg('')}catch(e){msg(e.message,true)}};
$('logout').onclick=async()=>{await send('/api/logout',{});$('dashboard').classList.add('hidden');$('login').classList.remove('hidden');msg('')};
let stockBusy=false;
const stockMap=locationMap($('stock-map'),()=>locations,cell=>{if(!stockBusy)selectStockCell(cell)});
const stockSearch=modelAutocomplete($('stock-search'),$('stock-search-options'),()=>stockTypes.map(x=>({name:x.name,stockId:x.id})),item=>{stockSearchType=item?.stockId||null;selectedCell=null;$('stock-form').classList.add('hidden');$('chosen-cell').textContent='Выберите ячейку с назначенными позициями.';showStockMap()});
$('stock-form').onsubmit=async e=>{
  e.preventDefault();if(stockBusy||!selectedCell)return;
  const items=[];for(const entry of stockSnapshot){const input=[...$('stock-lines').querySelectorAll('input')].find(x=>Number(x.dataset.stockId)===entry.stock_type_id),quantity=calculateQuantity(input.value,entry.quantity);if(quantity===null){msg('Для «'+entry.model+'» введите целое число, например 4, +4 или 2 + 4. Результат должен быть от 0 до 100000.',true);input.focus();return}items.push({stock_type_id:entry.stock_type_id,quantity,expected_quantity:entry.quantity})}
  stockBusy=true;$('stock-confirm').disabled=true;
  try{await send('/api/admin/stock/cell',{location_id:selectedCell,items,note:$('note').value});selectedCell=null;stockSnapshot=[];$('stock-form').classList.add('hidden');$('note').value='';await refresh();$('chosen-cell').textContent='Выберите ячейку с назначенными позициями.';msg('Остатки сохранены')}
  catch(err){msg(err.message,true);if(err.message.includes('изменились')){selectedCell=null;stockSnapshot=[];$('stock-form').classList.add('hidden');try{await refresh()}catch(refreshError){msg(refreshError.message,true)}}}
  finally{stockBusy=false;$('stock-confirm').disabled=false}
};
let moveModel=null, moveSource=null, moveDestination=null;
const moveSourceMap=locationMap($('move-source-map'),()=>locations,cell=>{moveSource=cell.id;moveDestination=null;$('move-source-label').textContent='Откуда: '+path(cell.id);$('move-destination-wrap').classList.remove('hidden');$('move-destination-label').textContent='Выберите ячейку назначения.';$('move-quantity').value='';moveDestinationMap.show({allowed:locations.filter(x=>x.kind==='cell'&&!x.is_refill&&x.id!==cell.id).map(x=>x.id)})});
const moveDestinationMap=locationMap($('move-destination-map'),()=>locations,cell=>{moveDestination=cell.id;$('move-destination-label').textContent='Куда: '+path(cell.id)});
const movePicker=modelAutocomplete($('move-model-search'),$('move-model-options'),()=>stockTypes,item=>{moveModel=item;moveSource=null;moveDestination=null;$('move-map-wrap').classList.toggle('hidden',!item);$('move-destination-wrap').classList.add('hidden');$('move-source-label').textContent='Выберите подсвеченную ячейку.';if(item){let matching=balances.filter(x=>x.stock_type_id===item.id&&x.quantity>0);moveSourceMap.show({allowed:matching.map(x=>x.location_id),counts:Object.fromEntries(matching.map(x=>[x.location_id,x.quantity]))})}});

const originalRefresh=refresh;
refresh=async function(){await originalRefresh();let [summary,refill,shipments]=await Promise.all([api('/api/admin/summary'),api('/api/admin/refill-balances'),api('/api/admin/refill-shipments')]);table('refill-shipments',['Отгрузка','Дата отгрузки','Группа / модель','Количество'],shipments.map(x=>['№'+x.id,new Date(x.shipped_at).toLocaleString('ru-RU'),x.name,x.quantity]));table('summary',['Группа / модель','Всего готовых','Ячейка'],summary.map(x=>[x.name,x.quantity,x.cells?'Назначена':'Не назначена']));table('refill-balances',['Модель','Ячейка','Пустых'],refill.map(x=>[x.name,x.shelf,x.quantity]));showStockMap();if(moveModel){let matching=balances.filter(x=>x.stock_type_id===moveModel.id&&x.quantity>0);moveSourceMap.show({allowed:matching.map(x=>x.location_id),counts:Object.fromEntries(matching.map(x=>[x.location_id,x.quantity])),selection:moveSource})}};
$('ship-refills').onclick=async()=>{if(!confirm('Сгрузить все пустые картриджи на заправку? Остатки в разделе «На заправку» обнулятся.'))return;const button=$('ship-refills');button.disabled=true;try{await send('/api/admin/refill-shipments',{});await refresh();msg('Картриджи сгружены на заправку')}catch(e){msg(e.message,true)}finally{button.disabled=false}};
$('move-form').onsubmit=async e=>{e.preventDefault();let quantity=Number($('move-quantity').value);if(!moveModel||!moveSource||!moveDestination){msg('Выберите модель, исходную ячейку и место назначения.',true);return}let submit=e.currentTarget.querySelector('button[type=submit]')||e.currentTarget.querySelector('button:not([type=button])');if(submit)submit.disabled=true;try{await send('/api/admin/stock/move',{stock_type_id:moveModel.id,source_id:moveSource,destination_id:moveDestination,quantity});movePicker.clear();await refresh();$('move-form').reset();msg('Картриджи перемещены')}catch(err){msg(err.message,true)}finally{if(submit)submit.disabled=false}};
window.addEventListener('pageshow', event=>{if(event.persisted){window.location.reload();return}document.querySelectorAll('form').forEach(form=>form.reset());movePicker.clear();selectedCell=null;moveModel=null;moveSource=null;moveDestination=null});
start();

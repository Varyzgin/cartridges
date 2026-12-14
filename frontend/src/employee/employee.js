const $=id=>document.getElementById(id); let models=[], locations=[], options=[], selectedModel=null, choice=null, busy=false, countdownTimer, generation=0, auditoriumId=null;
const params=new URLSearchParams(location.search), configured=params.get('room');
async function api(url, opts){let r=await fetch(url,opts); let d=await r.json(); if(!r.ok)throw Error(d.detail||'Ошибка запроса');return d}
function msg(t,error=false){$('message').textContent=t;$('message').className=t?'notice'+(error?' error':''):''}
function kind(){return document.querySelector('input[name=kind]:checked').value}
function setKind(value){document.querySelector(`input[name=kind][value=${value}]`).checked=true}
let returned=null;
function updateSearchAvailability(){
  const ready=['person','department','room'].every(id=>$(id).value.trim());
  const input=$('model-search');input.disabled=!ready;
  for(const id of ['person','department','room'])$(id).classList.toggle('required-empty',!$(id).value.trim());
  $('required-fields-hint').classList.toggle('hidden',!!ready);
  $('choices').classList.toggle('employee-map-locked',!ready);$('choices').setAttribute('aria-disabled',String(!ready));
  if(!ready&&selectedModel){picker.clear()}
}
function updateSubmit(){let k=kind(),needs=k!=='return'||$('want-replacement').checked;$('submit').disabled=busy||!selectedModel||(k!=='issue'&&!returned)||(needs&&!choice)}
function updateAfterCellSelection(){updateSubmit();if(!$('submit').disabled)requestAnimationFrame(()=>$('submit').scrollIntoView({behavior:'smooth',block:'center'}))}
const map=locationMap($('employee-map'),()=>locations,cell=>{choice=options.find(x=>x.location_id===cell.id)||null;updateAfterCellSelection()},{fixedRoom:true,onRefill:cell=>{returned=returned===cell.id?null:cell.id;map.setRefillSelected(returned);updateAfterCellSelection()}});
function renderInstructions(operation,needs){
  $('search-guide').textContent=operation==='issue'?'Введите модель нужного картриджа.':'Введите модель сдаваемого картриджа.';
  const list=$('map-guide');list.replaceChildren();if(!selectedModel)return;
  function addStep(before,ids,color,after){
    const li=document.createElement('li');li.append(document.createTextNode(before));
    const cells=[...new Set(ids)].map(id=>locations.find(x=>x.id===id)).filter(Boolean);
    if(cells.length){
      cells.forEach((cell,index)=>{const shelf=locations.find(x=>x.id===cell.parent_id),cabinet=locations.find(x=>x.id===shelf?.parent_id);if(index)li.append(document.createTextNode(' или '));if(cabinet)li.append(document.createTextNode('шкаф «'+cabinet.name+'», '));const badge=document.createElement('span');badge.className='instruction-location instruction-location-'+color;badge.textContent='полка «'+(shelf?.name||'')+'», ячейка «'+cell.name+'»';li.append(badge)});
    }else li.append(document.createTextNode(color==='return'?'выделенную жёлтым ячейку':'выделенную зелёным ячейку'));
    li.append(document.createTextNode(after));list.append(li);
  }
  if(operation!=='issue')addStep('Положите израсходованный картридж в ',locations.filter(x=>x.kind==='cell'&&x.is_refill&&roomOf(x)===auditoriumId).map(x=>x.id),'return',', затем нажмите «Сдать картридж».');
  if(needs)addStep(selectedModel.group_id?'Возьмите любой картридж из ':'Возьмите картридж модели '+selectedModel.name+' из ',options.map(x=>x.location_id),'take',selectedModel.group_id?' и нажмите «Взять любой».':' и нажмите «Взять '+selectedModel.name+'».');
}
const picker=modelAutocomplete($('model-search'),$('model-options'),()=>models,item=>{selectedModel=item;update()});
function roomOf(location){let current=location;while(current&&current.kind!=='auditorium')current=locations.find(x=>x.id===current.parent_id);return current?.id||null}
async function update(){let version=++generation,k=kind(),needs=k!=='return'||$('want-replacement').checked,refill=locations.find(x=>x.kind==='cell'&&x.is_refill&&roomOf(x)===auditoriumId);$('offer').classList.toggle('hidden',k!=='return');$('choices').classList.toggle('hidden',!auditoriumId);options=[];renderInstructions(k,needs);choice=null;returned=null;map.setRefillSelected(false);updateSubmit();if(auditoriumId){map.setRoom(auditoriumId);map.show({allowed:[],refill:false})}if(!selectedModel||!auditoriumId){msg('');return;}
 if(k!=='issue'&&(!refill||roomOf(refill)!==auditoriumId)){msg('Ячейка сдачи в этой аудитории не назначена. Обратитесь в IT.',true)}else msg('');
 if(needs){try{let result=await api('/api/available?model_id='+selectedModel.id+'&compatible='+(k!=='issue'));if(version!==generation)return;options=result.filter(x=>roomOf(locations.find(l=>l.id===x.location_id))===auditoriumId);if(!options.length)msg(k==='issue'?'Картриджей этой модели в аудитории нет.':'Подходящих картриджей в аудитории нет. Можно оформить только сдачу.',true)}catch(e){if(version===generation)msg(e.message,true);return}}
 map.setRoom(auditoriumId);map.show({allowed:options.map(x=>x.location_id),refill:k!=='issue',issueText:selectedModel.group_id?'Взять любой':'Взять '+selectedModel.name});renderInstructions(k,needs);
}
function reset(){clearInterval(countdownTimer);$('form').reset();setKind('replace');picker.clear();selectedModel=null;choice=null;returned=null;$('form').classList.remove('hidden');$('success').classList.add('hidden');msg('');updateSearchAvailability();update()}
window.addEventListener('pageshow',()=>{reset();$('model-search').value='';$('person').value='';$('department').value='';$('room').value='';$('want-replacement').checked=false;update()});
function startCountdown(){clearInterval(countdownTimer);const deadline=Date.now()+20000;$('countdown').textContent='20';countdownTimer=setInterval(()=>{let remaining=Math.max(0,Math.ceil((deadline-Date.now())/1000));$('countdown').textContent=String(remaining);if(remaining===0)reset()},250)}
$('repeat').addEventListener('click',()=>{let person=$('person').value,department=$('department').value;reset();$('person').value=person;$('department').value=department;$('room').value='';setKind('replace');updateSearchAvailability();update();$('room').focus()});
$('new-form').addEventListener('click',reset);
['person','department','room'].forEach(id=>$(id).addEventListener('input',updateSearchAvailability));
document.querySelectorAll('input[name=kind]').forEach(x=>x.addEventListener('change',update));$('want-replacement').addEventListener('change',update);
$('form').addEventListener('submit',async e=>{e.preventDefault();if(busy)return;if(!auditoriumId){msg('Аудитория в адресе не найдена. Обратитесь в IT.',true);return}if(!selectedModel){msg('Выберите модель из списка.',true);return}let k=kind(), needs=k!=='return'||$('want-replacement').checked;if(needs&&!choice){msg('Выберите доступную ячейку или оформите только сдачу.',true);return}let payload={kind:k==='return'&&needs?'replace':k,person:$('person').value,department:$('department').value,room:$('room').value,returned_model_id:k==='issue'?null:selectedModel.id,issued_model_id:needs?choice.model_id:null,location_id:needs?choice.location_id:null,auditorium_id:auditoriumId,refill_location_id:returned};busy=true;$('submit').disabled=true;try{await api('/api/operations',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});$('form').classList.add('hidden');$('success').classList.remove('hidden');startCountdown();$('success').scrollIntoView({behavior:'smooth',block:'start'})}catch(err){msg(err.message,true)}finally{busy=false;updateSubmit()}});
Promise.all([api('/api/models'),api('/api/locations'),api('/api/room?name='+encodeURIComponent(configured||''))]).then(([m,l,room])=>{models=m;locations=l;auditoriumId=room.id;update()}).catch(e=>{auditoriumId=null;msg(e.message,true);updateSubmit()});

// Keep shelf heights consistent across cabinets, including wrapped content.
function syncShelfHeights(layout){
  if(!layout.isConnected||!layout.getClientRects().length)return;
  const titles=[...layout.querySelectorAll('.cabinet-title')];
  titles.forEach(title=>title.style.height='');
  const titleHeight=Math.ceil(Math.max(0,...titles.map(title=>title.getBoundingClientRect().height)));
  if(titleHeight)titles.forEach(title=>title.style.height=titleHeight+'px');
  const shelves=[...layout.querySelectorAll('.shelf')];
  shelves.forEach(shelf=>shelf.style.height='');
  const height=Math.ceil(Math.max(0,...shelves.map(shelf=>shelf.getBoundingClientRect().height)));
  if(height)shelves.forEach(shelf=>shelf.style.height=height+'px');
}
function scheduleShelfHeights(layout){requestAnimationFrame(()=>syncShelfHeights(layout))}
function locationMap(root,getLocations,onPick,settings={}){
  let room=null,selected=null,enabled=null,quantities={},labels={},highlightRefill=false,refillSelected=null,issueText='Взять',highlighted=null;
  function render(){
    const locations=getLocations(),children=(parent,kind)=>locations.filter(x=>x.parent_id===parent&&x.kind===kind);
    const rooms=children(null,'auditorium');if(!rooms.some(x=>x.id===room))room=rooms[0]?.id||null;
    root.replaceChildren();let tabs=document.createElement('div');tabs.className='tabs';
    if(!settings.fixedRoom)rooms.forEach(r=>{let b=document.createElement('button');b.type='button';b.className='map-room'+(room===r.id?' selected':'');b.textContent=r.name;b.onclick=()=>{room=r.id;render()};tabs.append(b)});root.append(tabs);
    let wrap=document.createElement('div');wrap.className='shelf-scroller';let layout=document.createElement('div');layout.className='cabinet-layout';
    children(room,'cabinet').forEach(cab=>{let box=document.createElement('div');box.className='cabinet'+(settings.fixedRoom?' employee-cabinet':'');let h=document.createElement('div');h.className='cabinet-title';h.textContent=cab.name;box.append(h);
      children(cab.id,'shelf').forEach(s=>{let row=document.createElement('div');row.className='shelf';let name=document.createElement('div');name.className='map-shelf-name';name.textContent=s.name;row.append(name);let content=document.createElement('div');content.className='shelf-content';let cells=document.createElement('div');cells.className='cells';
        children(s.id,'cell').forEach(cell=>{let isRefill=cell.is_refill,available=!isRefill&&(enabled===null||enabled.has(cell.id)),canReturn=highlightRefill&&isRefill&&settings.onRefill;let b=document.createElement('button');b.type='button';b.className='map-cell'+(selected===cell.id?' cell-selected':'')+(canReturn?' map-refill-active':'')+(refillSelected===cell.id?' refill-selected':'')+(highlighted&&highlighted.has(cell.id)?' map-search-match':'');b.style.flexGrow=cell.width_weight>0?cell.width_weight:1;b.disabled=!available&&!canReturn;
          let details=document.createElement('span');details.className='map-cell-details';details.textContent=settings.fixedRoom?'':(isRefill?'На заправку':(quantities[cell.id]?quantities[cell.id]+' шт.':'')+(labels[cell.id]?' '+labels[cell.id]:''));b.append(details);
          if(canReturn||settings.fixedRoom&&available){let action=document.createElement('span');action.className=canReturn?'return-action':'take-action';if(canReturn){if(refillSelected===cell.id)action.textContent='Сдано ✓';else action.append('Сдайте',document.createElement('br'),'пустой',document.createElement('br'),'сюда')}else if(selected===cell.id)action.textContent='Взято ✓';else{let words=issueText.replace(/^Возьмите\s*/,'');action.append('Возьмите',document.createElement('br'),words,document.createElement('br'),'отсюда')}action.title=action.textContent||issueText;b.title=action.title;b.append(action)}
          let number=document.createElement('span');number.className='map-cell-name';number.textContent=cell.name;b.append(number);b.onclick=()=>{if(settings.interactive===false)return;if(canReturn){settings.onRefill(cell);return}selected=cell.id;render();onPick(cell)};cells.append(b)});
        if(!cells.children.length){let empty=document.createElement('span');empty.className='muted';empty.textContent='Нет ячеек';cells.append(empty)}content.append(cells);row.append(content);box.append(row)});layout.append(box)});
    if(!layout.children.length)layout.textContent='В этой аудитории нет шкафов.';wrap.append(layout);root.append(wrap);scheduleShelfHeights(layout);
  }
  window.addEventListener('resize',()=>{const layout=root.querySelector('.cabinet-layout');if(layout)scheduleShelfHeights(layout)});
  return {show({allowed=null,counts={},names={},selection=null,refill=false,issueText:label='Взять',matches=null}={}){highlighted=matches===null?null:new Set(matches);issueText=label;highlightRefill=refill;enabled=allowed===null?null:new Set(allowed);quantities=counts;labels=names;selected=selection;render()},setRoom(id){room=id;render()},setRefillSelected(value){refillSelected=value||null;render()},render};
}

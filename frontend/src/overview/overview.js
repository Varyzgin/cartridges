(async function(){
  const status=document.getElementById('overview-status');
  try{
    const [groupsResponse, locationsResponse]=await Promise.all([fetch('/api/overview'),fetch('/api/locations')]);
    if(!groupsResponse.ok||!locationsResponse.ok)throw Error('Не удалось загрузить данные. Попробуйте обновить страницу.');
    const groups=await groupsResponse.json(), locations=await locationsResponse.json();
    const rooms=document.getElementById('rooms');
    locations.filter(x=>x.kind==='auditorium'&&x.parent_id===null).forEach(room=>{
      const link=document.createElement('a'); link.className='overview-room';link.textContent=room.name;
      link.href='/?room='+encodeURIComponent(room.name);rooms.append(link);
    });
    if(!rooms.children.length)rooms.textContent='Аудитории ещё не созданы.';
    const max=Math.max(1,...groups.map(g=>Number(g.quantity)));
    const grid=document.getElementById('stock-groups');
    groups.forEach(group=>{
      const card=document.createElement('article');card.className='stock-card';
      card.style.backgroundColor=`hsl(${Math.round(120*Number(group.quantity)/max)} 70% 88%)`;
      const name=document.createElement('strong');name.textContent=group.name;
      const quantity=document.createElement('span');quantity.textContent=group.quantity+' шт.';
      card.append(name,quantity);grid.append(card);
    });
    status.textContent=groups.length?'':'Группы картриджей ещё не добавлены.';
  }catch(error){status.textContent=error.message;status.className='notice error'}
})();

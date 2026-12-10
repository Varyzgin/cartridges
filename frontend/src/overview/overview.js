(async function(){
  const status=document.getElementById('overview-status');
  try{
    const groupsResponse=await fetch('/api/overview');
    if(!groupsResponse.ok)throw Error('Не удалось загрузить данные. Попробуйте обновить страницу.');
    const groups=await groupsResponse.json();
    const max=Math.max(1,...groups.map(g=>Number(g.quantity)));
    const grid=document.getElementById('stock-groups');
    const emptyGrid=document.getElementById('empty-stock-groups');
    groups.forEach(group=>{
      const card=document.createElement('article');card.className='stock-card';
      card.style.backgroundColor=`hsl(${Math.round(120*Number(group.quantity)/max)} 70% 88%)`;
      const name=document.createElement('strong');name.textContent=group.name;
      const quantity=document.createElement('span');quantity.textContent=group.quantity+' шт.';
      card.append(name,quantity);(Number(group.quantity)===0?emptyGrid:grid).append(card);
    });
    document.getElementById('empty-stock-section').classList.toggle('hidden',!emptyGrid.children.length);
    status.textContent=groups.length?'':'Группы картриджей ещё не добавлены.';
  }catch(error){status.textContent=error.message;status.className='notice error'}
})();

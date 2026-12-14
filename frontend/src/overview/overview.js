(async function(){
  const status=document.getElementById('overview-status'),search=document.getElementById('overview-search');
  try{
    const [groupsResponse,modelsResponse]=await Promise.all([fetch('/api/overview'),fetch('/api/models')]);
    if(!groupsResponse.ok||!modelsResponse.ok)throw Error('Не удалось загрузить данные. Попробуйте обновить страницу.');
    const groups=await groupsResponse.json(),models=await modelsResponse.json();
    groups.sort((a,b)=>a.name.localeCompare(b.name,'ru',{numeric:true,sensitivity:'base'}));
    const grid=document.getElementById('stock-groups'),emptyGrid=document.getElementById('empty-stock-groups');
    function render(){
      grid.replaceChildren();emptyGrid.replaceChildren();const query=search.value.trim().toLocaleLowerCase('ru');
      for(const group of groups){
        const names=[group.name,...models.filter(m=>m.stock_type_id===group.id).map(m=>m.name)];
        if(!names.some(name=>name.toLocaleLowerCase('ru').includes(query)))continue;
        const quantity=Number(group.quantity),baseline=group.baseline===null?null:Number(group.baseline),ratio=baseline?Math.min(1,quantity/baseline):0;
        const card=document.createElement('article');card.className='stock-card';
        if(!quantity)card.style.backgroundColor='#b98e72';
        else if(!baseline)card.style.backgroundColor='#f2f4f3';
        else if(ratio>=.5)card.style.backgroundColor=`hsl(${Math.round(85+(ratio-.5)*70)} 55% 83%)`;
        else if(ratio>=.2)card.style.backgroundColor=`hsl(${Math.round(25+(ratio-.2)*100)} 85% 80%)`;
        else card.style.backgroundColor=`hsl(${Math.round(ratio*75)} 75% 82%)`;
        const name=document.createElement('strong');name.textContent=group.name;
        const count=document.createElement('span');count.textContent=quantity+' шт.';card.append(name,count);
        (quantity===0?emptyGrid:grid).append(card);
      }
      document.getElementById('empty-stock-section').classList.toggle('hidden',!emptyGrid.children.length);
      status.textContent=groups.length?(grid.children.length||emptyGrid.children.length?'':'Ничего не найдено.'):'Группы картриджей ещё не добавлены.';
    }
    search.addEventListener('input',render);render();
  }catch(error){status.textContent=error.message;status.className='notice error'}
})();

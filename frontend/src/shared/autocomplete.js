function modelAutocomplete(input, list, items, onSelect) {
  let selected = null, active = -1;
  function close() { list.classList.add('hidden'); input.setAttribute('aria-expanded', 'false'); active = -1; }
  function render() {
    const matches = items().filter(item => item.name.toLocaleLowerCase().includes(input.value.toLocaleLowerCase().trim()));
    list.replaceChildren(); active = -1;
    if (!matches.length) { const empty=document.createElement('div'); empty.className='autocomplete-empty'; empty.textContent='Ничего не найдено'; list.append(empty); }
    matches.forEach(item => { const option=document.createElement('button'); option.type='button'; option.className='autocomplete-option'; option.setAttribute('role','option'); option.textContent=item.name; option.addEventListener('mousedown', e=>e.preventDefault()); option.addEventListener('click',()=>choose(item)); list.append(option); });
    list.classList.remove('hidden'); input.setAttribute('aria-expanded','true');
    if (input.value.trim() && matches.length === 1 && selected !== matches[0]) choose(matches[0]);
  }
  function choose(item) { selected=item; input.value=item.name; close(); onSelect(item); input.scrollIntoView({behavior:'smooth',block:'start'}); }
  input.addEventListener('focus',()=>{input.select();input.scrollIntoView({behavior:'smooth',block:'start'});render()});
  input.addEventListener('input',()=>{selected=null;onSelect(null);render();});
  input.addEventListener('keydown',e=>{if(e.key==='Escape'){close();return} if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();if(list.classList.contains('hidden')) render();const opts=[...list.querySelectorAll('button')];if(!opts.length)return;active=(active+(e.key==='ArrowDown'?1:-1)+opts.length)%opts.length;opts.forEach((o,i)=>o.classList.toggle('active',i===active));opts[active].scrollIntoView({block:'nearest'});}else if(e.key==='Enter'&&active>=0){const opts=[...list.querySelectorAll('button')];if(opts[active]){e.preventDefault();opts[active].click();}}});
  input.addEventListener('blur',()=>setTimeout(close,120));
  return {set(item){choose(item)}, clear(){selected=null;input.value='';close();onSelect(null)}, get(){return selected}};
}

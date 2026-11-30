function filterRows(inputId, rowSelector, predicate, countId) {
  const input = document.getElementById(inputId);
  if (!input) return;
  const rows = [...document.querySelectorAll(rowSelector)];
  const count = countId ? document.getElementById(countId) : null;
  const update = () => {
    const query = input.value.trim().toLocaleLowerCase();
    let visible = 0;
    for (const row of rows) {
      const show = row.dataset.search.includes(query) && predicate(row);
      row.hidden = !show;
      if (show) visible++;
    }
    if (count) count.textContent = `${visible.toLocaleString()} songs`;
  };
  input.addEventListener('input', update);
  document.getElementById('music-mode')?.addEventListener('change', update);
  update();
}

filterRows('music-search', '#music-table tbody tr', row => {
  const mode = document.getElementById('music-mode').value;
  return !mode || row.dataset.modes.split('|').includes(mode);
}, 'music-count');
filterRows('news-search', '#news-list li', () => true);

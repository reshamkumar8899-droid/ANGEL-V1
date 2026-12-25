// What Angel says while she is hidden. Only plain text gets in here.
const card = document.getElementById('card'), words = document.getElementById('words');
window.angelWindow.onText(m => {
  words.textContent = m.text;
  words.scrollTop = 0;
  card.classList.toggle('reminder', m.kind === 'reminder');
  card.classList.toggle('light', !!m.light);
  card.style.fontSize = `${14 * (m.big || 1)}px`;
  document.fonts.ready.then(() => window.angelWindow.size(card.offsetHeight + 16));
});
card.onmouseenter = window.angelWindow.stay;
card.onmouseleave = window.angelWindow.go;
card.onclick = window.angelWindow.open;
document.getElementById('x').onclick = e => { e.stopPropagation(); window.angelWindow.close(); };

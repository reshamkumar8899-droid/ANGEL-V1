/* Her right-click menu: groups of rows, drawn with small line icons, for the mouse and the keyboard. */
const ICONS = {
  talk: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3"/>',
  type: '<path d="M4 20h16M14.5 4.5l4 4L9 18l-5 1 1-5z"/>',
  chat: '<path d="M4 5h16v11H11l-4.5 4V16H4z"/><path d="M8 9h8M8 12h5"/>',
  ear: '<path d="M7 9.5a5 5 0 0 1 10 0c0 3.5-3.5 4.5-3.5 7.5a2.7 2.7 0 0 1-5 1.3M9.8 9.8a2.2 2.2 0 0 1 4.4 0c0 1.5-1.7 1.7-1.7 3.4"/>',
  voice: '<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5zM15.5 9a4.3 4.3 0 0 1 0 6M18.2 6.5a8 8 0 0 1 0 11"/>',
  sit: '<circle cx="9" cy="5" r="2"/><path d="M9 8.5V14h6v6M5 11v6h7M9 10.5l5 1"/>',
  stand: '<circle cx="12" cy="4.5" r="2"/><path d="M12 7.5v6.5M8 11l4-2.5 4 2.5M12 14l-2.5 6.5M12 14l2.5 6.5"/>',
  size: '<path d="M14 4h6v6M20 4l-7 7M10 20H4v-6M4 20l7-7"/>',
  screen: '<rect x="3" y="5" width="18" height="12" rx="1.5"/><path d="M9 20.5h6M12 17v3.5M10 8.5l3 2.5-3 2.5"/>',
  settings: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  hide: '<path d="M4 4l16 16M10 6.3A9.5 9.5 0 0 1 12 6c5 0 8 4 9 6a14 14 0 0 1-2.6 3.5M6.5 8A14 14 0 0 0 3 12c1 2 4 6 9 6 1.5 0 2.8-.3 4-.9M10.2 10.3a2.5 2.5 0 0 0 3.5 3.5"/>',
  close: '<path d="M12 3.5v8M7 6.5a7.5 7.5 0 1 0 10 0"/>',
};
const icon = name => {
  const box = document.createElement('span');
  box.className = 'menu-icon';
  box.innerHTML = `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name]}</svg>`;       // only the drawings above
  return box;
};
const text = (tag, words, name) => Object.assign(document.createElement(tag), { textContent: words, className: name || '' });

let menu = null, done = null;
const rows = () => [...menu.querySelectorAll('.menu-row')];
const inRow = row => row.matches('button') ? [row] : [...row.querySelectorAll('button')];

/** groups: [[{ icon, label, run, on? (a switch), choices?: [[short, long, chosen, run], ...] }, ...], ...]. after() runs when the menu is gone. */
export function showMenu(el, groups, x, y, after) {
  if (!menu) el.addEventListener('keydown', keys);
  menu = el; done = after;
  const pick = run => () => { hideMenu(); run(); done?.(); };
  menu.replaceChildren(...groups.filter(g => g.length).map(group => {
    const box = document.createElement('div');
    box.setAttribute('role', 'group');
    box.append(...group.map(item => {
      if (item.choices) {
        const row = document.createElement('div'), choices = text('span', '', 'menu-choices');
        row.className = 'menu-row';
        choices.setAttribute('role', 'group'); choices.setAttribute('aria-label', item.label);
        choices.append(...item.choices.map(([short, long, chosen, run]) => {
          const b = Object.assign(text('button', short), { title: long, tabIndex: -1, onclick: pick(run) });
          b.setAttribute('role', 'menuitemradio'); b.setAttribute('aria-checked', chosen); b.setAttribute('aria-label', long);
          return b;
        }));
        row.append(icon(item.icon), text('span', item.label, 'menu-label'), choices);
        return row;
      }
      const b = Object.assign(text('button', '', 'menu-row'), { tabIndex: -1, onclick: pick(item.run) });
      b.append(icon(item.icon), text('span', item.label, 'menu-label'));
      if ('on' in item) {
        b.setAttribute('role', 'menuitemcheckbox'); b.setAttribute('aria-checked', item.on);
        b.append(text('span', item.on ? 'On' : 'Off', 'menu-state'));
      } else b.setAttribute('role', 'menuitem');
      return b;
    }));
    return box;
  }));
  menu.tabIndex = -1;
  menu.classList.add('open');
  // At the mouse, and always whole on the screen
  const w = menu.offsetWidth, h = menu.offsetHeight;
  menu.style.left = Math.max(8, x + w + 8 > innerWidth ? Math.min(x - w, innerWidth - w - 8) : x) + 'px';
  menu.style.top = Math.max(8, y + h + 8 > innerHeight ? Math.min(y, innerHeight - h - 8) : y) + 'px';
  menu.scrollTop = 0;
  menu.focus();
}
export function hideMenu() {
  if (!menu?.classList.contains('open')) return;
  menu.classList.remove('open');
  if (menu.contains(document.activeElement)) document.activeElement.blur();
}

function keys(e) {
  const all = rows(), at = all.findIndex(r => r.contains(document.activeElement)), last = all.length - 1;
  const to = n => { const buttons = inRow(all[n]); (buttons.find(b => b.getAttribute('aria-checked') === 'true' && b.role === 'menuitemradio') || buttons[0]).focus(); };
  if (e.key === 'ArrowDown' || e.key === 'Tab' && !e.shiftKey) to(at < last ? at + 1 : 0);
  else if (e.key === 'ArrowUp' || e.key === 'Tab') to(at > 0 ? at - 1 : last);
  else if (e.key === 'Home') to(0);
  else if (e.key === 'End') to(last);
  else if ((e.key === 'ArrowRight' || e.key === 'ArrowLeft') && at >= 0) {
    const buttons = inRow(all[at]), n = buttons.indexOf(document.activeElement) + (e.key === 'ArrowRight' ? 1 : -1);
    buttons[(n + buttons.length) % buttons.length].focus();
  } else if (e.key === 'Escape') { hideMenu(); done?.(); }
  else if (e.key.length === 1 && e.key !== ' ' && !e.ctrlKey && !e.metaKey && !e.altKey) {          // the first letter goes to the next row that starts with it
    const starts = n => all[n].querySelector('.menu-label').textContent.toLowerCase().startsWith(e.key.toLowerCase());
    for (let i = 1; i <= all.length; i++) if (starts((at + i) % all.length)) { to((at + i) % all.length); break; }
  } else return;                                            // Enter and the space bar press the button by themselves
  e.preventDefault(); e.stopPropagation();
}

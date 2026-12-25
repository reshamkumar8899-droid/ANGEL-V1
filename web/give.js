/* A dropped .vrm file goes to angel.py in pieces: the next one leaves when the last one has arrived. Used by her and by the settings window. */
const PIECE = 45000;             // as base64 this still fits into one message
const base64 = bytes => { let s = ''; for (let i = 0; i < bytes.length; i += 8192) s += String.fromCharCode(...bytes.subarray(i, i + 8192)); return btoa(s); };

/** send(message) sends, far(0 to 1) tells how much is there, end(error or '') is called once. The answer's hear(message) wants avatar_next, avatar_added and trouble; true when it was for this file. */
export function give(file, send, far, end) {
  const id = Math.random().toString(36).slice(2);
  let late = 0, over = false;
  const finish = why => { if (over) return; over = true; clearTimeout(late); end(why); };
  const piece = async at => {
    clearTimeout(late);
    late = setTimeout(() => finish("That took too long. Is Angel still open?"), 20000);
    try {
      const data = base64(new Uint8Array(await file.slice(at, at + PIECE).arrayBuffer()));
      if (!over) send({ type: 'avatar_piece', id, name: file.name, size: file.size, at, data });
    } catch { finish("I couldn't read that file."); }
  };
  piece(0);
  return msg => {
    if (over) return false;
    if (msg.type === 'trouble' && msg.of === 'avatar_piece') finish(msg.text);
    else if (msg.id !== id) return false;
    else if (msg.type === 'avatar_next') { far(msg.at / file.size); piece(msg.at); } else if (msg.type === 'avatar_added') finish('');
    else return false;
    return true;
  };
}
export const isAvatar = file => /\.vrm$/i.test(file?.name || '');

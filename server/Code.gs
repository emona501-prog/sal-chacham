/**
 * סל חכם – שרת סנכרון לחשבון משותף (Google Apps Script)
 * כל חשבון משותף נשמר כקובץ JSON בתיקייה "sal-chacham-sync" ב-Google Drive של הבעלים.
 * פריסה: Deploy → New deployment → Web app → Execute as: Me → Who has access: Anyone
 */
const FOLDER_NAME = 'sal-chacham-sync';

function doGet() { return out({ ok: true, app: 'sal-chacham-sync', v: 1 }); }

function doPost(e) {
  let q;
  try { q = JSON.parse(e.postData.contents); } catch (_) { return out({ ok: false, err: 'bad' }); }
  const code = String(q.code || '').toUpperCase();
  if (!/^[A-Z0-9]{8,16}$/.test(code)) return out({ ok: false, err: 'code' });
  const props = PropertiesService.getScriptProperties();
  const rk = 'rev_' + code;

  if (q.a === 'get') {
    const rev = +(props.getProperty(rk) || 0);
    if (!rev) return out({ ok: false, err: 'nf' });
    if (+q.have === rev) return out({ ok: true, rev: rev, same: true });
    return out({ ok: true, rev: rev, data: readData(code) });
  }

  if (q.a === 'create' || q.a === 'put') {
    if (typeof q.data !== 'string' || q.data.length > 20e6) return out({ ok: false, err: 'data' });
    const lock = LockService.getScriptLock();
    if (!lock.tryLock(15000)) return out({ ok: false, err: 'busy' });
    try {
      const rev = +(props.getProperty(rk) || 0);
      if (q.a === 'create') {
        if (rev) return out({ ok: false, err: 'exists' });
        writeData(code, q.data); props.setProperty(rk, '1');
        return out({ ok: true, rev: 1 });
      }
      if (!rev) return out({ ok: false, err: 'nf' });
      if (+q.base !== rev) return out({ ok: false, err: 'conflict', rev: rev, data: readData(code) });
      writeData(code, q.data); props.setProperty(rk, String(rev + 1));
      return out({ ok: true, rev: rev + 1 });
    } finally { lock.releaseLock(); }
  }
  return out({ ok: false, err: 'action' });
}

function folder() {
  const it = DriveApp.getFoldersByName(FOLDER_NAME);
  return it.hasNext() ? it.next() : DriveApp.createFolder(FOLDER_NAME);
}
function fileOf(code, create) {
  const props = PropertiesService.getScriptProperties();
  const id = props.getProperty('f_' + code);
  if (id) { try { return DriveApp.getFileById(id); } catch (_) {} }
  const f = folder(), it = f.getFilesByName(code + '.json');
  if (it.hasNext()) { const x = it.next(); props.setProperty('f_' + code, x.getId()); return x; }
  if (!create) return null;
  const x = f.createFile(code + '.json', '{}', 'application/json');
  props.setProperty('f_' + code, x.getId());
  return x;
}
function readData(code) { const f = fileOf(code, false); return f ? f.getBlob().getDataAsString('UTF-8') : '{}'; }
function writeData(code, s) { fileOf(code, true).setContent(s); }
function out(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }

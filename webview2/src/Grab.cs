namespace NightcampViewer
{
    // สคริปต์ดึงบิลด์จากเกม Night Camp (ตรรกะเดียวกับบุ๊กมาร์กเดิม) ทำงานในหน้าเกมของจอนั้น
    // อ่านเฉพาะข้อมูลบิลด์ + ค่าออโต้สกิล ไม่อ่านข้อมูลล็อกอิน
    public static class Grab
    {
        public const string Js = @"(function (LAB) {
  var W = window, N = W.NC, O = N && N.Online, s = O && O.snap && O.snap.self;
  if (!s || !s.job) return { ok: false, msg: 'ยังไม่พบข้อมูลตัวละคร: เข้าเกมและเข้าแมพก่อนแล้วกดใหม่' };
  var pick = function (o, keys) { var r = {}; if (o && typeof o === 'object') for (var i = 0; i < keys.length; i++) if (o[keys[i]] !== undefined) r[keys[i]] = o[keys[i]]; return r; };
  var read = function (k) { try { return JSON.parse(W.localStorage.getItem(k) || 'null'); } catch (e) { return null; } };
  var bag = Array.isArray(O.bag) ? O.bag : [], worn = {}, equip = {}, skills = {}, FASH = { hair: 1, fhat: 1, frobe: 1 }, k, i;
  for (k in s.wu || {}) for (i = 0; i < bag.length; i++) if (bag[i] && bag[i].u === s.wu[k]) { worn[k] = pick(bag[i], ['id', 'rows', 'ref', 'g', 'taint', 'rv', 'dm']); break; }
  for (k in s.equip || {}) if (s.equip[k] && !FASH[k]) equip[k] = { id: s.equip[k] };
  for (k in s.skills || {}) { var v = s.skills[k], lv = typeof v === 'number' ? v : v && v.lv; if (lv > 0) skills[k] = { lv: lv }; }
  var auto = null; try { auto = N.Auto && N.Auto.set ? N.Auto.set : read('nightcamp.auto.v1'); } catch (e) { auto = null; }
  var prem = read('nightcamp.autoprem.v1'), name = String(s.name || '');
  var f = pick(s, ['job', 'lv', 'jobLv', 'base', 'derived', 'hotbar', 'buffs']);
  f.name = name; f.skills = skills; f.equip = equip; f.worn = worn;
  f.buildLoot = pick(s.buildLoot, ['runes', 'keystone', 'relics', 'relicsOn', 'pas', 'pas2', 'pas3']);
  f.auto = pick(auto, ['skills', 'skillOnly', 'slots', 'keepBuffs']);
  if (prem && prem[name]) { f.autoPremium = {}; f.autoPremium[name] = pick(prem[name], ['skillMode', 'skillOrder']); }
  f.at = new Date().toISOString();
  var pack = { tool: 'JAMESMER Build Export', version: 1, at: f.at, me: { name: name, lv: s.lv, jobLv: s.jobLv, job: s.job }, buildFull: f };
  var code = W.btoa(unescape(encodeURIComponent(JSON.stringify(pack)))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  return { ok: true, url: LAB + '#m=' + code, name: name };
})(__LAB__)";
    }
}

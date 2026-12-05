/**
 * LSMX – Frais d'envoi automatiques vers le Hub (lsmx-pieces.com/hub)
 * Tourne toutes les heures sur les serveurs Google, sans PC.
 * Lit dans Gmail : étiquettes eBay, achats Chronopost par carte, ajustements Packlink,
 * et envoie les montants au Hub (le Hub évite les doublons tout seul).
 * Ne modifie, n'envoie et ne supprime aucun mail.
 */
var HUB_URL = 'https://lsmx-pieces.com/wp-json/lsmx-hub/v1/envois-push';
var JOURS = 10; // fenêtre relue à chaque passage

function synchroniserFrais() {
  var key = PropertiesService.getScriptProperties().getProperty('LSMX_KEY');
  if (!key) throw new Error('Clé LSMX_KEY manquante : lancer installer() une fois.');
  var ev = [].concat(lireEtiquettesEbay_(), lireChronopostCB_(), lireAjustementsPacklink_());
  if (!ev.length) { console.log('Rien de nouveau'); return; }
  var res = UrlFetchApp.fetch(HUB_URL, {
    method: 'post', contentType: 'application/json', muteHttpExceptions: true,
    headers: { 'X-LSMX-Key': key },
    payload: JSON.stringify({ events: ev })
  });
  console.log(res.getResponseCode() + ' ' + res.getContentText().slice(0, 1500));
  if (res.getResponseCode() !== 200) throw new Error('Hub : ' + res.getResponseCode());
}

function texte_(m) {
  var t = m.getPlainBody() || '';
  if (t.length < 50) t = (m.getBody() || '').replace(/<[^>]+>/g, ' ');
  return t.replace(/ /g, ' ').replace(/[ \t]+/g, ' ');
}
function num_(s) { return parseFloat(String(s).replace(/\s/g, '').replace(',', '.')); }
function messages_(q) {
  var out = [];
  GmailApp.search(q + ' newer_than:' + JOURS + 'd', 0, 100).forEach(function (th) {
    th.getMessages().forEach(function (m) { out.push(m); });
  });
  return out;
}

// eBay : « Votre bordereau d'envoi est prêt » -> n° de commande + montant prélevé
function lireEtiquettesEbay_() {
  var ev = [];
  messages_('from:ebay@ebay.fr subject:"bordereau d\'envoi est prêt"').forEach(function (m) {
    if (!/bordereau d.envoi est pr/i.test(m.getSubject())) return;
    var t = texte_(m);
    var o = t.match(/Num[ée]ro de commande\D{0,30}?(\d{2}-\d{5}-\d{5})/i);
    var a = t.match(/Montant total pr[ée]lev[ée] sur\D{0,40}?(\d+[.,]\d{2})/i);
    if (o && a) ev.push({ type: 'ebay_label', id: m.getId(), order: o[1], amount: num_(a[1]), date: m.getDate().toISOString() });
    else console.log('eBay non lu : ' + m.getId());
  });
  return ev;
}

// Chronopost par carte : « Confirmation de votre commande » -> total TTC/HT + n° de colis
function lireChronopostCB_() {
  var ev = [];
  messages_('from:ne-pas-repondre@chronopost.fr subject:"Confirmation de votre commande"').forEach(function (m) {
    var t = texte_(m);
    var ttc = t.match(/Total TTC\s*:\s*([\d.,]+)\s*EUR/i), ht = t.match(/Total HT\s*:\s*([\d.,]+)\s*EUR/i);
    var cmd = t.match(/N°\s*:\s*(O\d+)/);
    var i = t.search(/envois de votre commande sont/i);
    var tracks = i >= 0 ? (t.slice(i, i + 600).match(/\b[A-Z]{2}\d{9}[A-Z]{2}\b/g) || []) : [];
    if (ttc && tracks.length) ev.push({ type: 'chrono_cb', id: m.getId(), ttc: num_(ttc[1]), ht: ht ? num_(ht[1]) : 0, cmd: cmd ? cmd[1] : '', tracks: tracks, date: m.getDate().toISOString() });
    else console.log('Chronopost non lu : ' + m.getId());
  });
  return ev;
}

// Packlink : « Ajustement de prix » -> référence + montant (HT + 20 % TVA)
function lireAjustementsPacklink_() {
  var ev = [];
  messages_('from:adjustments@packlink.com').forEach(function (m) {
    var t = m.getSubject() + ' ' + texte_(m);
    var r = t.match(/FR\d{4}EBAY\d+/), a = t.match(/ajustement de prix de\s*([\d.,]+)\s*€/i);
    if (r && a) ev.push({ type: 'packlink_adj', id: m.getId(), ref: r[0], amount: Math.round(num_(a[1]) * 120) / 100, date: m.getDate().toISOString() });
  });
  return ev;
}

// À lancer une seule fois : enregistre la clé et programme le passage toutes les heures.
function installer() {
  PropertiesService.getScriptProperties().setProperty('LSMX_KEY', '__CLE__');
  ScriptApp.getProjectTriggers().forEach(function (tr) { ScriptApp.deleteTrigger(tr); });
  ScriptApp.newTrigger('synchroniserFrais').timeBased().everyHours(1).create();
  synchroniserFrais();
}

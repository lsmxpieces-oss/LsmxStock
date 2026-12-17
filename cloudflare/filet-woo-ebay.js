// ======================================================================
// FILET DE SÉCURITÉ WooCommerce → eBay (ajout déc. 2026)
// Toutes les 2 min : toute pièce modifiée récemment qui n'est plus dispo sur le site
// (stock 0, rupture, brouillon/réservée, corbeille) est retirée d'eBay si elle y est encore.
// Ne dépend plus du webhook : vente site, vente au comptoir, statut « Vendue » dans le Hub… tout est couvert.
// La nuit : même contrôle sur les 3 derniers jours.
// ======================================================================
async function reconcileWooToEbay(env, full) {
  const auth = btoa(`${env.WOO_CONSUMER_KEY}:${env.WOO_CONSUMER_SECRET}`);
  const since = new Date(Date.now() - (full ? 72 * 3600000 : 30 * 60000)).toISOString().slice(0, 19);
  let page = 1, checked = 0, withdrawn = 0;
  const errors = [], done = [];
  const maxPages = full ? 10 : 3;
  while (page <= maxPages) {
    const q = `${env.WOO_URL}/wp-json/wc/v3/products?status=any&per_page=100&page=${page}` +
      `&modified_after=${since}&dates_are_gmt=true&orderby=modified&order=desc` +
      `&_fields=id,sku,status,stock_quantity,stock_status,manage_stock,meta_data`;
    const res = await fetch(q, { headers: { Authorization: `Basic ${auth}` } });
    if (!res.ok) { errors.push(`WooCommerce ${res.status}`); break; }
    const list = await res.json();
    if (!Array.isArray(list) || list.length === 0) break;
    for (const p of list) {
      const synced = (p.meta_data || []).find((m) => m.key === "_ebay_synced");
      if (!synced || synced.value !== "yes") continue;
      const gone = p.status !== "publish" || p.stock_status === "outofstock" ||
        (p.manage_stock && (p.stock_quantity == null || p.stock_quantity <= 0));
      if (!gone) continue;
      checked++;
      const sku = p.sku || `LSMX-${p.id}`;
      try {
        const r = await updateEbayQuantity(sku, 0, env);
        if ((r.steps_done || []).includes("offer_withdrawn")) {
          withdrawn++; done.push(sku);
          console.log(`[filet] ✅ ${sku} retirée d'eBay (plus dispo sur le site)`);
        }
      } catch (e) {
        if (!/Aucune Offer/.test(e.message)) {
          errors.push(`${sku}: ${e.message.slice(0, 150)}`);
          console.log(`[filet] ⚠️ ${sku}: ${e.message.slice(0, 200)}`);
        }
      }
    }
    if (list.length < 100) break;
    page++;
  }
  return { checked, withdrawn, withdrawn_skus: done, errors: errors.slice(0, 8) };
}

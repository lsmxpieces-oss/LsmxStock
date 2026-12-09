<?php
/**
 * LSMX — Page « Contenu du bac » (QR code collé sur chaque bac)
 * Adresse : https://lsmx-pieces.com/bac/C11?k=CODE
 * - Aucune connexion demandée : le code secret dans le lien suffit.
 * - Affiche les pièces dont le champ « Emplacement » (lsmx_emplacement) = le bac.
 * - Page non indexée par Google, jamais mise en cache.
 */
if ( ! defined( 'ABSPATH' ) ) exit;

define( 'LSMX_BAC_KEY', 'dc848d1589' ); // code secret présent dans les QR codes

add_action( 'template_redirect', function () {
    $path = trim( (string) parse_url( $_SERVER['REQUEST_URI'], PHP_URL_PATH ), '/' );
    if ( ! preg_match( '#^bac/([A-Za-z0-9 _-]{1,20})$#', urldecode( $path ), $m ) ) return;

    if ( ! defined( 'DONOTCACHEPAGE' ) ) define( 'DONOTCACHEPAGE', true );
    do_action( 'litespeed_control_set_nocache', 'lsmx bac' );
    nocache_headers();
    header( 'X-Robots-Tag: noindex, nofollow' );
    header( 'Content-Type: text/html; charset=utf-8' );

    $norm = function ( $s ) { return strtoupper( preg_replace( '/[^A-Za-z0-9]/', '', (string) $s ) ); };
    $bac  = $norm( $m[1] );
    $key  = isset( $_GET['k'] ) ? (string) $_GET['k'] : '';
    if ( ! hash_equals( LSMX_BAC_KEY, $key ) && ! current_user_can( 'manage_woocommerce' ) ) {
        status_header( 403 );
        echo '<!DOCTYPE html><meta name="viewport" content="width=device-width,initial-scale=1"><body style="background:#0f0b14;color:#a597b5;font-family:system-ui;display:grid;place-items:center;min-height:100vh;margin:0">Lien incomplet : rescanne le QR code du bac.</body>';
        exit;
    }
    status_header( 200 );

    global $wpdb;
    $ids = $wpdb->get_col( $wpdb->prepare(
        "SELECT pm.post_id FROM {$wpdb->postmeta} pm JOIN {$wpdb->posts} p ON p.ID = pm.post_id
         WHERE pm.meta_key = 'lsmx_emplacement' AND p.post_type = 'product' AND p.post_status IN ('publish','private','draft','pending')
         AND REPLACE(REPLACE(REPLACE(UPPER(pm.meta_value),' ',''),'-',''),'_','') = %s",
        $bac
    ) );

    $dispo = array(); $vendu = array(); $total = 0;
    foreach ( $ids as $id ) {
        $p = wc_get_product( $id );
        if ( ! $p ) continue;
        $img = wp_get_attachment_image_url( $p->get_image_id(), 'thumbnail' );
        $it  = array(
            'n'    => $p->get_name(),
            'sku'  => $p->get_sku(),
            'prix' => (float) $p->get_price(),
            'etat' => (string) $p->get_meta( 'etat_du_produit' ),
            'img'  => $img ? $img : wc_placeholder_img_src( 'thumbnail' ),
            'url'  => $p->get_status() === 'publish' ? get_permalink( $id ) : '',
        );
        $sold = ! $p->is_in_stock() || ( $p->managing_stock() && (int) $p->get_stock_quantity() <= 0 );
        if ( $sold ) { $vendu[] = $it; } else { $dispo[] = $it; $total += $it['prix']; }
    }
    $by = function ( $a, $b ) { return strcmp( $b['sku'], $a['sku'] ); };
    usort( $dispo, $by ); usort( $vendu, $by );

    $e    = function ( $s ) { return esc_html( $s ); };
    $prix = function ( $v ) { return $v ? number_format( $v, 0, ',', ' ' ) . ' €' : '—'; };
    $row  = function ( $it, $sold ) use ( $e, $prix ) {
        $tag = $it['url'] && ! $sold ? 'a href="' . esc_url( $it['url'] ) . '"' : 'div';
        $end = $it['url'] && ! $sold ? 'a' : 'div';
        return '<' . $tag . ' class="it' . ( $sold ? ' sold' : '' ) . '"><img src="' . esc_url( $it['img'] ) . '" alt="" loading="lazy">'
             . '<div class="t"><b>' . $e( $it['n'] ) . '</b><span>' . $e( $it['sku'] ) . ( $it['etat'] ? ' · ' . $e( $it['etat'] ) : '' ) . ( $sold ? ' · <i>vendue</i>' : '' ) . '</span></div>'
             . '<div class="p">' . $prix( $it['prix'] ) . '</div></' . $end . '>';
    };
    $n = count( $dispo );
    ?><!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#0f0b14"><title>Bac <?php echo $e( $bac ); ?> · LSMX</title>
<link href="https://fonts.googleapis.com/css2?family=Bebas+Neue&family=Barlow:wght@500;600;700&display=swap" rel="stylesheet">
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{background:#0f0b14;color:#f3ecf7;font-family:'Barlow',system-ui,sans-serif;min-height:100vh;
 background-image:radial-gradient(700px 320px at 100% -10%,rgba(255,122,26,.18),transparent 60%),radial-gradient(600px 400px at -20% 110%,rgba(163,59,255,.14),transparent 60%);background-attachment:fixed}
.w{max-width:560px;margin:0 auto;padding:22px 16px 40px}
.top{display:flex;align-items:flex-end;justify-content:space-between;gap:12px;margin-bottom:18px}
.lg{font-family:'Bebas Neue';font-size:22px;letter-spacing:2px;color:#a597b5}
.bac{font-family:'Bebas Neue';font-size:92px;line-height:.82;background:linear-gradient(135deg,#ff7a1a,#ff4f6d 55%,#a33bff);-webkit-background-clip:text;background-clip:text;color:transparent}
.kp{display:flex;gap:8px;margin-bottom:16px}
.k{flex:1;background:#1e1628;border:1px solid #33274a;border-radius:14px;padding:10px 12px}
.k small{display:block;font-size:11px;letter-spacing:1.5px;text-transform:uppercase;color:#a597b5;font-weight:700}
.k b{font-family:'Bebas Neue';font-size:32px;line-height:1.1}
.l{display:flex;flex-direction:column;gap:7px}
.it{display:flex;align-items:center;gap:11px;background:#1e1628;border:1px solid #33274a;border-radius:14px;padding:8px 12px 8px 8px;color:inherit;text-decoration:none}
.it img{width:52px;height:52px;border-radius:10px;object-fit:cover;flex:none;background:#000}
.t{flex:1;min-width:0}
.t b{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-size:14.5px;line-height:1.25;font-weight:600}
.t span{display:block;font-size:12px;color:#a597b5;margin-top:2px;font-variant-numeric:tabular-nums}
.p{font-family:'Bebas Neue';font-size:24px;color:#ffb23f;white-space:nowrap}
.sold{opacity:.45}.sold .p{color:#a597b5;text-decoration:line-through}
.sold i{color:#ff4f6d;font-style:normal;font-weight:700}
h2{font-size:12px;letter-spacing:2px;text-transform:uppercase;color:#a597b5;margin:20px 2px 8px}
.e{text-align:center;color:#a597b5;padding:40px 10px;background:#1e1628;border-radius:14px}
.f{text-align:center;color:#5d4f6d;font-size:12px;margin-top:24px}
</style></head><body><div class="w">
<div class="top"><div><div class="lg">LSMX · BAC</div><div class="bac"><?php echo $e( $bac ); ?></div></div></div>
<?php if ( $n || $vendu ) : ?>
<div class="kp"><div class="k"><small>Pièces</small><b><?php echo $n; ?></b></div><div class="k"><small>Valeur</small><b><?php echo $prix( $total ); ?></b></div></div>
<div class="l"><?php foreach ( $dispo as $it ) echo $row( $it, false ); ?></div>
<?php if ( $vendu ) : ?><h2>Vendues · à sortir du bac si encore là</h2><div class="l"><?php foreach ( $vendu as $it ) echo $row( $it, true ); ?></div><?php endif; ?>
<?php else : ?>
<div class="e">Aucune pièce enregistrée dans ce bac.<br><small>Vérifie le champ « Emplacement » des fiches.</small></div>
<?php endif; ?>
<div class="f">Mis à jour en direct · <?php echo esc_html( wp_date( 'd/m/Y H:i' ) ); ?></div>
</div></body></html>
<?php
    exit;
} );

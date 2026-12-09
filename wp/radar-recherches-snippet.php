<?php
/**
 * LSMX — Radar des recherches v1
 * ---------------------------------------------------------------
 * Enregistre ce que les clients cherchent sur lsmx-pieces.com SANS rien trouver
 * (barre FiboSearch + page de résultats), et aussi les recherches dont tous
 * les résultats sont des pièces déjà VENDUES (on l'a eue, on peut la retrouver).
 *
 *  - Regroupe les recherches identiques : "pompe cr 250" = "250 CR pompe" = "pompes cr250"
 *  - Ne compte pas la frappe en cours : "pom", "pomp", "pompe" = une seule recherche
 *  - Ignore les admins connectés (Esteban / Maxence) et les robots
 *  - Aucune adresse IP stockée (empreinte anonyme qui change chaque jour)
 *  - Page admin : Produits > 🔎 Radar (7 / 30 / 90 / 365 jours, bouton "Masquer")
 *  - Mail récapitulatif chaque lundi vers 8 h
 *  - API pour le Hub : GET /wp-json/lsmx/v1/radar?days=30 (compte admin uniquement)
 *  - Données de plus de 400 jours supprimées automatiquement
 *
 * WPCode : Ajouter un snippet > « Code PHP » > Insertion « Exécuter partout » > Activer.
 * À installer EN PLUS de « Recherche intelligente v2 » (il réutilise sa normalisation).
 */
if ( ! defined( 'ABSPATH' ) ) exit;

// ===== RÉGLAGES =====
if ( ! defined( 'LSMX_RADAR_EMAIL' ) ) define( 'LSMX_RADAR_EMAIL', '' ); // vide = email admin WordPress
define( 'LSMX_RADAR_DB_VER', '1' );
// ====================

function lsmx_radar_table() {
    global $wpdb;
    return $wpdb->prefix . 'lsmx_radar';
}

/* ------------------------------------------------------------------
 * Création de la table (une seule fois)
 * ------------------------------------------------------------------ */
add_action( 'init', function () {
    if ( get_option( 'lsmx_radar_db' ) === LSMX_RADAR_DB_VER ) return;
    global $wpdb;
    require_once ABSPATH . 'wp-admin/includes/upgrade.php';
    $t = lsmx_radar_table();
    $c = $wpdb->get_charset_collate();
    dbDelta( "CREATE TABLE $t (
        id bigint(20) unsigned NOT NULL AUTO_INCREMENT,
        q varchar(190) NOT NULL,
        qkey varchar(190) NOT NULL,
        sold tinyint(1) NOT NULL DEFAULT 0,
        src varchar(10) NOT NULL DEFAULT '',
        visitor char(32) NOT NULL,
        created datetime NOT NULL,
        PRIMARY KEY  (id),
        KEY qkey (qkey),
        KEY created (created),
        KEY visitor (visitor)
    ) $c;" );
    update_option( 'lsmx_radar_db', LSMX_RADAR_DB_VER, true );
} );

/* ------------------------------------------------------------------
 * Outils
 * ------------------------------------------------------------------ */

/** Clé de regroupement : mots normalisés, sans mots vides, au singulier, triés */
function lsmx_radar_key( $q ) {
    if ( function_exists( 'lsmx_s_norm' ) ) {
        $n = lsmx_s_norm( $q );
    } else {
        $n = mb_strtolower( remove_accents( html_entity_decode( (string) $q, ENT_QUOTES, 'UTF-8' ) ), 'UTF-8' );
        $n = preg_replace( '/[^a-z0-9]+/', ' ', $n );
        $n = preg_replace( '/([a-z])([0-9])/', '$1 $2', $n );
        $n = preg_replace( '/([0-9])([a-z])/', '$1 $2', $n );
    }
    $stop  = function_exists( 'lsmx_s_stopwords' ) ? lsmx_s_stopwords() : array();
    $words = array();
    foreach ( explode( ' ', trim( $n ) ) as $w ) {
        if ( $w === '' || in_array( $w, $stop, true ) ) continue;
        if ( ! ctype_digit( $w ) && strlen( $w ) > 4 && preg_match( '/[sx]$/', $w ) ) $w = substr( $w, 0, -1 ); // pluriel
        $words[] = $w;
    }
    $words = array_values( array_unique( $words ) );
    sort( $words, SORT_STRING );
    return substr( implode( ' ', $words ), 0, 190 );
}

function lsmx_radar_is_bot() {
    $ua = isset( $_SERVER['HTTP_USER_AGENT'] ) ? strtolower( $_SERVER['HTTP_USER_AGENT'] ) : '';
    if ( $ua === '' ) return true;
    return (bool) preg_match( '/bot|crawl|spider|slurp|facebookexternalhit|preview|monitor|curl|wget|python|headless|lsmx-/', $ua );
}

/** Empreinte anonyme du visiteur (change chaque jour, aucune IP stockée) */
function lsmx_radar_visitor() {
    $ip = ! empty( $_SERVER['HTTP_CF_CONNECTING_IP'] ) ? $_SERVER['HTTP_CF_CONNECTING_IP']
        : ( isset( $_SERVER['REMOTE_ADDR'] ) ? $_SERVER['REMOTE_ADDR'] : '' );
    $ua = isset( $_SERVER['HTTP_USER_AGENT'] ) ? $_SERVER['HTTP_USER_AGENT'] : '';
    return md5( $ip . '|' . $ua . '|' . wp_salt( 'auth' ) . '|' . gmdate( 'Y-m-d' ) );
}

/**
 * Enregistre une recherche.
 * $status : 'none' (aucun résultat), 'sold' (que des pièces vendues), 'ok' (trouvé)
 */
function lsmx_radar_record( $phrase, $status, $src ) {
    if ( ( function_exists( 'current_user_can' ) && current_user_can( 'manage_woocommerce' ) ) || lsmx_radar_is_bot() ) return;

    $q = trim( preg_replace( '/\s+/', ' ', wp_strip_all_tags( (string) $phrase ) ) );
    if ( mb_strlen( $q ) < 3 ) return;
    $q   = mb_substr( $q, 0, 190 );
    $key = lsmx_radar_key( $q );
    if ( $key === '' ) return;

    global $wpdb;
    $t   = lsmx_radar_table();
    $vis = lsmx_radar_visitor();
    $now = wp_date( 'Y-m-d H:i:s' );

    // Dernière recherche de ce visiteur dans les 90 dernières secondes (frappe en cours)
    $last = $wpdb->get_row( $wpdb->prepare(
        "SELECT id, q FROM $t WHERE visitor = %s AND created >= %s ORDER BY id DESC LIMIT 1",
        $vis, wp_date( 'Y-m-d H:i:s', time() - 90 )
    ) );
    $a = $last ? mb_strtolower( $last->q, 'UTF-8' ) : null;
    $b = mb_strtolower( $q, 'UTF-8' );

    if ( $status === 'ok' ) {
        // Il a continué à taper et a fini par trouver : on retire la ligne précédente
        if ( $last && $a !== $b && strpos( $b, $a ) === 0 ) $wpdb->delete( $t, array( 'id' => (int) $last->id ) );
        return;
    }

    $row = array( 'q' => $q, 'qkey' => $key, 'sold' => ( $status === 'sold' ) ? 1 : 0, 'src' => $src, 'visitor' => $vis, 'created' => $now );

    if ( $last ) {
        if ( $a === $b ) return; // même recherche (ex : barre puis page de résultats)
        if ( strpos( $b, $a ) === 0 || strpos( $a, $b ) === 0 ) { // il complète ou corrige sa frappe
            $wpdb->update( $t, $row, array( 'id' => (int) $last->id ) );
            return;
        }
    }
    $wpdb->insert( $t, $row );
}

/* ------------------------------------------------------------------
 * 1) Barre de recherche FiboSearch (passe APRÈS le moteur LSMX v2)
 * ------------------------------------------------------------------ */
add_filter( 'dgwt/wcas/search_results/output', function ( $output ) {
    $phrase = isset( $_REQUEST['s'] ) ? $_REQUEST['s'] : ( isset( $_REQUEST['phrase'] ) ? $_REQUEST['phrase'] : '' );
    $phrase = sanitize_text_field( wp_unslash( $phrase ) );

    $first = null;
    if ( ! empty( $output['suggestions'] ) && is_array( $output['suggestions'] ) ) {
        foreach ( $output['suggestions'] as $s ) {
            if ( isset( $s['type'] ) && in_array( $s['type'], array( 'product', 'product_variation' ), true ) ) { $first = $s; break; }
        }
    }
    if ( ! $first ) {
        lsmx_radar_record( $phrase, 'none', 'barre' );
    } else {
        // Le moteur LSMX met les pièces en stock en premier : si la 1re est vendue, toutes le sont
        $p = isset( $first['post_id'] ) ? wc_get_product( (int) $first['post_id'] ) : null;
        lsmx_radar_record( $phrase, ( $p && ! $p->is_in_stock() ) ? 'sold' : 'ok', 'barre' );
    }
    return $output;
}, 10000, 1 );

/* ------------------------------------------------------------------
 * 2) Page de résultats /?s=...
 * ------------------------------------------------------------------ */
add_action( 'template_redirect', function () {
    if ( is_admin() || ! is_search() || (int) get_query_var( 'paged' ) > 1 ) return;
    global $wp_query;
    $phrase = get_search_query( false );
    if ( empty( $wp_query->posts ) ) {
        lsmx_radar_record( $phrase, 'none', 'page' );
        return;
    }
    $first = $wp_query->posts[0];
    $p     = ( $first && $first->post_type === 'product' ) ? wc_get_product( $first->ID ) : null;
    lsmx_radar_record( $phrase, ( $p && ! $p->is_in_stock() ) ? 'sold' : 'ok', 'page' );
}, 20 );

/* ------------------------------------------------------------------
 * Statistiques (utilisées par la page admin, le mail et le Hub)
 * ------------------------------------------------------------------ */
function lsmx_radar_stats( $days = 7, $limit = 50 ) {
    global $wpdb;
    $t     = lsmx_radar_table();
    $since = wp_date( 'Y-m-d H:i:s', time() - (int) $days * DAY_IN_SECONDS );
    $rows  = $wpdb->get_results( $wpdb->prepare(
        "SELECT qkey, MAX(q) AS q, COUNT(*) AS fois, COUNT(DISTINCT visitor) AS personnes,
                MAX(sold) AS vendu, MAX(created) AS derniere
         FROM $t WHERE created >= %s
         GROUP BY qkey
         ORDER BY personnes DESC, fois DESC, derniere DESC
         LIMIT %d",
        $since, (int) $limit * 3
    ), ARRAY_A );

    $ignored = (array) get_option( 'lsmx_radar_ignored', array() );
    $out = array( 'jours' => (int) $days, 'introuvables' => array(), 'deja_vendues' => array() );
    foreach ( (array) $rows as $r ) {
        if ( in_array( $r['qkey'], $ignored, true ) ) continue;
        $item = array(
            'recherche' => $r['q'],
            'cle'       => $r['qkey'],
            'personnes' => (int) $r['personnes'],
            'fois'      => (int) $r['fois'],
            'derniere'  => $r['derniere'],
        );
        $bucket = $r['vendu'] ? 'deja_vendues' : 'introuvables';
        if ( count( $out[ $bucket ] ) < $limit ) $out[ $bucket ][] = $item;
    }
    return $out;
}

/* ------------------------------------------------------------------
 * 3) Page admin : Produits > 🔎 Radar
 * ------------------------------------------------------------------ */
add_action( 'admin_menu', function () {
    add_submenu_page( 'edit.php?post_type=product', 'Radar des recherches', '🔎 Radar', 'manage_woocommerce', 'lsmx-radar', 'lsmx_radar_page' );
} );

add_action( 'admin_init', function () {
    if ( empty( $_GET['page'] ) || $_GET['page'] !== 'lsmx-radar' || empty( $_GET['radar_action'] ) ) return;
    if ( ! current_user_can( 'manage_woocommerce' ) ) return;
    check_admin_referer( 'lsmx_radar' );
    $act = sanitize_key( $_GET['radar_action'] );
    $ign = (array) get_option( 'lsmx_radar_ignored', array() );
    if ( $act === 'masquer' && ! empty( $_GET['cle'] ) ) {
        $ign[] = sanitize_text_field( wp_unslash( $_GET['cle'] ) );
        update_option( 'lsmx_radar_ignored', array_values( array_unique( $ign ) ), false );
    } elseif ( $act === 'reafficher' ) {
        update_option( 'lsmx_radar_ignored', array(), false );
    } elseif ( $act === 'mail' ) {
        lsmx_radar_send_mail();
    }
    $days = isset( $_GET['jours'] ) ? (int) $_GET['jours'] : 30;
    wp_safe_redirect( admin_url( 'edit.php?post_type=product&page=lsmx-radar&jours=' . $days . '&fait=' . $act ) );
    exit;
} );

function lsmx_radar_page() {
    $days = isset( $_GET['jours'] ) ? (int) $_GET['jours'] : 30;
    if ( ! in_array( $days, array( 7, 30, 90, 365 ), true ) ) $days = 30;
    $st   = lsmx_radar_stats( $days, 100 );
    $base = admin_url( 'edit.php?post_type=product&page=lsmx-radar' );
    $act  = function ( $a, $extra = array() ) use ( $base, $days ) {
        return wp_nonce_url( add_query_arg( array_merge( array( 'radar_action' => $a, 'jours' => $days ), $extra ), $base ), 'lsmx_radar' );
    };
    $nbIgn = count( (array) get_option( 'lsmx_radar_ignored', array() ) );

    echo '<div class="wrap"><h1>🔎 Radar des recherches</h1>';
    if ( ! empty( $_GET['fait'] ) && $_GET['fait'] === 'mail' ) echo '<div class="notice notice-success"><p>Résumé envoyé.</p></div>';
    echo '<p>Ce que les clients ont cherché sur le site sans trouver. Les admins connectés ne sont pas comptés : pour tester, utilise une fenêtre privée.</p><p>';
    foreach ( array( 7 => '7 jours', 30 => '30 jours', 90 => '3 mois', 365 => '1 an' ) as $d => $l ) {
        $cls = ( $d === $days ) ? 'button button-primary' : 'button';
        echo '<a class="' . $cls . '" href="' . esc_url( add_query_arg( 'jours', $d, $base ) ) . '">' . esc_html( $l ) . '</a> ';
    }
    echo ' &nbsp; <a class="button" href="' . esc_url( $act( 'mail' ) ) . '">📧 Envoyer le résumé maintenant</a>';
    if ( $nbIgn ) echo ' <a class="button" href="' . esc_url( $act( 'reafficher' ) ) . '">Réafficher les ' . (int) $nbIgn . ' masquées</a>';
    echo '</p>';

    $table = function ( $title, $help, $items ) use ( $act ) {
        echo '<h2>' . esc_html( $title ) . ' (' . count( $items ) . ')</h2><p class="description">' . esc_html( $help ) . '</p>';
        if ( ! $items ) { echo '<p><em>Rien pour cette période.</em></p>'; return; }
        echo '<table class="widefat striped" style="max-width:1000px"><thead><tr><th>Recherche</th><th>Personnes</th><th>Fois</th><th>Dernière</th><th></th></tr></thead><tbody>';
        foreach ( $items as $it ) {
            echo '<tr><td><strong>' . esc_html( $it['recherche'] ) . '</strong></td>'
               . '<td>' . (int) $it['personnes'] . '</td><td>' . (int) $it['fois'] . '</td>'
               . '<td>' . esc_html( mysql2date( 'd/m/Y H:i', $it['derniere'] ) ) . '</td>'
               . '<td><a href="' . esc_url( home_url( '/?s=' . rawurlencode( $it['recherche'] ) . '&post_type=product' ) ) . '" target="_blank">Tester</a> · '
               . '<a href="' . esc_url( $act( 'masquer', array( 'cle' => $it['cle'] ) ) ) . '">Masquer</a></td></tr>';
        }
        echo '</tbody></table>';
    };
    $table( '❌ Introuvables', 'Aucune pièce sur le site ne correspond : pièces ou motos à rechercher en priorité.', $st['introuvables'] );
    $table( '🔁 Déjà vendues', 'On a eu cette pièce, elle est partie : elle se revend, ça vaut le coup d\'en retrouver.', $st['deja_vendues'] );
    echo '</div>';
}

/* ------------------------------------------------------------------
 * 4) Mail du lundi
 * ------------------------------------------------------------------ */
add_action( 'init', function () {
    if ( wp_next_scheduled( 'lsmx_radar_weekly' ) ) return;
    $d = new DateTime( 'next monday 08:00', new DateTimeZone( 'Europe/Paris' ) );
    wp_schedule_event( $d->getTimestamp(), 'weekly', 'lsmx_radar_weekly' );
} );

add_action( 'lsmx_radar_weekly', function () {
    lsmx_radar_send_mail();
    global $wpdb; // purge des vieilles données
    $wpdb->query( $wpdb->prepare( 'DELETE FROM ' . lsmx_radar_table() . ' WHERE created < %s', wp_date( 'Y-m-d H:i:s', time() - 400 * DAY_IN_SECONDS ) ) );
} );

function lsmx_radar_send_mail() {
    $st = lsmx_radar_stats( 7, 15 );
    $to = LSMX_RADAR_EMAIL ? LSMX_RADAR_EMAIL : get_option( 'admin_email' );

    $list = function ( $items ) {
        if ( ! $items ) return '<p style="color:#888"><em>Rien cette semaine.</em></p>';
        $h = '<table cellpadding="6" style="border-collapse:collapse;font-family:Arial,sans-serif;font-size:14px">';
        foreach ( $items as $i => $it ) {
            $h .= '<tr style="border-bottom:1px solid #eee"><td style="color:#999">' . ( $i + 1 ) . '.</td><td><strong>' . esc_html( $it['recherche'] ) . '</strong></td>'
                . '<td style="color:#E3001B">' . (int) $it['personnes'] . ' pers.</td></tr>';
        }
        return $h . '</table>';
    };

    $html = '<div style="font-family:Arial,sans-serif;max-width:600px">'
          . '<h2 style="margin:0 0 4px">🔎 Radar LSMX — la semaine</h2>'
          . '<p style="color:#666;margin:0 0 18px">Ce que les clients ont cherché sur lsmx-pieces.com ces 7 derniers jours.</p>'
          . '<h3 style="margin:18px 0 6px">❌ Introuvables</h3>' . $list( $st['introuvables'] )
          . '<h3 style="margin:18px 0 6px">🔁 Déjà vendues (à retrouver)</h3>' . $list( $st['deja_vendues'] )
          . '<p style="margin-top:22px"><a href="' . esc_url( admin_url( 'edit.php?post_type=product&page=lsmx-radar&jours=30' ) ) . '">Voir le radar complet</a></p></div>';

    $n = count( $st['introuvables'] ) + count( $st['deja_vendues'] );
    wp_mail( $to, '🔎 Radar LSMX — ' . $n . ' recherche' . ( $n > 1 ? 's' : '' ) . ' à regarder', $html, array( 'Content-Type: text/html; charset=UTF-8' ) );
}

/* ------------------------------------------------------------------
 * 5) API pour le Hub : GET /wp-json/lsmx/v1/radar?days=30
 * ------------------------------------------------------------------ */
add_action( 'rest_api_init', function () {
    register_rest_route( 'lsmx/v1', '/radar', array(
        'methods'             => 'GET',
        'permission_callback' => function () { return current_user_can( 'manage_woocommerce' ); },
        'callback'            => function ( $r ) {
            $d = (int) $r->get_param( 'days' );
            $d = $d > 0 ? min( 365, $d ) : 30;
            return lsmx_radar_stats( $d, 100 );
        },
    ) );
} );

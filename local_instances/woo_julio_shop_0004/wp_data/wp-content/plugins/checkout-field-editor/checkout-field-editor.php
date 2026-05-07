<?php
/**
 * Plugin Name: Checkout Field Editor for WooCommerce
 * Description: Easily disable checkout fields in WooCommerce.
 * Version: 1.0.0
 * Author: Scott Paterson
 * Text Domain: checkout-field-editor
 * Domain Path: /languages
 * Requires at least: 6.0
 * Requires PHP: 7.0
 * WC requires at least: 5.0
 * WC tested up to: 9.0
 * Requires Plugins: woocommerce
 * License: GPL2
 * License URI: http://www.gnu.org/licenses/gpl-2.0.txt
 */

if ( ! defined( 'ABSPATH' ) ) {
    exit; // Exit if accessed directly
}

// Define plugin file constant
define( 'CFEWP_PLUGIN_FILE', __FILE__ );
define( 'CFEWP_PLUGIN_SLUG', 'checkout-field-editor' );
define( 'CFEWP_VERSION', '1.0.0' );

// Include required files
require_once plugin_dir_path( __FILE__ ) . 'includes/class-cfewp-checkout-fields.php';
require_once plugin_dir_path( __FILE__ ) . 'includes/class-cfewp-helper.php';
require_once plugin_dir_path( __FILE__ ) . 'includes/class-cfewp-admin.php';

// Initialize admin
CFEWP_Checkout_Fields::include_files();
CFEWP_Helper::init();
CFEWP_Admin::init();

/**
 * Set transient on plugin activation
 */
function cfewp_activate() {
    set_transient( 'cfewp_activated', true, 5 );
}
register_activation_hook( __FILE__, 'cfewp_activate' );
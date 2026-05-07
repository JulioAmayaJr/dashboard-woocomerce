<?php
/**
 * Class CFEWP_Helper
 *
 * Handles helper functionality for Checkout Field Editor
 */
class CFEWP_Helper {
    /**
     * Initialize admin hooks
     */
    public static function init() {
        // Check if WooCommerce is active
        if ( ! in_array( 'woocommerce/woocommerce.php', apply_filters( 'active_plugins', get_option( 'active_plugins' ) ) ) ) {
            return;
        }

        // Add admin hooks
        add_action('admin_enqueue_scripts', array(__CLASS__, 'enqueue_admin_assets'));
        add_action('admin_menu', array(__CLASS__, 'add_settings_page'), 60);
        add_action('admin_notices', array(__CLASS__, 'admin_notice'));
        add_filter('plugin_action_links_' . plugin_basename(CFEWP_PLUGIN_FILE), array(__CLASS__, 'plugin_action_links'));
        add_action('before_woocommerce_init', array(__CLASS__, 'declare_hpos_compatibility'));
    }

    /**
     * Declare compatibility with WooCommerce HPOS (High-Performance Order Storage)
     */
    public static function declare_hpos_compatibility() {
        if ( class_exists( 'Automattic\WooCommerce\Utilities\FeaturesUtil' ) ) {
            \Automattic\WooCommerce\Utilities\FeaturesUtil::declare_compatibility( 'custom_order_tables', CFEWP_PLUGIN_FILE, true );
        }
    }

    /**
     * Enqueue admin assets for the plugin settings page
     */
    public static function enqueue_admin_assets($hook) {
        if (!current_user_can('manage_woocommerce')) {
            return;
        }
        
        // Check if we're on our specific settings page using the hook
        if ($hook === 'woocommerce_page_cfewp-settings') {
            wp_enqueue_style(
                'cfewp-admin-css',
                plugin_dir_url(dirname(__FILE__)) . 'assets/admin.css',
                array(),
                CFEWP_VERSION
            );
            
            wp_enqueue_script(
                'cfewp-admin-js',
                plugin_dir_url(dirname(__FILE__)) . 'assets/admin.js',
                array('jquery'),
                CFEWP_VERSION,
                true
            );
            
            // Add nonce and translations for AJAX
            wp_localize_script('cfewp-admin-js', 'cfewp_params', array(
                'nonce' => wp_create_nonce('cfewp_nonce'),
                'success_message' => __('Settings saved successfully!', 'checkout-field-editor')
            ));
        }
    }

    /**
     * Add settings page to WooCommerce menu
     */
    public static function add_settings_page() {
        add_submenu_page(
            'woocommerce',
            __( 'Checkout Fields', 'checkout-field-editor' ),
            __( 'Checkout Fields', 'checkout-field-editor' ),
            'manage_woocommerce',
            'cfewp-settings',
            array(__CLASS__, 'render_settings_page')
        );
    }

    /**
     * Render the settings page
     */
    public static function render_settings_page() {
        CFEWP_Admin::render_settings_page();
    }

    /**
     * Show admin notice on plugin activation
     */
    public static function admin_notice() {
        if ( get_transient( 'cfewp_activated' ) ) {
            ?>
            <div class="notice notice-success is-dismissible">
                <p><?php 
                    $message = sprintf(
                        /* translators: %s: Settings page URL */
                        __( 'Thank you for installing Checkout Field Editor. Please <a href="%s">configure your settings</a> to start customizing your checkout fields.', 'checkout-field-editor' ),
                        esc_url( admin_url( 'admin.php?page=cfewp-settings' ) )
                    );
                    echo wp_kses_post( $message );
                ?></p>
            </div>
            <?php
            delete_transient( 'cfewp_activated' );
        }
    }

    /**
     * Add settings link on plugin page
     */
    public static function plugin_action_links( $links ) {
        $settings_link = '<a href="' . admin_url( 'admin.php?page=cfewp-settings' ) . '">' . __( 'Settings', 'checkout-field-editor' ) . '</a>';
        array_unshift( $links, $settings_link );
        return $links;
    }
} 
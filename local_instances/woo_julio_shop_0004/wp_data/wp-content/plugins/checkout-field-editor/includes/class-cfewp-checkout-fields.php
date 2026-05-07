<?php
/**
 * Class CFEWP_Checkout_Fields
 *
 * Handles including necessary files for the plugin
 */
class CFEWP_Checkout_Fields {
    /**
     * Default field settings
     */
    private static $default_field_settings = array(
        'billing_first_name'   => false,
        'billing_last_name'    => false,
        'billing_company'      => false,
        'billing_address_1'    => false,
        'billing_address_2'    => false,
        'billing_city'         => false,
        'billing_postcode'     => false,
        'billing_country'      => false,
        'billing_state'        => false,
        'billing_phone'        => false,
        'billing_email'        => false,
        'shipping_first_name'  => false,
        'shipping_last_name'   => false,
        'shipping_company'     => false,
        'shipping_address_1'   => false,
        'shipping_address_2'   => false,
        'shipping_city'        => false,
        'shipping_postcode'    => false,
        'shipping_country'     => false,
        'shipping_state'       => false,
        'order_comments'       => false
    );

    /**
     * Include required files
     */
    public static function include_files() {
        // Initialize the checkout fields functionality
        add_action('plugins_loaded', array(__CLASS__, 'init'));
    }

    /**
     * Initialize the checkout fields functionality
     */
    public static function init() {
        // Remove fields based on settings
        add_filter('woocommerce_checkout_fields', array(__CLASS__, 'remove_checkout_fields'), 99);
        
        // Get settings and apply filters conditionally
        $settings = self::get_field_settings();
        
        // Disable order notes only if set in settings
        if (isset($settings['order_comments']) && $settings['order_comments']) {
            add_filter('woocommerce_enable_order_notes_field', '__return_false');
        }
        
        // Check if ANY shipping field is enabled (not disabled)
        $any_shipping_field_enabled = false;
        foreach ($settings as $field => $disabled) {
            if (strpos($field, 'shipping_') === 0 && !$disabled) {
                $any_shipping_field_enabled = true;
                break;
            }
        }
        
        // If no shipping fields are enabled, hide the shipping section completely
        if (!$any_shipping_field_enabled) {
            // Hide the shipping address toggle completely
            add_filter('woocommerce_cart_needs_shipping_address', '__return_false');
            
            // Force shipping to billing address
            add_filter('woocommerce_ship_to_different_address_checked', '__return_false');
            
            // Force WooCommerce shipping destination setting
            add_filter('option_woocommerce_ship_to_destination', function($value) {
                return 'billing_only';
            }, 100);
            
            // Remove shipping fields from checkout
            add_filter('woocommerce_checkout_fields', function($fields) {
                if (isset($fields['shipping'])) {
                    foreach ($fields['shipping'] as $key => $field) {
                        unset($fields['shipping'][$key]);
                    }
                }
                return $fields;
            }, 100);
        }
    }

    /**
     * Get field settings from options
     *
     * @return array Field settings
     */
    private static function get_field_settings() {
        $settings = get_option('cfewp_checkout_fields_settings', array());
        $settings = wp_parse_args($settings, self::$default_field_settings);
        
        // Allow developers to filter which fields are disabled
        return apply_filters('cfewp_disabled_checkout_fields', $settings);
    }

    /**
     * Remove checkout fields using WooCommerce filter
     *
     * @param array $fields WooCommerce checkout fields
     * @return array Modified checkout fields
     */
    public static function remove_checkout_fields($fields) {
        $field_settings = self::get_field_settings();

        // Remove each field based on settings
        foreach ($field_settings as $field => $should_remove) {
            if ($should_remove) {
                $parts = explode('_', $field, 2);
                if (count($parts) === 2) {
                    $section = $parts[0]; // billing, shipping, order
                    $field_name = $parts[1]; // first_name, last_name, etc.
                    
                    // Handle special case for order_comments
                    if ($field === 'order_comments' && isset($fields['order'][$field])) {
                        unset($fields['order'][$field]);
                    } 
                    // Regular fields
                    elseif (isset($fields[$section][$field])) {
                        unset($fields[$section][$field]);
                    }
                }
            }
        }
        
        return $fields;
    }
}
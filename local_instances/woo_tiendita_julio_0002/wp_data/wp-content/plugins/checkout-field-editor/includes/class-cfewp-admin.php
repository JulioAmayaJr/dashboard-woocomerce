<?php
/**
 * Admin class for Checkout Field Editor
 *
 * @package CFEWP
 */

if ( ! defined( 'ABSPATH' ) ) {
    exit; // Exit if accessed directly
}

/**
 * CFEWP_Admin Class
 */
class CFEWP_Admin {

    /**
     * Constructor
     */
    public function __construct() {
    }

    /**
     * Initialize the class
     */
    public static function init() {
        add_action('wp_ajax_cfewp_save_settings', array('CFEWP_Admin', 'save_settings'));
        $admin = new self();
    }

    /**
     * Save settings via AJAX
     */
    public static function save_settings() {
        if (!current_user_can('manage_woocommerce')) {
            wp_send_json_error('Unauthorized');
        }

        check_ajax_referer('cfewp_nonce', 'nonce');

        $settings = isset($_POST['settings']) ? map_deep(wp_unslash($_POST['settings']), 'sanitize_text_field') : array();
        $sanitized_settings = array();

        // Make sure settings is an array before processing
        if (is_array($settings)) {
            foreach ($settings as $field => $value) {
                // Sanitize the field key (should be a valid field name)
                $field = sanitize_key($field);
                
                // Sanitize and convert to boolean
                $sanitized_settings[$field] = ($value === true || $value === 'true' || $value === 1 || $value === '1');
            }
        }

        update_option('cfewp_checkout_fields_settings', $sanitized_settings);
        wp_send_json_success('Settings saved successfully');
    }

    /**
     * Render the settings page
     */
    public static function render_settings_page() {
        $settings = get_option('cfewp_checkout_fields_settings', array());
        $billing_fields = array(
            'billing_first_name' => __('First Name', 'checkout-field-editor'),
            'billing_last_name' => __('Last Name', 'checkout-field-editor'),
            'billing_email' => __('Email', 'checkout-field-editor'),
            'billing_company' => __('Company', 'checkout-field-editor'),
            'billing_address_1' => __('Address Line 1', 'checkout-field-editor'),
            'billing_address_2' => __('Address Line 2', 'checkout-field-editor'),
            'billing_city' => __('City', 'checkout-field-editor'),
            'billing_postcode' => __('Zip Code / Postcode', 'checkout-field-editor'),
            'billing_country' => __('Country', 'checkout-field-editor'),
            'billing_state' => __('State', 'checkout-field-editor'),
            'billing_phone' => __('Phone', 'checkout-field-editor'),
        );
        $shipping_fields = array(
            'shipping_first_name' => __('First Name', 'checkout-field-editor'),
            'shipping_last_name' => __('Last Name', 'checkout-field-editor'),
            'shipping_company' => __('Company', 'checkout-field-editor'),
            'shipping_address_1' => __('Address Line 1', 'checkout-field-editor'),
            'shipping_address_2' => __('Address Line 2', 'checkout-field-editor'),
            'shipping_city' => __('City', 'checkout-field-editor'),
            'shipping_postcode' => __('Zip Code / Postcode', 'checkout-field-editor'),
            'shipping_country' => __('Country', 'checkout-field-editor'),
            'shipping_state' => __('State', 'checkout-field-editor'),
        );
        $additional_fields = array(
            'order_comments' => __('Order Comments', 'checkout-field-editor'),
        );
        ?>
        <div class="wrap cfewp-settings-wrap">
            <h1><?php echo esc_html__('Checkout Field Editor for WooCommerce', 'checkout-field-editor'); ?></h1>
            <p style="margin-top: 0; color: #555; font-size: 15px;">
                <br>
                <?php echo esc_html__('- If the switch is On (blue), the field will be disabled. If it is Off (gray), the field will not be disabled.', 'checkout-field-editor'); ?>
                <br>
                <?php echo esc_html__('- Note: The Billing First Name, Last Name, and Email fields are typically required by WooCommerce. Disabling them might cause checkout validation issues.', 'checkout-field-editor'); ?>
            </p>
            <br>

            <div class="cfewp-settings-container-wrapper" style="width: 100%; float: left;">




            <div class="cfewp-master-switch">
                <div class="cfewp-field-item">
                    <label class="cfewp-switch">
                        <input type="checkbox" id="cfewp-master-switch" class="cfewp-master-switch-input">
                        <span class="cfewp-slider"></span>
                    </label>
                    <span class="cfewp-field-label"><?php echo esc_html__('Disable All Fields', 'checkout-field-editor'); ?></span>
                </div>
            </div>








                <div class="cfewp-settings-container">
                    <div class="cfewp-settings-section">
                        <h2><?php echo esc_html__('Billing Fields', 'checkout-field-editor'); ?></h2>
                        <div class="cfewp-fields-grid">
                            <?php
                            foreach ($billing_fields as $field => $label) {
                                $checked = isset($settings[$field]) ? $settings[$field] : false;
                                ?>
                                <div class="cfewp-field-item">
                                    <label class="cfewp-switch">
                                        <input type="checkbox" 
                                               name="cfewp_settings[<?php echo esc_attr($field); ?>]" 
                                               value="1" 
                                               class="cfewp-field-switch"
                                               <?php checked($checked, true); ?>>
                                        <span class="cfewp-slider"></span>
                                    </label>
                                    <span class="cfewp-field-label"><?php echo esc_html($label); ?></span>
                                </div>
                                <?php
                            }
                            ?>
                        </div>
                    </div>



                    <div class="cfewp-settings-section">
                        <h2><?php echo esc_html__('Shipping Fields', 'checkout-field-editor'); ?></h2>
                        <div class="cfewp-fields-grid">
                            <?php
                            foreach ($shipping_fields as $field => $label) {
                                $checked = isset($settings[$field]) ? $settings[$field] : false;
                                ?>
                                <div class="cfewp-field-item">
                                    <label class="cfewp-switch">
                                        <input type="checkbox" 
                                               name="cfewp_settings[<?php echo esc_attr($field); ?>]" 
                                               value="1" 
                                               class="cfewp-field-switch"
                                               <?php checked($checked, true); ?>>
                                        <span class="cfewp-slider"></span>
                                    </label>
                                    <span class="cfewp-field-label"><?php echo esc_html($label); ?></span>
                                </div>
                                <?php
                            }
                            ?>
                        </div>
                    </div>



                    <div class="cfewp-settings-section">
                        <h2><?php echo esc_html__('Additional Fields', 'checkout-field-editor'); ?></h2>
                        <div class="cfewp-fields-grid">
                            <?php
                            foreach ($additional_fields as $field => $label) {
                                $checked = isset($settings[$field]) ? $settings[$field] : false;
                                ?>
                                <div class="cfewp-field-item">
                                    <label class="cfewp-switch">
                                        <input type="checkbox" 
                                               name="cfewp_settings[<?php echo esc_attr($field); ?>]" 
                                               value="1" 
                                               class="cfewp-field-switch"
                                               <?php checked($checked, true); ?>>
                                        <span class="cfewp-slider"></span>
                                    </label>
                                    <span class="cfewp-field-label"><?php echo esc_html($label); ?></span>
                                </div>
                                <?php
                            }
                            ?>
                        </div>
                    </div>


                </div>
            </div>

        </div>
        <?php
    }
} 
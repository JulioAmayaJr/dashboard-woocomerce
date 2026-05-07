/**
 * Admin JavaScript for Checkout Field Editor
 */ 

jQuery(document).ready(function($) {
    // Add success message element to the page
    $('body').append('<div class="cfewp-save-success">' + cfewp_params.success_message + '</div>');

    // Function to save settings
    function saveSettings(settings) {
        $.ajax({
            url: ajaxurl,
            type: 'POST',
            data: {
                action: 'cfewp_save_settings',
                nonce: cfewp_params.nonce,
                settings: settings
            },
            success: function(response) {
                if (response.success) {
                    // Show success message
                    $('.cfewp-save-success').fadeIn().delay(2000).fadeOut();
                }
            }
        });
    }

    // Handle master switch
    $('#cfewp-master-switch').on('change', function() {
        const isChecked = $(this).is(':checked');
        
        // Update all field switches
        $('.cfewp-field-switch').prop('checked', isChecked);
        
        // Collect all settings
        const settings = {};
        $('.cfewp-field-switch').each(function() {
            const field = $(this).attr('name').match(/\[(.*?)\]/)[1];
            settings[field] = isChecked;
        });

        // Save settings
        saveSettings(settings);
    });

    // Handle individual field switches
    $('.cfewp-field-switch').on('change', function() {
        const settings = {};
        
        // Collect all settings
        $('.cfewp-field-switch').each(function() {
            const field = $(this).attr('name').match(/\[(.*?)\]/)[1];
            settings[field] = $(this).is(':checked');
        });

        // Update master switch state
        const allChecked = $('.cfewp-field-switch:checked').length === $('.cfewp-field-switch').length;
        $('#cfewp-master-switch').prop('checked', allChecked);

        // Save settings
        saveSettings(settings);
    });

    // Initialize master switch state
    const allChecked = $('.cfewp-field-switch:checked').length === $('.cfewp-field-switch').length;
    $('#cfewp-master-switch').prop('checked', allChecked);
}); 
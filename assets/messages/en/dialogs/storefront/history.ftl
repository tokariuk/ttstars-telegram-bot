messages-history_list_screen =
    <blockquote><b><tg-emoji emoji-id="5382065781095830261">📃</tg-emoji> Operation History</b></blockquote>

    Choose an operation using the buttons below.

messages-history_list_empty_screen =
    <blockquote><b><tg-emoji emoji-id="5382065781095830261">📃</tg-emoji> Operation History</b></blockquote>

    No operations yet. Start with Stars, Premium, or a balance top-up from the main menu.

messages-history_operation_button = #{ $order_id } · { $product } · { $amount } { $currency }

messages-history_page_indicator = { $current }/{ $total }

messages-history_product_stars_button = Stars { $stars }

messages-history_product_premium_button = Premium { $months } months

messages-history_product_gift_button = Gift

messages-history_product_topup_button = Top-up

messages-history_detail_screen =
    <blockquote><b><tg-emoji emoji-id="5382065781095830261">📃</tg-emoji> Operation #{ $order_id }</b></blockquote>

    <b>Status:</b> { $status }
    <b>Product:</b> { $product }
    <b>Provider:</b> { $provider }
    <b>Recipient:</b> { $recipient }
    <b>Amount:</b> <code>{ $amount } { $currency }</code>

    <blockquote expandable><b>Technical details</b>
    <b>Created:</b> { $created }
    <b>Paid:</b> { $paid }
    <b>Fulfilled:</b> { $fulfilled }

    <b>Provider ref:</b> { $provider_ref }
    <b>TX:</b> { $tx_hash }</blockquote>

messages-history_detail_not_found =
    <blockquote><tg-emoji emoji-id="5381889309479574958">⚠️</tg-emoji> Operation not found or unavailable.</blockquote>

messages-profile_screen =
    <blockquote><b><tg-emoji emoji-id="5382268847149590875">👤</tg-emoji> Profile</b></blockquote>

    <b>ID:</b> <code>{ $user_id }</code>
    <b>Currency:</b> <code>{ $currency }</code>
    <b>Balance:</b> <code>{ $balance } { $currency }</code>
    <b>Referral balance:</b> <code>{ $referral_balance } { $currency }</code>

    <b>Purchased Stars:</b> <code>{ $total_stars }</code> <tg-emoji emoji-id="5381819344462327797">⭐</tg-emoji> (<code>{ $total_stars_usd } { $currency }</code>)
    <b>Purchased Premium:</b> <code>{ $total_premiums }</code> months (<code>{ $total_premiums_usd } { $currency }</code>)

messages-currency_screen =
    <blockquote><b><tg-emoji emoji-id="5382268847149590875">👤</tg-emoji> Currency</b></blockquote>

    Current currency: <code>{ $currency }</code>
    Prices and balances will be shown in the currency you pick.

messages-currency_updated =
    <blockquote><tg-emoji emoji-id="5382230286933205157">✅</tg-emoji> Currency saved</blockquote>

    Prices are now shown in <b>{ $currency }</b>.

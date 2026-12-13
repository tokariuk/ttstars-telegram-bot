messages-profile_screen =
    <blockquote><b><tg-emoji emoji-id="5382268847149590875">👤</tg-emoji> Профіль</b></blockquote>

    <b>ID:</b> <code>{ $user_id }</code>
    <b>Валюта:</b> <code>{ $currency }</code>
    <b>Баланс:</b> <code>{ $balance } { $currency }</code>
    <b>Реферальний баланс:</b> <code>{ $referral_balance } { $currency }</code>

    <b>Куплено Stars:</b> <code>{ $total_stars }</code> <tg-emoji emoji-id="5381819344462327797">⭐</tg-emoji> (<code>{ $total_stars_usd } { $currency }</code>)
    <b>Куплено Premium:</b> <code>{ $total_premiums }</code> міс. (<code>{ $total_premiums_usd } { $currency }</code>)

messages-currency_screen =
    <blockquote><b><tg-emoji emoji-id="5382268847149590875">👤</tg-emoji> Валюта</b></blockquote>

    Поточна валюта: <code>{ $currency }</code>
    Ціни та баланс будуть показані у вибраній валюті.

messages-currency_updated =
    <blockquote><tg-emoji emoji-id="5382230286933205157">✅</tg-emoji> Валюту збережено</blockquote>

    Ціни тепер показуються у <b>{ $currency }</b>.

messages-profile_screen =
    <blockquote><b><tg-emoji emoji-id="5382268847149590875">👤</tg-emoji> Профиль</b></blockquote>

    <b>ID:</b> <code>{ $user_id }</code>
    <b>Валюта:</b> <code>{ $currency }</code>
    <b>Баланс:</b> <code>{ $balance } { $currency }</code>
    <b>Реферальный баланс:</b> <code>{ $referral_balance } { $currency }</code>

    <b>Куплено Stars:</b> <code>{ $total_stars }</code> <tg-emoji emoji-id="5381819344462327797">⭐</tg-emoji> (<code>{ $total_stars_usd } { $currency }</code>)
    <b>Куплено Premium:</b> <code>{ $total_premiums }</code> мес. (<code>{ $total_premiums_usd } { $currency }</code>)

messages-currency_screen =
    <blockquote><b><tg-emoji emoji-id="5382268847149590875">👤</tg-emoji> Валюта</b></blockquote>

    Текущая валюта: <code>{ $currency }</code>
    Цены и баланс будут показаны в выбранной валюте.

messages-currency_updated =
    <blockquote><tg-emoji emoji-id="5382230286933205157">✅</tg-emoji> Валюта сохранена</blockquote>

    Цены теперь показываются в <b>{ $currency }</b>.

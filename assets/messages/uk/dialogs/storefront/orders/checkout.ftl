messages-order_checkout_message_stars =
    <blockquote><b><tg-emoji emoji-id="5381819344462327797">⭐</tg-emoji> Оплата · Stars</b></blockquote>

    <table bordered compact>
    <tr><td>Отримувач</td><td><code>@{ $recipient }</code></td></tr>
    <tr><td>Кількість</td><td><code>{ $stars }</code> <tg-emoji emoji-id="5381819344462327797">⭐</tg-emoji></td></tr>
    <tr><td>Сума замовлення</td><td><code>{ $amount } { $currency }</code></td></tr>
    <tr><td>Комісія</td><td><code>{ $fee_text }</code></td></tr>
    <tr><th>До оплати</th><td><mark>{ $pay_amount } { $pay_currency }</mark></td></tr>
    </table>

messages-order_checkout_message_premium =
    <blockquote><b><tg-emoji emoji-id="5380078671526666610">⭐</tg-emoji> Оплата · Premium</b></blockquote>

    <table bordered compact>
    <tr><td>Отримувач</td><td><code>@{ $recipient }</code></td></tr>
    <tr><td>Пакет</td><td><code>{ $months }</code> міс.</td></tr>
    <tr><td>Сума замовлення</td><td><code>{ $amount } { $currency }</code></td></tr>
    <tr><td>Комісія</td><td><code>{ $fee_text }</code></td></tr>
    <tr><th>До оплати</th><td><mark>{ $pay_amount } { $pay_currency }</mark></td></tr>
    </table>

messages-order_checkout_message_topup =
    <blockquote><b><tg-emoji emoji-id="5379761711530163623">⭐</tg-emoji> Оплата · Поповнення</b></blockquote>

    <table bordered compact>
    <tr><td>До зарахування</td><td><code>{ $amount } { $currency }</code></td></tr>
    <tr><td>Комісія</td><td><code>{ $fee_text }</code></td></tr>
    <tr><th>До оплати</th><td><mark>{ $pay_amount } { $pay_currency }</mark></td></tr>
    </table>

messages-order_checkout_send_failed =
    <blockquote><b><tg-emoji emoji-id="5381932538325404900">⭐</tg-emoji> Потрібна перевірка</b></blockquote>

    Інвойс створено, але повідомлення з посиланням на оплату не надійшло. Відкрий історію операцій або спробуй ще раз.

messages-payment_provider_unavailable =
    <blockquote><b><tg-emoji emoji-id="5381932538325404900">⭐</tg-emoji> Потрібна перевірка</b></blockquote>

    Цей метод оплати тимчасово недоступний.

messages-balance_not_enough =
    <blockquote><b><tg-emoji emoji-id="5381932538325404900">⭐</tg-emoji> Потрібна перевірка</b></blockquote>

    На балансі недостатньо коштів.

messages-order_checkout_canceled_note =
    <blockquote><b><tg-emoji emoji-id="5381932538325404900">⭐</tg-emoji> Скасовано</b></blockquote>

    Це замовлення закрито.

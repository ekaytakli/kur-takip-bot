"""Turkish commands and stateless inline menu routes; private chats only."""

import asyncio
import logging
import sqlite3
from datetime import datetime
from decimal import DecimalException
from io import BytesIO

import httpx
from telegram import InlineKeyboardButton as Button
from telegram import InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from kur_bot.commands import COMMAND_NAMES, HELP, parse_command
from kur_bot.config import Settings
from kur_bot.database import Database
from kur_bot.history import HistoryUnavailable, change_text, chart_png
from kur_bot.models import convert, parse_amount, summary_time, validate_alert
from kur_bot.presentation import mode_description, quote_details, rate_text
from kur_bot.rates import RateService, RatesUnavailable

LOGGER = logging.getLogger(__name__)
MENU = InlineKeyboardMarkup(
    [
        [
            Button("Kurlar", callback_data="menu:kur"),
            Button("Hesapla", callback_data="menu:hesapla"),
        ],
        [
            Button("Grafikler", callback_data="menu:grafik"),
            Button("Değişimler", callback_data="menu:degisim"),
        ],
        [
            Button("Alarm oluştur", callback_data="menu:alarm"),
            Button("Alarmlarım", callback_data="menu:alarmlar"),
        ],
        [
            Button("Günlük özet", callback_data="menu:ozet"),
            Button("Yardım", callback_data="menu:yardim"),
        ],
    ]
)


class Handlers:
    def __init__(self, db: Database, rates: RateService, settings: Settings, history=None):
        self.db, self.rates, self.settings = db, rates, settings
        self.history = history

    async def reply(self, update: Update, text: str, markup=None) -> None:
        if update.effective_message:
            await update.effective_message.reply_text(
                text, reply_markup=markup, disable_web_page_preview=True
            )

    async def allowed(self, update: Update) -> bool:
        if not update.effective_user or not update.effective_chat:
            return False
        if update.effective_chat.type != "private":
            await self.reply(update, "KurTakip’i kullanmak için botla özel sohbet açın.")
            return False
        return True

    async def command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self.allowed(update):
            return
        username = getattr(getattr(context, "bot", None), "username", None)
        parsed = parse_command(update.effective_message.text or "", username)
        if not parsed:
            return
        context.user_data.pop("draft", None)
        context.user_data.pop("utility", None)
        name, args = parsed
        # Fallback handlers do not populate context.args. Parse once from the message.
        await self.route(name, update, context, args)

    async def route(
        self, name: str, update: Update, context: ContextTypes.DEFAULT_TYPE, args: list[str]
    ) -> None:
        if name == "start":
            await self.reply(
                update,
                "KurTakip\n\n"
                "Kurları izleyin, döviz hesaplayın ve hedefinizde bildirim alın.\n"
                "Grafikler, alarm geçmişi ve günlük özet bir arada.\n\n"
                f"{mode_description(self.settings.rate_provider)}\n\n"
                "Başlamak için aşağıdaki menüden bir işlem seçin.",
                MENU,
            )
        elif name == "kur":
            await self.show_rates(update)
        elif name == "hesapla":
            if args:
                await self.calculate(update, args)
            else:
                context.user_data["utility"] = ("convert", datetime.now().timestamp())
                await self.reply(
                    update,
                    "Döviz Hesaplama\n\n100 USD TRY gibi bir tutar ve iki para birimi yazın.\n"
                    "Desteklenenler: USD, EUR, TRY.\nDoğrudan komut: /hesapla 100 USD TRY\n"
                    "Vazgeçmek için /iptal yazın.",
                    MENU,
                )
        elif name == "grafik":
            if args:
                await self.show_chart(update, args)
            else:
                await self.reply(
                    update,
                    "Kur Grafikleri\n\nParite ve dönemi seçin. "
                    "Tamamlanmış günlük kapanışlar gösterilir.",
                    InlineKeyboardMarkup(
                        [
                            [
                                Button(f"{c}/TRY • {d} gün", callback_data=f"chart:{c}:{d}")
                                for d in (7, 30)
                            ]
                            for c in ("USD", "EUR")
                        ]
                        + [[Button("Ana menü", callback_data="menu:start")]]
                    ),
                )
        elif name == "degisim":
            await self.show_changes(update)
        elif name == "ozet":
            await self.summary_settings(update, context, args)
        elif name == "kimlik":
            await self.reply(update, f"Özel sohbet ID'niz: {update.effective_chat.id}", MENU)
        elif name == "yardim":
            await self.reply(
                update, HELP + "\n\n" + mode_description(self.settings.rate_provider), MENU
            )
        elif name == "alarm":
            if args:
                if len(args) != 3:
                    await self.reply(
                        update, "Kullanım: /alarm USD ust 45,50 veya /alarm EUR alt 48"
                    )
                else:
                    await self.create(update, *args)
            else:
                await self.reply(
                    update,
                    "Alarm için döviz seçin:",
                    InlineKeyboardMarkup(
                        [
                            [
                                Button("USD/TRY", callback_data="new:USD"),
                                Button("EUR/TRY", callback_data="new:EUR"),
                            ],
                            [Button("İptal", callback_data="cancel")],
                        ]
                    ),
                )
        elif name in {"alarmlar", "sil"}:
            if name == "sil" and args:
                if len(args) != 1 or not args[0].isascii() or not args[0].isdigit():
                    await self.reply(update, "Kullanım: /sil 12")
                else:
                    await self.delete(update, args[0])
            else:
                categories = {
                    "aktif": "active",
                    "tamamlanan": "completed",
                    "iptal": "cancelled",
                    "sorun": "issues",
                }
                if name == "alarmlar" and args and (len(args) != 1 or args[0] not in categories):
                    await self.reply(
                        update, "Kullanım: /alarmlar aktif | tamamlanan | iptal | sorun", MENU
                    )
                else:
                    await self.list_alerts(
                        update, categories.get(args[0], "active") if args else "active"
                    )
        elif name == "iptal":
            await self.reply(update, "İşlem iptal edildi.", MENU)
        else:
            await self.reply(update, "Komut anlaşılamadı. Kullanım için /yardim yazın.", MENU)

    async def show_rates(self, update: Update) -> None:
        try:
            snapshot = await self.rates.get()
        except RatesUnavailable as exc:
            await self.reply(update, str(exc), MENU)
            return
        text = rate_text(snapshot, self.rates.stale(snapshot), self.rates.degraded)
        if self.history:
            text += "\n\n" + await self.changes_text()
        await self.reply(update, text, MENU)

    async def calculate(self, update: Update, args: list[str]) -> None:
        try:
            if len(args) != 3:
                raise ValueError("Kullanım: /hesapla 100 USD TRY")
            amount = parse_amount(args[0])
            source, target = args[1].upper(), args[2].upper()
            if source not in {"USD", "EUR", "TRY"} or target not in {"USD", "EUR", "TRY"}:
                raise ValueError("Desteklenen para birimleri: USD, EUR, TRY.")
            snapshot = await self.rates.get()
            if self.rates.stale(snapshot):
                raise ValueError("Güncel kur verisi yok veya piyasa kapalı. Hesaplama yapılmadı.")
            result = convert(snapshot, amount, source, target)
        except (ValueError, RatesUnavailable) as exc:
            await self.reply(update, str(exc), MENU)
            return
        except (DecimalException, sqlite3.Error, httpx.HTTPError) as exc:
            LOGGER.warning("calculation_unavailable:%s", type(exc).__name__)
            await self.reply(
                update,
                "Kur verisi şu anda işlenemiyor. Hesaplama yapılmadı. "
                "Kısa bir süre sonra yeniden deneyin.",
                MENU,
            )
            return
        await self.reply(
            update,
            "Döviz Hesaplama\n\n"
            + f"{amount:f} {source} ≈ {result:.2f} {target}".replace(".", ",")
            + f"\n\n{quote_details(snapshot)}\n\n"
            "Gösterge kura göre hesaplanır; makas ve komisyon içermez.",
            MENU,
        )

    async def changes_text(self) -> str:
        if not self.history:
            return "Bu veri modunda geçmiş değişimler sunulmuyor."
        lines = ["Geçmiş Kur Değişimleri"]
        for currency in ("USD", "EUR"):
            try:
                history = await self.history.get(currency)
                lines.append(change_text(history))
                if currency in self.history.degraded:
                    lines.append("Son geçmiş veri sorgusu başarısız; önbellek kullanılıyor.")
            except HistoryUnavailable as exc:
                lines.append(f"{currency}/TRY: {exc}")
        lines.append(
            "Kaynak: biquote OHLC • Tamamlanmış günlük kapanışlar (UTC).\n"
            "Günlük: önceki kapanışa göre; haftalık: 7 gün önce veya en fazla "
            "3 gün öncesindeki mevcut kapanışa göre. Canlı fiyatla karşılaştırılmaz."
        )
        return "\n\n".join(lines)

    async def show_changes(self, update: Update) -> None:
        await self.reply(update, await self.changes_text(), MENU)

    async def show_chart(self, update: Update, args: list[str]) -> None:
        try:
            if (
                len(args) != 2
                or args[0].upper() not in {"USD", "EUR"}
                or args[1] not in {"7", "30"}
            ):
                raise HistoryUnavailable("Kullanım: /grafik USD 7 (USD/EUR ve 7/30 gün).")
            if not self.history:
                raise HistoryUnavailable("Bu veri modunda geçmiş grafikler sunulmuyor.")
            currency, days = args[0].upper(), int(args[1])
            history = await self.history.get(currency)
            png = await asyncio.to_thread(chart_png, history, days)
        except HistoryUnavailable as exc:
            await self.reply(update, str(exc), MENU)
            return
        warning = (
            "\nSon sorgu başarısız; önbellekteki geçmiş veri kullanıldı."
            if currency in self.history.degraded
            else ""
        )
        await update.effective_message.reply_photo(
            photo=BytesIO(png),
            filename=f"{currency.lower()}-try-{days}-gun.png",
            caption=f"{currency}/TRY • Son {days} takvim günü\n"
            "Kaynak: biquote OHLC. Tamamlanmış günlük kapanışlar (UTC).\n"
            "Eksik günler doldurulmaz; gün içi fiyatlar gösterilmez." + warning,
            reply_markup=MENU,
        )

    async def summary_settings(self, update: Update, context, args: list[str]) -> None:
        uid = update.effective_user.id
        sub = await self.db.subscription(uid)
        if len(args) == 1 and args[0].casefold() in {"aç", "ac", "kapat"}:
            args = ["ac" if args[0].casefold() in {"aç", "ac"} else "kapat"]
        if args:
            if args == ["kapat"]:
                await self.db.disable_subscription(uid)
                await self.reply(update, "Günlük özet kapatıldı.", MENU)
                return
            if args == ["ac"] and sub:
                args = [sub["local_time"]]
            try:
                if len(args) != 1:
                    raise ValueError("Kullanım: /ozet 09:00 veya /ozet kapat")
                clock = summary_time(args[0])
            except ValueError as exc:
                await self.reply(update, str(exc), MENU)
                return
            await self.db.subscribe(uid, update.effective_chat.id, clock)
            await self.reply(
                update,
                f"Günlük özet açıldı.\nHer gün {clock} (İstanbul).\n"
                "Botun ve internet bağlantısının açık olması gerekir.\nKapatmak için: /ozet kapat",
                MENU,
            )
            return
        status = f"Açık • {sub['local_time']} (İstanbul)" if sub and sub["enabled"] else "Kapalı"
        delivery = sub.get("last_delivery") if sub else None
        last = "Henüz gönderim yok."
        if delivery:
            labels = {
                "sent": "gönderildi",
                "claimed": "gönderiliyor",
                "retry": "tekrar bekliyor",
                "failed": "gönderilemedi",
                "uncertain": "teslim durumu belirsiz; tekrar yok",
            }
            last = f"{delivery['local_date']} • {labels[delivery['status']]}"
        await self.reply(
            update,
            f"Günlük Döviz Özeti\n\nDurum: {status}\nSon özet: {last}\n\n"
            "Saat belirlemek için /ozet 09:00 yazın veya aşağıdaki düğmeyi kullanın.",
            InlineKeyboardMarkup(
                [
                    [Button("Saat belirle", callback_data="summary:time")],
                    [
                        Button("Aç", callback_data="summary:on"),
                        Button("Kapat", callback_data="summary:off"),
                    ],
                    [Button("Ana menü", callback_data="menu:start")],
                ]
            ),
        )

    async def create(self, update: Update, currency: str, condition: str, raw: str) -> bool:
        try:
            currency, condition, target = validate_alert(currency, condition, raw)
            alert_id = await self.db.create(
                update.effective_user.id,
                update.effective_chat.id,
                currency,
                condition,
                target,
                self.settings.max_alerts,
            )
        except ValueError as exc:
            await self.reply(update, str(exc))
            return False
        sign = "≥" if condition == "above" else "≤"
        await self.reply(
            update,
            f"✅ Alarm #{alert_id} oluşturuldu: {currency}/TRY {sign} "
            + f"{target:f}".replace(".", ",")
            + " TL.\n"
            f"Kontrol aralığı: {self.settings.effective_check_interval} saniye. "
            "Güncel veride koşul sağlanınca bir kez bildirim gönderilir.\n"
            f"{mode_description(self.settings.rate_provider)}",
            MENU,
        )
        return True

    async def list_alerts(self, update: Update, category: str = "active", offset: int = 0) -> None:
        categories = {
            "active": "Aktif",
            "completed": "Tamamlanan",
            "cancelled": "İptal edilen",
            "issues": "Teslim sorunları",
        }
        if category not in categories or not 0 <= offset <= 1000000:
            await self.reply(update, "Geçersiz alarm sayfası.", MENU)
            return
        alerts = await self.db.list_user(update.effective_user.id, category, 11, offset)
        labels = {
            "active": "aktif",
            "claimed": "gönderiliyor",
            "failed": "gönderilemedi",
            "uncertain": "teslim durumu belirsiz; otomatik tekrar yok",
            "sent": "tamamlandı",
            "cancelled": "iptal edildi",
        }
        lines = [f"Alarmlarım • {categories[category]}"]
        buttons = []
        if not alerts:
            lines.append("Bu kategoride alarmınız yok.")
        for alert in alerts[:10]:
            sign = "≥" if alert.condition == "above" else "≤"
            lines.append(
                f"#{alert.id} {alert.currency}/TRY {sign} "
                + f"{alert.target:f}".replace(".", ",")
                + f" TL — {labels[alert.status]}"
            )
            if alert.status in {"active", "failed", "uncertain"}:
                buttons.append([Button(f"#{alert.id} iptal et", callback_data=f"del:{alert.id}")])
        nav = []
        if offset:
            nav.append(Button("Önceki", callback_data=f"alist:{category}:{max(0, offset - 10)}"))
        if len(alerts) > 10:
            nav.append(Button("Sonraki", callback_data=f"alist:{category}:{offset + 10}"))
        if nav:
            buttons.append(nav)
        buttons.extend(
            [[Button(title, callback_data=f"alist:{key}:0")] for key, title in categories.items()]
        )
        buttons.append([Button("Ana menü", callback_data="menu:start")])
        if category == "issues":
            lines.append(
                "Belirsiz teslimatlar tekrar gönderilmez. "
                "Gerekirse alarmı iptal edip yeniden oluşturun."
            )
        await self.reply(update, "\n\n".join(lines), InlineKeyboardMarkup(buttons))

    async def delete(self, update: Update, raw_id: str) -> None:
        if len(raw_id) > 18 or not raw_id.isascii() or not raw_id.isdigit():
            await self.reply(update, "Geçersiz alarm numarası.")
            return
        deleted = await self.db.delete(update.effective_user.id, int(raw_id))
        await self.reply(
            update,
            "Alarm iptal edildi. İptal edilen alarmlarda saklanır."
            if deleted
            else "Alarm bulunamadı, size ait değil, tamamlanmış veya gönderim sürüyor.",
            MENU,
        )

    async def callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        await query.answer()
        if not await self.allowed(update):
            return
        data = query.data or ""
        context.user_data.pop("utility", None)
        context.user_data.pop("draft", None)
        if data.startswith("menu:"):
            context.user_data.pop("draft", None)
            await self.route(data[5:], update, context, [])
        elif data.startswith("chart:"):
            context.user_data.pop("draft", None)
            await self.show_chart(update, data.split(":")[1:])
        elif data.startswith("alist:"):
            parts = data.split(":")
            if (
                len(parts) != 3
                or not parts[2].isascii()
                or not parts[2].isdigit()
                or len(parts[2]) > 7
            ):
                await self.reply(update, "Geçersiz alarm sayfası.", MENU)
            else:
                await self.list_alerts(update, parts[1], int(parts[2]))
        elif data.startswith("summary:"):
            context.user_data.pop("draft", None)
            if data == "summary:time":
                context.user_data["utility"] = ("summary", datetime.now().timestamp())
                await self.reply(
                    update, "Özet saatini 09:00 gibi yazın (İstanbul). İptal: /iptal", MENU
                )
            elif data == "summary:off":
                await self.summary_settings(update, context, ["kapat"])
            elif data == "summary:on":
                sub = await self.db.subscription(update.effective_user.id)
                if sub:
                    await self.summary_settings(update, context, ["ac"])
                else:
                    context.user_data["utility"] = ("summary", datetime.now().timestamp())
                    await self.reply(update, "Özet saatini 09:00 gibi yazın (İstanbul).", MENU)
            else:
                await self.reply(update, "Geçersiz özet menüsü.", MENU)
        elif data in {"new:USD", "new:EUR"}:
            context.user_data.pop("draft", None)
            currency = data[4:]
            await self.reply(
                update,
                f"{currency}/TRY için koşul seçin:",
                InlineKeyboardMarkup(
                    [
                        [Button("Hedef ve üzeri ≥", callback_data=f"cond:{currency}:above")],
                        [Button("Hedef ve altı ≤", callback_data=f"cond:{currency}:below")],
                        [Button("İptal", callback_data="cancel")],
                    ]
                ),
            )
        elif data in {f"cond:{c}:{s}" for c in ("USD", "EUR") for s in ("above", "below")}:
            _, currency, condition = data.split(":")
            context.user_data["draft"] = (currency, condition, datetime.now().timestamp())
            await self.reply(update, "Hedef kuru yazın (örnek: 45,50). İptal: /iptal")
        elif data.startswith("del:"):
            await self.delete(update, data[4:])
        elif data == "cancel":
            context.user_data.pop("draft", None)
            await self.reply(update, "İşlem iptal edildi.", MENU)
        else:
            await self.reply(update, "Menü geçersiz. /yardim ile yeniden başlayın.")

    async def text(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        # Some imported/client messages omit BOT_COMMAND entities; never consume a
        # slash command as an alarm amount or calculator input in that case.
        if (update.effective_message.text or "").lstrip().startswith("/"):
            await self.command(update, context)
            return
        if not await self.allowed(update):
            return
        utility = context.user_data.get("utility")
        if utility:
            kind, started = utility
            if datetime.now().timestamp() - started > 600:
                context.user_data.pop("utility", None)
                await self.reply(update, "İşlem süresi doldu. Ana menüden yeniden başlayın.", MENU)
            elif kind == "convert":
                await self.calculate(update, update.effective_message.text.split())
            else:
                await self.summary_settings(
                    update, context, [update.effective_message.text.strip()]
                )
                # Keep invalid time entry editable; a successful subscription ends the flow.
                try:
                    summary_time(update.effective_message.text.strip())
                except ValueError:
                    pass
                else:
                    context.user_data.pop("utility", None)
            return
        draft = context.user_data.get("draft")
        if not draft:
            await self.reply(update, "Başlamak için /alarm veya /yardim yazın.", MENU)
            return
        currency, condition, started = draft
        if datetime.now().timestamp() - started > 600:
            context.user_data.pop("draft", None)
            await self.reply(update, "İşlem süresi doldu. /alarm ile yeniden başlayın.")
            return
        if await self.create(update, currency, condition, update.effective_message.text):
            context.user_data.pop("draft", None)


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    # Never log exception strings or update bodies; Telegram URLs can include the token.
    LOGGER.error("handler_failed:%s", type(context.error).__name__)
    # Only fixed project file/line and an allowlisted action; no exception text,
    # Telegram body, amounts, user IDs, URL, token or local variables.
    action = "other"
    if isinstance(update, Update) and update.effective_message:
        parsed = parse_command(update.effective_message.text or "")
        if parsed and parsed[0] in COMMAND_NAMES:
            action = parsed[0]
    frame = context.error.__traceback__
    location = "unknown"
    while frame:
        filename = frame.tb_frame.f_code.co_filename.replace("\\", "/")
        if "/kur_bot/" in filename:
            location = f"{filename.rsplit('/', 1)[-1]}:{frame.tb_lineno}"
        frame = frame.tb_next
    LOGGER.error("handler_location:%s:%s", action, location)
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text(
                "İşlem tamamlanamadı. Kısa bir süre sonra yeniden deneyin. "
                "Alarm işlemlerinizin durumunu /alarmlar ile kontrol edebilirsiniz.",
                disable_web_page_preview=True,
            )
        except Exception:
            LOGGER.warning("error_reply_failed")

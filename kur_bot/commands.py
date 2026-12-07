"""One catalogue for Telegram registration, help and command parsing."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class CommandSpec:
    name: str
    description: str
    usage: str


CATALOGUE = (
    CommandSpec("start", "Ana menü", "/start"),
    CommandSpec("kur", "Kurlar ve veri zamanı", "/kur"),
    CommandSpec("hesapla", "Döviz hesaplama", "/hesapla 100 USD TRY"),
    CommandSpec("degisim", "Günlük ve haftalık değişimler", "/degisim"),
    CommandSpec("grafik", "7 ve 30 günlük grafikler", "/grafik USD 7"),
    CommandSpec("alarm", "Kur alarmı oluştur", "/alarm USD ust 45,50"),
    CommandSpec("alarmlar", "Alarmlar ve geçmiş", "/alarmlar"),
    CommandSpec("sil", "Alarmı iptal et", "/sil 12"),
    CommandSpec("ozet", "Günlük özet ayarları", "/ozet 09:00"),
    CommandSpec("yardim", "Komutlar ve kullanım", "/yardim"),
    CommandSpec("iptal", "Devam eden işlemi iptal et", "/iptal"),
    CommandSpec("kimlik", "Özel sohbet ID’si", "/kimlik"),
)
COMMANDS = [(item.name, item.description) for item in CATALOGUE]
COMMAND_NAMES = frozenset(item.name for item in CATALOGUE)
HELP = (
    "KurTakip • Komutlar\n\n"
    + "\n".join(f"{item.usage} — {item.description}" for item in CATALOGUE)
    + "\n\nHesaplama: USD, EUR, TRY. Grafik: USD/EUR ve 7/30 gün.\n"
    "Alarm koşulları: ust / alt. Alarm eşikleri eşitliği de kapsar.\n"
    "Alarm geçmişi: /alarmlar tamamlanan veya /alarmlar iptal\n"
    "Özeti kapat: /ozet kapat • Yeniden aç: /ozet ac\n"
    "Özet saatleri İstanbul’a göredir. Veri kaynağı ve zamanları: /kur"
)


def parse_command(text: str, username: str | None = None) -> tuple[str, list[str]] | None:
    parts = text.split()
    if not parts:
        return None
    match = re.fullmatch(r"/([A-Za-z0-9_]{1,32})(?:@([A-Za-z0-9_]{1,32}))?", parts[0])
    if not match:
        return None
    name, mention = match.groups()
    if mention and username and mention.lower() != username.lower():
        return None
    return name.lower(), parts[1:]

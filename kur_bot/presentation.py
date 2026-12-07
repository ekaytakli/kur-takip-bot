"""Honest data labels shared by rate screens and alert notifications."""

from zoneinfo import ZoneInfo

from kur_bot.models import Snapshot

ISTANBUL = ZoneInfo("Europe/Istanbul")


def mode_description(provider: str) -> str:
    if provider == "biquote":
        return (
            "Broker kaynaklı gösterge kurlar kullanılır; işlem yapılabilir fiyat garantisi yoktur."
        )
    return "ECB günlük referans kurları kullanılır. Anlık piyasa fiyatı sunulmaz."


def quote_details(snapshot: Snapshot, currency: str | None = None) -> str:
    if snapshot.provider == "ecb":
        return (
            f"Veri tarihi: {snapshot.observed:%d.%m.%Y} (yayın saati verilmez)\n"
            "Kaynak: ECB / Frankfurter\nhttps://frankfurter.dev"
        )
    lines = []
    for code in (currency,) if currency else ("USD", "EUR"):
        info = snapshot.info(code)
        stamp = info.observed_at.astimezone(ISTANBUL)
        lines.append(f"{code}/TRY veri zamanı: {stamp:%d.%m.%Y %H:%M:%S} (İstanbul)")
        lines.append(f"{code}/TRY kaynak: biquote / {info.source}")
    lines.append("https://biquote.io")
    return "\n".join(lines)


def rate_text(snapshot: Snapshot, stale: bool, degraded: bool = False) -> str:
    status = "Güncel • ECB yayın takvimine uygun."
    if snapshot.provider == "biquote":
        status = "Güncel • Zaman damgalı gösterge kur (mid)."
    if stale:
        status = "⚠️ ESKİ VERİ — alarm bildirimleri duraklatıldı."
    if snapshot.provider == "biquote" and any(
        item.market_state == "closed" for item in (snapshot.usd_info, snapshot.eur_info)
    ):
        status = "Piyasa kapalı • Son fiyatlar gösteriliyor; alarmlar bekliyor."
    warning = "\nSon yenileme başarısız; önbellekteki veri gösteriliyor." if degraded else ""
    fetched = snapshot.fetched_at.astimezone(ISTANBUL)
    return (
        "Döviz Kurları\n\n"
        f"USD/TRY   {snapshot.usd:.4f} TL\nEUR/TRY   {snapshot.eur:.4f} TL\n\n".replace(".", ",")
        + f"{quote_details(snapshot)}\n\n"
        f"Son başarılı sorgu: {fetched:%d.%m.%Y %H:%M} (İstanbul)\n"
        f"{status}{warning}\n\n{mode_description(snapshot.provider)}"
    )

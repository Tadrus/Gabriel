"""4-locale email templates, copied verbatim from the i18n plan (section 9).

API:
    render(key, locale, **kwargs) -> (subject, body)

``key`` is one of ``"magic"``, ``"donasi"``, ``"report"``. An unknown locale
falls back to ``"id"``. Values are interpolated with ``str.format`` so every
template must supply the placeholders it references.
"""
from __future__ import annotations

from app.config import LOCALES

# key -> locale -> (subject, body)
_TEMPLATES: dict[str, dict[str, tuple[str, str]]] = {
    "magic": {
        "id": (
            "Tautan masuk Gabriel",
            "Assalamu'alaikum. Klik tautan ini untuk masuk ke Gabriel. "
            "Tautan berlaku 15 menit dan hanya bisa dipakai sekali: {link} "
            "Jika kamu tidak memintanya, abaikan email ini. — Tadrus AI",
        ),
        "en": (
            "Your Gabriel sign-in link",
            "Assalamu'alaikum. Click this link to sign in to Gabriel. "
            "It is valid for 15 minutes and can be used once: {link} "
            "If you did not request it, ignore this email. — Tadrus AI",
        ),
        "zh": (
            "你的 Gabriel 登录链接",
            "愿平安与你同在。点击此链接登录 Gabriel。链接 15 分钟内有效，"
            "仅可使用一次：{link} 若非本人操作，请忽略此邮件。——Tadrus AI",
        ),
        "ar": (
            "رابط الدخول إلى Gabriel",
            "السلام عليكم. اضغط هذا الرابط للدخول إلى Gabriel. صالح ١٥ دقيقة "
            "ويُستخدم مرة واحدة: {link} إن لم تطلبه فتجاهل هذه الرسالة. — Tadrus AI",
        ),
    },
    "donasi": {
        "id": (
            "Terima kasih atas sedekahmu",
            "Jazakallahu khairan. Sedekah Rp{amount} dari {email} sudah kami terima. "
            "100% penghasilan Gabriel digunakan untuk anak yatim, orang miskin, duafa, "
            "dan pengembangan Gabriel; rincian penyaluran akan dikirim ke email ini. — Tadrus AI",
        ),
        "en": (
            "Thank you for your charity",
            "Jazakallahu khairan. We have received your charity of Rp{amount} from "
            "{email}. 100% of Gabriel's revenue goes to orphans, the poor, the destitute, "
            "and Gabriel's development; details of the distribution will be sent to this "
            "address. — Tadrus AI",
        ),
        "zh": (
            "感谢你的施舍",
            "Jazakallahu khairan。我们已收到来自 {email} 的 Rp{amount} 施舍。Gabriel "
            "的收入 100% 用于孤儿、穷人、贫弱者与 Gabriel 的开发；分发明细将发送到本邮箱。——Tadrus AI",
        ),
        "ar": (
            "شكرًا على صدقتك",
            "جزاك الله خيرًا. وصلتنا صدقتك بمبلغ Rp{amount} من {email}. ١٠٠٪ من إيراد "
            "Gabriel يُصرف على اليتامى والفقراء والضعفاء وتطوير Gabriel، وستُرسَل تفاصيل "
            "التوزيع إلى هذا البريد. — Tadrus AI",
        ),
    },
    "report": {
        "id": (
            "Laporan penyaluran penghasilan Gabriel",
            "Assalamu'alaikum. Berikut laporan penyaluran penghasilan Gabriel: terkumpul "
            "Rp{collected}, belum dipakai Rp{unspent}, pengembangan & operasional Rp{dev}, "
            "disedekahkan Rp{donated}. Rincian: {details} — Tadrus AI",
        ),
        "en": (
            "Gabriel revenue distribution report",
            "Assalamu'alaikum. Here is the distribution report for Gabriel's revenue: "
            "collected Rp{collected}, not yet used Rp{unspent}, development & operations "
            "Rp{dev}, given as charity Rp{donated}. Details: {details} — Tadrus AI",
        ),
        "zh": (
            "Gabriel 收入分发报告",
            "愿平安与你同在。以下是 Gabriel 收入分发报告：累计收到 Rp{collected}，尚未使用 "
            "Rp{unspent}，开发与运营 Rp{dev}，已用于施舍 Rp{donated}。明细：{details} "
            "——Tadrus AI",
        ),
        "ar": (
            "تقرير توزيع إيرادات Gabriel",
            "السلام عليكم. هذا تقرير توزيع إيرادات Gabriel: المجموع Rp{collected}، غير "
            "المستخدم Rp{unspent}، التطوير والتشغيل Rp{dev}، المصروف صدقةً Rp{donated}. "
            "التفاصيل: {details} — Tadrus AI",
        ),
    },
}


def render(key: str, locale: str, **kwargs) -> tuple[str, str]:
    """Return ``(subject, body)`` for ``key`` in ``locale`` (fallback ``id``)."""
    if locale not in LOCALES:
        locale = "id"
    subject, body = _TEMPLATES[key][locale]
    return subject, body.format(**kwargs)
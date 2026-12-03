"""Tayyor savollar bazasi (data/savollar/*.json) — API kalitisiz ishlaydi.

Fayl tuzilishi: {"kod", "nomi", "manba", "savollar": [{"b": bo'lim, "q": savol,
"a": [to'g'ri javob, 3 ta noto'g'ri variant], "e": izoh}]}.
Faylda to'g'ri javob doim birinchi turadi, foydalanuvchiga berishda variantlar aralashtiriladi.
"""
from __future__ import annotations

import json
import random
import re
from pathlib import Path

APOS = "ʻʼ‘’`'"


def _key(s: str) -> str:
    s = re.sub(r"\(.*?\)", "", s.lower())
    s = re.sub(rf"[{APOS}]", "", s)
    return re.sub(r"[^0-9a-zа-яёўқғҳ]+", "", s)


def _words(s: str) -> list[str]:
    s = re.sub(r"\(.*?\)", " ", s.lower())
    s = re.sub(rf"[{APOS}]", "", s)
    return [w for w in re.split(r"[^0-9a-zа-яёўқғҳ]+", s) if w and not w.isdigit()]


class QuestionBank:
    def __init__(self, folder: str | Path):
        self.subjects: dict[str, dict] = {}
        for p in sorted(Path(folder).glob("*.json")):
            d = json.loads(p.read_text(encoding="utf-8"))
            qs = [q for q in d.get("savollar", []) if len(q.get("a", [])) == 4]
            if qs:
                self.subjects[p.stem] = {**d, "id": p.stem, "savollar": qs}
        # Ruxsatnomadagi fanlar: muqobil nomlar (qidiruv uchun) va savollari hali yo'q fanlar ("tez orada")
        self.aliases: dict[str, list[str]] = {}
        self.soon: dict[str, dict] = {}
        lst = Path(folder).parent / "fanlar_royxati.json"
        if lst.exists():
            r = json.loads(lst.read_text(encoding="utf-8"))
            for m in r.get("mapped", []):
                if m.get("bank") in self.subjects:
                    self.aliases.setdefault(m["bank"], []).append(m["nomi"])
            for s in r.get("tez_orada", []):
                self.soon[s["id"]] = s

    def listing(self) -> list[dict]:
        order = {"umumtalim": 0, "maxsus": 1, "bosqich1": 2}
        cats = self.categories()  # type: ignore[attr-defined]
        kat = {sid: title for _, title, ids in cats for sid in ids}
        kat_n = {sid: n for n, (_, _, ids) in enumerate(cats) for sid in ids}
        return [{"id": s["id"], "kod": s.get("kod", ""), "nomi": s["nomi"], "soni": len(s["savollar"]),
                 "turi": s.get("turi", "maxsus"), "manba": s.get("manba", ""), "kat": kat.get(s["id"], ""), "kalit": s.get("kalit", ""), "kat_n": kat_n.get(s["id"], 99),
                 "bolimlar": list(dict.fromkeys(q.get("b", "") for q in s["savollar"] if q.get("b")))}
                for s in sorted(self.subjects.values(),
                                key=lambda x: (order.get(x.get("turi", "maxsus"), 1), x["nomi"].lower()))]

    def soon_listing(self) -> list[dict]:
        cats = self.categories()  # type: ignore[attr-defined]
        kat = {sid: title for _, title, ids in cats for sid in ids}
        kat_n = {sid: n for n, (_, _, ids) in enumerate(cats) for sid in ids}
        return [{"id": s["id"], "nomi": s["nomi"], "kat": kat.get(s["id"], ""), "kat_n": kat_n.get(s["id"], 99)}
                for s in self.soon.values()]

    def match(self, nomi: str, kod: str = "") -> str | None:
        """Fan nomi yoki kodi bo'yicha bazadagi mos fanni topadi.

        Nom bo'yicha: fan nomi baza fani nomi bilan boshlanishi kerak ("Kiberxavfsizlik asoslari" →
        "Kiberxavfsizlik") yoki "Oliy/Umumiy/Amaliy" so'zidan keyin shu nom kelishi kerak
        ("Oliy matematika" → "Matematika"). "Tizimli dasturlash" kabi o'rtadagi moslik hisoblanmaydi.
        """
        fw = _words(nomi)
        if not fw:
            return None
        subjects = [x for x in self.subjects.values() if x.get("turi") != "bosqich1"]
        for s in subjects:
            bw = _words(s["nomi"])
            if not bw:
                continue
            core = fw[1:] if fw[0] in ("oliy", "umumiy", "amaliy") else fw
            prefix = core[:len(bw)] == bw and (len(bw) > 1 or len(core) - len(bw) <= 2)
            shorter = len(fw) >= 2 and bw[:len(fw)] == fw
            if prefix or shorter:
                return s["id"]
        # kod bo'yicha — faqat nom ham yaqin bo'lsa (hujjatlarda kodlar ba'zan siljigan)
        if kod:
            for s in subjects:
                if s.get("kod") == kod and _words(s["nomi"])[:1] == fw[:1]:
                    return s["id"]
        return None

    def _render(self, sid: str, idx: int) -> dict:
        q = self.subjects[sid]["savollar"][idx]
        opts = list(q["a"])
        correct = opts[0]
        random.shuffle(opts)
        return {"qid": f"{sid}:{idx}", "sid": sid, "savol": q["q"], "variantlar": opts,
                "togri": opts.index(correct), "izoh": q.get("e", ""), "bolim": q.get("b", "")}

    def draw(self, sid: str, soni: int, only: list[str] | None = None) -> list[dict]:
        """Tasodifiy `soni` ta savol (variantlar aralashtirilgan). `only` — faqat shu qid'lardan."""
        n = len(self.subjects[sid]["savollar"])
        pool = list(range(n))
        if only is not None:
            allowed = {int(q.split(":")[1]) for q in only if q.startswith(sid + ":")}
            pool = [i for i in pool if i in allowed]
        return [self._render(sid, i) for i in random.sample(pool, min(soni, len(pool)))]


# ---------------- yo'nalishlar bo'yicha guruhlash va qidiruv ----------------
CATEGORIES: list[tuple[str, str, list[str]]] = [
    ("til", "🗣 Tillar", ["ingliz_tili", "rus_tili", "nemis_tili", "fransuz_tili", "xitoy_tili", "koreys_tili", "fors_tili", "turk_tili", "ona_tili_adabiyot", "qoraqalpoq_tili", "ozbek_davlat_tili"]),
    ("ijt", "🏛 Ijtimoiy fanlar", ["tarix", "davlat_va_huquq_asoslari", "tarbiya", "chaqiruvga_qadar_tayyorgarlik", "biznes_asoslari", "falsafa", "jinoyat_protsessual", "davlat_huquq_nazariyasi", "ekologik_huquq", "fuqarolik_huquqi", "konstitutsiyaviy_huquq", "mehnat_huquqi"]),
    ("it", "💻 Axborot texnologiyalari", [
        "shaxsiy_kompyuter_arxitekturasi", "dasturlash", "algoritmlar", "malumotlar_bazasi", "kompyuter_tarmoqlari", "kiberxavfsizlik",
        "dasturiy_taminotni_testlash", "iqtisodiyotda_axborot_kommunikatsiya_tex",
        "qishloq_xojaligida_axborot_kommunikatsio", "qurilishda_axborot_texnologiyalari",
        "texnik_tizimlarda_at", "tibbiyotda_axborot_texnologiyalari", "muhandislik_grafikasi", "raqamli_axborot", "web_dasturlash", "operatsion_tizimlar", "tarmoq_iot", "modellashtirish_3d", "media_savodxonlik", "axborot_texnologiyalari_asoslari"]),
    ("muh", "⚙️ Muhandislik va texnika", [
        "amaliy_matematika", "hisob", "mexanika", "texnik_mexanika", "elektrotexnika", "elektr_jihozlari", "qurilish", "payvandlash",
        "konstruksion_materiallar", "metrologiya", "chizma_geometriya", "issiqlik_texnikasi_va_gidroenergetika",
        "radiotexnika_antenna", "geodeziya", "mehnat_muhofazasi", "kon_ishi", "neft_gaz", "gaz_chang_tozalash", "suv_kip", "texnologik_loyihalash", "fv_huquqiy_asoslar", "avtomatika_kip", "bino_elektr_taminoti", "quduq_geofizikasi", "elektr_mashinalari", "elektr_stansiya_tarmoqlari", "elektr_olchashlar", "elektrotexnik_materiallar", "foydali_qazilmalarni_boyitish", "gaz_taminoti", "hayot_faoliyati_xavfsizligi", "interyer_pardozlash", "kimyo_sanoati_xomashyolari", "kimyoviy_ishlab_chiqarish", "laboratoriya_jihozlari", "magistral_gaz_quvurlari", "maishiy_texnika", "metallar_texnologiyasi", "metallurgiya_jihozlari", "muqobil_energiya", "qurilish_fizikasi", "qurilish_materiallari", "qurilish_chizmachiligi", "sanoat_elektr_jihozlari", "suyuqlik_gaz_xususiyatlari", "sanitar_texnik_chilangarlik", "tokarlik_frezalash", "gisht_tosh_terish"]),
    ("tib", "🩺 Tibbiyot", [
        "hamshiralik_ishi", "terapiyada_hamshiralik_ishi", "xirurgiya_hamshiralik", "akusherlik_ginekologiya", "pediatriya_hamshiralik", "farmakologiya", "anatomiya_fiziologiya_patologiya",
        "lotin_tili_va_tibbiy_terminologiya", "mikrobiologiya_virusologiya_va_immunolog", "yuqumli_kasalliklar", "klinik_laboratoriya", "reabilitatsiya", "tor_klinik", "stomatologiya", "farmatsiya", "favqulodda", "dezinfeksiya", "biofizika", "bioetika", "oziq_mikrobiologiya",
        "tibbiy_biologiya_umumiy_genetika", "tibbiy_psixologiya_va_shaxslararo_muloqo",
        "umumiy_gigiyena_va_ekologiya", "jamiyat_sogliqni_saqlash_va_tibbiy_stati", "valeologiya", "biokimyo", "farmakognoziya", "gematologiya", "gistologiya", "klinik_diagnostika", "nutritsiologiya", "oftalmologiya", "otorinolaringologiya", "teri_tanosil", "tibbiy_kimyo", "xalq_tabobati"]),
    ("tr", "🚆 Transport", [
        "temir_yol_umumiy_kursi", "temir_yollardan_texnik_foydalanish_qoida", "tashishlarni_tashkil_etish",
        "vagon_konteyner", "yol_harakati_qoidalari_va_harakat_xavfsi", "avtomobillar_tuzilishi", "avtomobil_yollari", "avtomobillar_txk", "logistika", "lokomotivlar", "stansiya_navbatchisi"]),
    ("qx", "🌱 Qishloq xo'jaligi va biologiya", [
        "biologiya", "botanika_va_osimliklar_fiziologiyasi", "osimlikshunoslik", "ekologiya", "traktorlar", "melioratsiya", "tuproqshunoslik", "veterinariya", "asalarichilik", "kinologiya", "osimlik_himoyasi", "dendrologiya", "kooperativ", "davlat_kadastri", "dehqonchilik_melioratsiya", "gidromeliorativ_mashinalar", "hayvonlarni_oziqlantirish", "muhofaza_hududlar", "paxtachilik", "qx_elektrlashtirish", "qx_mashinalari", "sabzavotchilik", "urugchilik_seleksiya", "uzumchilik", "veterinariya_akusherligi"]),
    ("iqt", "📈 Iqtisodiyot va boshqaruv", ["iqtisodiyot_nazariyasi", "menejment_asoslari", "buxgalteriya_hisobi", "moliya_bank", "audit_tahlil", "marketing_savdo", "sifat_menejmenti", "bank_ishi", "davlat_byudjeti", "iqtisodiy_tahlil", "nazorat_kassa_mashinalari", "soliq", "ulgurji_savdo"]),
    ("xiz", "✂️ Yengil sanoat, dizayn va xizmat", ["tikuvchilik", "kompyuter_grafikasi", "pazandachilik", "mehmonxona_turizm", "turizm", "toqimachilik", "kostyum", "vinochilik", "ovqatlanish_kalkulyatsiya", "oziq_ovqat_tovarshunosligi", "sut_pasterizatsiya", "tabiiy_tolalar", "taom_tayyorlash", "tikuv_buyumlarini_loyihalash", "ovqatlanish_sanitariya", "ovqatlanish_uskunalari", "milliy_pazandachilik"]),
    ("ped", "🎵 San'at va pedagogika", ["maktabgacha_pedagogika", "musiqiy_talim", "pedagogik_mahorat", "psixologiya", "mtt_metodika", "kutubxonashunoslik", "rasm_rangtasvir", "inklyuziv_talim", "badiiy_ijodiy_faoliyat", "bibliografiya", "bolalar_jismoniy_tarbiyasi", "ilk_qadam", "mtt_kompyuter_savodxonligi", "mtt_meyoriy_hujjatlar", "mtt_bolalar_psixologiyasi", "nutq_ostirish", "sport_psixologiyasi", "sport_pedagogik_mahorat", "tabiat_bilan_tanishtirish", "tasviriy_faoliyat_metodikasi"]),
    ("um", "📘 Umumta'lim fanlari", ["matematika", "fizika", "kimyo", "informatika", "jismoniy_tarbiya", "geografiya", "analitik_kimyo", "kartografiya", "umumiy_kimyo", "tasviriy_sanat_chizmachilik"]),
]

# Qidiruvda qo'shimcha kalit so'zlar (foydalanuvchi boshqacha yozishi mumkin)
ALIASES: dict[str, str] = {
    "it": "informatika axborot kompyuter dasturchi akt",
    "muh": "texnika muhandis texnik",
    "tib": "tibbiyot meditsina hamshira shifokor tibbiy",
    "tr": "transport temiryol temir yol poyezd avtomobil",
    "qx": "qishloq agronomiya dehqonchilik",
    "iqt": "iqtisod iqtisodiyot buxgalteriya boshqaruv",
    "xiz": "tikuv tikuvchi kiyim dizayn yengil sanoat xizmat",
    "ped": "musiqa pedagogika pedagogik",
    "um": "umumtalim",
    "til": "til tillar language english ingliz rus nemis xitoy koreys fors turk",
    "ijt": "ijtimoiy tarix huquq",
}


CYR = dict(zip("абвгдезийклмнопрстуфхцчшэюяўқғҳыъь",
               ["a", "b", "v", "g", "d", "e", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s", "t", "u",
                "f", "x", "ts", "ch", "sh", "e", "yu", "ya", "o", "q", "g", "h", "i", "", ""]))
CYR.update({"ж": "j", "ё": "yo", "щ": "sh"})


def norm(s: str) -> str:
    """Kichik harf, apostrofsiz, kirill → lotin (foydalanuvchi kirillcha yozsa ham topilsin)."""
    s = "".join(CYR.get(ch, ch) for ch in s.lower())
    s = re.sub(rf"[{APOS}]", "", s)
    return " ".join(re.split(r"[^0-9a-z]+", s)).strip()


def _search(bank: "QuestionBank", query: str) -> tuple[list[str], list[str]]:
    """(mos fanlar id'lari, mos yo'nalishlar id'lari). Har bir so'z (3+ harf) fan nomidagi
    biror so'zning boshi bo'lishi kerak: "kiber", "temir yo'l", "tibbiy psix"."""
    qw = [w for w in norm(query).split() if len(w) >= 2]
    if not qw:
        return [], []
    hits: list[tuple[int, str]] = []
    for sid, s in bank.subjects.items():
        words = norm(" ".join([s["nomi"], sid.replace("_", " "), s.get("kalit", ""), *bank.aliases.get(sid, [])])).split()
        if all(any(w.startswith(q) or (len(q) >= 5 and q in w) for w in words) for q in qw):
            score = sum(1 for q in qw for w in words if w == q)
            hits.append((-score, s["nomi"].lower(), sid))
    soon_hits: list[tuple[int, str, str]] = []
    for sid, s in bank.soon.items():
        words = norm(s["nomi"]).split()
        if all(any(w.startswith(q) or (len(q) >= 5 and q in w) for w in words) for q in qw):
            soon_hits.append((-sum(1 for q in qw for w in words if w == q), s["nomi"].lower(), sid))
    cats = [cid for cid, title, _ in CATEGORIES
            if all(any(w.startswith(q) for w in norm(title + " " + ALIASES.get(cid, "")).split()) for q in qw)]
    return [h[-1] for h in sorted(hits)] + [h[-1] for h in sorted(soon_hits)], cats


def _categories(bank: "QuestionBank") -> list[tuple[str, str, list[str]]]:
    """Bazada bor fanlar, so'ng shu yo'nalishdagi "tez orada" fanlar; ro'yxatga kirmay qolgan
    yangi fanlar "Boshqa" guruhiga tushadi."""
    used: set[str] = set()
    out = []
    for cid, title, ids in CATEGORIES:
        ids = [i for i in ids if i in bank.subjects]
        used.update(ids)
        soon = sorted((k for k, s in bank.soon.items() if s.get("kat") == cid), key=lambda k: bank.soon[k]["nomi"].lower())
        if ids or soon:
            out.append((cid, title, ids + soon))
    rest = sorted((i for i in bank.subjects if i not in used), key=lambda i: bank.subjects[i]["nomi"].lower())
    if rest:
        out.append(("boshqa", "📂 Boshqa fanlar", rest))
    return out


def _name(bank: "QuestionBank", sid: str) -> str:
    return bank.subjects[sid]["nomi"] if sid in bank.subjects else bank.soon.get(sid, {}).get("nomi", sid)


QuestionBank.name = _name  # type: ignore[attr-defined]
QuestionBank.search = _search  # type: ignore[attr-defined]
QuestionBank.categories = _categories  # type: ignore[attr-defined]

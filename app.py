import base64
import hashlib
import json
import os
import random
import secrets
import socket
import time
from datetime import datetime
from typing import Optional
from urllib.parse import urlparse

import pandas as pd
import streamlit as st
from supabase import Client, create_client

st.set_page_config(page_title="Onlayn Test Platformasi", page_icon="🎓", layout="wide")

DB_FILE = "platform_data.json"
STORE_KEY = "main_data"
TEST_DURATION_SECONDS = 70 * 60  # 70 daqiqa = 4200 soniya
MAX_QUESTIONS_PER_TEST = 30
MAX_RETAKES = 2  # Asosiy urinishdan tashqari maksimal 2 marta qayta topshirish
THUMBNAIL_ROW_HEIGHT = 115  # Taxminan 2 sm x 3 sm rasm ko'rinishi uchun qator balandligi


def hash_password(password: str, salt: Optional[str] = None) -> dict:
    if salt is None:
        salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000
    ).hex()
    return {"salt": salt, "hash": digest}


def verify_password(password: str, auth_record: Optional[dict]) -> bool:
    if not auth_record or not isinstance(auth_record, dict):
        return False
    salt = auth_record.get("salt")
    expected_hash = auth_record.get("hash")
    if not salt or not expected_hash:
        return False
    computed = hash_password(password, salt)["hash"]
    return secrets.compare_digest(computed, expected_hash)


def calculate_grade(score: int, total: int) -> int:
    if total <= 0:
        return 2
    scaled = round((score / total) * 30) if total != 30 else score
    if scaled >= 28:
        return 5
    if scaled >= 24:
        return 4
    if scaled >= 21:
        return 3
    return 2


def is_grade_passed(grade: int) -> bool:
    return grade >= 3


def number_df_from_one(df: pd.DataFrame) -> pd.DataFrame:
    """Jadvalning tartib raqamini (index) 1 dan boshlab raqamlaydi."""
    if df.empty:
        return df
    out = df.copy()
    out.index = range(1, len(out) + 1)
    return out


def encode_photo_data_url(uploaded_photo) -> Optional[str]:
    """Kameradan olingan rasmni ixcham data-URL ko'rinishiga o'tkazadi."""
    if uploaded_photo is None:
        return None
    try:
        raw_bytes = uploaded_photo.getvalue()
        if not raw_bytes:
            return None
        b64_str = base64.b64encode(raw_bytes).decode("ascii")
        return f"data:image/jpeg;base64,{b64_str}"
    except Exception:
        return None


def _is_host_resolvable(url: str) -> bool:
    try:
        parsed = urlparse(url if "://" in url else f"https://{url}")
        host = parsed.hostname
        if not host:
            return False
        socket.getaddrinfo(host, 443)
        return True
    except Exception:
        return False


@st.cache_resource
def get_supabase_client() -> Optional[Client]:
    url = ""
    key = ""
    try:
        url = str(st.secrets.get("SUPABASE_URL", "") or "").strip()
        key = str(st.secrets.get("SUPABASE_KEY", "") or "").strip()
    except Exception:
        pass

    if not url:
        url = os.getenv("SUPABASE_URL", "").strip()
    if not key:
        key = os.getenv("SUPABASE_KEY", "").strip()

    if url and key:
        if not _is_host_resolvable(url):
            st.warning(
                f"Supabase manzili topilmadi ({url}). Secrets ichidagi SUPABASE_URL yoki Supabase loyihasi holatini tekshiring."
            )
            return None
        try:
            return create_client(url, key)
        except Exception as e:
            st.warning(f"Supabase ulanishida xatolik: {e}")
    return None


def _normalize_data(raw_loaded: Optional[dict]) -> dict:
    default_data = {
        "admin_auth": None,
        "subjects": ["Umumiy fan"],
        "students": [],
        "teachers": [],
        "questions": [],
        "results": [],
    }
    loaded = dict(raw_loaded) if isinstance(raw_loaded, dict) else {}

    for k, v in default_data.items():
        if k not in loaded:
            loaded[k] = v

    if not isinstance(loaded.get("subjects"), list) or not loaded["subjects"]:
        loaded["subjects"] = ["Umumiy fan"]
    default_subj = loaded["subjects"][0]

    for t_item in loaded.get("teachers", []):
        if not t_item.get("subject"):
            t_item["subject"] = default_subj
        elif t_item["subject"] not in loaded["subjects"]:
            loaded["subjects"].append(t_item["subject"])

    for q in loaded.get("questions", []):
        if not q.get("subject"):
            q["subject"] = default_subj
        elif q["subject"] not in loaded["subjects"]:
            loaded["subjects"].append(q["subject"])

    for r in loaded.get("results", []):
        if not r.get("subject"):
            r["subject"] = default_subj
        if not r.get("role"):
            r["role"] = "student"
        score = int(r.get("score", 0))
        total = int(r.get("total", MAX_QUESTIONS_PER_TEST) or MAX_QUESTIONS_PER_TEST)
        if "grade" not in r:
            r["grade"] = calculate_grade(score, total)
        if "passed" not in r:
            r["passed"] = is_grade_passed(int(r["grade"]))
        if "attempt_num" not in r:
            r["attempt_num"] = 1
        if "photo_data_url" not in r:
            r["photo_data_url"] = None

    return loaded


def load_data() -> dict:
    sb = get_supabase_client()
    st.session_state["supabase_read_ok"] = False

    if sb is not None:
        try:
            res = (
                sb.table("platform_store")
                .select("value")
                .eq("key", STORE_KEY)
                .limit(1)
                .execute()
            )
            st.session_state["supabase_read_ok"] = True
            if res.data and len(res.data) > 0:
                val = res.data[0].get("value")
                if isinstance(val, str):
                    val = json.loads(val)
                return _normalize_data(val)
            return _normalize_data(None)
        except Exception as e:
            st.session_state["supabase_read_ok"] = False
            st.warning(
                f"Supabase'dan o'qishda xatolik (xavfsizlik himoyasi yoqilgan — bazaga yozish vaqtincha bloklandi): {e}"
            )

    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            return _normalize_data(loaded)
        except Exception:
            pass

    return _normalize_data(None)


def save_data(data: dict, force_supabase: bool = False) -> bool:
    normalized = _normalize_data(data)
    sb = get_supabase_client()
    can_write_sb = st.session_state.get("supabase_read_ok", False) or force_supabase
    sb_saved = False

    if sb is not None:
        if not can_write_sb:
            st.error(
                "🛡️ Xavfsizlik himoyasi: Supabase'dan avval muvaffaqiyatli o'qilmagani uchun ma'lumotlar bazadagi eski yozuv ustiga yozilmadi!"
            )
        else:
            try:
                sb.table("platform_store").upsert(
                    {
                        "key": STORE_KEY,
                        "value": normalized,
                        "updated_at": datetime.utcnow().isoformat() + "Z",
                    },
                    on_conflict="key",
                ).execute()
                st.session_state["supabase_read_ok"] = True
                sb_saved = True
            except Exception as e:
                st.error(f"Supabase'ga saqlashda xatolik: {e}")

    try:
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(normalized, f, ensure_ascii=False, indent=4)
    except Exception:
        pass

    return sb_saved


def format_attempt_label(attempt_num: int, T: dict) -> str:
    if attempt_num <= 1:
        return T["attempt_1"]
    return T["attempt_retake"].format(n=attempt_num - 1)


def format_grade_label(grade: int, T: dict) -> str:
    return T["grade_fmt"].format(g=grade)


def build_group_report_df(
    group_students: list[dict],
    results: list[dict],
    selected_subject: str,
    default_subj: str,
    T: dict,
) -> pd.DataFrame:
    rows = []
    student_results_only = [r for r in results if r.get("role", "student") == "student"]

    def append_student_results(st_item: dict, st_results: list[dict], subj_label: str):
        if st_results:
            sorted_res = sorted(
                st_results, key=lambda x: (x.get("attempt_num", 1), x.get("date", ""))
            )
            for res in sorted_res:
                score = int(res.get("score", 0))
                total = int(res.get("total", MAX_QUESTIONS_PER_TEST))
                wrong = max(0, total - score)
                grade = int(res.get("grade", calculate_grade(score, total)))
                passed = bool(res.get("passed", is_grade_passed(grade)))
                att_num = int(res.get("attempt_num", 1))
                photo_val = res.get("photo_data_url") or None
                rows.append({
                    T["col_photo"]: photo_val,
                    T["col_name"]: st_item["name"],
                    T["col_group"]: st_item["group"],
                    T["col_subject"]: res.get("subject", subj_label),
                    T["col_attempt"]: format_attempt_label(att_num, T),
                    T["col_status"]: T["status_passed"] if passed else T["status_not_passed"],
                    T["col_grade"]: format_grade_label(grade, T),
                    T["col_correct"]: score,
                    T["col_wrong"]: wrong,
                    T["col_percent"]: res["percent"],
                    T["col_date"]: res["date"],
                })
        else:
            rows.append({
                T["col_photo"]: None,
                T["col_name"]: st_item["name"],
                T["col_group"]: st_item["group"],
                T["col_subject"]: subj_label,
                T["col_attempt"]: "-",
                T["col_status"]: T["status_not_passed"],
                T["col_grade"]: "-",
                T["col_correct"]: "-",
                T["col_wrong"]: "-",
                T["col_percent"]: 0.0,
                T["col_date"]: "-",
            })

    if selected_subject == T["all_subjects"]:
        for st_item in group_students:
            st_results = [r for r in student_results_only if r["login"] == st_item["login"]]
            append_student_results(st_item, st_results, default_subj if not st_results else "-")
    else:
        for st_item in group_students:
            st_results = [
                r
                for r in student_results_only
                if r["login"] == st_item["login"] and r.get("subject") == selected_subject
            ]
            append_student_results(st_item, st_results, selected_subject)

    return number_df_from_one(pd.DataFrame(rows))


def build_teacher_report_df(
    teachers: list[dict],
    results: list[dict],
    selected_subject: str,
    T: dict,
) -> pd.DataFrame:
    rows = []
    teacher_results_only = [r for r in results if r.get("role") == "teacher"]

    filtered_teachers = [
        t
        for t in teachers
        if selected_subject == T["all_subjects"] or t.get("subject") == selected_subject
    ]

    for t_item in filtered_teachers:
        t_subj = t_item.get("subject", "")
        t_res = [
            r
            for r in teacher_results_only
            if r["login"] == t_item["login"] and r.get("subject") == t_subj
        ]
        if t_res:
            sorted_res = sorted(
                t_res, key=lambda x: (x.get("attempt_num", 1), x.get("date", ""))
            )
            for res in sorted_res:
                score = int(res.get("score", 0))
                total = int(res.get("total", MAX_QUESTIONS_PER_TEST))
                wrong = max(0, total - score)
                grade = int(res.get("grade", calculate_grade(score, total)))
                passed = bool(res.get("passed", is_grade_passed(grade)))
                att_num = int(res.get("attempt_num", 1))
                photo_val = res.get("photo_data_url") or None
                rows.append({
                    T["col_photo"]: photo_val,
                    T["col_name"]: t_item["name"],
                    T["col_subject"]: t_subj,
                    T["col_attempt"]: format_attempt_label(att_num, T),
                    T["col_status"]: T["status_passed"] if passed else T["status_not_passed"],
                    T["col_grade"]: format_grade_label(grade, T),
                    T["col_correct"]: score,
                    T["col_wrong"]: wrong,
                    T["col_percent"]: res["percent"],
                    T["col_date"]: res["date"],
                })
        else:
            rows.append({
                T["col_photo"]: None,
                T["col_name"]: t_item["name"],
                T["col_subject"]: t_subj,
                T["col_attempt"]: "-",
                T["col_status"]: T["status_not_passed"],
                T["col_grade"]: "-",
                T["col_correct"]: "-",
                T["col_wrong"]: "-",
                T["col_percent"]: 0.0,
                T["col_date"]: "-",
            })

    return number_df_from_one(pd.DataFrame(rows))


def compute_group_pass_fail_rates(
    group_students: list[dict],
    results: list[dict],
    selected_subject: str,
    T: dict,
) -> tuple[float, float, int, int]:
    total_students = len(group_students)
    if total_students == 0:
        return 0.0, 0.0, 0, 0

    student_results_only = [r for r in results if r.get("role", "student") == "student"]
    passed_students = 0
    for st_item in group_students:
        if selected_subject == T["all_subjects"]:
            st_res = [r for r in student_results_only if r["login"] == st_item["login"]]
        else:
            st_res = [
                r
                for r in student_results_only
                if r["login"] == st_item["login"] and r.get("subject") == selected_subject
            ]

        if st_res:
            best_res = max(
                st_res,
                key=lambda r: (
                    int(
                        r.get(
                            "grade",
                            calculate_grade(int(r.get("score", 0)), int(r.get("total", 1))),
                        )
                    ),
                    int(r.get("score", 0)),
                ),
            )
            best_grade = int(
                best_res.get(
                    "grade",
                    calculate_grade(
                        int(best_res.get("score", 0)), int(best_res.get("total", 1))
                    ),
                )
            )
            if is_grade_passed(best_grade):
                passed_students += 1

    not_passed_students = total_students - passed_students
    passed_pct = round((passed_students / total_students) * 100, 1)
    not_passed_pct = round((not_passed_students / total_students) * 100, 1)
    return passed_pct, not_passed_pct, passed_students, not_passed_students


def prepare_shuffled_questions(
    subject_questions: list[dict], limit: int = MAX_QUESTIONS_PER_TEST
) -> list[dict]:
    pool = list(subject_questions)
    random.shuffle(pool)
    selected = pool[: min(limit, len(pool))]

    prepared = []
    keys = ["A", "B", "C", "D"]
    for q in selected:
        correct_key = q.get("correct", "A")
        opts_uz = q.get("options_uz", {})
        opts_ru = q.get("options_ru", {})

        shuffled_keys = list(keys)
        random.shuffle(shuffled_keys)

        new_opts_uz = {}
        new_opts_ru = {}
        new_correct = "A"

        for new_k, old_k in zip(keys, shuffled_keys):
            new_opts_uz[new_k] = opts_uz.get(old_k, "")
            new_opts_ru[new_k] = opts_ru.get(old_k, opts_uz.get(old_k, ""))
            if old_k == correct_key:
                new_correct = new_k

        prepared.append({
            "subject": q.get("subject", ""),
            "q_uz": q.get("q_uz", ""),
            "q_ru": q.get("q_ru", ""),
            "options_uz": new_opts_uz,
            "options_ru": new_opts_ru,
            "correct": new_correct,
        })
    return prepared


def finalize_and_save_test(
    user_info: dict,
    user_role: str,
    subject_name: str,
    attempt_num: int,
    prepared_questions: list[dict],
    answers_map: dict,
    data: dict,
    photo_data_url: Optional[str] = None,
) -> dict:
    total = len(prepared_questions)
    score = 0
    for idx, q in enumerate(prepared_questions):
        chosen = answers_map.get(f"q_{idx}")
        if chosen == q.get("correct"):
            score += 1

    percent = round((score / total) * 100, 1) if total > 0 else 0.0
    grade = calculate_grade(score, total)
    passed = is_grade_passed(grade)
    default_group_label = "O'qituvchi" if user_role == "teacher" else ""

    record = {
        "role": user_role,
        "login": user_info["login"],
        "name": user_info["name"],
        "group": user_info.get("group", default_group_label),
        "subject": subject_name,
        "attempt_num": attempt_num,
        "score": score,
        "total": total,
        "percent": percent,
        "grade": grade,
        "passed": passed,
        "photo_data_url": photo_data_url,
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    data["results"].append(record)
    save_data(data)
    return record


data = load_data()

TEXTS = {
    "uz": {
        "title": "🎓 Onlayn Test Platformasi",
        "role_select": "Kirish turini tanlang:",
        "role_student": "O'quvchi",
        "role_teacher": "O'qituvchi",
        "role_admin": "Admin",
        "login": "Login",
        "password": "Parol",
        "enter_btn": "Kirish",
        "logout_btn": "Chiqish",
        "wrong_pass": "Login yoki parol noto'g'ri!",
        "setup_admin_title": "🔐 Birinchi kirish: Admin parolini o'rnating",
        "setup_admin_desc": "Xavfsizlik maqsadida tizimda hali admin paroli o'rnatilmagan. Davom etish uchun kuchli parol yarating (kamida 6 belgi).",
        "new_admin_pass": "Yangi admin paroli",
        "confirm_admin_pass": "Parolni tasdiqlang",
        "set_pass_btn": "Parolni o'rnatish va kirish",
        "pass_too_short": "Parol kamida 6 ta belgidan iborat bo'lishi kerak!",
        "pass_mismatch": "Kiritilgan parollar bir-biriga mos kelmadi!",
        "pass_set_success": "Admin paroli xavfsiz o'rnatildi!",
        "admin_panel": "Administrator Boshqaruv Paneli",
        "tab_students": "👥 O'quvchilar va Parollar",
        "tab_teachers": "👨‍🏫 O'qituvchilar",
        "tab_subjects_q": "📚 Fanlar va Test Savollari",
        "tab_results": "📊 Natijalar va Hujjatlar",
        "tab_security": "🔐 Xavfsizlik (Parol)",
        "change_pass_title": "Admin parolini yangilash",
        "current_pass": "Joriy admin paroli",
        "new_pass": "Yangi parol",
        "confirm_new_pass": "Yangi parolni tasdiqlang",
        "update_pass_btn": "Parolni yangilash",
        "wrong_current_pass": "Joriy parol noto'g'ri!",
        "pass_updated": "Parol muvaffaqiyatli yangilandi!",
        "add_student": "Yangi o'quvchi qo'shish",
        "st_name": "F.I.Sh (Masalan: Karimov Ali)",
        "st_group": "Guruh nomi (Masalan: 101-guruh)",
        "st_login": "O'quvchi logini",
        "st_pass": "O'quvchi paroli",
        "add_teacher": "Yangi o'qituvchi tayinlash",
        "tr_name": "O'qituvchi F.I.Sh (Masalan: Tursunov Sardor)",
        "tr_subject": "Biriktiriladigan fan",
        "tr_login": "O'qituvchi logini",
        "tr_pass": "O'qituvchi paroli",
        "teachers_list": "Ro'yxatdan o'tgan o'qituvchilar",
        "no_teachers": "Hozircha o'qituvchilar kiritilmagan.",
        "teachers_results_window": "👨‍🏫 O'qituvchilar test natijalari",
        "download_teacher_doc": "📥 O'qituvchilar natijalarini yuklab olish (CSV/Excel)",
        "save_btn": "Saqlash",
        "saved_msg": "Muvaffaqiyatli saqlandi!",
        "exists_msg": "Bu login band! Boshqa login kiriting.",
        "students_list": "Ro'yxatdan o'tgan o'quvchilar",
        "delete": "O'chirish",
        "manage_subjects": "Fanlarni boshqarish (Qo'shish va Nomini o'zgartirish)",
        "new_subject_name": "Yangi fan nomi (Masalan: Marketing, Buxgalteriya hisobi)",
        "add_subject_btn": "Fan qo'shish",
        "subject_exists": "Bunday fan nomi allaqachon mavjud!",
        "subject_empty": "Fan nomini kiriting!",
        "rename_subject_title": "Mavjud fan nomini o'zgartirish",
        "select_old_subject": "O'zgartiriladigan fanni tanlang",
        "new_renamed_subject": "Yangi fan nomi",
        "rename_btn": "Nomini o'zgartirish",
        "renamed_msg": "Fan nomi muvaffaqiyatli o'zgartirildi!",
        "delete_subject_title": "Fanni o'chirish",
        "del_subject_warning": "Diqqat: fan o'chirilsa, unga tegishli savollar ham o'chiriladi.",
        "subject_select": "Fanni tanlang",
        "all_subjects": "Barcha fanlar",
        "add_question": "Yangi test savoli qo'shish",
        "q_uz": "Savol matni (O'zbekcha)",
        "q_ru": "Savol matni (Ruscha)",
        "opt_a": "A variant",
        "opt_b": "B variant",
        "opt_c": "C variant",
        "opt_d": "D variant",
        "correct_opt": "To'g'ri javob",
        "questions_list": "Kiritilgan savollar ro'yxati",
        "group_filter": "Guruhni tanlang:",
        "all_groups": "Barcha guruhlar",
        "group_window": "Guruh natijalari darchasi",
        "no_students_in_group": "Ushbu guruhda o'quvchilar mavjud emas.",
        "subject_filter": "Fanni tanlang:",
        "status_passed": "✅ Topshirgan",
        "status_not_passed": "❌ Topshirolmagan",
        "download_doc": "📥 Ushbu guruh natijalarini yuklab olish (CSV/Excel)",
        "download_json": "💾 Bazani saqlash uchun yuklab olish (platform_data.json)",
        "restore_json_title": "♻️ Zaxira nusxa (.json) dan bazani tiklash",
        "restore_json_btn": "📥 Zaxira faylni Supabase'ga yuklash",
        "restore_json_ok": "Zaxira nusxa muvaffaqiyatli tiklandi!",
        "restore_json_err": "JSON fayl noto'g'ri formatda!",
        "json_tip": "Ma'lumotlar Supabase bulut bazasida avtomatik saqlanadi; zaxira nusxa uchun JSON faylni ham yuklab olishingiz mumkin.",
        "print_tip": "🖨️ PDF/Qog'ozga chiqarish uchun klaviaturada Ctrl + P tugmasini bosing.",
        "group_avg": "Guruh o'rtacha foizi",
        "passed_pct_label": "Topshirganlar (%)",
        "not_passed_pct_label": "Topshirolmaganlar (%)",
        "grading_rule_info": "Baholash shkalasi (30 savol): 28–30 = 5 baho | 24–27 = 4 baho | 21–23 = 3 baho | ≤20 = 2 baho (topshirolmagan).",
        "student_welcome": "Xush kelibsiz",
        "your_group": "Guruhingiz",
        "your_subject": "Sizning faningiz",
        "choose_test_subject": "Test topshirish uchun fanni tanlang:",
        "face_capture_title": "📸 Test boshlashdan oldin yuzni suratga olish (Face ID tekshiruvi)",
        "face_capture_desc": "Testni boshlash uchun kamerada 1 marta rasmga tushing. Rasm test natijasi bilan birga saqlanadi.",
        "face_camera_label": "Kameradan rasm oling",
        "face_required_msg": "Testni boshlash uchun avval kameradan rasmga tushing!",
        "face_captured_ok": "Rasm olindi! Endi testni boshlashingiz mumkin.",
        "photo_yes": "📷 Bor",
        "photo_no": "—",
        "submit_test": "Testni yakunlash",
        "start_test": "Testni boshlash (70 daqiqa)",
        "retake_test": "🔄 Qayta topshirish",
        "retake_section_title": "🔁 Fan bo'yicha qayta topshirish bo'limi",
        "no_questions": "Tanlangan fan bo'yicha hozircha test savollari kiritilmagan.",
        "timer_label": "Qolgan vaqt",
        "time_expired_msg": "⏰ 70 daqiqalik vaqt tugadi! Test avtomatik yakunlandi va natija saqlandi.",
        "retakes_left_msg": "Qayta topshirish imkoniyati qoldi: {n} marta (maksimal 2 marta).",
        "no_retakes_left": "Ushbu fan bo'yicha qayta topshirish limitidan (2 marta) foydalanib bo'ldingiz.",
        "test_info_banner": "Har bir testda {n} tagacha savol tasodifiy tartibda tushadi. Vaqt: 70 daqiqa. Test to'liq ekranda o'tadi.",
        "attempt_1": "1-urinish",
        "attempt_retake": "{n}-qayta topshirish",
        "grade_fmt": "{g} baho",
        "col_name": "F.I.Sh",
        "col_group": "Guruh",
        "col_subject": "Fan",
        "col_attempt": "Urinish",
        "col_photo": "Rasm (2×3 sm)",
        "col_status": "Holati",
        "col_grade": "Baho",
        "col_correct": "To'g'ri javob",
        "col_wrong": "Noto'g'ri javob",
        "col_percent": "Foiz (%)",
        "col_date": "Sana",
    },
    "ru": {
        "title": "🎓 Онлайн Тест Платформа",
        "role_select": "Выберите роль для входа:",
        "role_student": "Ученик",
        "role_teacher": "Преподаватель",
        "role_admin": "Админ",
        "login": "Логин",
        "password": "Пароль",
        "enter_btn": "Войти",
        "logout_btn": "Выйти",
        "wrong_pass": "Неверный логин или пароль!",
        "setup_admin_title": "🔐 Первый вход: задайте пароль администратора",
        "setup_admin_desc": "В целях безопасности пароль администратора ещё не задан. Создайте надёжный пароль (минимум 6 символов).",
        "new_admin_pass": "Новый пароль администратора",
        "confirm_admin_pass": "Подтвердите пароль",
        "set_pass_btn": "Сохранить пароль и войти",
        "pass_too_short": "Пароль должен содержать не менее 6 символов!",
        "pass_mismatch": "Введённые пароли не совпадают!",
        "pass_set_success": "Пароль администратора успешно сохранён!",
        "admin_panel": "Панель управления администратора",
        "tab_students": "👥 Ученики и пароли",
        "tab_teachers": "👨‍🏫 Преподаватели",
        "tab_subjects_q": "📚 Предметы и вопросы",
        "tab_results": "📊 Результаты и документы",
        "tab_security": "🔐 Безопасность (Пароль)",
        "change_pass_title": "Изменить пароль администратора",
        "current_pass": "Текущий пароль администратора",
        "new_pass": "Новый пароль",
        "confirm_new_pass": "Подтвердите новый пароль",
        "update_pass_btn": "Обновить пароль",
        "wrong_current_pass": "Неверный текущий пароль!",
        "pass_updated": "Пароль успешно обновлён!",
        "add_student": "Добавить нового ученика",
        "st_name": "Ф.И.О (Например: Каримов Али)",
        "st_group": "Название группы (Например: 101-группа)",
        "st_login": "Логин ученика",
        "st_pass": "Пароль ученика",
        "add_teacher": "Назначить преподавателя",
        "tr_name": "Ф.И.О преподавателя (Например: Турсунов Сардор)",
        "tr_subject": "Закреплённый предмет",
        "tr_login": "Логин преподавателя",
        "tr_pass": "Пароль преподавателя",
        "teachers_list": "Зарегистрированные преподаватели",
        "no_teachers": "Преподаватели пока не добавлены.",
        "teachers_results_window": "👨‍🏫 Результаты тестов преподавателей",
        "download_teacher_doc": "📥 Скачать результаты преподавателей (CSV/Excel)",
        "save_btn": "Сохранить",
        "saved_msg": "Успешно сохранено!",
        "exists_msg": "Этот логин занят! Введите другой логин.",
        "students_list": "Зарегистрированные ученики",
        "delete": "Удалить",
        "manage_subjects": "Управление предметами (Добавление и переименование)",
        "new_subject_name": "Название нового предмета",
        "add_subject_btn": "Добавить предмет",
        "subject_exists": "Такой предмет уже существует!",
        "subject_empty": "Введите название предмета!",
        "rename_subject_title": "Переименовать предмет",
        "select_old_subject": "Выберите предмет для изменения",
        "new_renamed_subject": "Новое название предмета",
        "rename_btn": "Изменить название",
        "renamed_msg": "Название предмета успешно обновлено!",
        "delete_subject_title": "Удалить предмет",
        "del_subject_warning": "Внимание: при удалении предмета удалятся и вопросы по нему.",
        "subject_select": "Выберите предмет",
        "all_subjects": "Все предметы",
        "add_question": "Добавить новый вопрос",
        "q_uz": "Текст вопроса (На узбекском)",
        "q_ru": "Текст вопроса (На русском)",
        "opt_a": "Вариант A",
        "opt_b": "Вариант B",
        "opt_c": "Вариант C",
        "opt_d": "Вариант D",
        "correct_opt": "Правильный ответ",
        "questions_list": "Список добавленных вопросов",
        "group_filter": "Выберите группу:",
        "all_groups": "Все группы",
        "group_window": "Окно результатов группы",
        "no_students_in_group": "В этой группе нет учеников.",
        "subject_filter": "Выберите предмет:",
        "status_passed": "✅ Сдал(а)",
        "status_not_passed": "❌ Не сдал(а)",
        "download_doc": "📥 Скачать результаты группы (CSV/Excel)",
        "download_json": "💾 Скачать базу для сохранения (platform_data.json)",
        "restore_json_title": "♻️ Восстановить базу из резервной копии (.json)",
        "restore_json_btn": "📥 Загрузить резервный файл в Supabase",
        "restore_json_ok": "Резервная копия успешно восстановлена!",
        "restore_json_err": "Неверный формат JSON-файла!",
        "json_tip": "Данные автоматически сохраняются в облачной базе Supabase; при необходимости можно скачать резервную копию в JSON.",
        "print_tip": "🖨️ Для печати или сохранения в PDF нажмите Ctrl + P на клавиатуре.",
        "group_avg": "Средний % группы",
        "passed_pct_label": "Сдали (%)",
        "not_passed_pct_label": "Не сдали (%)",
        "grading_rule_info": "Шкала оценок (30 вопросов): 28–30 = оценка 5 | 24–27 = оценка 4 | 21–23 = оценка 3 | ≤20 = оценка 2 (не сдал).",
        "student_welcome": "Добро пожаловать",
        "your_group": "Ваша группа",
        "your_subject": "Ваш предмет",
        "choose_test_subject": "Выберите предмет для прохождения теста:",
        "face_capture_title": "📸 Фотофиксация перед тестом (Face ID проверка)",
        "face_capture_desc": "Сделайте 1 снимок с камеры перед началом теста. Фото сохранится вместе с результатом теста.",
        "face_camera_label": "Сделайте фото с камеры",
        "face_required_msg": "Чтобы начать тест, сначала сделайте фото с камеры!",
        "face_captured_ok": "Фото сделано! Теперь можно начать тест.",
        "photo_yes": "📷 Есть",
        "photo_no": "—",
        "submit_test": "Завершить тест",
        "start_test": "Начать тест (70 минут)",
        "retake_test": "🔄 Пересдать тест",
        "retake_section_title": "🔁 Раздел пересдачи по предмету",
        "no_questions": "По выбранному предмету вопросы пока не добавлены.",
        "timer_label": "Оставшееся время",
        "time_expired_msg": "⏰ Время 70 минут истекло! Тест автоматически завершён и сохранён.",
        "retakes_left_msg": "Осталось пересдач: {n} (максимум 2).",
        "no_retakes_left": "Лимит пересдач (2 раза) по этому предмету исчерпан.",
        "test_info_banner": "В тесте выпадает до {n} случайных вопросов в перемешанном порядке. Время: 70 минут. Тест открывается в полноэкранном режиме.",
        "attempt_1": "1-я попытка",
        "attempt_retake": "{n}-я пересдача",
        "grade_fmt": "Оценка {g}",
        "col_name": "Ф.И.О",
        "col_group": "Группа",
        "col_subject": "Предмет",
        "col_attempt": "Попытка",
        "col_photo": "Фото (2×3 см)",
        "col_status": "Статус",
        "col_grade": "Оценка",
        "col_correct": "Правильные ответы",
        "col_wrong": "Неправильные ответы",
        "col_percent": "Процент (%)",
        "col_date": "Дата",
    },
}

if "lang" not in st.session_state:
    st.session_state.lang = "uz"
if "auth_role" not in st.session_state:
    st.session_state.auth_role = None
if "current_user" not in st.session_state:
    st.session_state.current_user = None
if "active_test" not in st.session_state:
    st.session_state.active_test = None
if "last_finished_record" not in st.session_state:
    st.session_state.last_finished_record = None
if "time_expired_notice" not in st.session_state:
    st.session_state.time_expired_notice = False
if "pre_test_photo" not in st.session_state:
    st.session_state.pre_test_photo = None

col_title, col_lang = st.columns([4, 1])
with col_lang:
    lang_choice = st.selectbox(
        "🌐 Til / Язык",
        options=["O'zbekcha", "Русский"],
        index=0 if st.session_state.lang == "uz" else 1,
    )
    st.session_state.lang = "uz" if lang_choice == "O'zbekcha" else "ru"

T = TEXTS[st.session_state.lang]

with col_title:
    st.title(T["title"])

st.divider()

# ================= KIRISH OYNASI =================
if st.session_state.auth_role is None:
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        role = st.radio(
            T["role_select"],
            [T["role_student"], T["role_teacher"], T["role_admin"]],
            horizontal=True,
        )

        if role == T["role_admin"]:
            if data.get("admin_auth") is None:
                st.info(T["setup_admin_desc"])
                st.subheader(T["setup_admin_title"])
                with st.form("setup_admin_form"):
                    p1 = st.text_input(T["new_admin_pass"], type="password")
                    p2 = st.text_input(T["confirm_admin_pass"], type="password")
                    set_btn = st.form_submit_button(T["set_pass_btn"], use_container_width=True)

                    if set_btn:
                        if len(p1) < 6:
                            st.error(T["pass_too_short"])
                        elif p1 != p2:
                            st.error(T["pass_mismatch"])
                        else:
                            data["admin_auth"] = hash_password(p1)
                            save_data(data)
                            st.session_state.auth_role = "admin"
                            st.success(T["pass_set_success"])
                            st.rerun()
            else:
                admin_pass = st.text_input(T["password"], type="password")
                if st.button(T["enter_btn"], use_container_width=True):
                    if verify_password(admin_pass, data.get("admin_auth")):
                        st.session_state.auth_role = "admin"
                        st.rerun()
                    else:
                        st.error(T["wrong_pass"])
        elif role == T["role_teacher"]:
            tr_login = st.text_input(T["login"])
            tr_pass = st.text_input(T["password"], type="password")
            if st.button(T["enter_btn"], use_container_width=True):
                matched_tr = next(
                    (
                        t
                        for t in data["teachers"]
                        if t["login"] == tr_login and t["password"] == tr_pass
                    ),
                    None,
                )
                if matched_tr:
                    st.session_state.auth_role = "teacher"
                    st.session_state.current_user = matched_tr
                    st.session_state.active_test = None
                    st.session_state.last_finished_record = None
                    st.session_state.time_expired_notice = False
                    st.session_state.pre_test_photo = None
                    st.rerun()
                else:
                    st.error(T["wrong_pass"])
        else:
            st_login = st.text_input(T["login"])
            st_pass = st.text_input(T["password"], type="password")
            if st.button(T["enter_btn"], use_container_width=True):
                matched = next(
                    (
                        s
                        for s in data["students"]
                        if s["login"] == st_login and s["password"] == st_pass
                    ),
                    None,
                )
                if matched:
                    st.session_state.auth_role = "student"
                    st.session_state.current_user = matched
                    st.session_state.active_test = None
                    st.session_state.last_finished_record = None
                    st.session_state.time_expired_notice = False
                    st.session_state.pre_test_photo = None
                    st.rerun()
                else:
                    st.error(T["wrong_pass"])

# ================= ADMIN PANELI =================
elif st.session_state.auth_role == "admin":
    top_c1, top_c2 = st.columns([5, 1])
    with top_c1:
        st.subheader(T["admin_panel"])
    with top_c2:
        if st.button(T["logout_btn"], use_container_width=True):
            st.session_state.auth_role = None
            st.rerun()

    tab1, tab_tr, tab2, tab3, tab4 = st.tabs([
        T["tab_students"],
        T["tab_teachers"],
        T["tab_subjects_q"],
        T["tab_results"],
        T["tab_security"],
    ])

    with tab1:
        st.markdown(f"#### {T['add_student']}")
        with st.form("add_student_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            name = c1.text_input(T["st_name"])
            group = c2.text_input(T["st_group"])
            login = c1.text_input(T["st_login"])
            password = c2.text_input(T["st_pass"])
            submitted = st.form_submit_button(T["save_btn"])

            if submitted and name and group and login and password:
                clean_login = login.strip()
                if any(s["login"] == clean_login for s in data["students"]):
                    st.warning(T["exists_msg"])
                else:
                    data["students"].append({
                        "name": name.strip(),
                        "group": group.strip(),
                        "login": clean_login,
                        "password": password.strip(),
                    })
                    save_data(data)
                    st.success(T["saved_msg"])
                    st.rerun()

        st.markdown(f"#### {T['students_list']}")
        if data["students"]:
            df_students = number_df_from_one(pd.DataFrame(data["students"]))
            st.dataframe(df_students, use_container_width=True)

            del_login = st.selectbox(T["delete"], [s["login"] for s in data["students"]])
            if st.button(f"🗑️ {T['delete']}"):
                data["students"] = [s for s in data["students"] if s["login"] != del_login]
                data["results"] = [
                    r
                    for r in data["results"]
                    if not (r.get("role", "student") == "student" and r["login"] == del_login)
                ]
                save_data(data)
                st.rerun()

    with tab_tr:
        st.markdown(f"#### {T['add_teacher']}")
        with st.form("add_teacher_form", clear_on_submit=True):
            tc1, tc2 = st.columns(2)
            tr_name = tc1.text_input(T["tr_name"])
            tr_subject = tc2.selectbox(T["tr_subject"], data["subjects"])
            tr_login = tc1.text_input(T["tr_login"])
            tr_password = tc2.text_input(T["tr_pass"])
            tr_submitted = st.form_submit_button(T["save_btn"])

            if tr_submitted and tr_name and tr_subject and tr_login and tr_password:
                clean_tr_login = tr_login.strip()
                if any(t["login"] == clean_tr_login for t in data["teachers"]):
                    st.warning(T["exists_msg"])
                else:
                    data["teachers"].append({
                        "name": tr_name.strip(),
                        "subject": tr_subject,
                        "login": clean_tr_login,
                        "password": tr_password.strip(),
                    })
                    save_data(data)
                    st.success(T["saved_msg"])
                    st.rerun()

        st.markdown(f"#### {T['teachers_list']}")
        if data["teachers"]:
            df_teachers = number_df_from_one(pd.DataFrame(data["teachers"]))
            st.dataframe(df_teachers, use_container_width=True)

            del_tr_login = st.selectbox(
                T["delete"],
                [t["login"] for t in data["teachers"]],
                key="del_teacher_select",
            )
            if st.button(f"🗑️ {T['delete']}", key="del_teacher_btn"):
                data["teachers"] = [t for t in data["teachers"] if t["login"] != del_tr_login]
                data["results"] = [
                    r
                    for r in data["results"]
                    if not (r.get("role") == "teacher" and r["login"] == del_tr_login)
                ]
                save_data(data)
                st.rerun()
        else:
            st.info(T["no_teachers"])

    with tab2:
        st.markdown(f"#### {T['manage_subjects']}")
        col_add_s, col_ren_s, col_del_s = st.columns(3)

        with col_add_s:
            with st.form("add_subject_form", clear_on_submit=True):
                new_subj = st.text_input(T["new_subject_name"])
                add_s_btn = st.form_submit_button(f"➕ {T['add_subject_btn']}")
                if add_s_btn:
                    clean_s = new_subj.strip()
                    if not clean_s:
                        st.warning(T["subject_empty"])
                    elif clean_s in data["subjects"]:
                        st.warning(T["subject_exists"])
                    else:
                        data["subjects"].append(clean_s)
                        save_data(data)
                        st.success(T["saved_msg"])
                        st.rerun()

        with col_ren_s:
            with st.form("rename_subject_form", clear_on_submit=True):
                st.caption(T["rename_subject_title"])
                old_subj = st.selectbox(T["select_old_subject"], data["subjects"])
                updated_subj = st.text_input(T["new_renamed_subject"])
                ren_s_btn = st.form_submit_button(f"✏️ {T['rename_btn']}")
                if ren_s_btn:
                    clean_new = updated_subj.strip()
                    if not clean_new:
                        st.warning(T["subject_empty"])
                    elif clean_new != old_subj and clean_new in data["subjects"]:
                        st.warning(T["subject_exists"])
                    else:
                        data["subjects"] = [
                            clean_new if s == old_subj else s for s in data["subjects"]
                        ]
                        for t_item in data["teachers"]:
                            if t_item.get("subject") == old_subj:
                                t_item["subject"] = clean_new
                        for q in data["questions"]:
                            if q.get("subject") == old_subj:
                                q["subject"] = clean_new
                        for r in data["results"]:
                            if r.get("subject") == old_subj:
                                r["subject"] = clean_new
                        save_data(data)
                        st.success(T["renamed_msg"])
                        st.rerun()

        with col_del_s:
            st.caption(T["delete_subject_title"])
            st.caption(T["del_subject_warning"])
            if len(data["subjects"]) > 1:
                del_subj = st.selectbox(T["subject_select"], data["subjects"], key="del_subj_box")
                if st.button(f"🗑️ {T['delete']}", key="del_subj_btn"):
                    data["subjects"] = [s for s in data["subjects"] if s != del_subj]
                    data["questions"] = [q for q in data["questions"] if q.get("subject") != del_subj]
                    data["results"] = [r for r in data["results"] if r.get("subject") != del_subj]
                    save_data(data)
                    st.rerun()

        st.divider()

        st.markdown(f"#### {T['add_question']}")
        with st.form("add_q_form", clear_on_submit=True):
            q_subject = st.selectbox(T["subject_select"], data["subjects"])
            q_uz = st.text_area(T["q_uz"])
            q_ru = st.text_area(T["q_ru"])

            col_uz, col_ru = st.columns(2)
            with col_uz:
                st.caption("O'zbekcha variantlar")
                uz_a = st.text_input(f"{T['opt_a']} (UZ)")
                uz_b = st.text_input(f"{T['opt_b']} (UZ)")
                uz_c = st.text_input(f"{T['opt_c']} (UZ)")
                uz_d = st.text_input(f"{T['opt_d']} (UZ)")
            with col_ru:
                st.caption("Варианты на русском")
                ru_a = st.text_input(f"{T['opt_a']} (RU)")
                ru_b = st.text_input(f"{T['opt_b']} (RU)")
                ru_c = st.text_input(f"{T['opt_c']} (RU)")
                ru_d = st.text_input(f"{T['opt_d']} (RU)")

            correct = st.selectbox(T["correct_opt"], ["A", "B", "C", "D"])
            q_sub = st.form_submit_button(T["save_btn"])

            if q_sub and (q_uz or q_ru):
                data["questions"].append({
                    "subject": q_subject,
                    "q_uz": q_uz if q_uz else q_ru,
                    "q_ru": q_ru if q_ru else q_uz,
                    "options_uz": {"A": uz_a, "B": uz_b, "C": uz_c, "D": uz_d},
                    "options_ru": {
                        "A": ru_a if ru_a else uz_a,
                        "B": ru_b if ru_b else uz_b,
                        "C": ru_c if ru_c else uz_c,
                        "D": ru_d if ru_d else uz_d,
                    },
                    "correct": correct,
                })
                save_data(data)
                st.success(T["saved_msg"])
                st.rerun()

        st.divider()

        filter_subj_q = st.selectbox(
            T["subject_filter"],
            [T["all_subjects"]] + data["subjects"],
            key="filter_q_subject",
        )
        filtered_questions = [
            (orig_idx, q)
            for orig_idx, q in enumerate(data["questions"])
            if filter_subj_q == T["all_subjects"] or q.get("subject") == filter_subj_q
        ]

        st.markdown(f"#### {T['questions_list']} ({len(filtered_questions)})")
        for display_num, (orig_idx, q) in enumerate(filtered_questions, start=1):
            subj_label = q.get("subject", data["subjects"][0])
            with st.expander(f"{display_num}. [{subj_label}] {q['q_uz']} / {q['q_ru']}"):
                st.write("UZ:", q["options_uz"])
                st.write("RU:", q["options_ru"])
                st.write(f"**{T['correct_opt']}: {q['correct']}**")
                if st.button(f"{T['delete']} #{display_num}", key=f"del_q_{orig_idx}"):
                    data["questions"].pop(orig_idx)
                    save_data(data)
                    st.rerun()

    with tab3:
        st.caption(T["grading_rule_info"])
        groups = sorted(list(set(s["group"] for s in data["students"])))
        f_col1, f_col2 = st.columns(2)
        selected_group = f_col1.selectbox(T["group_filter"], [T["all_groups"]] + groups)
        selected_subject_res = f_col2.selectbox(
            T["subject_filter"],
            [T["all_subjects"]] + data["subjects"],
            key="res_subj_filter",
        )

        groups_to_render = groups if selected_group == T["all_groups"] else [selected_group]
        default_subj = data["subjects"][0] if data.get("subjects") else "Umumiy fan"

        photo_col_cfg = {
            T["col_photo"]: st.column_config.ImageColumn(
                label=T["col_photo"],
                width="small",
            )
        }

        if not groups_to_render:
            st.info(T["no_students_in_group"])
        else:
            for g_idx, grp_name in enumerate(groups_to_render):
                grp_students = [s for s in data["students"] if s["group"] == grp_name]
                df_grp = build_group_report_df(
                    group_students=grp_students,
                    results=data["results"],
                    selected_subject=selected_subject_res,
                    default_subj=default_subj,
                    T=T,
                )

                passed_pct, not_passed_pct, passed_cnt, not_passed_cnt = compute_group_pass_fail_rates(
                    group_students=grp_students,
                    results=data["results"],
                    selected_subject=selected_subject_res,
                    T=T,
                )

                with st.container(border=True):
                    st.markdown(f"### 👥 {grp_name} — {T['group_window']}")
                    if df_grp.empty:
                        st.info(T["no_students_in_group"])
                    else:
                        scored_df = df_grp[df_grp[T["col_correct"]] != "-"]
                        avg_pct = (
                            round(scored_df[T["col_percent"]].mean(), 1)
                            if not scored_df.empty
                            else 0.0
                        )

                        m1, m2, m3, m4 = st.columns(4)
                        m1.metric(
                            T["passed_pct_label"],
                            f"{passed_pct}%",
                            f"{passed_cnt} / {len(grp_students)}",
                        )
                        m2.metric(
                            T["not_passed_pct_label"],
                            f"{not_passed_pct}%",
                            f"{not_passed_cnt} / {len(grp_students)}",
                        )
                        m3.metric(T["group_avg"], f"{avg_pct}%")
                        m4.metric(T["col_attempt"], len(scored_df))

                        st.dataframe(
                            df_grp,
                            use_container_width=True,
                            row_height=THUMBNAIL_ROW_HEIGHT,
                            column_config=photo_col_cfg,
                        )

                        export_df = df_grp.drop(columns=[T["col_photo"]], errors="ignore")
                        csv_data = export_df.to_csv(index=False).encode("utf-8-sig")
                        safe_grp_slug = (
                            "".join(ch if ch.isalnum() else "_" for ch in grp_name).strip("_")
                            or "guruh"
                        )
                        st.download_button(
                            label=T["download_doc"],
                            data=csv_data,
                            file_name=f"natijalar_{safe_grp_slug}_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
                            mime="text/csv",
                            key=f"dl_grp_{g_idx}_{safe_grp_slug}",
                        )

        if data["teachers"]:
            with st.container(border=True):
                st.markdown(f"### {T['teachers_results_window']}")
                df_tr_res = build_teacher_report_df(
                    teachers=data["teachers"],
                    results=data["results"],
                    selected_subject=selected_subject_res,
                    T=T,
                )
                if df_tr_res.empty:
                    st.info(T["no_teachers"])
                else:
                    st.dataframe(
                        df_tr_res,
                        use_container_width=True,
                        row_height=THUMBNAIL_ROW_HEIGHT,
                        column_config=photo_col_cfg,
                    )
                    tr_export_df = df_tr_res.drop(columns=[T["col_photo"]], errors="ignore")
                    tr_csv = tr_export_df.to_csv(index=False).encode("utf-8-sig")
                    st.download_button(
                        label=T["download_teacher_doc"],
                        data=tr_csv,
                        file_name=f"oqituvchilar_natijalari_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
                        mime="text/csv",
                        key="dl_teachers_res",
                    )

        st.info(T["print_tip"])

        st.divider()
        json_bytes = json.dumps(data, ensure_ascii=False, indent=4).encode("utf-8")
        st.download_button(
            label=T["download_json"],
            data=json_bytes,
            file_name=f"platform_data_backup_{datetime.now().strftime('%Y%m%d_%H%M')}.json",
            mime="application/json",
        )
        st.caption(T["json_tip"])

        st.markdown(f"#### {T['restore_json_title']}")
        uploaded_json = st.file_uploader("JSON", type=["json"], label_visibility="collapsed")
        if uploaded_json is not None:
            if st.button(T["restore_json_btn"]):
                try:
                    raw_backup = json.loads(uploaded_json.getvalue().decode("utf-8"))
                    if isinstance(raw_backup, dict):
                        restored = _normalize_data(raw_backup)
                        save_data(restored, force_supabase=True)
                        st.success(T["restore_json_ok"])
                        st.rerun()
                    else:
                        st.error(T["restore_json_err"])
                except Exception:
                    st.error(T["restore_json_err"])

    with tab4:
        st.markdown(f"#### {T['change_pass_title']}")
        with st.form("change_admin_pass_form", clear_on_submit=True):
            curr_p = st.text_input(T["current_pass"], type="password")
            new_p1 = st.text_input(T["new_pass"], type="password")
            new_p2 = st.text_input(T["confirm_new_pass"], type="password")
            upd_btn = st.form_submit_button(T["update_pass_btn"])

            if upd_btn:
                if not verify_password(curr_p, data.get("admin_auth")):
                    st.error(T["wrong_current_pass"])
                elif len(new_p1) < 6:
                    st.error(T["pass_too_short"])
                elif new_p1 != new_p2:
                    st.error(T["pass_mismatch"])
                else:
                    data["admin_auth"] = hash_password(new_p1)
                    save_data(data)
                    st.success(T["pass_updated"])

# ================= O'QUVCHI VA O'QITUVCHI TEST PANELI =================
elif st.session_state.auth_role in ("student", "teacher"):
    current_role = st.session_state.auth_role
    user_obj = st.session_state.current_user

    top_c1, top_c2 = st.columns([5, 1])
    with top_c1:
        if current_role == "teacher":
            st.subheader(
                f"{T['student_welcome']}, {user_obj['name']}! ({T['your_subject']}: {user_obj['subject']})"
            )
        else:
            st.subheader(
                f"{T['student_welcome']}, {user_obj['name']}! ({T['your_group']}: {user_obj['group']})"
            )
    with top_c2:
        if st.button(T["logout_btn"], use_container_width=True):
            st.session_state.active_test = None
            st.session_state.pre_test_photo = None
            st.session_state.auth_role = None
            st.session_state.current_user = None
            st.rerun()

    if st.session_state.time_expired_notice:
        st.warning(T["time_expired_msg"])
        st.session_state.time_expired_notice = False

    if st.session_state.last_finished_record:
        fin = st.session_state.last_finished_record
        wrong_cnt = max(0, int(fin["total"]) - int(fin["score"]))
        st.success(
            f"{fin['subject']} ({format_attempt_label(fin.get('attempt_num', 1), T)}): "
            f"{T['col_correct']}: {fin['score']} | {T['col_wrong']}: {wrong_cnt} "
            f"({fin['percent']}%) — {format_grade_label(fin.get('grade', 2), T)}"
        )

    active = st.session_state.active_test

    if active is not None:
        elapsed = int(time.time() - active["start_ts"])
        remaining = max(0, active["duration"] - elapsed)
        mins, secs = divmod(remaining, 60)

        if remaining <= 0:
            saved_rec = finalize_and_save_test(
                user_info=user_obj,
                user_role=current_role,
                subject_name=active["subject"],
                attempt_num=active["attempt_num"],
                prepared_questions=active["questions"],
                answers_map=st.session_state,
                data=data,
                photo_data_url=active.get("photo_data_url"),
            )
            st.session_state.active_test = None
            st.session_state.pre_test_photo = None
            st.session_state.last_finished_record = saved_rec
            st.session_state.time_expired_notice = True
            st.rerun()

        st.markdown(
            f"### 📘 {active['subject']} — {format_attempt_label(active['attempt_num'], T)}"
        )

        st.components.v1.html(
            f"""
            <div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:10px;
                        background:#fef2f2; border:1px solid #fecaca; border-radius:8px; padding:10px 14px; margin-bottom:8px;
                        font-family:sans-serif;">
                <div style="font-size:17px; font-weight:700; color:#b91c1c;">
                    ⏳ {T['timer_label']}: <span id="cd_timer">{mins:02d}:{secs:02d}</span>
                </div>
                <div style="display:flex; align-items:center; gap:12px;">
                    <span id="cheat_status" style="font-size:13px; font-weight:600; color:#991b1b;">
                        🛡️ Nazorat faol (boshqa oynaga o'tish taqiqlangan: 0/3)
                    </span>
                    <button type="button" onclick="enterFullScreen()"
                            style="background:#1d4ed8; color:#fff; border:none; border-radius:6px; padding:6px 12px; cursor:pointer; font-size:13px;">
                        ⛶ To'liq ekran
                    </button>
                </div>
            </div>

            <script>
                let rem = {remaining};
                let warnings = 0;
                const maxWarnings = 3;
                const el = document.getElementById("cd_timer");
                const statusEl = document.getElementById("cheat_status");

                function enterFullScreen() {{
                    const docEl = window.parent.document.documentElement;
                    if (docEl.requestFullscreen && !window.parent.document.fullscreenElement) {{
                        docEl.requestFullscreen().catch(() => {{}});
                    }}
                }}

                enterFullScreen();

                function handleFocusLoss() {{
                    warnings += 1;
                    if (statusEl) {{
                        statusEl.textContent = "⚠️ Ogohlantirish! Boshqa oynaga o'tildi: " + warnings + "/" + maxWarnings;
                    }}
                    if (warnings >= maxWarnings) {{
                        alert("Diqqat! Boshqa oyna yoki saytga 3 marta o'tganingiz sababli test avtomatik yakunlanadi!");
                        const buttons = window.parent.document.querySelectorAll("button");
                        for (const btn of buttons) {{
                            if (btn.innerText && btn.innerText.includes("{T['submit_test']}")) {{
                                btn.click();
                                break;
                            }}
                        }}
                    }} else {{
                        alert("DIQQAT! Test vaqtida boshqa sayt yoki dasturga o'tish taqiqlangan (" + warnings + "/" + maxWarnings + "). Yana takrorlansa test avtomatik yopiladi!");
                    }}
                }}

                window.parent.document.addEventListener("visibilitychange", () => {{
                    if (window.parent.document.hidden) {{
                        handleFocusLoss();
                    }}
                }});

                window.parent.document.addEventListener("contextmenu", (e) => e.preventDefault());

                const interval = setInterval(() => {{
                    if (rem <= 0) {{
                        clearInterval(interval);
                        window.parent.location.reload();
                        return;
                    }}
                    rem -= 1;
                    const m = String(Math.floor(rem / 60)).padStart(2, "0");
                    const s = String(rem % 60).padStart(2, "0");
                    if (el) el.textContent = m + ":" + s;
                }}, 1000);
            </script>
            """,
            height=62,
        )

        with st.form(f"test_form_{current_role}_{active['subject']}_{active['attempt_num']}"):
            for idx, q in enumerate(active["questions"]):
                q_text = q["q_uz"] if st.session_state.lang == "uz" else q["q_ru"]
                opts = q["options_uz"] if st.session_state.lang == "uz" else q["options_ru"]
                st.markdown(f"**{idx + 1}. {q_text}**")
                st.radio(
                    label=f"q_lbl_{idx}",
                    options=["A", "B", "C", "D"],
                    format_func=lambda opt, d=opts: f"{opt}) {d.get(opt, '')}",
                    index=None,
                    key=f"q_{idx}",
                    label_visibility="collapsed",
                )
                st.write("")

            submitted_test = st.form_submit_button(
                f"✅ {T['submit_test']}", use_container_width=True
            )
            if submitted_test:
                saved_rec = finalize_and_save_test(
                    user_info=user_obj,
                    user_role=current_role,
                    subject_name=active["subject"],
                    attempt_num=active["attempt_num"],
                    prepared_questions=active["questions"],
                    answers_map=st.session_state,
                    data=data,
                    photo_data_url=active.get("photo_data_url"),
                )
                st.session_state.active_test = None
                st.session_state.pre_test_photo = None
                st.session_state.last_finished_record = saved_rec
                st.rerun()

    else:
        if current_role == "teacher":
            chosen_subject = user_obj["subject"]
            st.info(f"📘 {T['your_subject']}: **{chosen_subject}**")
        else:
            chosen_subject = st.selectbox(T["choose_test_subject"], data["subjects"])

        subject_questions = [q for q in data["questions"] if q.get("subject") == chosen_subject]

        user_subj_results = sorted(
            [
                r
                for r in data["results"]
                if r.get("role", "student") == current_role
                and r["login"] == user_obj["login"]
                and r.get("subject") == chosen_subject
            ],
            key=lambda r: (r.get("attempt_num", 1), r.get("date", "")),
        )

        attempts_count = len(user_subj_results)
        max_total_attempts = 1 + MAX_RETAKES
        retakes_used = max(0, attempts_count - 1)
        retakes_left = max(0, MAX_RETAKES - retakes_used)

        st.info(T["test_info_banner"].format(n=MAX_QUESTIONS_PER_TEST))

        captured_photo_url = None
        if subject_questions and attempts_count < max_total_attempts:
            with st.container(border=True):
                st.markdown(f"#### {T['face_capture_title']}")
                st.caption(T["face_capture_desc"])
                cam_img = st.camera_input(
                    T["face_camera_label"],
                    key=f"cam_snap_{current_role}_{user_obj['login']}_{chosen_subject}_{attempts_count + 1}",
                )
                if cam_img is not None:
                    encoded_url = encode_photo_data_url(cam_img)
                    if encoded_url:
                        st.session_state.pre_test_photo = encoded_url
                        captured_photo_url = encoded_url
                        st.success(T["face_captured_ok"])
                else:
                    st.session_state.pre_test_photo = None
                    st.warning(T["face_required_msg"])

        if not subject_questions:
            st.warning(T["no_questions"])
        else:
            if attempts_count == 0:
                if st.button(
                    f"▶️ {T['start_test']}",
                    use_container_width=True,
                    disabled=(captured_photo_url is None),
                ):
                    shuffled_q = prepare_shuffled_questions(subject_questions, MAX_QUESTIONS_PER_TEST)
                    st.session_state.active_test = {
                        "subject": chosen_subject,
                        "attempt_num": 1,
                        "start_ts": time.time(),
                        "duration": TEST_DURATION_SECONDS,
                        "questions": shuffled_q,
                        "photo_data_url": captured_photo_url,
                    }
                    st.session_state.last_finished_record = None
                    st.rerun()

        st.divider()
        st.markdown(f"#### {T['retake_section_title']} — **{chosen_subject}**")

        if user_subj_results:
            hist_rows = []
            for r in user_subj_results:
                score_val = int(r.get("score", 0))
                total_val = int(r.get("total", MAX_QUESTIONS_PER_TEST))
                wrong_val = max(0, total_val - score_val)
                g_val = int(r.get("grade", calculate_grade(score_val, total_val)))
                p_val = bool(r.get("passed", is_grade_passed(g_val)))
                hist_rows.append({
                    T["col_attempt"]: format_attempt_label(int(r.get("attempt_num", 1)), T),
                    T["col_status"]: T["status_passed"] if p_val else T["status_not_passed"],
                    T["col_grade"]: format_grade_label(g_val, T),
                    T["col_correct"]: score_val,
                    T["col_wrong"]: wrong_val,
                    T["col_percent"]: r["percent"],
                    T["col_date"]: r["date"],
                })
            st.dataframe(number_df_from_one(pd.DataFrame(hist_rows)), use_container_width=True)

            if retakes_left > 0 and subject_questions:
                st.info(T["retakes_left_msg"].format(n=retakes_left))
                if st.button(
                    f"{T['retake_test']} ({format_attempt_label(attempts_count + 1, T)})",
                    use_container_width=True,
                    disabled=(captured_photo_url is None),
                ):
                    shuffled_q = prepare_shuffled_questions(subject_questions, MAX_QUESTIONS_PER_TEST)
                    st.session_state.active_test = {
                        "subject": chosen_subject,
                        "attempt_num": attempts_count + 1,
                        "start_ts": time.time(),
                        "duration": TEST_DURATION_SECONDS,
                        "questions": shuffled_q,
                        "photo_data_url": captured_photo_url,
                    }
                    st.session_state.last_finished_record = None
                    st.rerun()
            elif retakes_left == 0:
                st.caption(T["no_retakes_left"])
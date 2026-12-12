import hashlib
import json
import os
import secrets
from typing import Optional
from datetime import datetime
import pandas as pd
import streamlit as st
from supabase import Client, create_client

st.set_page_config(page_title="Onlayn Test Platformasi", page_icon="🎓", layout="wide")

DB_FILE = "platform_data.json"
STORE_KEY = "main_data"


def hash_password(password: str, salt: Optional[str] = None) -> dict:
    if salt is None:
        salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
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
        "questions": [],
        "results": [],
    }
    loaded = dict(raw_loaded) if isinstance(raw_loaded, dict) else {}

    for k, v in default_data.items():
        if k not in loaded:
            loaded[k] = v

    default_subj = loaded["subjects"][0] if loaded.get("subjects") else "Umumiy fan"
    if not loaded.get("subjects"):
        loaded["subjects"] = [default_subj]

    for q in loaded.get("questions", []):
        if not q.get("subject"):
            q["subject"] = default_subj
        elif q["subject"] not in loaded["subjects"]:
            loaded["subjects"].append(q["subject"])

    for r in loaded.get("results", []):
        if not r.get("subject"):
            r["subject"] = default_subj

    return loaded


def load_data() -> dict:
    sb = get_supabase_client()

    if sb is not None:
        try:
            res = (
                sb.table("platform_store")
                .select("value")
                .eq("key", STORE_KEY)
                .limit(1)
                .execute()
            )
            if res.data and len(res.data) > 0:
                val = res.data[0].get("value")
                if isinstance(val, str):
                    val = json.loads(val)
                return _normalize_data(val)
        except Exception as e:
            st.warning(f"Supabase'dan o'qishda xatolik, lokal fayl tekshirilmoqda: {e}")

    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            return _normalize_data(loaded)
        except Exception:
            pass

    return _normalize_data(None)


def save_data(data: dict) -> None:
    normalized = _normalize_data(data)
    sb = get_supabase_client()

    if sb is not None:
        try:
            sb.table("platform_store").upsert(
                {
                    "key": STORE_KEY,
                    "value": normalized,
                    "updated_at": datetime.utcnow().isoformat() + "Z",
                },
                on_conflict="key",
            ).execute()
        except Exception as e:
            st.error(f"Supabase'ga saqlashda xatolik: {e}")

    try:
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(normalized, f, ensure_ascii=False, indent=4)
    except Exception:
        pass


def build_group_report_df(group_students: list[dict], results: list[dict], selected_subject: str, default_subj: str, T: dict) -> pd.DataFrame:
    rows = []
    if selected_subject == T["all_subjects"]:
        for st_item in group_students:
            st_results = [r for r in results if r["login"] == st_item["login"]]
            if st_results:
                for res in st_results:
                    rows.append({
                        T["col_name"]: st_item["name"],
                        T["col_group"]: st_item["group"],
                        T["col_subject"]: res.get("subject", default_subj),
                        T["col_status"]: T["status_passed"],
                        T["col_score"]: f"{res['score']} / {res['total']}",
                        T["col_percent"]: res["percent"],
                        T["col_date"]: res["date"],
                    })
            else:
                rows.append({
                    T["col_name"]: st_item["name"],
                    T["col_group"]: st_item["group"],
                    T["col_subject"]: "-",
                    T["col_status"]: T["status_not_passed"],
                    T["col_score"]: "-",
                    T["col_percent"]: 0.0,
                    T["col_date"]: "-",
                })
    else:
        for st_item in group_students:
            res = next(
                (
                    r for r in results
                    if r["login"] == st_item["login"] and r.get("subject") == selected_subject
                ),
                None,
            )
            if res:
                rows.append({
                    T["col_name"]: st_item["name"],
                    T["col_group"]: st_item["group"],
                    T["col_subject"]: selected_subject,
                    T["col_status"]: T["status_passed"],
                    T["col_score"]: f"{res['score']} / {res['total']}",
                    T["col_percent"]: res["percent"],
                    T["col_date"]: res["date"],
                })
            else:
                rows.append({
                    T["col_name"]: st_item["name"],
                    T["col_group"]: st_item["group"],
                    T["col_subject"]: selected_subject,
                    T["col_status"]: T["status_not_passed"],
                    T["col_score"]: "-",
                    T["col_percent"]: 0.0,
                    T["col_date"]: "-",
                })
    return pd.DataFrame(rows)


data = load_data()

TEXTS = {
    "uz": {
        "title": "🎓 Onlayn Test Platformasi",
        "role_select": "Kirish turini tanlang:",
        "role_student": "O'quvchi",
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
        "status_not_passed": "❌ Topshirmagan",
        "download_doc": "📥 Ushbu guruh natijalarini yuklab olish (CSV/Excel)",
        "download_json": "💾 Bazani saqlash uchun yuklab olish (platform_data.json)",
        "json_tip": "Ma'lumotlar Supabase bulut bazasida avtomatik saqlanadi; zaxira nusxa uchun JSON faylni ham yuklab olishingiz mumkin.",
        "print_tip": "🖨️ PDF/Qog'ozga chiqarish uchun klaviaturada Ctrl + P tugmasini bosing.",
        "group_avg": "Guruh o'rtacha ko'rsatkichi",
        "passed_count": "Topshirganlar",
        "not_passed_count": "Topshirmaganlar",
        "student_welcome": "Xush kelibsiz",
        "your_group": "Guruhingiz",
        "choose_test_subject": "Test topshirish uchun fanni tanlang:",
        "already_taken": "Siz ushbu fan bo'yicha testni topshirib bo'lgansiz!",
        "your_score": "Sizning natijangiz",
        "submit_test": "Testni yakunlash va yuborish",
        "no_questions": "Tanlangan fan bo'yicha hozircha test savollari kiritilmagan.",
        "col_name": "F.I.Sh",
        "col_group": "Guruh",
        "col_subject": "Fan",
        "col_status": "Holati",
        "col_score": "To'g'ri javoblar",
        "col_percent": "Foiz (%)",
        "col_date": "Sana",
    },
    "ru": {
        "title": "🎓 Онлайн Тест Платформа",
        "role_select": "Выберите роль для входа:",
        "role_student": "Ученик",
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
        "json_tip": "Данные автоматически сохраняются в облачной базе Supabase; при необходимости можно скачать резервную копию в JSON.",
        "print_tip": "🖨️ Для печати или сохранения в PDF нажмите Ctrl + P на клавиатуре.",
        "group_avg": "Средний показатель группы",
        "passed_count": "Сдали тест",
        "not_passed_count": "Не сдали тест",
        "student_welcome": "Добро пожаловать",
        "your_group": "Ваша группа",
        "choose_test_subject": "Выберите предмет для прохождения теста:",
        "already_taken": "Вы уже прошли тест по этому предмету!",
        "your_score": "Ваш результат",
        "submit_test": "Завершить и отправить тест",
        "no_questions": "По выбранному предмету вопросы пока не добавлены.",
        "col_name": "Ф.И.О",
        "col_group": "Группа",
        "col_subject": "Предмет",
        "col_status": "Статус",
        "col_score": "Правильные ответы",
        "col_percent": "Процент (%)",
        "col_date": "Дата",
    },
}

if "lang" not in st.session_state:
    st.session_state.lang = "uz"
if "auth_role" not in st.session_state:
    st.session_state.auth_role = None
if "current_student" not in st.session_state:
    st.session_state.current_student = None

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
        role = st.radio(T["role_select"], [T["role_student"], T["role_admin"]], horizontal=True)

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
        else:
            st_login = st.text_input(T["login"])
            st_pass = st.text_input(T["password"], type="password")
            if st.button(T["enter_btn"], use_container_width=True):
                matched = next(
                    (s for s in data["students"] if s["login"] == st_login and s["password"] == st_pass),
                    None,
                )
                if matched:
                    st.session_state.auth_role = "student"
                    st.session_state.current_student = matched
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

    tab1, tab2, tab3, tab4 = st.tabs([
        T["tab_students"],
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
                if any(s["login"] == login for s in data["students"]):
                    st.warning(T["exists_msg"])
                else:
                    data["students"].append({
                        "name": name.strip(),
                        "group": group.strip(),
                        "login": login.strip(),
                        "password": password.strip(),
                    })
                    save_data(data)
                    st.success(T["saved_msg"])
                    st.rerun()

        st.markdown(f"#### {T['students_list']}")
        if data["students"]:
            df_students = pd.DataFrame(data["students"])
            st.dataframe(df_students, use_container_width=True)

            del_login = st.selectbox(T["delete"], [s["login"] for s in data["students"]])
            if st.button(f"🗑️ {T['delete']}"):
                data["students"] = [s for s in data["students"] if s["login"] != del_login]
                data["results"] = [r for r in data["results"] if r["login"] != del_login]
                save_data(data)
                st.rerun()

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

                with st.container(border=True):
                    st.markdown(f"### 👥 {grp_name} — {T['group_window']}")
                    if df_grp.empty:
                        st.info(T["no_students_in_group"])
                    else:
                        passed_df = df_grp[df_grp[T["col_status"]] == T["status_passed"]]
                        avg_pct = round(passed_df[T["col_percent"]].mean(), 1) if not passed_df.empty else 0.0

                        m1, m2, m3 = st.columns(3)
                        m1.metric(T["group_avg"], f"{avg_pct}%")
                        m2.metric(T["passed_count"], len(passed_df))
                        m3.metric(T["not_passed_count"], len(df_grp) - len(passed_df))

                        st.dataframe(df_grp, use_container_width=True)

                        csv_data = df_grp.to_csv(index=False).encode("utf-8-sig")
                        safe_grp_slug = "".join(ch if ch.isalnum() else "_" for ch in grp_name).strip("_") or "guruh"
                        st.download_button(
                            label=T["download_doc"],
                            data=csv_data,
                            file_name=f"natijalar_{safe_grp_slug}_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
                            mime="text/csv",
                            key=f"dl_grp_{g_idx}_{safe_grp_slug}",
                        )

            st.info(T["print_tip"])

        st.divider()
        json_bytes = json.dumps(data, ensure_ascii=False, indent=4).encode("utf-8")
        st.download_button(
            label=T["download_json"],
            data=json_bytes,
            file_name=DB_FILE,
            mime="application/json",
        )
        st.caption(T["json_tip"])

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

# ================= O'QUVCHI PANELI =================
elif st.session_state.auth_role == "student":
    student = st.session_state.current_student
    top_c1, top_c2 = st.columns([5, 1])
    with top_c1:
        st.subheader(f"{T['student_welcome']}, {student['name']}! ({T['your_group']}: {student['group']})")
    with top_c2:
        if st.button(T["logout_btn"], use_container_width=True):
            st.session_state.auth_role = None
            st.session_state.current_student = None
            st.rerun()

    chosen_subject = st.selectbox(T["choose_test_subject"], data["subjects"])
    subject_questions = [q for q in data["questions"] if q.get("subject") == chosen_subject]

    existing_res = next(
        (
            r for r in data["results"]
            if r["login"] == student["login"] and r.get("subject") == chosen_subject
        ),
        None,
    )

    if existing_res:
        st.success(T["already_taken"])
        st.metric(
            label=f"{T['your_score']} ({chosen_subject})",
            value=f"{existing_res['score']} / {existing_res['total']} ({existing_res['percent']}%)",
        )
    elif not subject_questions:
        st.warning(T["no_questions"])
    else:
        with st.form(f"student_test_form_{chosen_subject}"):
            user_answers = {}
            for idx, q in enumerate(subject_questions):
                q_text = q["q_uz"] if st.session_state.lang == "uz" else q["q_ru"]
                opts = q["options_uz"] if st.session_state.lang == "uz" else q["options_ru"]

                st.markdown(f"**{idx+1}. {q_text}**")
                options_display = [f"{k}) {v}" for k, v in opts.items()]
                choice = st.radio(
                    label=f"q_{chosen_subject}_{idx}",
                    options=options_display,
                    label_visibility="collapsed",
                    index=None,
                )
                user_answers[idx] = choice[0] if choice else None
                st.divider()

            submit_btn = st.form_submit_button(T["submit_test"], use_container_width=True)
            if submit_btn:
                score = 0
                total = len(subject_questions)
                for idx, q in enumerate(subject_questions):
                    if user_answers.get(idx) == q["correct"]:
                        score += 1
                percent = round((score / total) * 100, 1)
                data["results"].append({
                    "login": student["login"],
                    "name": student["name"],
                    "group": student["group"],
                    "subject": chosen_subject,
                    "score": score,
                    "total": total,
                    "percent": percent,
                    "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                })
                save_data(data)
                st.rerun()
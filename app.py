import streamlit as st
import pandas as pd
import json
import os
import hashlib
import secrets
from datetime import datetime

st.set_page_config(page_title="Onlayn Test Platformasi", page_icon="🎓", layout="wide")

DB_FILE = "platform_data.json"


def hash_password(password: str, salt: str | None = None) -> dict:
    if salt is None:
        salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return {"salt": salt, "hash": digest}


def verify_password(password: str, auth_record: dict | None) -> bool:
    if not auth_record or not isinstance(auth_record, dict):
        return False
    salt = auth_record.get("salt")
    expected_hash = auth_record.get("hash")
    if not salt or not expected_hash:
        return False
    computed = hash_password(password, salt)["hash"]
    return secrets.compare_digest(computed, expected_hash)


def load_data() -> dict:
    default_data = {
        "admin_auth": None,  # Birinchi kirishda admin o'rnatadi: {"salt": ..., "hash": ...}
        "students": [],
        "questions": [],
        "results": [],
    }
    if os.path.exists(DB_FILE):
        with open(DB_FILE, "r", encoding="utf-8") as f:
            loaded = json.load(f)
            for k, v in default_data.items():
                if k not in loaded:
                    loaded[k] = v
            return loaded
    return default_data


def save_data(data: dict) -> None:
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)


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
        "tab_questions": "📝 Test Savollari",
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
        "status_passed": "✅ Topshirgan",
        "status_not_passed": "❌ Topshirmagan",
        "download_doc": "📥 Natijalarni hujjat (CSV/Excel) shaklida yuklab olish",
        "print_tip": "🖨️ PDF/Qog'ozga chiqarish uchun klaviaturada Ctrl + P tugmasini bosing.",
        "group_avg": "Guruh o'rtacha ko'rsatkichi",
        "passed_count": "Topshirganlar",
        "not_passed_count": "Topshirmaganlar",
        "student_welcome": "Xush kelibsiz",
        "your_group": "Guruhingiz",
        "already_taken": "Siz ushbu testni topshirib bo'lgansiz!",
        "your_score": "Sizning natijangiz",
        "submit_test": "Testni yakunlash va yuborish",
        "no_questions": "Hozircha test savollari kiritilmagan.",
        "col_name": "F.I.Sh",
        "col_group": "Guruh",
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
        "tab_questions": "📝 Вопросы теста",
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
        "status_passed": "✅ Сдал(а)",
        "status_not_passed": "❌ Не сдал(а)",
        "download_doc": "📥 Скачать результаты в виде документа (CSV/Excel)",
        "print_tip": "🖨️ Для печати или сохранения в PDF нажмите Ctrl + P на клавиатуре.",
        "group_avg": "Средний показатель группы",
        "passed_count": "Сдали тест",
        "not_passed_count": "Не сдали тест",
        "student_welcome": "Добро пожаловать",
        "your_group": "Ваша группа",
        "already_taken": "Вы уже прошли этот тест!",
        "your_score": "Ваш результат",
        "submit_test": "Завершить и отправить тест",
        "no_questions": "Вопросы теста пока не добавлены.",
        "col_name": "Ф.И.О",
        "col_group": "Группа",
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
        T["tab_questions"],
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
        st.markdown(f"#### {T['add_question']}")
        with st.form("add_q_form", clear_on_submit=True):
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

        st.markdown(f"#### {T['questions_list']} ({len(data['questions'])})")
        for idx, q in enumerate(data["questions"]):
            with st.expander(f"{idx+1}. {q['q_uz']} / {q['q_ru']}"):
                st.write("UZ:", q["options_uz"])
                st.write("RU:", q["options_ru"])
                st.write(f"**{T['correct_opt']}: {q['correct']}**")
                if st.button(f"{T['delete']} #{idx+1}", key=f"del_q_{idx}"):
                    data["questions"].pop(idx)
                    save_data(data)
                    st.rerun()

    with tab3:
        groups = sorted(list(set(s["group"] for s in data["students"])))
        selected_group = st.selectbox(T["group_filter"], [T["all_groups"]] + groups)

        report_rows = []
        for st_item in data["students"]:
            if selected_group != T["all_groups"] and st_item["group"] != selected_group:
                continue
            res = next((r for r in data["results"] if r["login"] == st_item["login"]), None)
            if res:
                report_rows.append({
                    T["col_name"]: st_item["name"],
                    T["col_group"]: st_item["group"],
                    T["col_status"]: T["status_passed"],
                    T["col_score"]: f"{res['score']} / {res['total']}",
                    T["col_percent"]: res["percent"],
                    T["col_date"]: res["date"],
                })
            else:
                report_rows.append({
                    T["col_name"]: st_item["name"],
                    T["col_group"]: st_item["group"],
                    T["col_status"]: T["status_not_passed"],
                    T["col_score"]: "-",
                    T["col_percent"]: 0.0,
                    T["col_date"]: "-",
                })

        if report_rows:
            df_report = pd.DataFrame(report_rows)
            passed_df = df_report[df_report[T["col_status"]] == T["status_passed"]]
            avg_pct = round(passed_df[T["col_percent"]].mean(), 1) if not passed_df.empty else 0.0

            m1, m2, m3 = st.columns(3)
            m1.metric(T["group_avg"], f"{avg_pct}%")
            m2.metric(T["passed_count"], len(passed_df))
            m3.metric(T["not_passed_count"], len(df_report) - len(passed_df))

            st.dataframe(df_report, use_container_width=True)

            csv_data = df_report.to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                label=T["download_doc"],
                data=csv_data,
                file_name=f"test_natijalari_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
                mime="text/csv",
            )
            st.info(T["print_tip"])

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

    existing_res = next((r for r in data["results"] if r["login"] == student["login"]), None)

    if existing_res:
        st.success(T["already_taken"])
        st.metric(
            label=T["your_score"],
            value=f"{existing_res['score']} / {existing_res['total']} ({existing_res['percent']}%)",
        )
    elif not data["questions"]:
        st.warning(T["no_questions"])
    else:
        with st.form("student_test_form"):
            user_answers = {}
            for idx, q in enumerate(data["questions"]):
                q_text = q["q_uz"] if st.session_state.lang == "uz" else q["q_ru"]
                opts = q["options_uz"] if st.session_state.lang == "uz" else q["options_ru"]

                st.markdown(f"**{idx+1}. {q_text}**")
                options_display = [f"{k}) {v}" for k, v in opts.items()]
                choice = st.radio(
                    label=f"q_{idx}",
                    options=options_display,
                    label_visibility="collapsed",
                    index=None,
                )
                user_answers[idx] = choice[0] if choice else None
                st.divider()

            submit_btn = st.form_submit_button(T["submit_test"], use_container_width=True)
            if submit_btn:
                score = 0
                total = len(data["questions"])
                for idx, q in enumerate(data["questions"]):
                    if user_answers.get(idx) == q["correct"]:
                        score += 1
                percent = round((score / total) * 100, 1)
                data["results"].append({
                    "login": student["login"],
                    "name": student["name"],
                    "group": student["group"],
                    "score": score,
                    "total": total,
                    "percent": percent,
                    "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                })
                save_data(data)
                st.rerun()
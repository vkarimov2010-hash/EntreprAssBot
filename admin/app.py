"""Streamlit admin panel for document management."""

import os
import threading
import time
import streamlit as st
import requests

FASTAPI_URL = os.getenv("FASTAPI_URL", "http://localhost:8000")

# Page config
st.set_page_config(
    page_title="Помощник предпринимателя — Админ",
    page_icon="📄",
    layout="wide",
)

st.title("Административная панель — Помощник предпринимателя")

# Таймауты увеличены: первый запрос может занять 60+ сек (загрузка модели эмбеддингов)
API_TIMEOUT_GET = 120
API_TIMEOUT_POST = 180


def api_get(path: str, params=None, headers=None):
    try:
        r = requests.get(f"{FASTAPI_URL}{path}", params=params, headers=headers, timeout=API_TIMEOUT_GET)
        r.raise_for_status()
        return r.json()
    except requests.exceptions.RequestException as e:
        st.error(f"Ошибка API: {e}")
        return None


def api_put(path: str, json=None, headers=None):
    try:
        r = requests.put(f"{FASTAPI_URL}{path}", json=json, headers=headers, timeout=API_TIMEOUT_GET)
        r.raise_for_status()
        return r.json()
    except requests.exceptions.RequestException as e:
        st.error(f"Ошибка API: {e}")
        return None


def api_post(path: str, data=None, files=None):
    try:
        if files:
            r = requests.post(f"{FASTAPI_URL}{path}", data=data, files=files, timeout=API_TIMEOUT_POST)
        else:
            r = requests.post(f"{FASTAPI_URL}{path}", json=data, timeout=API_TIMEOUT_GET)
        r.raise_for_status()
        return r.json()
    except requests.exceptions.RequestException as e:
        st.error(f"Ошибка API: {e}")
        return None


def api_patch(path: str, json=None):
    try:
        r = requests.patch(f"{FASTAPI_URL}{path}", json=json, timeout=API_TIMEOUT_GET)
        r.raise_for_status()
        return r.json()
    except requests.exceptions.RequestException as e:
        st.error(f"Ошибка API: {e}")
        return None


def api_delete(path: str):
    try:
        r = requests.delete(f"{FASTAPI_URL}{path}", timeout=API_TIMEOUT_GET)
        r.raise_for_status()
        return r.json()
    except requests.exceptions.RequestException as e:
        st.error(f"Ошибка API: {e}")
        return None


# Sidebar navigation
pages = ["Загрузка документа", "Управление документами", "Поиск / Тестирование"]
try:
    r = requests.get(f"{FASTAPI_URL}/admin/settings/status", timeout=10)
    settings_status = r.json() or {} if r.ok else {}
except Exception:
    settings_status = {}
if settings_status.get("enabled"):
    pages.append("Настройки системы")
page = st.sidebar.radio("Раздел", pages)


if page == "Загрузка документа":
    st.header("Загрузка документа")
    st.caption("Поддерживаются форматы: PDF, DOCX, TXT")

    uploaded_file = st.file_uploader("Выберите файл", type=["pdf", "docx", "txt"])

    # Проверка похожих имён при выборе файла
    similar_warning = None
    if uploaded_file:
        similar_resp = api_get("/admin/documents/check-similar", params={"filename": uploaded_file.name})
        if similar_resp and similar_resp.get("similar"):
            similar_warning = similar_resp

    title = st.text_input("Название", placeholder="Постановление о грантах...")
    date = st.text_input("Дата", placeholder="31.12.2024", help="Формат: ДД.ММ.ГГГГ")
    number = st.text_input("Номер", placeholder="№ 123")

    # Папка: выбор из существующих или ввод новой
    folders = api_get("/admin/folders") or []
    folder_options = ["(без папки)"] + sorted(folders)
    folder_choice = st.selectbox("Папка", folder_options)
    new_folder = st.text_input("Или введите новую папку", placeholder="Название папки (оставьте пустым, чтобы использовать выбранную)")
    folder = new_folder.strip() if new_folder and new_folder.strip() else (folder_choice if folder_choice != "(без папки)" else None)

    # Категория: выбор из существующих или ввод своей
    base_categories = ["МСП", "Самозанятые", "Торговля", "Строительство", "Другое"]
    existing_categories = api_get("/admin/categories") or []
    category_options = sorted(set(base_categories + existing_categories))
    category_choice = st.selectbox("Категория", ["(без категории)"] + category_options)
    new_category = st.text_input("Или введите свою категорию", placeholder="Название категории (оставьте пустым для выбранной)")
    category = new_category.strip() if new_category and new_category.strip() else (category_choice if category_choice != "(без категории)" else None)

    tags = st.text_input("Теги (через запятую)", placeholder="грант, фермерство")

    if similar_warning:
        st.warning(
            f"⚠️ {similar_warning.get('message', '')}\n\n"
            + "\n".join(
                f"• {s.get('filename', '')} — {s.get('title', '')} ({s.get('match', '')})"
                for s in similar_warning.get("similar", [])
            )
        )
        st.caption("Проверьте, не дублируете ли вы документ. При необходимости измените название или папку.")

    if st.button("Загрузить и обработать") and uploaded_file:
        if not title:
            title = uploaded_file.name
        files = {"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type or "application/octet-stream")}
        data = {
            "title": title,
            "folder": folder or "",
            "date": date or "",
            "number": number or "",
            "category": category,
            "tags": tags or "",
        }

        result_container = {"value": None, "error": None}

        def do_upload():
            try:
                r = requests.post(
                    f"{FASTAPI_URL}/admin/documents/upload",
                    data=data,
                    files=files,
                    timeout=API_TIMEOUT_POST,
                )
                r.raise_for_status()
                result_container["value"] = r.json()
            except requests.exceptions.RequestException as e:
                result_container["error"] = str(e)

        thread = threading.Thread(target=do_upload)
        thread.start()

        progress_bar = st.progress(0, text="Отправка файла...")
        max_progress = 0.95
        step = 0.03
        interval = 0.8

        while thread.is_alive():
            if "upload_progress" not in st.session_state:
                st.session_state.upload_progress = 0
            st.session_state.upload_progress = min(
                st.session_state.upload_progress + step,
                max_progress
            )
            progress_bar.progress(
                st.session_state.upload_progress,
                text="Обработка: извлечение текста → эмбеддинги → сохранение в Qdrant..."
            )
            time.sleep(interval)

        if "upload_progress" in st.session_state:
            del st.session_state.upload_progress
        progress_bar.progress(1.0, text="Готово!")
        time.sleep(0.2)
        progress_bar.empty()

        if result_container["error"]:
            st.error(f"Ошибка API: {result_container['error']}")
        elif result_container["value"]:
            result = result_container["value"]
            st.success(f"Документ загружен! Чанков: {result.get('chunks_count', 0)}")


elif page == "Управление документами":
    st.header("Управление документами")

    filter_active = st.radio("Фильтр", ["Все", "Только активные", "Только неактивные"], horizontal=True)
    is_active_param = None
    if filter_active == "Только активные":
        is_active_param = True
    elif filter_active == "Только неактивные":
        is_active_param = False

    folders = api_get("/admin/folders") or []
    folder_options = ["Все папки", "(без папки)"] + sorted(folders)
    filter_folder = st.selectbox("Папка", folder_options)
    folder_param = None
    if filter_folder == "(без папки)":
        folder_param = ""
    elif filter_folder != "Все папки":
        folder_param = filter_folder

    categories = api_get("/admin/categories") or []
    category_options = ["Все категории", "(без категории)"] + sorted(categories)
    filter_category = st.selectbox("Категория", category_options)
    category_param = None
    if filter_category == "(без категории)":
        category_param = ""
    elif filter_category != "Все категории":
        category_param = filter_category

    all_tags = api_get("/admin/tags") or []
    filter_tags = st.multiselect("Теги (любой из выбранных)", all_tags, default=[])
    tags_param = ",".join(filter_tags) if filter_tags else None

    params = {}
    if is_active_param is not None:
        params["is_active"] = is_active_param
    if folder_param is not None:
        params["folder"] = folder_param
    if category_param is not None:
        params["category"] = category_param
    if tags_param:
        params["tags"] = tags_param
    docs = api_get("/admin/documents", params=params if params else None)

    if docs:
        for d in docs:
            with st.container():
                col1, col2, col3 = st.columns([3, 1, 1])
                with col1:
                    st.write(f"**{d['title']}**")
                    folder_str = d.get("folder") or "(без папки)"
                    category_str = d.get("category") or "(без категории)"
                    doc_tags = d.get("tags") or []
                    tags_str = ", ".join(doc_tags) if doc_tags else "(нет)"
                    st.caption(
                        f"ID: {d['id']} | {d['filename']} | Папка: {folder_str} | "
                        f"Категория: {category_str} | Теги: {tags_str} | Чанков: {d.get('chunk_count', 0)}"
                    )
                    # Выбор папки для документа
                    move_options = ["(без папки)"] + sorted(set(folders + [d.get("folder") or ""]) - {""})
                    current = d.get("folder") or "(без папки)"
                    idx = move_options.index(current) if current in move_options else 0
                    new_f = st.selectbox("Папка", move_options, index=idx, key=f"folder_{d['id']}")
                    move_to_new = st.text_input("Или новая папка", key=f"newfolder_{d['id']}", placeholder="")
                    target_folder = move_to_new.strip() if move_to_new and move_to_new.strip() else (None if new_f == "(без папки)" else new_f)
                    if target_folder != (d.get("folder") or None):
                        if st.button("Применить", key=f"apply_folder_{d['id']}"):
                            api_patch(f"/admin/documents/{d['id']}/folder", json={"folder": target_folder})
                            st.rerun()
                with col2:
                    status = "Деактивировать" if d["is_active"] else "Активировать"
                    if st.button(status, key=f"toggle_{d['id']}"):
                        api_patch(f"/admin/documents/{d['id']}/toggle")
                        st.rerun()
                with col3:
                    if st.button("Удалить", key=f"del_{d['id']}"):
                        api_delete(f"/admin/documents/{d['id']}")
                        st.rerun()
                st.divider()
    else:
        st.info("Нет документов")


elif page == "Настройки системы":
    st.header("Настройки системы")
    st.caption("Редактирование промпта бота и контактов. Требуется пароль сисадмина.")

    if "sysadmin_auth" not in st.session_state:
        st.session_state.sysadmin_auth = False
    if "sysadmin_password" not in st.session_state:
        st.session_state.sysadmin_password = ""

    if not st.session_state.sysadmin_auth:
        pwd = st.text_input("Пароль сисадмина", type="password", key="sysadmin_pwd_input")
        if st.button("Войти"):
            if pwd:
                verify = api_post("/admin/settings/verify", data={"password": pwd})
                if verify and verify.get("ok"):
                    st.session_state.sysadmin_auth = True
                    st.session_state.sysadmin_password = pwd
                    st.rerun()
                else:
                    st.error("Неверный пароль")
            else:
                st.warning("Введите пароль")
    else:
        if st.button("Выйти"):
            st.session_state.sysadmin_auth = False
            st.session_state.sysadmin_password = ""
            st.rerun()

        headers = {"X-Admin-Password": st.session_state.sysadmin_password}
        data = api_get("/admin/settings", headers=headers)
        if data:
            system_prompt = st.text_area(
                "Системный промпт бота",
                value=data.get("system_prompt", ""),
                height=150,
                help="Инструкция для LLM. Используется при генерации ответов.",
            )
            support_phone = st.text_input(
                "Телефон поддержки",
                value=data.get("support_phone", ""),
                placeholder="+7 (34767) 5-00-00",
            )
            st.subheader("Токены (только для просмотра)")
            tokens = data.get("tokens_masked", {})
            for k, v in tokens.items():
                st.text(f"{k}: {v}")
            st.caption("Токены задаются в .env. Для изменения перезапустите контейнер с обновлённым .env.")

            if st.button("Сохранить"):
                result = api_put(
                    "/admin/settings",
                    json={"system_prompt": system_prompt, "support_phone": support_phone},
                    headers=headers,
                )
                if result:
                    st.success("Настройки сохранены")


elif page == "Поиск / Тестирование":
    st.header("Поиск и тестирование")
    st.caption("Проверьте, как бот отвечает на вопросы")

    query = st.text_input("Введите вопрос", placeholder="Какие гранты доступны для МСП?")
    if st.button("Проверить") and query:
        with st.spinner("Поиск..."):
            result = api_get("/admin/search", params={"query": query})
        if result:
            st.subheader("Найденные фрагменты")
            for i, c in enumerate(result.get("chunks", []), 1):
                with st.expander(f"Чанк {i} (score: {c.get('score', 0):.2f})"):
                    st.text(c.get("content", "")[:500] + "..." if len(c.get("content", "")) > 500 else c.get("content", ""))
            st.subheader("Ответ")
            st.write(result.get("response", "—"))

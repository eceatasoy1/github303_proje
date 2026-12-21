"""Qever AI frontend, written in Python with Streamlit.

Run: python -m streamlit run app.py   (the backend must be running on port 8000)

Streamlit runs this file from top to bottom after every click. Values that must
survive between two runs are kept in st.session_state.
"""
import datetime as dt
import re

import altair as alt
import pandas as pd
import streamlit as st

import api_client as api

PAGES = ["Panel", "Yükle", "Galeri", "İstatistik"]
QUALITY = {"good": "İyi", "medium": "Orta", "bad": "Kötü"}
QUALITY_ICONS = {"good": "🟢", "medium": "🟠", "bad": "🔴"}
QUALITY_COLORS = ["#22a06b", "#d9911a", "#d64545"]
CORAL = "#ef6a4c"
SORTS = {"newest": "En yeni", "score_desc": "Puan: yüksekten düşüğe", "score_asc": "Puan: düşükten yükseğe"}
MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz",
          "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
UPLOAD_ERRORS = {
    "Unsupported format": "Desteklenmeyen format",
    "File too large": "Dosya çok büyük",
    "Image too large": "Resim çok büyük",
    "Unreadable image": "Resim okunamadı",
    "Upload failed": "Yükleme başarısız",
}
PAGE_SIZE = 24  # photos shown in the gallery before "Daha fazla"


# --- Small helpers ---
def plain(text: str) -> str:
    """Show user text as it is: escape the characters Markdown would change."""
    return re.sub(r"([\\`*_{}\[\]()#+\-!$~:<>|])", r"\\\1", text)


def format_date(value: str | None) -> str:
    if not value:
        return ""
    day = dt.date.fromisoformat(value)
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def quality_label(photo: dict) -> str:
    if photo["status"] == "processing":
        return "⏳ Analizde"
    if photo["status"] == "failed":
        return "⚠️ Analiz edilemedi"
    quality = photo["quality_class"]
    return f"{QUALITY_ICONS[quality]} {QUALITY[quality]} · {photo['quality_score']:.0f}"


@st.cache_data(max_entries=500, show_spinner=False)
def load_image(url: str, uploaded_at: str) -> bytes:
    """Cached, so an image is downloaded once. uploaded_at tells reused addresses apart."""
    return api.get_image(url)


def show_image(photo: dict, key: str) -> None:
    try:
        st.image(load_image(photo[key], photo["uploaded_at"]), width="stretch")
    except api.ApiError:
        st.caption("Resim yüklenemedi")


def open_page(name: str) -> None:
    st.session_state.page = name


# --- Dialogs ---
@st.dialog("Yeni etkinlik")
def new_event_dialog() -> None:
    with st.form("new_event", border=False):
        name = st.text_input("Etkinlik adı")
        date = st.date_input("Tarih", format="DD.MM.YYYY")
        location = st.text_input("Konum")
        guests = st.number_input("Misafir sayısı", min_value=0, max_value=1_000_000, step=1)
        submitted = st.form_submit_button("Oluştur", type="primary")
    if not submitted:
        return
    if not name.strip():
        st.error("Etkinlik adı boş olamaz.")
        return
    try:
        event = api.create_event(name.strip(), date.isoformat(), location.strip() or None, int(guests))
    except api.ApiError as err:
        st.error(str(err))
        return
    st.session_state.select_event = event["id"]
    st.rerun()


@st.dialog("Etkinliği sil")
def delete_event_dialog(event: dict) -> None:
    st.write(f"**{plain(event['name'])}** ve bütün fotoğrafları silinsin mi? Bu işlem geri alınamaz.")
    if st.button("Evet, sil", type="primary"):
        try:
            api.delete_event(event["id"])
        except api.ApiError as err:
            st.error(str(err))
            return
        st.rerun()


@st.dialog("Fotoğraf detayı", width="large")
def photo_dialog(photo: dict) -> None:
    image, details = st.columns([3, 2])
    with image:
        show_image(photo, "url")
    with details:
        st.subheader(plain(photo["filename"]))
        st.write(quality_label(photo))
        if photo["status"] == "done":
            st.write(f"Netlik: **%{photo['sharpness'] * 100:.0f}**")
            st.write(f"Parlaklık: **%{photo['brightness'] * 100:.0f}**")
            st.write(f"Bulunan yüz: **{photo['faces']}**")
        st.write(f"Boyut: **{photo['width']}×{photo['height']}**")
        if st.button("Fotoğrafı sil"):
            try:
                api.delete_photo(photo["id"])
            except api.ApiError as err:
                st.error(str(err))
                return
            st.rerun()


# --- Shared parts ---
def photo_grid(photos: list[dict], columns: int, key: str) -> None:
    for start in range(0, len(photos), columns):
        row = st.columns(columns)
        for column, photo in zip(row, photos[start:start + columns]):
            with column.container(border=True):
                show_image(photo, "thumbnail_url")
                st.write(quality_label(photo))
                if st.button("Detay", key=f"{key}_{photo['id']}", width="stretch"):
                    photo_dialog(photo)


@st.fragment(run_every=2)
def watch_analysis(event_id: int, waiting: int) -> None:
    """Runs every 2 seconds and refreshes the page when an analysis has finished."""
    st.info(f"{waiting} fotoğraf analiz ediliyor…", icon="⏳")
    try:
        now = sum(p["status"] == "processing" for p in api.get_photos(event_id))
    except api.ApiError:
        return  # try again in 2 seconds
    if now != waiting:
        st.rerun()


# --- Pages ---
def dashboard_page(event: dict, photos: list[dict]) -> None:
    stats = api.get_stats(event["id"])
    title, actions = st.columns([3, 2], vertical_alignment="bottom")
    with title:
        st.title(plain(event["name"]))
        details = [format_date(event["date"]), plain(event["location"] or "")]
        st.caption(" · ".join(d for d in details if d))
    with actions.container(horizontal=True, horizontal_alignment="right"):
        if st.button("Etkinliği sil"):
            delete_event_dialog(event)
        st.button("Fotoğraf yükle", type="primary", on_click=open_page, args=["Yükle"])

    columns = st.columns(4)
    columns[0].metric("📷 Fotoğraf", stats["photo_count"], border=True)
    columns[1].metric("🎬 Video", stats["video_count"], border=True)
    columns[2].metric("👥 Misafir", stats["guest_count"], border=True)
    columns[3].metric("✨ Ort. kalite", stats["avg_quality"], border=True)

    st.subheader("Son yüklenenler")
    if photos:
        photo_grid(photos[:6], columns=6, key="recent")
    else:
        st.write("Henüz fotoğraf yok.")


def upload_page(event: dict, photos: list[dict]) -> None:
    st.title("Fotoğraf yükle")
    st.caption("Yüklenen fotoğraflar Python tarafında analiz edilip kalite sınıfına ayrılır.")
    with st.form("upload", clear_on_submit=True):
        files = st.file_uploader("Fotoğraflar", type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True)
        submitted = st.form_submit_button("Yükle", type="primary")

    if submitted and not files:
        st.warning("Önce en az bir fotoğraf seç.")
    elif submitted:
        uploaded, errors = [], []
        progress = st.progress(0.0)
        for number, file in enumerate(files, start=1):
            progress.progress(number / len(files), text=f"{number}/{len(files)} yükleniyor")
            try:
                result = api.upload_photo(event["id"], file.name, file.getvalue())
            except api.ApiError as err:
                errors.append(f"{file.name}: {err}")
                continue
            uploaded += [photo["id"] for photo in result["uploaded"]]
            errors += [f"{f['filename']}: {UPLOAD_ERRORS.get(f['error'], f['error'])}" for f in result["failed"]]
        st.session_state.last_upload = {"event_id": event["id"], "ids": uploaded, "errors": errors}
        st.rerun()

    last = st.session_state.get("last_upload")
    if not last or last["event_id"] != event["id"]:
        return
    for error in last["errors"]:
        st.error(plain(error))
    for photo in photos:
        if photo["id"] in last["ids"]:
            with st.container(border=True):
                image, name, result = st.columns([1, 6, 2], vertical_alignment="center")
                with image:
                    show_image(photo, "thumbnail_url")
                name.write(plain(photo["filename"]))
                result.write(quality_label(photo))


def gallery_page(event: dict) -> None:
    st.title("Galeri")
    left, middle, right = st.columns([3, 2, 2], vertical_alignment="bottom")
    quality = left.segmented_control("Kalite", list(QUALITY), format_func=QUALITY.get, help="Boş bırakırsan hepsi görünür")
    search = middle.text_input("Dosya adı ara")
    sort = right.selectbox("Sıralama", list(SORTS), format_func=SORTS.get)

    photos = api.get_photos(event["id"], quality, sort)
    photos = [p for p in photos if search.strip().lower() in p["filename"].lower()]
    st.caption(f"{len(photos)} fotoğraf")
    if not photos:
        st.write("Gösterilecek fotoğraf yok.")
        return

    shown = st.session_state.setdefault("shown", PAGE_SIZE)
    photo_grid(photos[:shown], columns=4, key="gallery")
    if len(photos) > shown and st.button("Daha fazla göster"):
        st.session_state.shown += PAGE_SIZE
        st.rerun()


def bar_chart(data: pd.DataFrame, x: str, y: str, color) -> alt.Chart:
    return alt.Chart(data).mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6).encode(
        x=alt.X(f"{x}:N", sort=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y(f"{y}:Q", axis=alt.Axis(tickMinStep=1, format="d")),
        color=color,
        tooltip=[x, y],
    ).properties(height=280)


def stats_page(event: dict) -> None:
    st.title("İstatistikler")
    st.caption("Pandas ve NumPy ile hesaplanan etkinlik analizleri.")
    stats = api.get_stats(event["id"])
    if not stats["photo_count"]:
        st.write("Grafikler için önce fotoğraf yükle.")
        return

    left, right = st.columns(2)
    with left.container(border=True):
        st.subheader("Kalite dağılımı")
        data = pd.DataFrame({
            "Kalite": list(QUALITY.values()),
            "Fotoğraf": [stats["quality_distribution"][q] for q in QUALITY],
        })
        chart = alt.Chart(data).mark_arc(innerRadius=65).encode(
            theta="Fotoğraf:Q",
            color=alt.Color("Kalite:N", scale=alt.Scale(domain=list(QUALITY.values()), range=QUALITY_COLORS),
                            legend=alt.Legend(orient="bottom", title=None)),
            tooltip=["Kalite", "Fotoğraf"],
        ).properties(height=280)
        st.altair_chart(chart, width="stretch")
    with right.container(border=True):
        st.subheader("Saatlik yükleme")
        data = pd.DataFrame(stats["uploads_by_hour"]).rename(columns={"hour": "Saat", "count": "Fotoğraf"})
        st.altair_chart(bar_chart(data, "Saat", "Fotoğraf", alt.value(CORAL)), width="stretch")
    with st.container(border=True):
        st.subheader("Kalite puanı dağılımı")
        data = pd.DataFrame(stats["score_histogram"]).rename(columns={"range": "Puan", "count": "Fotoğraf"})
        colors = alt.Color("Puan:N", legend=None, scale=alt.Scale(
            domain=list(data["Puan"]), range=["#d64545", "#e07a3f", "#d9911a", "#7fae4e", "#22a06b"]))
        st.altair_chart(bar_chart(data, "Puan", "Fotoğraf", colors), width="stretch")


# --- Main program ---
def main() -> None:
    st.set_page_config(page_title="Qever AI", page_icon="📸", layout="wide")

    if not api.is_online():
        st.title("Qever AI")
        st.error(f"Backend'e ulaşılamıyor ({api.BASE_URL}). `backend` klasöründe şu komutla başlat:")
        st.code(".venv/bin/uvicorn app.main:app --port 8000", language="bash")
        st.button("Tekrar dene")
        return

    events = {event["id"]: event for event in api.get_events()}
    # A new event is selected here, before the select box below is drawn.
    if "select_event" in st.session_state:
        st.session_state.event_id = st.session_state.pop("select_event")
    if st.session_state.get("event_id") not in events:
        st.session_state.pop("event_id", None)

    with st.sidebar:
        st.title("📸 Qever :primary[AI]")
        if events:
            st.selectbox("Etkinlik", list(events), key="event_id", format_func=lambda i: events[i]["name"])
        if st.button("+ Yeni etkinlik", width="stretch"):
            new_event_dialog()
        st.caption("🟢 Backend bağlı")

    if not events:
        st.title("Etkinlik yok")
        st.write("Başlamak için soldan yeni bir etkinlik oluştur.")
        return

    event = events[st.session_state.event_id]
    page = st.segmented_control("Sayfa", PAGES, key="page", default="Panel", required=True,
                                label_visibility="collapsed")

    photos = api.get_photos(event["id"])
    waiting = sum(photo["status"] == "processing" for photo in photos)
    if waiting:
        watch_analysis(event["id"], waiting)

    if page == "Panel":
        dashboard_page(event, photos)
    elif page == "Yükle":
        upload_page(event, photos)
    elif page == "Galeri":
        gallery_page(event)
    else:
        stats_page(event)


try:
    main()
except api.ApiError as error:
    st.error(f"{error}. Sayfayı yenileyip tekrar dene.")

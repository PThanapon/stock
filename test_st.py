import pandas as pd
import streamlit as st
import zxingcpp
from PIL import Image
from pathlib import Path

CODE = "รหัสซื้อขาย"
NAME = "ชื่อสินค้า"
ACTUAL = "สต.จริง (ลัง)"



def load(file):
    df = pd.read_excel(file, sheet_name="เช็คสต็อก", header=[0, 1], dtype={CODE: str})
    df.columns = [
        top if str(bottom).startswith("Unnamed") else f"{top} {bottom}"
        for top, bottom in df.columns
    ]
    return df

def norm(code):
    return str(code).strip().removesuffix(".0").lstrip("0")


st.set_page_config(page_title="นับสต็อก", layout="wide")
st.title("นับสต็อก")

EXCEL_DIR = Path(__file__).parent / "excel"

source = st.radio("แหล่งไฟล์", ["อัปโหลดไฟล์ใหม่", "เลือกไฟล์ที่มีอยู่"], horizontal=True)

if source == "อัปโหลดไฟล์ใหม่":
    file = st.file_uploader("อัปโหลดไฟล์ Excel", type=["xlsx"])
    if file is None:
        st.stop()
    file_id = file.file_id
else:
    # Skip Excel's temporary lock files (~$name.xlsx); newest first
    files = sorted(
        (p for p in EXCEL_DIR.glob("*.xlsx") if not p.name.startswith("~$")),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not files:
        st.info("ไม่พบไฟล์ Excel ในโฟลเดอร์ excel/")
        st.stop()
    file = st.selectbox(
        "เลือกไฟล์",
        options=files,
        index=None,
        format_func=lambda p: p.name,
        placeholder="พิมพ์ชื่อไฟล์เพื่อค้นหา",
    )
    if file is None:
        st.stop()
    file_id = f"{file.name}:{file.stat().st_mtime}"

# Load once per file, so typed values survive reruns
if st.session_state.get("file_id") != file_id:
    df = load(file)
    df[ACTUAL] = pd.to_numeric(df[ACTUAL], errors="coerce")
    st.session_state.df = df
    st.session_state.file_id = file_id
    st.session_state.pop("picked", None)  # row index from the old file

df = st.session_state.df

mode = st.radio("สแกนบาร์โค้ด", ["ปิด", "กล้อง", "อัปโหลดรูป"], horizontal=True)
photo = None
if mode == "กล้อง":
    photo = st.camera_input("ถ่ายภาพบาร์โค้ด")
elif mode == "อัปโหลดรูป":
    photo = st.file_uploader(
        "ถ่ายหรือเลือกรูปบาร์โค้ด", type=["jpg", "jpeg", "png"], key="barcode_photo"
    )

# Process each photo once, so it doesn't override later manual searches
if photo is not None and st.session_state.get("scan_id") != photo.file_id:
    st.session_state.scan_id = photo.file_id
    results = zxingcpp.read_barcodes(Image.open(photo))
    if not results:
        st.warning("อ่านบาร์โค้ดไม่ได้ ลองถ่ายใหม่ให้ชัดและใกล้ขึ้น")
    else:
        text = results[0].text
        print(type(text))
        matches = df.index[df[CODE].map(norm) == norm(text)]
        if len(matches):
            st.session_state.picked = matches[0]  # must be set before the selectbox
            st.success(f"พบสินค้า: {text}")
        else:
            st.session_state.picked = None
            st.warning(f"ไม่พบบาร์โค้ด {text} ในรายการ")

picked = st.selectbox(
    "ค้นหาชื่อสินค้าหรือบาร์โค้ด",
    options=df.index,
    index=None,
    format_func=lambda i: f"{df.at[i, NAME]} ({df.at[i, CODE]})",
    placeholder="พิมพ์เพื่อค้นหา หรือเลือกจากรายการ",
    key="picked",
)
only_missing = st.checkbox("แสดงเฉพาะรายการที่ยังไม่ได้กรอก")

mask = pd.Series(True, index=df.index)
if picked is not None:
    mask &= df.index == picked
if only_missing:
    mask &= df[ACTUAL].isna()

# A form keeps rows from jumping around while you type
with st.form("count"):
    edited = st.data_editor(
        df[mask],
        hide_index=True,
        disabled=[c for c in df.columns if c != ACTUAL],
        column_config={ACTUAL: st.column_config.NumberColumn(min_value=0, step=1)},
        width="stretch",
    )
    if st.form_submit_button("บันทึก"):
        df.loc[edited.index, ACTUAL] = edited[ACTUAL]
        st.rerun()

st.write(f"กรอกแล้ว {df[ACTUAL].notna().sum()} จาก {len(df)} รายการ")

col = df.columns[-2].split()[1]
col = col[:col.index("(")][4:]

new_df = df.copy().iloc[:,[0,-1]]
new_df['คลัง'] = 19
new_df["สต.จริง (ลัง)"] = pd.to_numeric(new_df["สต.จริง (ลัง)"], errors="coerce").round().astype("Int64")
csv_name = Path(file.name).with_suffix(".csv").name

st.download_button(
    "ดาวน์โหลด CSV",
    new_df.to_csv(index=False, header=False).encode("utf-8-sig"),
    file_name=csv_name,
    mime="text/csv",
)
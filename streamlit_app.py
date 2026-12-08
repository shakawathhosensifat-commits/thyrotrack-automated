"""Cloud launcher for the reviewed ThyroTrack 6 source bundle.
Only synthetic demonstration is enabled on the cloud.
"""
import os
import sys
import runpy
import tempfile
import hashlib
from pathlib import Path
from zipfile import ZipFile
import streamlit as st

ROOT = Path(__file__).resolve().parent
BUNDLE = ROOT / "ThyroTrack_6_Automated_Streamlit.zip"
REQUIRED = (
    "streamlit_app.py", "automation.py", "features.py", "inference.py",
    "validation.json", "model.joblib",
)
if not BUNDLE.is_file():
    st.set_page_config(page_title="ThyroTrack | Setup", layout="wide")
    st.title("ThyroTrack 6 · Research Studio")
    st.info("The GitHub branch and Streamlit launcher are ready. The reviewed application bundle still needs to be uploaded to the repository.")
    st.code(BUNDLE.name, language=None)
    st.warning("Do not upload patient recordings, laboratory records, or credentials. Keep fitted model artifacts private unless approved for public release.")
    st.stop()

@st.cache_resource
def prepare(bundle_hash):
    tmp = tempfile.TemporaryDirectory(prefix="thyrotrack_cloud_")
    dest = Path(tmp.name)
    with ZipFile(BUNDLE) as archive:
        for name in REQUIRED:
            info = archive.getinfo(name)
            if info.file_size > 10_000_000:
                raise ValueError("Unexpected bundle size.")
            (dest / name).write_bytes(archive.read(info))
    return tmp

os.environ.pop("THYROTRACK_LOCAL_USB", None)
tmp = prepare(hashlib.sha256(BUNDLE.read_bytes()).hexdigest())
folder = tmp.name
if folder not in sys.path:
    sys.path.insert(0, folder)
runpy.run_path(str(Path(folder) / "streamlit_app.py"), run_name="__main__")
